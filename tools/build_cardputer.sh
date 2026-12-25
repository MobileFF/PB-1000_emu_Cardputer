#!/usr/bin/env bash
# Build the M5Stack Cardputer firmware for the PB-1000 emulator.
#
# Usage: tools/build_cardputer.sh [clean]
#   clean  delete the build directory first (full rebuild)
#
# Paths can be overridden with environment variables:
#   IDF_DIR   ESP-IDF v5.5.2              (default: ~/projects/esp-idf)
#   MPY_DIR   MicroPython v1.28.0 checkout (default: ~/projects/micropython.cardputer)
#   COPY_DIR  local copy of src/ for building (default: ~/projects/hd61700_cardputer)
#
# What it does:
#   1. Copies esp32_board_backup/M5STACK_CARDPUTER/ into
#      $MPY_DIR/ports/esp32/boards/M5STACK_CARDPUTER/, rewriting the freeze()
#      paths in manifest.py to this project's actual location.
#   2. Copies src/ to $COPY_DIR/src (a local disk) and builds from there. Building
#      straight from a Google Drive mount has missed changes to src/*.c before
#      (mtime handling; see doc/cardputer_guide.md, 2026-08-11).
#   3. Runs make BOARD=M5STACK_CARDPUTER.
#   4. Copies the results to $COPY_DIR/out/ (the project's firmware/ is left
#      untouched, so the last known-good firmware is never overwritten).
set -euo pipefail

PROJ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IDF_DIR="${IDF_DIR:-$HOME/projects/esp-idf}"
MPY_DIR="${MPY_DIR:-$HOME/projects/micropython.cardputer}"
COPY_DIR="${COPY_DIR:-$HOME/projects/hd61700_cardputer}"
BOARD=M5STACK_CARDPUTER
PORT="$MPY_DIR/ports/esp32"
BOARD_DIR="$PORT/boards/$BOARD"
BUILD="$PORT/build-$BOARD"

[ -f "$IDF_DIR/export.sh" ] || { echo "ESP-IDF not found: $IDF_DIR" >&2; exit 1; }
[ -d "$PORT" ] || { echo "MicroPython esp32 port not found: $PORT" >&2; exit 1; }

# 1. Board definition
mkdir -p "$BOARD_DIR"
cp "$PROJ"/esp32_board_backup/$BOARD/* "$BOARD_DIR/"
# freeze("<any path>/PB-1000_emu_cardputer/mp...") -> this project's mp/
sed -i -E "s#\"[^\"]*/PB-1000_emu_cardputer/mp#\"$PROJ/mp#g" "$BOARD_DIR/manifest.py"
grep -q "\"$PROJ/mp\"" "$BOARD_DIR/manifest.py" || { echo "manifest.py path rewrite failed" >&2; exit 1; }

# 2. Local copy of the C sources
rm -rf "$COPY_DIR/src"
mkdir -p "$COPY_DIR/src" "$COPY_DIR/out"
cp "$PROJ"/src/*.c "$PROJ"/src/*.h "$PROJ"/src/micropython_esp32.cmake "$COPY_DIR/src/"

# 3. Build
# shellcheck disable=SC1091
source "$IDF_DIR/export.sh" >/dev/null
cd "$PORT"
if [ "${1:-}" = clean ]; then
  rm -rf "$BUILD"
fi
make BOARD=$BOARD USER_C_MODULES="$COPY_DIR/src/micropython_esp32.cmake" submodules
make BOARD=$BOARD USER_C_MODULES="$COPY_DIR/src/micropython_esp32.cmake" -j"$(nproc)"

# 4. Results
cp "$BUILD/micropython.bin" "$COPY_DIR/out/micropython_cardputer.bin"
cp "$BUILD/bootloader/bootloader.bin" "$COPY_DIR/out/bootloader_cardputer.bin"
cp "$BUILD/partition_table/partition-table.bin" "$COPY_DIR/out/partition-table_cardputer.bin"
cp "$BUILD/firmware.bin" "$COPY_DIR/out/firmware_cardputer_full.bin" 2>/dev/null || true
ls -l "$COPY_DIR/out/"
echo
echo "Flash (whole image at 0x0):"
echo "  esptool.py --chip esp32s3 --port <PORT> write_flash 0x0 $COPY_DIR/out/firmware_cardputer_full.bin"
