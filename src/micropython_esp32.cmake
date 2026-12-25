# M5Stack Cardputer (ESP32-S3) build of the PB-1000 emulator's C modules.
#
# To use this module, add the following to your MicroPython build command:
# USER_C_MODULES=<path-to>/PB-1000_emu_cardputer/src/micropython_esp32.cmake
#
# This is the ESP32 counterpart to micropython.cmake (the RP2350/Pico build).
# It intentionally does NOT include usb_host_core.c / modusb_host.c: the
# Cardputer port dropped USB-host keyboard support in favour of the
# built-in physical keyboard (see doc/hardware_guide.md).

add_library(hd61700_lib INTERFACE)

target_sources(hd61700_lib INTERFACE
    ${CMAKE_CURRENT_LIST_DIR}/hd61700.c
    ${CMAKE_CURRENT_LIST_DIR}/modhd61700.c
    ${CMAKE_CURRENT_LIST_DIR}/lcd_controller.c
    ${CMAKE_CURRENT_LIST_DIR}/modlcd_controller.c
    ${CMAKE_CURRENT_LIST_DIR}/moddotds64.c
)

target_include_directories(hd61700_lib INTERFACE
    ${CMAKE_CURRENT_LIST_DIR}
)

# The top-level micropython.elf CMake target (used for e.g. QSTR extraction)
# compiles USER_C_MODULES sources without ESP-IDF's own -DESP_PLATFORM (that
# only gets added when these sources are compiled as part of the "main" IDF
# component). If an object built without ESP_PLATFORM ends up the one that's
# actually linked into micropython.elf, lcd_controller.c's ESP32 SPI-DMA
# render path (#ifdef ESP_PLATFORM) silently falls back to its no-op stub
# implementation (used for headless/unix builds) — no error, no crash, LCD
# render() just does nothing. Defining it unconditionally here (this cmake
# file is ESP32-only, see header comment above) makes every compile of these
# sources produce the real implementation regardless of which target's
# object wins the link.
target_compile_definitions(hd61700_lib INTERFACE
    ESP_PLATFORM
)

# Temporary bisection toggle for an intermittent boot crash — see the
# comment next to CARDPUTER_BISECT_SKIP_PORT_GPIO in modhd61700.c.
# Enable with: cmake -DCARDPUTER_BISECT_SKIP_PORT_GPIO=1 (or pass
# CARDPUTER_BISECT_SKIP_PORT_GPIO=1 on the `make` command line).
if(DEFINED CARDPUTER_BISECT_SKIP_PORT_GPIO)
    target_compile_definitions(hd61700_lib INTERFACE
        CARDPUTER_BISECT_SKIP_PORT_GPIO=${CARDPUTER_BISECT_SKIP_PORT_GPIO})
endif()

target_link_libraries(usermod INTERFACE
    hd61700_lib
)
