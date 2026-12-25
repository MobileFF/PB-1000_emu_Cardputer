# LCD C-side render debug repro for Cardputer.
# Fills the screen, draws the bezel, then writes a known glyph pattern into
# lcd_c's VRAM via the real LCDC command protocol and calls render_to_display()
# — this exercises the exact code path that has been failing to paint dot
# content to the physical screen. The [lcd_c] mp_printf instrumentation in
# lcd_controller.c / modlcd_controller.c (added 2026-08-11) prints over this
# same USB CDC connection during render() / setup_display().
#
# Usage: mpremote connect /dev/ttyACM0 run mp/test/test_lcd_cardputer.py
import time
from main_boot_cardputer import init_display_cardputer
from lcd_controller_c import LCDControllerC
from pb1000 import draw_bezel

FONT = {
    'P': [0x7F, 0x09, 0x09, 0x09, 0x06],
    'B': [0x7F, 0x49, 0x49, 0x49, 0x36],
    '-': [0x08, 0x08, 0x08, 0x08, 0x08],
    '1': [0x42, 0x7F, 0x40, 0x00, 0x00],
    '0': [0x3E, 0x41, 0x41, 0x41, 0x3E],
    ' ': [0x00, 0x00, 0x00, 0x00, 0x00],
    'O': [0x3E, 0x41, 0x41, 0x41, 0x3E],
    'K': [0x7F, 0x08, 0x14, 0x22, 0x41],
    '!': [0x00, 0x00, 0x5F, 0x00, 0x00],
}

def test_display():
    print("Initializing test...")
    display, _touch, _sd, _spi = init_display_cardputer(mount_sd=False)
    display.fill_rect(0, 0, display.width, display.height, 0x0000)

    print("Drawing Bezel...")
    draw_bezel(display, x=16, y=40)

    lcd = LCDControllerC(display, debug=True)
    lcd.lcd_ctrl(lcd.LCDC_CMD_DISPLAY_ON_OFF)  # harmless no-op ctrl, mirrors test_lcd.py flow
    lcd.clear()

    print("Turning on display...")
    lcd.lcd_ctrl(0xDF)  # OP=1, CE=3 (both chips)
    lcd.lcd_write(0x14)
    lcd.lcd_ctrl(0xDE)  # OP=0, back to data-RAM mode

    print("Drawing text to VRAM...")
    text = "PB-1000 OK!"
    x = 10
    for char in text:
        chip = 0x00 if x < 96 else 0x10
        lcd.lcd_ctrl(0xDF)
        lcd.lcd_write(0x82 | chip)
        x_local = x % 96
        block = x_local // 48
        rem = x_local % 48
        cmd_col = (block << 7) | (rem * 2)
        lcd.lcd_write(cmd_col)
        lcd.lcd_write(1)  # row = page 1
        lcd.lcd_ctrl(0xDE)

        pattern = FONT.get(char, FONT[' '])
        for col_byte in pattern:
            rev_byte = sum(1 << (7 - i) for i in range(8) if (col_byte & (1 << i)))
            lcd.lcd_write(rev_byte)
        x += 6

    print("VRAM nonzero bytes:", sum(1 for b in lcd.vram if b != 0))
    print("is_dirty:", lcd.dirty, "is_display_on:", lcd.display_on)

    print("Updating physical display (render_to_display)...")
    lcd.render_to_display(x_offset=16, y_offset=40)
    print("Test Complete.")

if __name__ == "__main__":
    test_display()
