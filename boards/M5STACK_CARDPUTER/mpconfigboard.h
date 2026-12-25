#ifndef MICROPY_HW_BOARD_NAME
#define MICROPY_HW_BOARD_NAME               "M5Stack Cardputer"
#endif
#define MICROPY_HW_MCU_NAME                 "ESP32-S3FN8"

// StampS3 module: no PSRAM, 8MB flash.

// Shared with the Cardputer-ADV's TCA8418 keyboard I2C bus / ES8311 codec
// bus (G8=SDA, G9=SCL). On the standard Cardputer these two GPIOs are
// instead used as 74HC138 keyboard-matrix address lines (see the PB-1000
// emulator's keyboard driver), so machine.I2C(0) is only meaningful when
// running as Cardputer-ADV.
#define MICROPY_HW_I2C0_SCL                 (9)
#define MICROPY_HW_I2C0_SDA                 (8)

// 2026-12-22: Bluetooth is off in sdkconfig.no_bt (CONFIG_BT_ENABLED=n), so the
// MicroPython bluetooth module must be off too. Otherwise the NimBLE bindings
// are still compiled and fail on the missing host/ble_hs.h include path.
#define MICROPY_PY_BLUETOOTH                (0)
