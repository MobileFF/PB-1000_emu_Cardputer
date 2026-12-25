"""
PB-1000 Emulator - M5Stack Cardputer entry point.

Boots ROM -> runs CPU -> updates the LCD -> reads the built-in keyboard ->
drives BEEP, with profile selection, disk-swap (Fn+6), the emulator
settings menu (Fn+7), NTP/WiFi time sync, and cursor-key auto-repeat wired
in. Still narrower in scope than main.py (the Pico entry point) — no touch
input or joystick input, since Cardputer has neither piece of hardware.

mp/boot_session.py, mp/disk_select_ui.py, and mp/emulator_menu.py turned
out to already be entirely hd61700.get_last_key()-scancode-driven
internally (fkbar is an optional param, checked with `if fkbar is not
None`), so they work as-is over the physical keyboard with no touch
dependency — boot_session.select_profile_ui() needed one small addition
(an optional poll_fn callback) since Cardputer's keyboard has no
background polling the way Pico's USB HID does; see that function's
docstring. Unlike main.py, there's no GUI+F6/F7 gating for the menu/disk
actions — Fn+6/Fn+7 are the *only* way to produce those scancodes on this
keyboard at all (see mp/cardputer_keymap.py), so there's no risk of an
ordinary keypress accidentally triggering them.

Reuses main_boot.py's create_system() / load_default_roms() /
configure_c_keyboard() and all of main_runtime.py unchanged — none of
that is RP2040-specific. Only display/keyboard/BEEP/RS-232C construction
is Cardputer-specific (main_boot_cardputer.py).
"""
import gc
import sys
import time
import hd61700

from config import load_config, get_bool, get_int, get_str
from boot_session import scan_profiles, get_profile_dir, select_profile_ui
from main_boot import create_system, load_default_roms, configure_c_keyboard
from main_input import CursorRepeatManager
from main_boot_cardputer import (
    init_display_cardputer,
    init_cardputer_keyboard,
    init_cardputer_peripherals,
)
from main_runtime import (
    run_cpu_slice,
    service_pio_uart_bridge,
    service_timer_ticks,
    service_timer_realtime,
    update_frame_if_due,
)
from main_cleanup import dump_shutdown_state


class _MenuKeyboardShim:
    """Minimal stand-in for main_input.KeyboardInputManager, whose only use
    inside emulator_menu.py is enqueue_key() for the NEWALL menu action
    (System submenu).

    enqueue_key() itself only presses and records the coordinate — it must
    NOT sleep/release here, since it's called from deep inside the menu's
    blocking loop where CPU stepping is fully paused (main() blocks on the
    menu; run_cpu_slice() isn't being called at all). A press-then-
    time.sleep_ms()-then-release done entirely within that window never
    executes a single CPU instruction in between, so the ROM can't see the
    transition — by the time main() resumes stepping, the key has already
    been released. Release is deferred to service(), called from the main
    loop once CPU stepping has actually resumed (see its call site)."""

    def __init__(self):
        self._pending = None
        self._pending_ms = 0

    def enqueue_key(self, coord, label):
        row, ki = coord
        hd61700.press_row_ki(row, ki)
        self._pending = (row, ki)
        self._pending_ms = time.ticks_ms()

    def service(self, now, hold_ms=120):
        """Call once per main-loop iteration. Releases a pending key once
        it's been held for hold_ms of real (CPU-stepped) time."""
        if self._pending is not None and time.ticks_diff(now, self._pending_ms) >= hold_ms:
            row, ki = self._pending
            hd61700.release_row_ki(row, ki)
            self._pending = None


