"""
PB-1000 Emulator boot profile selection.
Scans /sd/rams/ for profile directories and presents a selection UI on LCD.
"""
import os
import time

PROFILE_ROOT = "/sd/rams"


def scan_profiles():
    """
    Scan /sd/rams/ for profile directories.
    Returns sorted list of profile names. Returns [] if unavailable.
    """
    try:
        entries = os.listdir(PROFILE_ROOT)
    except OSError:
        return []
    profiles = []
    for name in entries:
        try:
            os.stat(PROFILE_ROOT + "/" + name + "/.")
            profiles.append(name)
        except OSError:
            pass
    return sorted(profiles)


def get_profile_dir(name):
    """Return absolute path for a profile name."""
    return PROFILE_ROOT + "/" + name


def select_profile_ui(display, profiles, default, timeout_ms=30000, poll_fn=None,
                      sd_mounted=False):
    """
    Show profile selection UI on LCD.
    Up/Down keys navigate, Enter confirms. Auto-selects default after timeout.
    F1 enters the BIOS-style setup menu (mp/setup_menu.py) to edit pb1000.ini
    on flash/SD/per-profile; that menu either machine.reset()s (on save) or
    returns here (on discard), in which case the picker just redraws.
    F12 offers an escape hatch straight to the REPL without booting (see
    _confirm_exit_to_repl()'s docstring for why this matters on a board
    where main_cardputer.py auto-runs on every boot).
    Returns selected profile name, or None if profiles is empty.

    Always shows the picker (even for a single profile) so there is a
    chance to press F1/F12 before the timeout auto-selects; a
    single-profile list just has one row.

    poll_fn: optional zero-arg callable invoked once per loop iteration
    before reading hd61700.get_last_key(). On the Pico build, USB HID key
    events arrive via a background timer/interrupt independently of this
    loop, so key state is always current. Cardputer's built-in keyboard has
    no such background polling (see mp/cardputer_keyboard.py) — its scan
    must be driven explicitly, which is what poll_fn is for.
    """
    if not profiles:
        return None

    try:
        sel = profiles.index(default)
    except ValueError:
        sel = 0

    max_vis = _max_visible_rows(display)
    scroll = max(0, min(sel, len(profiles) - max_vis))

    _draw_profile_ui(display, profiles, sel, scroll, timeout_ms)
    deadline = time.ticks_add(time.ticks_ms(), timeout_ms)

    try:
        import hd61700
        while True:
            remaining = time.ticks_diff(deadline, time.ticks_ms())
            if remaining <= 0:
                print(f"[Boot] Timeout — auto-selected: {profiles[sel]}")
                return profiles[sel]

            if poll_fn is not None:
                poll_fn()

            sc = hd61700.get_last_key()
            if sc == 0x52:  # Up arrow (wraps to bottom)
                sel = (sel - 1) % len(profiles)
                if sel < scroll:
                    scroll = sel
                elif sel >= scroll + max_vis:            # wrapped to bottom
                    scroll = max(0, sel - max_vis + 1)
                deadline = time.ticks_add(time.ticks_ms(), timeout_ms)
                _draw_profile_ui(display, profiles, sel, scroll, timeout_ms)
            elif sc == 0x51:  # Down arrow (wraps to top)
                sel = (sel + 1) % len(profiles)
                if sel >= scroll + max_vis:
                    scroll = sel - max_vis + 1
                elif sel < scroll:                        # wrapped to top
                    scroll = 0
                deadline = time.ticks_add(time.ticks_ms(), timeout_ms)
                _draw_profile_ui(display, profiles, sel, scroll, timeout_ms)
            elif sc == 0x28:  # Enter
                print(f"[Boot] Selected profile: {profiles[sel]}")
                return profiles[sel]
            elif sc == 0x3A:  # F1 — BIOS-style setup menu
                import sys, gc
                import setup_menu
                setup_menu.run_setup_menu(display, sd_mounted, profiles, poll_fn=poll_fn)
                # Only reached on Discard (Save triggers machine.reset()).
                # Fully unload the module (not just the local name) so its
                # heap is freed for the rest of boot (ROM loading etc. needs
                # large contiguous blocks) — this menu is meant to cost
                # nothing unless F1 is actually used.
                sys.modules.pop('setup_menu', None)
                gc.collect()
                deadline = time.ticks_add(time.ticks_ms(), timeout_ms)
                _draw_profile_ui(display, profiles, sel, scroll, timeout_ms)
            elif sc == 0x45:  # F12 — bail out to the REPL without booting
                if _confirm_exit_to_repl(display, poll_fn):
                    print("[Boot] F12: exiting to REPL without booting.")
                    import sys
                    sys.exit()
                deadline = time.ticks_add(time.ticks_ms(), timeout_ms)
                _draw_profile_ui(display, profiles, sel, scroll, timeout_ms)

            time.sleep_ms(50)
    except Exception as e:
        print(f"[Boot] UI error: {e}, using: {profiles[sel]}")
        return profiles[sel]


