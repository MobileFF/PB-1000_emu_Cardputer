# PB-1000 エミュレータ for M5Stack Cardputer

[English](README_en.md)

<img src="doc/images/cardputer.jpg" width="600" alt="Cardputer の画面に「死霊騎士ヴァイオ」のタイトル画面が表示されている写真">

*Cardputer の実機で動作中の画面。ゲームは「[死霊騎士ヴァイオ](https://www.lsigame.com/pb-1000/softlib/pbsoft1.htm#VAIO)」 (C)1989 Jun Amano（本リポジトリには含まれません）*

M5Stack Cardputer (ESP32-S3) で動作する、カシオ PB-1000 ポケットコンピュータのエミュレータです。内蔵のキーボード・液晶・スピーカー・microSD だけで動き、追加の配線は要りません。

HD61700 CPU コアは C 言語、周辺機器の処理は MicroPython で実装しています。[Raspberry Pi Pico 2 版](https://github.com/MobileFF/PB-1000emu_pico2) からの移植です。

> **ROM イメージは含まれていません。** 動作には、ご自身の PB-1000 実機から吸い出した ROM（`rom0.bin`・`rom1.bin`）が必要です。

## 対応状況

| 機種 | 状況 |
|---|---|
| Cardputer（無印） | 実機で動作確認済み |
| Cardputer ADV | コードのみ。実機未検証（`pb1000.ini` で `variant = adv` を指定） |

| 機能 | 状況 |
|---|---|
| ROM の起動、画面表示、キー入力 | 動作確認済み |
| microSD、プロファイル選択、エミュレータメニュー | 動作確認済み |
| BEEP 音 | 音の出力は確認済み。PB-1000 側からの発音は未確認 |
| 仮想 FDD（MD-100） | 2026-12 に書き直した版は実機未確認（PC 上のテストは成功） |
| 仮想 RS-232C（Grove ポート） | データの送受信は未確認 |
| Wi-Fi 経由の時刻合わせ（NTP） | 実機未確認 |
| タッチパネル、ジョイスティック、USB キーボード | 非対応 |

## 必要なもの

- M5Stack Cardputer と、データ通信対応の USB-C ケーブル
- PB-1000 の ROM イメージ（`rom0.bin` 6KB、`rom1.bin` 32KB）
- ビルド用の PC（Linux）: ESP-IDF v5.5.2、MicroPython v1.28.0
- 書き込み・ファイル転送用のツール: `esptool`（ESP-IDF に付属）、`mpremote`
- （任意）microSD カード: RAM の保存や仮想 FDD に使います

## セットアップ

以下の `/dev/ttyACM0` は、お使いの環境のポート名に読み替えてください。

### 1. ビルド

ビルド済みファームウェアは配布していないので、ご自身でビルドします。

```bash
mkdir -p ~/projects && cd ~/projects
git clone --branch v5.5.2 --recursive https://github.com/espressif/esp-idf.git
./esp-idf/install.sh esp32s3
git clone --branch v1.28.0 https://github.com/micropython/micropython.git micropython.cardputer
git clone https://github.com/MobileFF/PB-1000_emu_Cardputer.git

bash PB-1000_emu_Cardputer/tools/build_cardputer.sh
```

成果物は `~/projects/hd61700_cardputer/out/` にできます。別の場所に置く場合は、環境変数 `IDF_DIR`・`MPY_DIR`・`COPY_DIR` で指定します。`sdkconfig` を変えたときは、引数に `clean` を付けてビルドし直してください。

### 2. 書き込み

> **注意:** 今入っているファームウェアは上書きされます。別のファームウェアから書き換える場合は、本体内のファイルも失われることがあるので、先にフラッシュ全体をバックアップしてください。

1. USB ケーブルを抜き、**G0 ボタンを押したまま**挿し直して、2 秒ほど待って離します（ダウンロードモード）。
2. 次を実行します。

```bash
source ~/projects/esp-idf/export.sh

# バックアップ（別のファームウェアが入っている場合）
python -m esptool --chip esp32s3 --port /dev/ttyACM0 -b 460800 --after no_reset \
  read_flash 0 0x800000 cardputer_backup.bin

# 書き込み
python -m esptool --chip esp32s3 --port /dev/ttyACM0 -b 460800 \
  write_flash 0x0 ~/projects/hd61700_cardputer/out/firmware_cardputer_full.bin
```

3. 電源を入れ直します。ダウンロードモードから書き込んだあとは、自動では起動しないことがあります。

通信が途中で止まる場合は `-b 115200` に下げてください。それでも書き込めないときは、[Cardputer ガイド](doc/cardputer_guide.md)の「3. 書き込み」を参照してください。

起動後に `The filesystem appears to be corrupted` と繰り返し表示される場合は、前のファームウェアのファイル領域が残っています。必要なデータをバックアップしてから `esptool erase_flash` で全消去し、書き込み直してください。

### 3. ROM と設定ファイルの転送

ROM と設定ファイルは、どちらも本体のフラッシュに置きます。`rom0.bin` と `rom1.bin` があるフォルダで実行してください。

```bash
mpremote connect /dev/ttyACM0 mkdir :/roms
mpremote connect /dev/ttyACM0 cp rom0.bin :/roms/rom0.bin
mpremote connect /dev/ttyACM0 cp rom1.bin :/roms/rom1.bin
mpremote connect /dev/ttyACM0 cp ~/projects/PB-1000_emu_Cardputer/mp/pb1000_cardputer.ini :/pb1000.ini
```

**どちらが欠けても正しく動きません。** ROM がないと画面が変化しないままになり、`pb1000.ini` がないと文字の表示が崩れます。

電源を入れ直すとエミュレータが自動で起動します。CAL モードの画面で、左上にカーソルが点滅すれば成功です。

### 4. microSD カード（任意）

```text
/sd/
├── disks/disk1.img     # 仮想 FDD のディスクイメージ
└── rams/<名前>/        # プロファイル（RAM の保存先）
```

`/sd/rams/` にプロファイルがあると、起動時に選択画面が出ます。`Fn` + `;` / `.` で選び、`Enter` で決定します。ディスクイメージは PC の `tools/md100.py` または `tools/md100_gui.py` で読み書きできます。

## キー操作

文字・数字・記号は、キートップの印字どおりに入力できます。PB-1000 特有のキーは次のとおりです。

| Cardputer | PB-1000 |
|---|---|
| `Enter` | EXE |
| `Opt` / `Alt` | SHIFT |
| `Ctrl` | CONTR |
| `Fn` + `` ` ``（ESC） | BRK |
| `Shift` + `Fn` + `` ` `` | CLS |
| `Fn` + `;` `,` `.` `/` | カーソル ↑ ← ↓ → |
| `Fn` + `Backspace` | DEL |
| `Fn` + `1` 〜 `4` | 画面最下段のタッチキー 4 つ |
| `Fn` + `5` | LCKEY |
| `Fn` + `6` | MENU |
| `Fn` + `7` | **エミュレータメニュー** |
| `Fn` + `8` / `9` | MEMO IN / MEMO |
| `Fn` + `0` / `-` | IN / OUT |
| `Fn` + `=` | CALC |
| `Alt` + `` ` `` | カナ |

エミュレータメニューでは、ディスクの入れ替え、RAM の保存・読み込み、画面の保存、表示色の変更、リセットなどができます。`Fn` + `;` / `.` で選び、`Enter` で決定、`Fn` + `` ` `` で戻ります。

## 設定（`pb1000.ini`）

よく使う項目は次のとおりです。全項目は [`mp/pb1000_cardputer.ini`](mp/pb1000_cardputer.ini) のコメントを参照してください。

| セクション | キー | 内容 |
|---|---|---|
| `[cardputer]` | `variant` | `std`（無印）または `adv` |
| `[cardputer]` | `enable_rs232` | Grove ポート（G1/G2）を仮想 RS-232C に使う |
| `[display]` | `scale` / `x_offset` / `y_offset` | 表示倍率と位置。倍率は `1.0` を推奨 |
| `[beep]` | `enable` / `freq_hz` / `duty` | BEEP 音 |
| `[disk]` | `enabled` / `path` / `readonly` | 仮想 FDD |
| `[wifi]` / `[ntp]` | `ssid` / `password` / `enable` | 起動時の時刻合わせ |

Wi-Fi のパスワードは平文で保存されます。設定を書き込んだ `pb1000.ini` は公開しないでください。

## ドキュメント

- [Cardputer ガイド](doc/cardputer_guide.md) - ピン配置、ビルドと書き込みの詳細、既知の問題、開発の記録
- [アーキテクチャ](doc/architecture.md) / [メモリマップ](doc/memory_map.md)
- [開発ガイド](doc/dev_guide.md) / [拡張 API](doc/extension_api.md) / [フックガイド](doc/ext_hooks_guide.md)
- [利用ガイド](doc/usage_guide.md) / [キーマップガイド](doc/keymap_guide.md)

「Cardputer ガイド」以外は Pico 2 版をもとにした文書です。配線・ビルド手順・タッチ操作など、Cardputer には当てはまらない記述があります。

## プロジェクト構造

```text
PB-1000_emu_Cardputer/
├── src/                 # C ソース（HD61700 CPU コア、LCD コントローラ）
├── mp/                  # MicroPython コード
│   ├── main_cardputer.py        # Cardputer 版の本体
│   ├── cardputer_*.py           # キーボード・BEEP・UART ドライバ
│   ├── st7789_cardputer.py      # LCD ドライバ
│   ├── pb1000_cardputer.ini     # Cardputer 用の設定ファイル
│   └── test/                    # テスト
├── boards/              # MicroPython のボード定義（M5STACK_CARDPUTER）
├── tools/               # ビルドスクリプト、ディスクイメージ・設定の編集ツール
├── sample/              # BASIC と拡張機能のサンプル
└── doc/                 # ドキュメント
```

`src/` と `mp/` には Pico 2 版と共通のコードがあり、Pico 2 専用のファイル（`main.py`、`usb_host_core.c` など）も含まれています。

## ライセンス

本プロジェクト（`src/`・`mp/` 以下の独自コード、ドキュメント一式）は **GNU General Public License v3.0 (GPL-3.0)** の下で公開されています。全文は [LICENSE](LICENSE) を参照してください。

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

### 対象範囲・注意事項

- **PB-1000 の ROM イメージは含まれません**。ROM は CASIO 社に著作権があり、本リポジトリでは配布していません。実機から吸い出したご自身の ROM イメージをお使いください（詳細は [Usage Guide](doc/usage_guide.md) 参照）。
- **HD61700 CPU コア（`src/hd61700.c`/`.h`）は MAME プロジェクトの `hd61700.cpp`（Sandro Ronco 氏作、BSD-3-Clause license）の C言語移植です。** パーミッシブライセンスのため GPL-3.0 への組み込みに問題はありませんが、著作権表示・条件・免責事項の全文を [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) に記載しています。
- **ディスクイメージ操作ツール（`tools/md100.py`）は、Marcus von Cube 氏作の `md100.c`（GNU GPL、[CASsette IO Utilities](https://www.mvcsys.de/doc/casioutil.html) に収録）の Python 移植です。** 詳細は [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) を参照してください。
- 「謝辞」に記載の Piotr Piatek 氏の PB-1000 エミュレータについては、ソースコードは本リポジトリに同梱しておらず、本プロジェクトのコードはこれに由来しません（動作の参考としてのみ使用）。仮想 FDD（MD-100）層は、以前の版では同氏のソースコードの移植でしたが、独立に書き直して置き換えました。詳細は [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) を参照してください。
- Cardputer 版のファームウェアは、ビルド時に **MicroPython**（MIT License）、**ESP-IDF**（Apache License 2.0）、**TinyUSB**（MIT License）をリンクします。これらのソースは本リポジトリに含まれません。

## 謝辞

- CPUの実装/エミュレータ動作の実装には、以下の資料を参考とさせていただきました。ありがとうございます。
  - CASIO社「TECHNICAL MANUAL PB-1000」（英語版）
  - あお氏による「HD61700アセンブリ言語簡易マニュアル(Ver 0.29 2008-05-05)」および「HD61700 INSTRUCTION SET」
  - Piotr Piatek氏による[PB-1000エミュレータ](https://www.pisi.com.pl/piotr433/pb1000ee.htm)のソースコード
  - Jun Amano氏による「[CASIO PB-1000/C FOREVER!](http://www.lsigame.com/pb-1000/pb-1000.htm)」の各種技術記事
  - MAME プロジェクトによる HD61700 のソースコード
- その他、PB-1000に関する情報を発信されているすべての皆様に感謝いたします。
- ソースコードの作成には主に以下のAIエージェントツールを利用しています。
  - Claude Code
  - OpenAI Codex
  - Google Antigravity
