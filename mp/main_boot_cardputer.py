"""
Cardputer counterpart to main_boot.py's display/hardware setup.

pb1000.py's init_display() assumes one shared SPI bus threaded through
LCD + touch + SD (true on the Pico build's breadboard wiring, where CS
pins arbitrate a single bus). Cardputer's LCD and microSD are on two
entirely separate SPI buses (see doc/cardputer_guide.md) and there is no
touch panel, so a separate init function is used here instead of adding
an ever-more-tangled branch to pb1000.py's.

create_system() / load_default_roms() / configure_c_keyboard() from
main_boot.py are unchanged and reused as-is — they only depend on the
(display, touch, sd_mounted, spi) tuple shape and generic system/hd61700
APIs, none of which are RP2040-specific.
"""
from machine import Pin, SPI
import sdcard
import os

from st7789_cardputer import ST7789Cardputer

_LCD_SCK, _LCD_MOSI, _LCD_CS, _LCD_DC, _LCD_RST, _LCD_BL = 36, 35, 37, 34, 33, 38
_SD_SCK, _SD_MOSI, _SD_MISO, _SD_CS = 40, 14, 39, 12


def init_display_cardputer(spi_baud=20_000_000, mount_sd=True):
    """Cardputer counterpart to pb1000.init_display(). Returns the same
    (display, touch, sd_mounted, spi) tuple shape main_boot.create_system()
    expects, with touch always None (Cardputer has no touch panel).

    mount_sd=False skips the microSD mount here (see mount_sd_cardputer()
    below) — on a board this memory-constrained (see doc/cardputer_guide.md),
    deferring it until after ROM loading leaves more contiguous heap free
    for the ~6-32KB single-allocation ROM file reads."""
    Pin(_LCD_BL, Pin.OUT, value=1)
    spi = SPI(1, baudrate=spi_baud, polarity=0, phase=0,
             sck=Pin(_LCD_SCK), mosi=Pin(_LCD_MOSI))
    cs = Pin(_LCD_CS, Pin.OUT, value=1)
    dc = Pin(_LCD_DC, Pin.OUT, value=0)
    rst = Pin(_LCD_RST, Pin.OUT, value=1)
    display = ST7789Cardputer(spi, cs, dc, rst, rotation=0)
    display.spi_baudrate = spi_baud
    display.fill_rect(0, 0, display.width, display.height, 0x0000)
    print(f"Display: Cardputer ST7789 240x135")

    sd_mounted = mount_sd_cardputer() if mount_sd else False

    return display, None, sd_mounted, spi


def mount_sd_cardputer():
    """Mount the microSD card at /sd. Safe to call more than once (no-ops
    if already mounted)."""
    try:
        os.stat("/sd")
        return True  # already mounted
    except OSError:
        pass
    try:
        sd_spi = SPI(2, sck=Pin(_SD_SCK), mosi=Pin(_SD_MOSI), miso=Pin(_SD_MISO))
        sd_cs = Pin(_SD_CS, Pin.OUT, value=1)
        sd = sdcard.SDCard(sd_spi, sd_cs)
        os.mount(sd, "/sd")
        print(f"microSD mounted: {sd.sectors * 512 // (1024 * 1024)}MB")
        return True
    except Exception as e:
        print(f"microSD mount failed (continuing without it): {e}")
        return False


def init_cardputer_keyboard(variant="std"):
    """Construct the keyboard backend standalone (no `system` needed), so it
    can be polled during boot_session.select_profile_ui() — which runs
    before create_system() even exists — as well as in the main loop.

    variant: "std" (74HC138 GPIO matrix, default) or "adv" (TCA8418 I2C).
    """
    if variant == "adv":
        from cardputer_adv_keyboard import CardputerADVKeyboard
        keyboard = CardputerADVKeyboard()
        print("Cardputer-ADV keyboard (TCA8418 I2C) initialized.")
    else:
        from cardputer_keyboard import CardputerKeyboard
        keyboard = CardputerKeyboard()
        print("Cardputer keyboard (74HC138 matrix) initialized.")
    return keyboard


def init_cardputer_peripherals(system, *, beep_freq_hz=1000, beep_duty=50,
                               enable_rs232=False, rs232_baudrate=9600):
    """Construct the BEEP tone generator and (optionally) the virtual
    RS-232C UART. Call once, after create_system() (needed for
    system.pio_uart). Keyboard construction is separate — see
    init_cardputer_keyboard() above."""
    beep = None
    try:
        from cardputer_beep import CardputerBeep
        beep = CardputerBeep(freq_hz=beep_freq_hz, duty=beep_duty)
        print(f"Cardputer BEEP (I2S) initialized: {beep_freq_hz}Hz duty={beep_duty}%")
    except Exception as e:
        print(f"BEEP init failed (continuing without it): {e}")

    if enable_rs232:
        try:
            from cardputer_uart import CardputerUart
            system.pio_uart = CardputerUart(baudrate=rs232_baudrate)
            print(f"Cardputer virtual RS-232C (Grove port UART) initialized @ {rs232_baudrate}bps.")
        except Exception as e:
            print(f"RS-232C UART init failed: {e}")

    return beep
