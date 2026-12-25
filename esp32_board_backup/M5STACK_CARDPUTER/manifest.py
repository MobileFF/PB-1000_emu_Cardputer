# Inherit the port's default manifest — critically, this freezes
# $(PORT_DIR)/modules, which includes _boot.py (the script that mounts or
# first-time-formats the "vfs" flash partition at boot; see main.c's
# boardctrl_startup()). Omitting this include left the filesystem
# perpetually unformatted (root mounted but every write failed with
# ENODEV) since nothing ever called inisetup.setup().
include("$(PORT_DIR)/boards/manifest.py")

# Freeze mp/cardputer_entry/main.py as the frozen module path "main.py" so
# MicroPython auto-runs it after boot (see main.c's boardctrl_startup(),
# which looks for a module at that exact path). It just dispatches to
# main_cardputer.main() below. This can't be mp/main.py itself — that file
# is the unrelated Pico-target entry point sharing this same mp/ tree, and
# freezing it here would auto-run the wrong platform's code. Without this,
# nothing ever invokes main_cardputer.main() automatically: every prior
# "real machine confirmed" run in this project's history was via an
# interactive `mpremote run main_cardputer.py`, never a persisted boot-time
# entry point (2026-08-19 session).
freeze(
    "/path/to/M5Stack/PB-1000_emu_cardputer/mp/cardputer_entry",
    ("main.py",),
)

# Freeze the PB-1000 emulator's Cardputer-relevant Python modules into the
# firmware image (see mpconfigboard.cmake for why). Source of truth for
# these files is the Google Drive project, not this MicroPython checkout —
# see PB-1000_emu_cardputer/CLAUDE.md.
freeze(
    "/path/to/M5Stack/PB-1000_emu_cardputer/mp",
    (
        "pb1000.py",
        "boot_session.py",
        "main_boot.py",
        "main_cardputer.py",
        "main_boot_cardputer.py",
        "main_runtime.py",
        "main_actions.py",
        "main_cleanup.py",
        "config.py",
        "keymap.py",
        "fdd_storage.py",
        "md100_link.py",
        "md100_volume.py",
        "workarea.py",
        "lcd_controller_c.py",
        "st7789_cardputer.py",
        "draw_text.py",
        "sdcard.py",
        "cardputer_keyboard.py",
        "cardputer_keymap.py",
        "cardputer_adv_keyboard.py",
        "cardputer_beep.py",
        "cardputer_uart.py",
        "emulator_menu.py",
        "emulator_menu_ext.py",
        "disk_select_ui.py",
        "main_input.py",
        "ntp_sync.py",
    ),
)