# ---- rendering helpers -------------------------------------------------------

# Shared fixed-buffer text helper (see draw_text.py) -- replaces this
# module's old copy, which allocated a buffer sized to the whole string
# (up to ~3.8KB for a full line) on every call.
from draw_text import draw_text as _draw_text


_LIST_TOP = 20
_ROW_H = 14
_FOOTER_MARGIN = 16


def _max_visible_rows(display):
    """How many profile rows fit between the title and the footer — used to
    decide when select_profile_ui() needs to scroll instead of just letting
    the cursor move onto an off-screen (and therefore invisible) entry."""
    return max(1, (display.height - _FOOTER_MARGIN - _LIST_TOP) // _ROW_H)


def _draw_profile_ui(display, profiles, sel, scroll, timeout_ms):
    """Render profile list on LCD using the common ILI9341/ST7796 drawing API (set_window/fill_rect).

    scroll: index of the first visible profile — without this, a list
    longer than fits on screen just silently truncated and the cursor
    could move onto an entry with no way to see it (no scrolling at all)."""
    try:
        W = display.width
        H = display.height

        # Clear screen
        display.fill_rect(0, 0, W, H, 0x0000)

        # Title
        _draw_text(display, 4, 4, "Select Profile:", 0xFFFF)

        # Profile list
        max_vis = _max_visible_rows(display)
        y = _LIST_TOP
        for i in range(scroll, min(len(profiles), scroll + max_vis)):
            name = profiles[i]
            if i == sel:
                display.fill_rect(0, y - 2, W, _ROW_H, 0x0210)  # dark green highlight
                _draw_text(display, 4, y, "> " + name, 0x07E0, 0x0210)
            else:
                _draw_text(display, 4, y, "  " + name, 0xFFFF, 0x0000)
            y += _ROW_H

        # Footer
        secs = (timeout_ms + 999) // 1000
        _draw_text(display, 4, H - 12, f"F1:Setup F12:Exit Auto:{secs}s", 0x7BEF)

    except Exception as e:
        print(f"[Boot] Draw error: {e}")


def _confirm_exit_to_repl(display, poll_fn=None):
    """F12's Yes/No prompt (EXE=yes, BRK=no).

    Recovery escape hatch: a freshly-flashed main_cardputer.py could have a
    bug that hangs later in boot or in the interactive loop, which would
    otherwise leave no way back to the REPL short of a BOOTSEL + full flash
    wipe (main_cardputer.py auto-runs on every boot, so a hang there blocks
    any mpremote reconnect — this project hit exactly that class of bug
    repeatedly during Cardputer bring-up). This screen runs before ROM/RAM
    loading or CPU startup, so it's the safest point to offer a clean way
    out. Raises SystemExit (via sys.exit(), not caught by the caller's
    `except Exception` or by main()'s own try/except) so it unwinds
    straight out of main() to the REPL."""
    import hd61700
    W, H = display.width, display.height
    y0 = H // 2 - 14
    display.fill_rect(0, 0, W, H, 0x0000)
    _draw_text(display, 4, y0 + 4, "Exit to REPL without booting?", 0xFFE0)
    _draw_text(display, 4, y0 + 16, "EXE:yes  BRK:no", 0x7BEF)
    prev_sc = -1
    while True:
        if poll_fn is not None:
            poll_fn()
        sc = hd61700.get_last_key()
        if sc != prev_sc:
            prev_sc = sc
            if sc == 0x28:   # EXE
                return True
            elif sc == 0x29: # BRK
                return False
        time.sleep_ms(30)
