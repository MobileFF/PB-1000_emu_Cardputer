# Cardputer board entry point, frozen as "main.py" so MicroPython auto-runs
# it on every boot (soft reset or true power-on). Kept in its own
# subdirectory (frozen separately from mp/main_cardputer.py) so it doesn't
# collide with mp/main.py, which is the unrelated Pico-target entry point
# living in the same shared mp/ source tree — see
# boards/M5STACK_CARDPUTER/manifest.py.
import main_cardputer

main_cardputer.main()
