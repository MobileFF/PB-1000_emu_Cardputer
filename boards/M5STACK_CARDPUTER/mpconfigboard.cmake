set(IDF_TARGET esp32s3)

set(SDKCONFIG_DEFAULTS
    boards/sdkconfig.base
    boards/ESP32_GENERIC_S3/sdkconfig.board
    ${MICROPY_BOARD_DIR}/sdkconfig.partition_only
    ${MICROPY_BOARD_DIR}/sdkconfig.coredump_only
    ${MICROPY_BOARD_DIR}/sdkconfig.usbconsole
    ${MICROPY_BOARD_DIR}/sdkconfig.no_bt
    ${MICROPY_BOARD_DIR}/sdkconfig.flash40m
)
# 2026-12-21: boards/sdkconfig.ble removed and sdkconfig.no_bt added. Bluetooth
# was turned off on the build machine on 2026-08-19/20 to fix a power-on hang,
# but that change never made it into this backup (the 2026-08-21 firmware has
# no BLE stack). See doc/cardputer_guide.md.
# NOTE: a boards/M5STACK_CARDPUTER/sdkconfig.board + custom partitions.csv
# adding CONFIG_ESP_COREDUMP_ENABLE_TO_FLASH were tried here (2026-07-26)
# to diagnose an intermittent crash, but the resulting firmware never
# reached native USB CDC (stuck presenting the ROM's USB-Serial/JTAG
# interface indefinitely after every reset) — a regression, not a fix.
# Reverted. See project memory / doc/cardputer_guide.md before retrying;
# the files are still present in this directory (sdkconfig.board,
# partitions.csv) but are not referenced above.
#
# 2026-07-28 bisection step 1/2: re-add ONLY the custom partition table
# (sdkconfig.partition_only, no coredump flags) to isolate whether the
# partition-table layout change itself is what breaks boot, independent
# of the coredump-to-flash feature. sdkconfig.board (full coredump
# config) remains unreferenced for now.

# ESP32-S3FN8 has no PSRAM (8MB flash only), leaving a very small
# MicroPython GC heap (~100KB). The PB-1000 emulator's Python modules
# (pb1000.py alone compiles to ~29KB of bytecode) were originally
# designed for the Pico 2 W's 520KB SRAM; loading them as .mpy files from
# the filesystem still allocates their code objects/constants into that
# tiny heap at import time, which isn't enough headroom left over for ROM
# loading and runtime buffers. Freezing them into the firmware image
# instead keeps their bytecode in flash (XIP), out of the GC heap.
set(MICROPY_FROZEN_MANIFEST ${MICROPY_BOARD_DIR}/manifest.py)
