"""
Shared logical keyboard layout for both Cardputer keyboard backends
(standard 74HC138 matrix scan in cardputer_keyboard.py, and Cardputer-ADV
TCA8418 I2C in cardputer_adv_keyboard.py).

Both backends resolve their own hardware-specific electrical position to
the same logical (x, y) grid used by M5Stack's own official M5Cardputer
Arduino library's `_key_value_map[4][14]` (4 logical rows x 14 logical
columns = 56 keys) — see cardputer_keyboard.py's docstring for the
74HC138 (i, j) -> (x, y) formula, and cardputer_adv_keyboard.py's
docstring for the TCA8418 raw-event -> (x, y) remap formula (both taken
directly from M5Stack's official library source, not reverse-engineered).

BASE_XY / FN_XY below translate that (x, y) position into a standard USB
HID scancode, chosen so it flows through mp/keymap.py's existing USB_MAP
/ ADV_MAP unmodified via hd61700.process_usb_key() — see
cardputer_keyboard.py's module docstring for the reasoning behind the
non-obvious choices (Shift -> 0xE2, Ctrl -> 0x47, Fn handled as a local
layer-shift rather than forwarded as a scancode at all).
"""


# 2026-08-21 fix: was 0xE2. Per USB HID convention (and modhd61700.c's
# c_kb_process_usb_key(), which checks scancode==0xE1||0xE5 for shift vs
# 0xE2||0xE6 for alt), 0xE2 is *Left Alt*, not Shift. With the old value,
# holding Cardputer's physical Shift key set host_alt_physical instead of
# host_shift_physical, so current_mod was 2 (Alt) instead of 1 (Shift)
# whenever Shift was held — meaning every Shift+key ADV_MAP combo in
# keymap.py (mod=1) silently never matched and fell back to the unshifted
# base character. 0xE1 is the correct Left-Shift scancode.
SC_SHIFT = 0xE1
SC_CTRL = 0x47
# 0xE6 matches modhd61700.c's host_alt_physical tracking (scancode 0xE2 or
# 0xE6), so holding OPT/ALT sets the ALT modifier bit (current_mod |= 2)
# for ADV_MAP chord lookups — see keymap.py's (0x35, 2) NEWALL entry and
# the (0xE6, 2) "ALT alone acts as PB-1000 SFT" entry. Cardputer has no
# separate physical key needing 0xE2 now that SC_SHIFT owns it correctly.
SC_ALT = 0xE6
SC_FN = "FN"    # sentinel: handled locally, never sent as a scancode

# Logical (y, x) grid, matching M5Cardputer's _key_value_map[4][14]
# legend layout exactly (unshifted / base value).
BASE_XY = (
    # y=0: ` 1 2 3 4 5 6 7 8 9 0 - = BACKSPACE
    (0x35, 0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2D, 0x2E, 0x2A),
    # y=1: TAB q w e r t y u i o p [ ] '\'
    (0x2B, 0x14, 0x1A, 0x08, 0x15, 0x17, 0x1C, 0x18, 0x0C, 0x12, 0x13, 0x2F, 0x30, 0x31),
    # y=2: FN SHIFT a s d f g h j k l ; ' ENTER
    (SC_FN, SC_SHIFT, 0x04, 0x16, 0x07, 0x09, 0x0A, 0x0B, 0x0D, 0x0E, 0x0F, 0x33, 0x34, 0x28),
    # y=3: CTRL OPT ALT z x c v b n m , . / SPACE
    (SC_CTRL, SC_ALT, SC_ALT, 0x1D, 0x1B, 0x06, 0x19, 0x05, 0x11, 0x10, 0x36, 0x37, 0x38, 0x2C),
)

# Fn-layer override, only for positions with a printed Fn-layer legend.
# None = no override (key sends nothing while Fn is held).
FN_XY = (
    # y=0: ESC F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12 DELETE
    (0x29, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x3F, 0x40, 0x41, 0x42, 0x43, 0x44, 0x45, 0x4C),
    (None, None, None, None, None, None, None, None, None, None, None, None, None, None),
    # y=2: ';' -> UP
    (None, None, None, None, None, None, None, None, None, None, None, 0x52, None, None),
    # y=3: ',' -> LEFT, '.' -> DOWN, '/' -> RIGHT
    (None, None, None, None, None, None, None, None, None, None, 0x50, 0x51, 0x4F, None),
)

# Fn key's own logical position (never forwarded as a scancode).
FN_POS = (0, 2)


class KeyEdgeTracker:
    """Turns (x, y, pressed) edges into hd61700.process_usb_key() calls,
    applying the Fn layer-shift and tracking which scancode was sent for
    each held position so its release always matches (even if Fn state
    changes mid-hold)."""

    def __init__(self):
        self._fn_held = False
        self._active = {}

    def set_key(self, x, y, pressed):
        if (x, y) == FN_POS:
            self._fn_held = pressed
            return
        import hd61700
        if pressed:
            sc = FN_XY[y][x] if self._fn_held else None
            if sc is None:
                sc = BASE_XY[y][x]
            if sc is None or sc == SC_FN:
                return
            self._active[(x, y)] = sc
            hd61700.process_usb_key(sc, True)
        else:
            sc = self._active.pop((x, y), None)
            if sc is not None:
                hd61700.process_usb_key(sc, False)