def main(max_runtime_ms=None):
    # Pre-reserve a contiguous ROM-sized block before heap fragmentation
    # sets in, same trick as main.py's main() — released right before
    # load_default_roms() so the freed region can absorb the ~25-32KB
    # single f.read() each ROM file needs. Cardputer's heap is much
    # smaller than the Pico's (see doc/cardputer_guide.md), so this
    # matters even more here: rom1.bin (32KB) reliably failed to load
    # without it.
    gc.collect()
    _rom_reserve = None
    for _sz in (40960, 36864, 33792, 28672, 24576, 20480, 16384):
        try:
            _rom_reserve = bytearray(_sz)
            break
        except MemoryError:
            pass

    print("PB-1000 Emulator (Cardputer) Starting...")
    try:
        print(f"Firmware built: {hd61700.build_time()}")
    except Exception as e:
        print(f"build_time() unavailable: {e}")

    # SD is mounted now (needed for scan_profiles()/select_profile_ui()
    # below, which read /sd/rams/) — unlike the very first integration
    # pass, which deferred it past ROM loading purely for heap headroom.
    # If this ends up causing rom1.bin to fail to load again (see
    # doc/cardputer_guide.md's known-issues), the SD mount here is the
    # first thing to suspect and defer again.
    display_ret = init_display_cardputer(mount_sd=True)
    display = display_ret[0]
    sd_mounted = display_ret[2]

    cfg = load_config()

    # Keyboard is constructed standalone (no `system` needed yet) so
    # select_profile_ui() below can poll it — see
    # main_boot_cardputer.init_cardputer_keyboard()'s docstring.
    keyboard = init_cardputer_keyboard(get_str(cfg, "cardputer", "variant") or "std")

    profiles = scan_profiles()
    default_profile = get_str(cfg, "profile", "default_profile") or "default"
    ui_timeout_ms = get_int(cfg, "profile", "ui_timeout_ms") or 10000
    selected = select_profile_ui(display, profiles, default_profile, ui_timeout_ms,
                                 poll_fn=keyboard.poll, sd_mounted=sd_mounted)
    profile_dir = get_profile_dir(selected) if selected else None
    print(f"Profile: {selected or '(none)'}")
    display.fill_rect(0, 0, display.width, display.height, 0x0000)

    # Merged config (global + profile-specific override), matching main.py's
    # own two-stage load_config() call.
    cfg = load_config(profile_dir)

    system = create_system(display_ret, profile_dir=profile_dir, config=cfg)
    gc.collect()
    print(f"[MEM] after create_system: free={gc.mem_free()}")

    # ROM loading (while the reserved block above is still free memory's
    # least fragmented). No allocations (not even a print()) between
    # releasing the reservation and the actual ROM read — even a small
    # intervening string allocation can carve into the start of the
    # freshly-freed contiguous block (this bit it rom1.bin's 32KB load
    # once already).
    if _rom_reserve is not None:
        del _rom_reserve
        gc.collect()
    _failed_roms = load_default_roms(system)
    gc.collect()
    print(f"[MEM] after load_default_roms: free={gc.mem_free()}")
    if _failed_roms:
        # Missing ROM files don't stop the CPU from starting — it just runs
        # off empty memory instead, which looks like a total, silent hang
        # (PC wandering the whole address space forever, key_input_enabled
        # never True — see doc/cardputer_guide.md's 2026-08-20 entry, which
        # took hours to root-cause the first time this happened on a fresh
        # SD card). Print this loudly up front instead.
        print(f"*** ROM LOAD FAILED: {_failed_roms} — CPU will run on empty "
              f"memory (looks like a hang, not a crash). Copy ROM files to "
              f"/roms/ via mpremote. ***")

    # restore_cpu_state=False (not pb1000.py's default True): boot-time load
    # is unattended (the profile picker can time out with nobody at the
    # keyboard), so it must never be able to resume a bad/inconsistent save
    # with no way to recover. Pico's main.py now defaults to a full resume
    # here too, but only because it also has a "Startup sleep detected"
    # guard in its main loop's first 1.5s as a safety net -- Cardputer
    # doesn't have that guard (yet), so stay conservative here. The
    # emulator menu's user-initiated RAM Load (emulator_menu_ext.py) does
    # use the full resume, since a human is at the keyboard to notice and
    # recover if that particular save turns out to be bad.
    system.load_state(restore_cpu_state=False)
    gc.collect()

    # WiFi & NTP time sync (see main.py's identical block — ntp_sync.py is
    # generic MicroPython `network`/`socket`/`machine.RTC` code with no
    # RP2040/CYW43-specific bits, so it runs as-is here. ESP32-S3 has
    # native WiFi, unlike the Pico 2 which needs the W variant's CYW43
    # radio, so this is if anything simpler on Cardputer than on Pico).
    if get_bool(cfg, "ntp", "enable"):
        ssid = get_str(cfg, "wifi", "ssid")
        password = get_str(cfg, "wifi", "password")
        if ssid:
            has_wifi = False
            try:
                import ntp_sync
                has_wifi = ntp_sync.is_wifi_supported()
            except Exception as e:
                print(f"[NTP] Failed to check WiFi support: {e}")

            if has_wifi:
                print(f"[NTP] Sync initiating for SSID: {ssid}")
                try:
                    ntp_server = get_str(cfg, "ntp", "server") or "pool.ntp.org"
                    tz_offset = get_int(cfg, "ntp", "tz_offset_h")
                    timeout_ms = get_int(cfg, "ntp", "timeout_ms") or 15000
                    success = ntp_sync.ntp_sync_and_set(
                        ssid=ssid,
                        password=password,
                        ntp_server=ntp_server,
                        tz_offset_h=tz_offset,
                        timeout_ms=timeout_ms,
                    )
                    print("[NTP] Sync succeeded." if success else "[NTP] Sync failed.")
                except Exception as e:
                    print(f"[NTP] Error during sync: {e}")
                    sys.print_exception(e)
            else:
                print("[NTP] WiFi hardware not supported on this board. Skipping NTP sync.")

    beep = init_cardputer_peripherals(
        system,
        beep_freq_hz=get_int(cfg, "beep", "freq_hz") or 1000,
        beep_duty=get_int(cfg, "beep", "duty") or 50,
        enable_rs232=get_bool(cfg, "cardputer", "enable_rs232"),
    )

    cpu_core = configure_c_keyboard(system, enable_usb_kbd=True)

    system.power_on()
    # Draw the bezel once up front. force_full_redraw() is otherwise only
    # ever triggered by menu-close/scale-change events (see pb1000.py's
    # draw_bezel()), so without this the LCD area had no surrounding
    # bezel frame until the user happened to open a menu once.
    #
    # release_display() first is required here: LCDControllerC.__init__()
    # already called lcd_c.setup_display() via its own _auto_setup_hw()
    # (during create_system(), above), which hands the CS pin to ESP-IDF's
    # spi_master hardware-automatic GPIO-matrix control. draw_bezel() draws
    # through the *raw* st7789_cardputer.py driver, whose manual CS
    # toggling is a silent no-op once that's happened (no exception,
    # nothing drawn — see lcd_controller_c.py's release_display()
    # docstring). The emulator menu already does exactly this same
    # release-then-draw sequence before opening (see the Fn+7 handler
    # below), which is why its own post-close force_full_redraw() draws
    # the bezel correctly while this one silently didn't before this fix.
    system.lcd.release_display()
    system.force_full_redraw()
    print(f"System initialized. PC={system.pc:#06x}")

    frame_interval_ms     = get_int(cfg, "emulator", "frame_interval_ms") or 33
    active_step_count     = get_int(cfg, "emulator", "active_step_count") or 12000
    sleep_poll_ms         = get_int(cfg, "emulator", "sleep_poll_ms") or 10
    step_timer_tick_steps = get_int(cfg, "emulator", "step_timer_tick_steps") or 40000
    timer_tick_ms         = get_int(cfg, "emulator", "timer_tick_ms") or 1000
    loop_idle_ms          = get_int(cfg, "emulator", "loop_idle_ms") or 0
    step_chunk            = get_int(cfg, "emulator", "step_chunk") or 2048

    _menu_kbd_shim = _MenuKeyboardShim()
    cursor_repeat = CursorRepeatManager()

    tick_step_accum = 0
    frame_time = time.ticks_ms()
    last_timer_tick_ms = frame_time
    run_until = time.ticks_add(frame_time, max_runtime_ms) if max_runtime_ms else None

    try:
        while True:
            if run_until is not None and time.ticks_diff(run_until, time.ticks_ms()) <= 0:
                print("max_runtime_ms reached, stopping.")
                break

            service_pio_uart_bridge(system, cpu_core)

            tick_step_accum += run_cpu_slice(
                system,
                active_steps=active_step_count,
                sleep_ms=sleep_poll_ms,
                step_chunk=step_chunk,
            )

            now = time.ticks_ms()

            keyboard.poll()
            if beep is not None:
                beep.set_on(bool(hd61700.get_beep_state()))
                beep.service()
            _menu_kbd_shim.service(now)
            cursor_repeat.poll(system, now)

            sc = hd61700.get_last_key()
            # Fn+6 (scancode 0x3F) intentionally NOT intercepted here: it's
            # PB-1000's own MENU key, and letting it fall straight through
            # to the CPU (via cardputer_keyboard.poll()'s process_usb_key()
            # above) is how the emulator lets the ROM's MENU screen work.
            # Disk-swap used to be wired to this same key (main_actions.py's
            # handle_disk_swap) but that stole every MENU press for the
            # emulator's own disk picker instead — disabled for now.
            if sc == 0x40:  # Fn+7 -> emulator menu
                gc.collect()
                from emulator_menu import show_emulator_menu
                # release_display(): the menu draws via the raw
                # st7789_cardputer.py driver, not lcd_c's SPI device — see
                # lcd_controller_c.py's release_display() docstring for why
                # this handoff is required on Cardputer (ESP-IDF's SPI
                # driver otherwise keeps CS under hardware control and the
                # raw driver's writes silently go nowhere).
                system.lcd.release_display()
                show_emulator_menu(system, display, None, _menu_kbd_shim, None, cfg,
                                    poll_fn=keyboard.poll)

            frame_time = update_frame_if_due(
                system, now, frame_time, frame_interval_ms=frame_interval_ms,
            )

            if timer_tick_ms > 0:
                last_timer_tick_ms = service_timer_realtime(
                    system, last_timer_tick_ms, ms_per_tick=timer_tick_ms,
                )
            else:
                tick_step_accum = service_timer_ticks(
                    system, tick_step_accum, timer_tick_steps=step_timer_tick_steps,
                )

            time.sleep_ms(loop_idle_ms)

    except KeyboardInterrupt:
        print("\nEmulator stopped by user.")
    except Exception as e:
        print(f"\n*** MAIN LOOP EXCEPTION: {type(e).__name__}: {e}")
        sys.print_exception(e)
    finally:
        dump_shutdown_state(system)

    return system


if __name__ == '__main__':
    main()
