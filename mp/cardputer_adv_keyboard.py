"""
M5Stack Cardputer-ADV built-in keyboard driver — TCA8418 I2C model.

Cardputer-ADV replaces the standard model's 74HC138 GPIO matrix scan with
a TCA8418 I2C keypad-matrix controller (I2C address 0x34, on the same
I2C0 bus as the ADV's IMU/audio codec: SDA=8, SCL=9; interrupt pin G11 is
present but unused here — this driver polls the TCA8418's internal event
count register each call instead of wiring an IRQ, which is simpler and
avoids needing an ISR in MicroPython for what is a low-frequency human
input source).

This is a from-scratch MicroPython reimplementation of the register-level
protocol used by M5Stack's official M5Cardputer Arduino library
(src/utility/Keyboard/KeyboardReader/TCA8418.cpp, and the Adafruit_TCA8418
driver it wraps) — not a port of any existing MicroPython TCA8418 driver.
Register addresses/values and the raw-event -> (row, col) decode and the
(row, col) -> logical (x, y) "remap" formula are taken directly from that
source so this produces the exact same logical grid position as the
official library (and as cardputer_keyboard.py's 74HC138 scan — see
cardputer_keymap.py for the shared (x, y) -> scancode tables both
backends feed into).

NOTE: this backend has not been tested against real Cardputer-ADV
hardware (only the standard/74HC138 model was available during initial
bring-up). The register sequence matches the official library exactly,
but treat this as needing hardware verification before relying on it.
"""
from machine import I2C, Pin
from cardputer_keymap import KeyEdgeTracker

_ADDR = 0x34

_REG_CFG = 0x01
_REG_INT_STAT = 0x02
_REG_KEY_LCK_EC = 0x03
_REG_KEY_EVENT_A = 0x04
_REG_GPIO_INT_STAT_1 = 0x11
_REG_KP_GPIO_1 = 0x1D
_REG_KP_GPIO_2 = 0x1E
_REG_GPIO_INT_EN_1 = 0x1A
_REG_GPI_EM_1 = 0x20
_REG_GPIO_DIR_1 = 0x23
_REG_GPIO_INT_LVL_1 = 0x26

_CFG_GPI_IEN = 0x02
_CFG_KE_IEN = 0x01


class CardputerADVKeyboard:
    def __init__(self, i2c=None):
        self._i2c = i2c or I2C(0, scl=Pin(9), sda=Pin(8), freq=400000)
        self._tracker = KeyEdgeTracker()
        self._begin()

    def _wr(self, reg, val):
        self._i2c.writeto_mem(_ADDR, reg, bytes([val & 0xFF]))

    def _rd(self, reg):
        return self._i2c.readfrom_mem(_ADDR, reg, 1)[0]

    def _begin(self):
        for reg in (_REG_GPIO_DIR_1, _REG_GPIO_DIR_1 + 1, _REG_GPIO_DIR_1 + 2):
            self._wr(reg, 0x00)  # all GPIO pins default to input
        for reg in (_REG_GPI_EM_1, _REG_GPI_EM_1 + 1, _REG_GPI_EM_1 + 2):
            self._wr(reg, 0xFF)  # all pins participate in key events
        for reg in (_REG_GPIO_INT_LVL_1, _REG_GPIO_INT_LVL_1 + 1, _REG_GPIO_INT_LVL_1 + 2):
            self._wr(reg, 0x00)  # FALLING edge
        for reg in (_REG_GPIO_INT_EN_1, _REG_GPIO_INT_EN_1 + 1, _REG_GPIO_INT_EN_1 + 2):
            self._wr(reg, 0xFF)

        # matrix(rows=7, columns=8)
        self._wr(_REG_KP_GPIO_1, 0x7F)  # 7 row pins
        self._wr(_REG_KP_GPIO_2, 0xFF)  # 8 column pins

        # flush() - drain any stale FIFO/GPIO events left over from boot
        while self._rd(_REG_KEY_EVENT_A) != 0:
            pass
        self._rd(_REG_GPIO_INT_STAT_1)
        self._rd(_REG_GPIO_INT_STAT_1 + 1)
        self._rd(_REG_GPIO_INT_STAT_1 + 2)
        self._wr(_REG_INT_STAT, 0x03)

        # enableInterrupts() - only enables the TCA8418's own status bits;
        # we still poll rather than wiring the G11 IRQ pin (see module
        # docstring).
        cfg = self._rd(_REG_CFG)
        self._wr(_REG_CFG, cfg | _CFG_GPI_IEN | _CFG_KE_IEN)

    def poll(self):
        """Drain all pending key events and feed them into
        hd61700.process_usb_key(). Call this every main-loop iteration,
        the same as cardputer_keyboard.CardputerKeyboard.poll()."""
        count = self._rd(_REG_KEY_LCK_EC) & 0x0F
        for _ in range(count):
            ev = self._rd(_REG_KEY_EVENT_A)
            if ev == 0:
                break
            pressed = bool(ev & 0x80)
            buf = (ev & 0x7F) - 1
            row = buf // 10
            col = buf % 10
            # Same (row, col) -> logical (x, y) remap as the official
            # TCA8418KeyboardReader::remap().
            x = row * 2 + (1 if col > 3 else 0)
            y = (col + 4) % 4
            self._tracker.set_key(x, y, pressed)
        self._wr(_REG_INT_STAT, 0x01)
