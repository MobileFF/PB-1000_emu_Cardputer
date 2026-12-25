# PB-1000 Emulator for M5Stack Cardputer

[日本語](README.md)

<img src="doc/images/cardputer.jpg" width="600" alt="Photo of a Cardputer showing the title screen of Undead Knight VAIO">

*Running on a real Cardputer. Game: [Undead Knight "VAIO"](https://www.lsigame.com/pb-1000/softlib/pbsoft1.htm#VAIO), (C)1989 Jun Amano (not included in this repository)*

A Casio PB-1000 pocket computer emulator for the M5Stack Cardputer (ESP32-S3). It runs entirely on the built-in keyboard, LCD, speaker and microSD slot, with no extra wiring.

The HD61700 CPU core is written in C and the peripheral logic in MicroPython. It is a port of the [Raspberry Pi Pico 2 version](https://github.com/MobileFF/PB-1000emu_pico2).

> **ROM images are not included.** You need a ROM dump (`rom0.bin` and `rom1.bin`) taken from your own PB-1000.

## Status

| Model | Status |
|---|---|
| Cardputer (standard) | Confirmed on real hardware |
| Cardputer ADV | Code only, untested on hardware (set `variant = adv` in `pb1000.ini`) |

| Feature | Status |
|---|---|
| ROM boot, display, key input | Confirmed |
| microSD, profile selection, emulator menu | Confirmed |
| BEEP | Sound output confirmed; not yet confirmed when triggered by the PB-1000 itself |
| Virtual FDD (MD-100) | Rewritten in December 2026; not yet confirmed on hardware (PC tests pass) |
| Virtual RS-232C (Grove port) | Data transfer not yet confirmed |
| Clock setting over Wi-Fi (NTP) | Not yet confirmed on hardware |
| Touch panel, joystick, USB keyboard | Not supported |

## Requirements

- M5Stack Cardputer and a USB-C cable that carries data
- PB-1000 ROM images (`rom0.bin`, 6KB, and `rom1.bin`, 32KB)
- A Linux PC for building, with ESP-IDF v5.5.2 and MicroPython v1.28.0
- `esptool` (comes with ESP-IDF) and `mpremote` for flashing and file transfer
- (Optional) a microSD card, for saved RAM and the virtual FDD

## Setup

Replace `/dev/ttyACM0` below with the port name on your system.

### 1. Build

No prebuilt firmware is provided, so you need to build it yourself.

```bash
mkdir -p ~/projects && cd ~/projects
git clone --branch v5.5.2 --recursive https://github.com/espressif/esp-idf.git
./esp-idf/install.sh esp32s3
git clone --branch v1.28.0 https://github.com/micropython/micropython.git micropython.cardputer
git clone https://github.com/MobileFF/PB-1000_emu_Cardputer.git

bash PB-1000_emu_Cardputer/tools/build_cardputer.sh
```

The results go to `~/projects/hd61700_cardputer/out/`. To use other locations, set the environment variables `IDF_DIR`, `MPY_DIR` and `COPY_DIR`. After changing any `sdkconfig` file, rebuild with the `clean` argument.

### 2. Flash

> **Warning:** This overwrites the firmware currently on the device. If you are switching from a different firmware, files stored on the device may be lost too, so back up the whole flash first.

1. Unplug the USB cable, plug it back in **while holding the G0 button**, wait about 2 seconds and release (download mode).
2. Run:

```bash
source ~/projects/esp-idf/export.sh

# Back up (if a different firmware is installed)
python -m esptool --chip esp32s3 --port /dev/ttyACM0 -b 460800 --after no_reset \
  read_flash 0 0x800000 cardputer_backup.bin

# Flash
python -m esptool --chip esp32s3 --port /dev/ttyACM0 -b 460800 \
  write_flash 0x0 ~/projects/hd61700_cardputer/out/firmware_cardputer_full.bin
```

3. Power-cycle the device. It may not start by itself after being flashed from download mode.

If the transfer stops partway, lower the speed to `-b 115200`. If flashing still fails, see section 3 of the [Cardputer Guide](doc/cardputer_guide.md) (Japanese).

If the device keeps printing `The filesystem appears to be corrupted`, the previous firmware's file area is still there. Back up anything you need, erase everything with `esptool erase_flash`, and flash again.

### 3. Copy the ROMs and the configuration file

Both go in the device's internal flash. Run this in the folder that holds `rom0.bin` and `rom1.bin`:

```bash
mpremote connect /dev/ttyACM0 mkdir :/roms
mpremote connect /dev/ttyACM0 cp rom0.bin :/roms/rom0.bin
mpremote connect /dev/ttyACM0 cp rom1.bin :/roms/rom1.bin
mpremote connect /dev/ttyACM0 cp ~/projects/PB-1000_emu_Cardputer/mp/pb1000_cardputer.ini :/pb1000.ini
```

**The emulator does not work properly if either is missing.** Without the ROMs the screen never changes; without `pb1000.ini` the text is garbled.

Power-cycle the device and the emulator starts automatically. A blinking cursor at the top left, in CAL mode, means it is working.

### 4. microSD card (optional)

```text
/sd/
├── disks/disk1.img     # Virtual FDD disk image
└── rams/<name>/        # Profile (saved RAM)
```

If there are profiles in `/sd/rams/`, a selection screen appears at startup. Choose with `Fn` + `;` / `.` and confirm with `Enter`. On a PC, you can read and write disk images with `tools/md100.py` or `tools/md100_gui.py`.

## Keys

Letters, digits and symbols work as printed on the keycaps. Keys specific to the PB-1000 are:

| Cardputer | PB-1000 |
|---|---|
| `Enter` | EXE |
| `Opt` / `Alt` | SHIFT |
| `Ctrl` | CONTR |
| `Fn` + `` ` `` (ESC) | BRK |
| `Shift` + `Fn` + `` ` `` | CLS |
| `Fn` + `;` `,` `.` `/` | Cursor ↑ ← ↓ → |
| `Fn` + `Backspace` | DEL |
| `Fn` + `1` to `4` | The four touch keys in the bottom row of the screen |
| `Fn` + `5` | LCKEY |
| `Fn` + `6` | MENU |
| `Fn` + `7` | **Emulator menu** |
| `Fn` + `8` / `9` | MEMO IN / MEMO |
| `Fn` + `0` / `-` | IN / OUT |
| `Fn` + `=` | CALC |
| `Alt` + `` ` `` | KANA |

The emulator menu lets you swap disks, save and load RAM, save the screen, change display colors, reset, and more. Choose with `Fn` + `;` / `.`, confirm with `Enter`, and go back with `Fn` + `` ` ``.

## Configuration (`pb1000.ini`)

These are the common settings. See the comments in [`mp/pb1000_cardputer.ini`](mp/pb1000_cardputer.ini) (Japanese) for the rest.

| Section | Key | Description |
|---|---|---|
| `[cardputer]` | `variant` | `std` (standard) or `adv` |
| `[cardputer]` | `enable_rs232` | Use the Grove port (G1/G2) as the virtual RS-232C |
| `[display]` | `scale` / `x_offset` / `y_offset` | Display scale and position; a scale of `1.0` is recommended |
| `[beep]` | `enable` / `freq_hz` / `duty` | BEEP sound |
| `[disk]` | `enabled` / `path` / `readonly` | Virtual FDD |
| `[wifi]` / `[ntp]` | `ssid` / `password` / `enable` | Clock setting at startup |

The Wi-Fi password is stored in plain text. Do not publish a `pb1000.ini` that contains yours.

## Documentation

- [Cardputer Guide](doc/cardputer_guide.md) (Japanese) - pinout, build and flashing details, known issues, development log
- [Architecture](doc/architecture_en.md) / [Memory Map](doc/memory_map_en.md)
- [Development Guide](doc/dev_guide_en.md) / [Extension API](doc/extension_api_en.md) / [Hooks Guide](doc/ext_hooks_guide_en.md)
- [Usage Guide](doc/usage_guide_en.md) / [Keymap Guide](doc/keymap_guide_en.md)

Everything except the Cardputer Guide is based on the Pico 2 version. Some of it, such as wiring, build steps and touch operation, does not apply to the Cardputer.

## Project Structure

```text
PB-1000_emu_Cardputer/
├── src/                 # C source (HD61700 CPU core, LCD controller)
├── mp/                  # MicroPython code
│   ├── main_cardputer.py        # Cardputer main program
│   ├── cardputer_*.py           # Keyboard, BEEP and UART drivers
│   ├── st7789_cardputer.py      # LCD driver
│   ├── pb1000_cardputer.ini     # Configuration file for the Cardputer
│   └── test/                    # Tests
├── boards/              # MicroPython board definition (M5STACK_CARDPUTER)
├── tools/               # Build script, disk image and settings editors
├── sample/              # BASIC and extension samples
└── doc/                 # Documentation
```

`src/` and `mp/` share code with the Pico 2 version and also contain Pico 2-only files such as `main.py` and `usb_host_core.c`.

## License

This project (the original code under `src/` and `mp/`, and the documentation) is released under the **GNU General Public License v3.0 (GPL-3.0)**. See [LICENSE](LICENSE) for the full text.

```
PB-1000 emulator for M5Stack Cardputer
Copyright (C) 2026  MobileFF

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
```

### Scope and Notes

- **PB-1000 ROM images are not included.** The ROM is copyrighted by CASIO and is not distributed in this repository. Use a ROM image you have dumped from your own hardware (see the [Usage Guide](doc/usage_guide_en.md)).
- **The HD61700 CPU core (`src/hd61700.c`/`.h`) is a C port of the MAME project's `hd61700.cpp`** (by Sandro Ronco, BSD-3-Clause license). Being a permissive license, incorporating it into this GPL-3.0 project is not a problem; the full copyright notice, conditions, and disclaimer are reproduced in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
- **The disk image tool (`tools/md100.py`) is a Python port of `md100.c` by Marcus von Cube** (GNU GPL, from [CASsette IO Utilities](https://www.mvcsys.de/doc/casioutil.html)). See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) for details.
- Regarding Piotr Piatek's PB-1000 emulator mentioned in "Acknowledgments": its source code is not included in this repository, and no code in this project is derived from it (it was used only as a behavioral reference). The virtual FDD (MD-100) layer, which in earlier versions was a port of that source, has been independently rewritten and replaced. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) for details.
- The Cardputer firmware links **MicroPython** (MIT License), **ESP-IDF** (Apache License 2.0), and **TinyUSB** (MIT License) at build time. Their sources are not included in this repository.

## Acknowledgments

- The following resources were referenced for the CPU implementation and emulator behavior. Many thanks to all of them.
  - CASIO "TECHNICAL MANUAL PB-1000" (English edition).
  - "HD61700 Assembly Language Quick Manual (Ver 0.29 2008-05-05)" and "HD61700 INSTRUCTION SET" by Ao.
  - Source code of the [PB-1000 emulator](https://www.pisi.com.pl/piotr433/pb1000ee.htm) by Piotr Piatek.
  - Various technical articles from "[CASIO PB-1000/C FOREVER!](http://www.lsigame.com/pb-1000/pb-1000.htm)" by Jun Amano.
  - HD61700 source code from the MAME project.
- Thanks also to everyone who has shared information about the PB-1000.
- The source code was primarily developed using the following AI agent tools:
  - Claude Code
  - OpenAI Codex
  - Google Antigravity
