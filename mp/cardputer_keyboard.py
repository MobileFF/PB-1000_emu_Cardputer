"""
M5Stack Cardputer built-in keyboard driver — standard (74HC138) model.

Replaces USB-host keyboard input on the Pico build: instead of receiving
real USB HID reports, this module scans the Cardputer's 74HC138-based
8x7 physical key matrix and synthesizes standard USB HID scancodes for
each key position, then feeds them through the *same* scancode pipeline
the RP2350 build drives directly from usb_host_core.c (base map / ADV_MAP
chords / modifier tracking / debounce all live in modhd61700.c and are
reused unmodified) via the hd61700.process_usb_key(scancode, pressed)
entry point. This means mp/main_input.py needs no changes for Cardputer
support; mp/keymap.py's ADV_MAP shift-symbol combos (mod=1) were however
re-tuned for Cardputer's own US-legend physical keycaps — see keymap.py's
own comment for details.

Hardware (matches M5Stack's own official M5Cardputer Arduino library
Keyboard/KeyboardReader/IOMatrix.cpp exactly, so its "_key_value_map"
layout could be cross-checked against the physical device):
  - 3 GPIO address lines (8, 9, 11) drive a 74HC138 3-to-8 decoder that
    selects one of 8 matrix columns.
  - 7 GPIO input lines (13, 15, 3, 4, 5, 6, 7), each pulled up, read one
    matrix row per address value. 8 columns x 7 rows = 56 keys.

The (address_i, row_j) electrical position is converted to the M5Cardputer
library's own logical (x, y) grid position (matching its _key_value_map[4]
[14] legend layout) using the same formula as its IOMatrix.cpp::update():
  y = 3 - (i % 4)
  x = 2*j + (1 if i <= 3 else 0)
That logical (x, y) grid — and the scancode tables in cardputer_keymap.py
— is shared with the Cardputer-ADV's TCA8418 I2C driver
(cardputer_adv_keyboard.py), since both models print the same physical
key legends and the ADV's own official library remaps TCA8418 events onto
this identical grid.
"""
import time
from machine import Pin
from cardputer_keymap import KeyEdgeTracker

_ADDR_PINS = (8, 9, 11)
_ROW_PINS = (13, 15, 3, 4, 5, 6, 7)


class CardputerKeyboard:
    def __init__(self):
        self._addr_pins = [Pin(p, Pin.OUT, value=0) for p in _ADDR_PINS]
        self._row_pins = [Pin(p, Pin.IN, Pin.PULL_UP) for p in _ROW_PINS]
        self._prev_state = [[False] * 7 for _ in range(8)]
        self._tracker = KeyEdgeTracker()

    def _set_addr(self, i):
        self._addr_pins[0].value(i & 1)
        self._addr_pins[1].value((i >> 1) & 1)
        self._addr_pins[2].value((i >> 2) & 1)

    def _scan_raw(self):
        """Returns an 8x7 list of bool (True = key physically pressed)."""
        state = [[False] * 7 for _ in range(8)]
        for i in range(8):
            self._set_addr(i)
            # Small settle delay for the 74HC138 address lines + pull-ups.
            time.sleep_us(5)
            for j, pin in enumerate(self._row_pins):
                if pin.value() == 0:  # active low
                    state[i][j] = True
        return state

    def poll(self):
        """Scan the matrix once and feed press/release edges into
        hd61700.process_usb_key(). Call this every main-loop iteration,
        the same way the RP2350 build's USB HID poll loop does."""
        state = self._scan_raw()

        for i in range(8):
            for j in range(7):
                now = state[i][j]
                was = self._prev_state[i][j]
                if now == was:
                    continue
                self._prev_state[i][j] = now
                y = 3 - (i % 4)
                x = 2 * j + (1 if i <= 3 else 0)
                self._tracker.set_key(x, y, now)
