# M5Stack Cardputer 移植ガイド

このドキュメントは PB-1000 エミュレータの M5Stack Cardputer (ESP32-S3) 版に
ついて、Raspberry Pi Pico 2 W 版との違い・ビルド手順・既知のハードウェア
特性・現在の実装状況をまとめたものである。Pico 版の一般的なアーキテクチャ
説明は `architecture.md` / `dev_guide.md` を参照。本ドキュメントは Cardputer
固有の差分に絞る。

## 対応機種

- **無印 Cardputer**: 74HC138 3to8デコーダによる直接 GPIO マトリクス
  スキャン。実機で動作確認済み。
- **Cardputer ADV**: TCA8418 I2C キーエクスパンダ。コードは公式
  M5Cardputer ライブラリのソースと照合して実装したが、**実機未検証**
  (開発時点で実機が手元になかったため)。

両モデルとも microSD・LCD ピンは共通 (下記参照)。

## ハードウェアピン一覧

### LCD (ST7789V2, 240x135, 両モデル共通)

| 信号 | GPIO |
|---|---|
| BL (バックライト) | G38 |
| RST | G33 |
| DC/RS | G34 |
| MOSI | G35 |
| SCK | G36 |
| CS | G37 |

MISO なし (書き込み専用パネル)。SPI バス: ESP-IDF `SPI2_HOST` を
`lcd_c` C モジュールが専有 (`modlcd_controller.c`)。

### microSD (両モデル共通、LCD とは別の SPI バス)

| 信号 | GPIO |
|---|---|
| CS | G12 |
| MOSI | G14 |
| CLK | G40 |
| MISO | G39 |

`mp/sdcard.py` は RP2040 依存部分を持たない汎用実装のため無改造で
流用可能。`machine.SPI(2, sck=Pin(40), mosi=Pin(14), miso=Pin(39))` +
`Pin(12)` で構築する。実機で 26GB カードのマウント・読み書きを確認済み。

### キーボード

**無印 (74HC138 マトリクス, `mp/cardputer_keyboard.py`)**

| 信号 | GPIO |
|---|---|
| アドレス A0/A1/A2 | G8 / G9 / G11 |
| 行入力 (プルアップ) | G13 / G15 / G3 / G4 / G5 / G6 / G7 |

**ADV (TCA8418 I2C, `mp/cardputer_adv_keyboard.py`)**

| 信号 | GPIO |
|---|---|
| I2C SDA/SCL | G8 / G9 |
| INT (未使用、ポーリングで代替) | G11 |
| I2C アドレス | 0x34 |

両バックエンドとも物理キー位置を M5Stack 公式ライブラリと同じ論理
`(x, y)` グリッド (4行 x 14列) に変換し、`mp/cardputer_keymap.py` の
共通テーブルで USB HID スキャンコードへ変換する。これを
`hd61700.process_usb_key(scancode, pressed)` (今回新規追加した C API、
`modhd61700.c`) に渡すことで、`mp/keymap.py` の `USB_MAP`/`ADV_MAP` や
モディファイア・チョード処理など Pico 版と全く同じロジックを無改造で
再利用している。

物理キー→スキャンコードの対応方針の詳細 (Shift を 0xE2 に、Ctrl を
0x47 に、Fn をローカルなレイヤーシフトとして扱う理由等) は
`mp/cardputer_keyboard.py` / `mp/cardputer_keymap.py` のモジュール
docstring を参照。

### オーディオ (Beep)

| 信号 | GPIO |
|---|---|
| I2S BCLK | G41 |
| I2S SDATA | G42 |
| I2S LRCLK | G43 (マイクCLKと共用、時分割) |

Pico 版は圧電スピーカーへの直接 PWM 矩形波 (`modhd61700.c` の
`pwm_set_chan_level`)。Cardputer のスピーカー (NS4168) は I2S 専用アンプ
のため PWM 入力を持たない。そのため **BEEP 制御を C から Python に
移動**した:

- C 側 (`modhd61700.c`): `c_beep_apply()` は ESP32 では実際の PWM 制御
  をせず、`c_beep_on` 状態フラグの更新のみ行う (RS-232C GPIO 制御は
  従来通り C 側で実装済み)。新規 `hd61700.get_beep_state()` で
  Python から読み取り可能。
- Python 側 (`mp/cardputer_beep.py`): `machine.I2S` で矩形波バッファを
  生成し、メインループ毎に `get_beep_state()` をポーリングして
  on/off を反映する設計 (`CardputerBeep.service()` を他の
  `main_runtime.py` の `service_*()` 関数と同じ頻度で呼ぶ想定)。

I2S 単体の鳴動は実機で確認済み。ROM 経由での BEEP 発火 (実際の
PB-1000 プログラムがビープ音を鳴らすケース) は本セッションでは未検証
(ROM ファイルがこの開発環境になかったため)。

### 仮想 RS-232C (`mp/cardputer_uart.py`)

Cardputer は GPIO のほとんどが LCD・SD・キーボード・オーディオ等で
専有されているため、空いているのは Grove/HY2.0-4P ポート (G1/G2) のみ。
Pico 版の PIO ソフト UART (`pio_uart.py`) の代わりに ESP32-S3 の実
ハードウェア UART (`machine.UART`) を使用する。**この機能を使うと
Grove ポートの I2C 用途とは排他になる**。API は `PioUart` と同じ形状
(`write`/`service_tx`/`service_rx`/`read`/`any`/`clear_buffers`/
`flush_rx`/`deinit`) なので `pb1000.py` 側の変更は不要。構築のみで
実機確認済み (ループバック機器が手元になくデータ送受信自体は未検証)。

### REPL

Cardputer はネイティブ USB (TinyUSB CDC) を USB ホストとして使わない
ため、**Pico 版のような外付け USB-シリアル変換アダプタが不要**。
`mpremote connect /dev/ttyACM0` でそのまま REPL・ファイル転送が可能。

## ビルド手順

### 1. ESP-IDF 環境構築 (初回のみ)

```bash
cd /home/flex/projects
git clone --depth 1 --branch v5.5.2 https://github.com/espressif/esp-idf.git
git -C esp-idf submodule update --init --recursive --filter=tree:0
./esp-idf/install.sh esp32s3
```

2026-12-22 に asus-c202sa(ディスク 14GB)へ作った環境では、容量を節約するため
`esp-idf/tools/tools.json` の `riscv32-esp-elf` と `riscv32-esp-elf-gdb` を
`"install": "on_request"` に変えて、RISC-V ツールチェーン(ESP32-S3 では使わない)を
入れていない。このため `idf.py --version` は `v5.5.2-dirty` と出る。インストール後に
`~/.espressif/dist/` のアーカイブは消してよい。

以後の各セッションで:

```bash
source /home/flex/projects/esp-idf/export.sh
```

### 2. ビルド

2026-12-22 から `tools/build_cardputer.sh` でビルドする。Drive のマウントは実行属性が
ないので `bash` で起動する:

```bash
bash ~/gdrive/M5Stack/PB-1000_emu_cardputer/tools/build_cardputer.sh        # 差分ビルド
bash ~/gdrive/M5Stack/PB-1000_emu_cardputer/tools/build_cardputer.sh clean  # クリーンビルド
```

スクリプトがすること:

1. `boards/M5STACK_CARDPUTER/` を MicroPython の
   `ports/esp32/boards/M5STACK_CARDPUTER/` にコピーし、`manifest.py` の freeze パスを
   この PC の `mp/` に書き換える。**ボード定義の編集は必ず Drive 側の
   `boards/` で行う**(MicroPython 側のコピーは毎回上書きされる)。
2. `src/*.c`・`*.h`・`micropython_esp32.cmake` を `~/projects/hd61700_cardputer/src/` に
   コピーし、そこを `USER_C_MODULES` にする(Drive 上を直接ビルドすると mtime の問題で
   差分ビルドが変更を拾わないことがあるため)。
3. `export.sh` を読み込み、`make submodules` と `make BOARD=M5STACK_CARDPUTER` を実行。
4. 成果物を `~/projects/hd61700_cardputer/out/` にコピーする。プロジェクトの
   `firmware/`(2026-08-21 の動作実績のあるイメージ)には書き込まない。

パスは環境変数で変えられる: `IDF_DIR`(既定 `~/projects/esp-idf`)、`MPY_DIR`(既定
`~/projects/micropython.cardputer`)、`COPY_DIR`(既定 `~/projects/hd61700_cardputer`)。
`~/projects/micropython.cardputer` は `~/projects/micropython.pb1000` の git worktree で、
v1.28.0 を detached で checkout したもの。

**sdkconfig を変えたらクリーンビルドが必要**(ビルドディレクトリの `sdkconfig` が残るため)。
**同じ PC で 2 つのビルドを同時に走らせないこと**(2026-12-22、2 セッションが同時に
ビルドして mpy-cross を壊し合った)。

`micropython_esp32.cmake` は Pico 版の `micropython.cmake` とは別ファイル
(USB ホスト関連ターゲットや RP2040 専用 Bluetooth 無効化ブロックを含まない、
ESP32 向けの独立した USER_C_MODULES 定義)。

### 3. 書き込み

**フラッシュ前に、ビルド成果物に意図した変更が反映されているか検証する**
(GDrive FUSE マウントの mtime 粒度問題でインクリメンタルビルドが
`src/*.c` の変更を拾わないことがある — 2026-08-11 セッションで実際に
発生。`rm -rf build-M5STACK_CARDPUTER` からのクリーンビルドが必要な
場合がある):

```bash
# 追加/変更した文字列やシンボルが実際にリンクされているか確認
strings build-M5STACK_CARDPUTER/micropython.elf | grep "自分が入れたはずの文字列"
# 特定の関数がスタブ実装(no-op)にすり替わっていないか確認する例
# (entry a1,32 / retw.n だけならスタブ — 2026-08-11 セッション参照)
python -m esptool ... # 不要、objdump で十分
/home/flex/.espressif/tools/xtensa-esp-elf/esp-14.2.0_20251107/xtensa-esp-elf/bin/xtensa-esp32s3-elf-objdump \
  -d build-M5STACK_CARDPUTER/micropython.elf --disassemble=関数名
```

**基本のフラッシュコマンド**:

```bash
cd build-M5STACK_CARDPUTER
python -m esptool --port /dev/ttyACM0 --chip esp32s3 -b 460800 \
  --before default_reset --after hard_reset write_flash "@flash_args"
```

(`bootloader.bin`/`partition-table.bin` を変更していない場合は
`0x10000 micropython.bin` だけを個別に書き込んでも良い — その方が
転送量が少なく、通信が不安定な環境では成功しやすい:
```bash
python -m esptool --chip esp32s3 -p /dev/ttyACM0 -b 460800 \
  --before default_reset --after hard_reset write_flash \
  --flash_mode dio --flash_size 4MB --flash_freq 40m \
  0x10000 micropython.bin
```
)

**ブートローダーモードに入らない/通信できない場合の段階的対処法**
(2026-08-11 セッションで確認した、効果があった順の対処ラダー):

1. まず素直に `esptool` の `--before default_reset` に任せる
   (DTR/RTS 経由の自動リセット)。これは高確率(体感 5 割程度)で
   失敗する — 失敗しても慌てず次へ。
2. **USB-C ケーブルを一度完全に抜いてから、Cardputer の BOOT (G0)
   ボタンを押したまま挿し直す**(2 秒ほど待ってから離す)。
   `lsusb` で `303a:1001` (Espressif USB JTAG/serial debug unit) が
   見えればブートローダーモード成功。これが最も確実な方法。
3. アプリがすでに起動している状態 (`303a:4001`) からソフトウェア的に
   ブートローダーへ入れたい場合、**`mpremote connect <port> bootloader`
   コマンドを試す**(2026-08-11 セッションで成功した実績あり)。
   **`machine.bootloader()` を Python コードから直接呼ぶのは避ける** —
   このセッションで実機が完全に無応答になり、電源ボタン長押しでの
   完全電源断でしか復旧できなかった。
4. フラッシュ転送が **途中で** 止まる/失敗する
   (`Serial data stream stopped: Possible serial noise or corruption`
   など)場合は、`-b 460800` を `-b 115200` など低いボーレートに
   落として再試行する。ChromeOS の Linux 開発環境(crostini) 経由の
   USB パススルーは特に不安定になりやすい。
5. `lsusb` 上は `303a:1001` のまま見えているのに `esptool` が
   `No serial data received` や **`A serial exception error occurred:
   Write timeout`**(`/dev/ttyACM0` への書き込み自体がタイムアウトする)
   を返し続ける場合、デバイス側ではなく **ChromeOS 側の USB
   パススルー層が詰まっている**可能性が高い。この場合は単なる物理的な
   抜き差しでは直らないことがある — ChromeOS の設定/システムトレイから
   そのデバイスの「Linux で使用」共有を一度明示的にオフ→オンし直す。
6. どうしても復旧しない場合は、Cardputer の**電源ボタン長押しによる
   完全電源断**→再投入を試す(単なる USB 再接続より効果があることが
   多い)。それでも改善しない場合は、ChromeOS の crostini 環境自体との
   相性問題を疑い、素の Linux 環境や別マシンでの書き込みを検討する
   (2026-08-11 セッションはこれが理由で中断)。

ChromeOS の Linux 開発環境を使っている場合、USB 再列挙のたびに
「Linux で使用する」共有許可が外れることがあるため、その都度許可し
直す必要がある。また `lsusb` で PID が見えていても `/dev/ttyACM0` が
まだ生成されていないことがあるので、両方確認すること。

### 3.5 動作確認

ファームウェア書き込み後、`mpremote` で疎通確認:

```bash
mpremote connect /dev/ttyACM0 exec "print('hello')"
```

LCD の C 側 SPI 高速パス (`lcd_c`) が正しく動作しているかは、
`mp/test/test_lcd_cardputer.py`(ROM 起動を待たずに数秒で再現できる
最小テスト)で確認できる:

```bash
mpremote connect /dev/ttyACM0 run mp/test/test_lcd_cardputer.py
```

実行すると物理画面に「ベゼル(灰枠+オリーブ背景)+ "PB-1000 OK!"」が
表示されるはずなので目視確認する。**画面が変化する実機テストを実行する
前に、必ずユーザーに実行内容を伝えて画面を見てもらえる状態か確認してから
実行すること**(実行後に「何が見えましたか」と聞くのではなく、事前に
断ってから実行する)。あわせてコンソール出力に
`[lcd_c] render: spi_inst=... display_on=... pages=...` 等の
`[lcd_c]` ログが出ているか確認する(`src/lcd_controller.c`/
`src/modlcd_controller.c` の `mp_printf(&mp_plat_print, ...)`
デバッグ計装、2026-08-11 追加)。ログが一切出ない場合は、フラッシュした
ファームウェアが期待通りビルドされていない(上記の `strings`/`objdump`
検証を参照)。

### 4. ボード定義

このリポジトリの `boards/M5STACK_CARDPUTER/` にある(旧名 `esp32_board_backup/`)。
`tools/build_cardputer.sh` がビルドのたびに MicroPython の
`ports/esp32/boards/M5STACK_CARDPUTER/` へコピーする。PSRAM なし
(ESP32-S3FN8, Flash 8MB) 構成で、`M5STACK_ATOMS3_LITE` のボード定義を
土台にしている。

## 既知のハードウェア特性 (実機デバッグで判明)

ST7789 パネル固有の癖として、以下の 2 点がないと正しく描画されない
(データシートには明記されていないが実機で確認済み):

1. **GRAM オフセット**: `PANEL_X_OFFSET=40`, `PANEL_Y_OFFSET=53` を
   CASET/PASET のアドレスに加算しないと、画面の一部 (約200x86px) に
   しか描画されない。
2. **Display Inversion**: `INVON` (0x21) が必要。`INVOFF` (0x20) だと
   色が反転して表示される (赤が水色に見える等)。

両方とも `mp/st7789_cardputer.py` に反映済み。`lcd_c` (C側 SPI+DMA
パス) を使う場合は `lcd_c.setup_display()` の `x_offset`/`y_offset`
引数に同じ値を渡す必要がある (C 側はこのオフセットを自動では知らない)。

## メモリ制約と対処 (実機デバッグで判明した重大な問題)

ESP32-S3FN8 (PSRAM なし) の MicroPython 空きヒープは**わずか約90〜95KB**
しかない。Pico 2 W (RP2350, 520KB SRAM) 向けに設計された `pb1000.py`
(コンパイル後約29KB) 等をそのまま `.mpy` としてファイルシステムから
読み込むと、インポートだけで約77KBのヒープを消費し、ROM 読み込み等の
実行時バッファに割り当てる余地がなくなる。

**対処**: Cardputer 関連の Python モジュールをファームウェアに
**フリーズドモジュール化**した (`ports/esp32/boards/M5STACK_CARDPUTER/
manifest.py`)。バイトコードが flash 上に配置され (XIP)、ヒープをほぼ
消費しなくなる (同じモジュール群で約4〜9KBまで削減)。

**重要な落とし穴**: 独自の `manifest.py` を作る際、ESP32 ポート標準の
`boards/manifest.py` を `include()` し忘れると、ファイルシステムの
初回フォーマット処理を行う `_boot.py` (`ports/esp32/modules/_boot.py`)
が焼き込まれず、`os.listdir('/')` は成功するのに書き込みは全て
`OSError: [Errno 19] ENODEV` になるという分かりにくい壊れ方をする。
独自ボードで `MICROPY_FROZEN_MANIFEST` を設定する場合は必ず
`include("$(PORT_DIR)/boards/manifest.py")` を manifest.py の先頭に
書くこと。

フリーズドモジュール化により、`src/*.c` やマニフェスト自体を変更しない
限り、`mpy-cross` でクロスコンパイルした `.mpy` を `mpremote fs cp` で
ファイルシステムに置くだけで動作を上書き確認できる (フリーズド版より
ファイルシステム版が優先される)。素早い反復にはこちらを使う。

## 統合エントリポイント (`mp/main_cardputer.py`)

Pico 版 `main.py` 相当の Cardputer 専用エントリポイント。タッチ・
ジョイスティック (共にハードウェア非搭載)・NTP/WiFi は意図的に未実装。
設定は `mp/pb1000_cardputer.ini` を `/pb1000.ini` としてデバイスへ配置
して使う (Pico 版の `mp/pb1000.ini` とは別ファイル)。

**プロファイル選択UI (`boot_session.py`) は統合済み・実機確認済み**。
`select_profile_ui()` も内部的にはスキャンコード駆動だが、Pico 版では
USB HID のバックグラウンドポーリング (割り込み/タイマー) を前提に
ブロッキングループ内で `hd61700.get_last_key()` を読むだけで動いていた
のに対し、Cardputer の物理キーボードは明示的にポーリングしないと
状態が更新されない。そのため `select_profile_ui()` に **`poll_fn`
引数を追加**し、ループの毎周回で呼び出せるようにした
(`poll_fn=keyboard.poll`)。この都合上、キーボードは `create_system()`
より前に単体で構築する必要があるため、`main_boot_cardputer.py` の
キーボード構築部分を `init_cardputer_peripherals()` から
`init_cardputer_keyboard()` として独立させてある。

また `scan_profiles()`/`select_profile_ui()` は `/sd/rams/` を読むため、
microSD のマウントも ROM 読み込みより前 (`mount_sd=True`) に変更した。
これは以前 rom1.bin (32KB) の読み込み失敗の原因の一つとして避けていた
順序だが、実機で複数回検証した限り本バージョンでは問題なく共存できて
いる (真の原因は SD マウント自体ではなく、ROM 読み込み直前に割り込む
`print()` 等の割り当てだった可能性が高い)。

**Fn+6 (ディスク交換) / Fn+7 (エミュレータメニュー) は統合済み・実機確認済み**。
`mp/disk_select_ui.py` と `mp/emulator_menu.py` は内部的に完全に
`hd61700.get_last_key()` のスキャンコードだけで駆動しており、`fkbar` は
`if fkbar is not None` でガードされたオプション引数に過ぎないため、
タッチ非依存でそのまま物理キーボード経由で動作する。Pico 版のような
GUI+F6/F7 のゲーティングは行っていない — この物理キーボードでは
Fn+6/Fn+7 でしかそのスキャンコードを生成できないため不要。
`emulator_menu.py`/`disk_select_ui.py` はフリーズドモジュール一覧に
含まれていない (使用時に遅延インポートされる) ため、テスト時は
`main_cardputer.mpy` と一緒にファイルシステムへ配置すること。

`main_boot_cardputer.py` の `init_display_cardputer()`/
`mount_sd_cardputer()`/`init_cardputer_peripherals()` が Cardputer
固有の初期化を担当し、`main_boot.py` の `create_system()`/
`load_default_roms()`/`configure_c_keyboard()` は無改造で再利用する。

ROM 読み込み時のメモリ断片化対策として、`main()` の先頭で ROM サイズ分
(40960→16384バイトまで段階的に) のバッファを先に確保・即解放してから
`load_default_roms()` を呼ぶ (Pico 版 `main.py` と同じ手法)。**この
解放とROM読み込みの間に `print()` 等の割り当てを挟むと、空いたはずの
連続領域の先頭を割ってしまい ROM 読み込みが失敗する**ため注意。また
microSD マウントは ROM 読み込みの「後」に行う (`mount_sd_cardputer()`
を遅延実行) ことで、SD の FAT ランタイム構造体が ROM 読み込み用の
連続領域を圧迫しないようにしている。

## 現在の実装状況

実機確認済み:
- CPU コア (`hd61700`) 起動・レジスタ操作
- LCD 描画 (Python 直接描画 / `lcd_c` C SPI+DMA パスの両方)
- 内蔵キーボード (無印, 74HC138) — A/Space/Enter/Shift/Fn+1 で確認
- I2S BEEP 音出力 (単体)
- microSD マウント・読み書き
- **`main_cardputer.py` によるROM起動→CPU実行→LCD描画の統合**
  (rom0.bin/rom1.bin 両方読み込み成功、実行後にレジスタ/ワークエリアへ
  非ゼロ値が書き込まれることを確認 = ROM が実際に実行されている)。
  ただし起動シーケンス中に確率的に (体感 1/3 程度) USB 接続が切れる
  間欠的なクラッシュが未解決 (下記「既知の問題」参照)。
- Fn+6 (ディスク交換) / Fn+7 (エミュレータメニュー) — 実機でメニュー・
  画面遷移を確認済み。
- プロファイル選択UI — 実機で複数回連続成功を確認済み (プロファイル
  0件時は `(none)` として自動スキップされることも確認)。

コードのみ (実機未検証):
- Cardputer ADV キーボード (TCA8418 I2C)
- 仮想 RS-232C のデータ送受信 (構築のみ確認)
- ROM 経由での BEEP 発火

## 既知の問題

**間欠的クラッシュ (発生率 約1/3)**: `main_cardputer.main()` 実行中、
`PB1000System.__init__` が `hd61700.set_port_direct(6, 13, beep_pin,
...)` を呼ぶ直前後で、USB 接続が突然切れて実機が再起動することがある。
再現条件は特定できていない (タイミング依存/ヒープ隣接領域の破損の
可能性)。**この基板のコンソールはネイティブ USB CDC のため、クラッシュ
時のパニック出力を確認できない** — ESP-IDF のパニックハンドラは
デフォルトで UART0 (物理ピン、Cardputer では他機能と共用で露出していない)
と USB-Serial-JTAG (ネイティブ USB CDC とは別の USB インターフェース)
へ出力するため、動いているはずの CDC 接続では見えない。

flash coredump (`CONFIG_ESP_COREDUMP_ENABLE_TO_FLASH` + 専用パーティション)
を有効化して調査を試みたが、**その設定を入れた途端アプリがネイティブ
USB CDC まで起動しなくなる**退行が発生し、リバート済み。次に試すなら
`partitions.csv` 追加と `sdkconfig.board` (coredump設定) 追加を
**同時にではなく1つずつ**変更してクリーンビルド・実機確認する、または
物理UARTを別途配線してコンソールを冗長化するのが良い。

## 2026-07-27 追記: キーボード全数確認、ピン競合バグ修正、クラッシュ窓のさらなる絞り込み

**キーボード実機確認を拡大**: a-z, 0-9 を実際に全てなぞって押下し、
`hd61700.get_last_key()` が `cardputer_keymap.py` の `BASE_XY` 通りの
HIDスキャンコードを過不足なく返すことを確認。マトリクススキャン→
キーマップ変換のパイプラインはエンドツーエンドで正しく動作している。

**PB-1000の起動完了後の正しい状態を確認(重要)**: ROM起動完了後は
BASICの `READY` プロンプトではなく、**CALモードで左上にカーソルが
点滅するのみ**が正しい状態(ユーザー確認)。キー入力があればそのまま
画面に反映されるはず。したがって「VRAMが全てゼロ」であること自体は
(点滅の消灯タイミングと重なっただけの可能性があり)必ずしも異常では
ない。実際にはカーソル点滅・キー入力時の画面反映のどちらもまだ実機で
確認できていない(継続調査事項)。

**実バグを発見・修正**: `mp/pb1000.py`(Pico/Cardputer共通・無改造で
流用されているファイル)が `PB1000System.__init__` 内で無条件に
`cpu_core.set_port_direct(6, 13, beep_pin, ...)` を呼んでいた。これは
Pico版のRS-232C TX/RX ビットバンギング用ピン(GP6/GP13)のハード
コードだが、**Cardputerでは GP6 と GP13 は内蔵キーボードマトリクスの
行スキャンピンと重複している**(`cardputer_keyboard.py` の
`_ROW_PINS = (13, 15, 3, 4, 5, 6, 7)`)。C側の `set_port_direct` は
ESP-IDFの生GPIO API (`gpio_set_direction`/`gpio_set_level`) で GP6 を
強制的に「出力・常時HIGH」に再設定するため、MicroPythonの `Pin`
オブジェクトの管理外で74HC138マトリクススキャンと電気的に衝突しうる。
Cardputerの本来のRS-232Cは `cardputer_uart.py` の別ハードウェアUART
(Grove端子 G1/G2) で実装済みのため、この呼び出しはCardputerでは
本来不要(BEEPもESP_PLATFORMではこの関数内では未実装のnoop)。
**修正**: `sys.platform == "esp32"` の場合は `(-1, -1)` を渡してTX/RX
のGPIO再設定自体をスキップするよう変更(`[PORT] Direct C: TX=GP-1
RX=GP-1 ...` の出力で適用を確認済み)。**この修正自体は正しく残す
価値のあるものだが、間欠的クラッシュそのものは解消しなかった**
(修正適用後も同じクラッシュが再現した)。

**クラッシュ発生窓をさらに絞り込み(未解決)**: `pb1000.py` の
`PB1000System.__init__` 内、`cpu_core.reset()` / `set_key_debug()` /
`set_lcd_debug()` / `set_mem_callbacks()` / `set_port_callbacks()` /
`set_io_callbacks()` の各呼び出しの間に一時的な `[BISECT]` print文を
挿入(現在も `pb1000.py` に残存、`CARDPUTER_BISECT_SKIP_PORT_GPIO` と
同様に「原因特定後に削除」の目印付き)。**2回連続で全く同じ狭い窓
(`reset()` 直後 〜 `set_key_debug()` 呼び出し中)でクラッシュを再現**。
ただし `hd61700_set_key_debug()` のC実装は `cpu->key_debug_log =
enable;` という代入1行のみで、それ自体が原因とは考えにくい。これは
**特定のコード内容ではなく、起動からの経過時間やUSB CDC通信タイミング
に依存した問題**である可能性を強く示唆しており、2026-07-26セッションの
coredump/GPIO-skipビセクション実験が両方とも「レイアウト/タイミング
依存」と結論づけたことと整合する。

次セッションへの引き継ぎ: (1) `cpu_core.reset()` 内部をさらに
print挿入で絞り込む、(2) 2026-07-26に提案済みの物理UARTコンソール
配線(タイミング依存のクラッシュにはネイティブUSB CDCのみのコンソールは
最も信頼できない手法のため優先度高)、(3) flash coredumpを
`partitions.csv`/`sdkconfig.board` を1つずつ変更しながら再検証。

## 2026-07-28/29 追記: 間欠的クラッシュ、根本原因特定・修正(58/58成功)

上記(3)を実施。`partitions.csv`(coredump用パーティション追加)のみ、
続いて`CONFIG_ESP_COREDUMP_ENABLE_TO_FLASH`等のフラグ追加、と1つずつ
クリーンビルド・実機確認したところ、**どちらも単体では起動に問題なし**
(2026-07-26に見られた「1001に固まる」退行は再現せず — その時の退行は
この設定自体が原因ではなく、その回のビルド/フラッシュ固有の偶発事象
だった可能性が高い)。

coredump有効化状態でクラッシュを再現し、`espcoredump.py`で解析:
```
espcoredump.py --chip esp32s3 info_corefile --core coredump.bin \
  --core-format raw build/micropython.elf
```
(`--core-format raw` が重要。`elf`ではフラッシュ上のヘッダー分だけ
ズレてパースエラーになる。coredumpの読み出しは`esptool.py read_flash`
(BOOTボタンでのブートローダー突入が必要、かつ`--no-stub`必須 — 通常の
stubローダー読み出しはこの環境で転送エラーが頻発した)よりも、
**MicroPython側から`esp32.Partition.readblocks()`で直接読み出す方が
BOOTボタン操作が不要で遥かに楽**。

**根本原因が判明**: `src/modhd61700.c`の`py_callback_anchor_list`
(Pythonコールバックオブジェクトをアンカーする=GCから守るためのリスト)
が、単なるC言語の`static mp_obj_t`変数として宣言されており、
MicroPythonのGCルートポインタとして正しく登録されていなかった。
そのため何らかの`gc.collect()`のタイミングでこのリスト自体がGCに
「参照されていないゴミ」と誤認されて回収され(皮肉にも「他のオブジェクト
をGCから守る」ためのリストが自分自身は守られていなかった)、
次回の`anchor_callbacks()`呼び出し時に古い/再利用済みのポインタへ
書き込もうとしてクラッシュ(`StoreProhibitedCause`、アドレス`0x4`への
書き込み、`mp_obj_list_append()`内)していた。コード中には既に
「GCに知らせる」ための未使用の内部関数(`mod_init_anchor`/
`hd61700._init_anchor`)があったが、`mp_const_none`と`MP_OBJ_NULL`を
混同するバグがあり、かつPython側から一度も呼ばれておらず、実質死んだ
コードだった。

**修正**: `MP_REGISTER_ROOT_POINTER(mp_obj_t py_callback_anchor_list);`
でGCルートポインタとして正式に登録(`machine_pin.c`等の既存の作法に
準拠)、全ての参照箇所を`MP_STATE_PORT(py_callback_anchor_list)`
経由に変更。`mod_init_anchor`の`mp_const_none`/`MP_OBJ_NULL`混同も
同時に修正。ビルド後、`genhdr/root_pointers.h`に正しくフィールドが
生成されていることを確認済み。

**修正後の結果**: `main_cardputer.main()`を**58回連続実行してクラッシュ
0件**(修正前は概ね1/3〜1/2の確率でクラッシュ)。フラッシュ直後の
一時的なタイミングで一度だけ同一シグネチャのクラッシュを再捕捉したが、
その後の大規模な再テストでは完全に解消。長年未解決だった間欠的
クラッシュはこれでほぼ解消したとみられる。

なお2026-07-27に修正済みのGP6/GP13ピン競合修正(`set_port_direct`)は
このクラッシュ自体の原因ではなかった(その修正のみでは再現していた)。
2つの修正はどちらも独立して価値があり、両方残す。

**未完了の後片付け**: `pb1000.py`の一時的な`[BISECT]` print文はまだ
削除されていない(原因特定済みのため次回削除してよい)。coredump機能
(パーティション・フラグとも)は起動に無害と確認できたため、今後も
有効なままにしておくことを推奨。

### 2026-07-29追記: 第2のバグ発見・修正(anchor listの無制限リーク)

上記修正後もROM再配置後の実機テストで1回だけ再クラッシュ、さらに
`len(hd61700._init_anchor())`という`PB1000System`と無関係な単純な
診断コマンドだけで実機がクラッシュする事象が発生。coredump解析の結果、
`mp_obj_len()`内で`LoadProhibitedCause`(アドレス`0xb`読み込み) —
リストオブジェクト自体のヘッダが破損していた。

**原因**: `mod_set_mem_callbacks()`(`PB1000System.__init__`で毎回
最初に呼ばれるアンカー関連処理)が、`py_callback_anchor_list`に
**毎回追加するだけで一度もクリアしていなかった**。各初期化で6個の
束縛メソッドを追加し、それぞれが暗黙に前の`PB1000System`インスタンス
全体を生かし続けるため、同一電源サイクル内で(`mpremote exec`による
実機テストの反復呼び出しなど、C静的変数はリセットされない)何度も
`main_cardputer.main()`を呼ぶと際限なくメモリを消費し、最終的に
ヒープ破損に至っていた。GCルート登録の修正だけでは不十分だった。

**修正**: `mod_set_mem_callbacks()`の先頭で、既存のリストに追加する
代わりに**新しい空リストに置き換える**(`mp_obj_new_list(0, NULL)`)
よう変更。これにより前のインスタンスがGCで正しく回収されるようになる。

**検証**: 修正後、`main_cardputer.main()`を**100回連続実行して失敗0件**
(40回+60回の2バッチ)。アンカーリスト長も6のまま(蓄積なし)、
`gc.mem_free()`も起動直後と同水準に復帰することを確認。長らく未解決
だった間欠的クラッシュは、これで解消したとみられる。

**まだ未確認**: クラッシュは解消したが、当初の目的だった「CALモードで
カーソル点滅・キー入力の画面反映」は依然として実機で確認できていない
(クリーンな30秒実行でも点滅なし)。クラッシュに邪魔されなくなった今、
次回はこの調査に集中できる。

### 2026-07-29続報: 描画パイプライン問題を`lcd_c`(C側SPI高速パス)に絞り込み(未解決)

ROM(`rom0.bin`/`rom1.bin`/`charset.bin`、内蔵フラッシュ`/roms/`へ再配置、
SDではなくハードコードされたパス)を再配置して実機確認したところ:

- **ROM→VRAMの経路は正常**: キー入力前後で`lcd_c.get_vram()`に実際の
  変化があり(押下前6バイト非ゼロ→押下後9バイト、12バイト変化)、
  カーソル下線らしきビットパターンも確認。`get_pixel()`でもビット単位で
  正しいON/OFFを確認。
- **VRAM→物理画面の経路(`lcd_c`のC側SPI高速パス)が機能していない**:
  `display.fill_rect()`(Python直接描画)は赤塗り・オリーブ全画面塗りとも
  確実に動作するが、`lcd_c.render()`経由の描画は、`is_dirty()`,
  `is_display_on()`, VRAM内容, `get_pixel()`, オフセット計算(GRAMオフセット
  40/53の二重適用なし確認済み)など**あらゆるチェックが「正常」を示す
  にも関わらず、物理画面に一切反映されない**。VDPモード(`vdp_enabled`が
  デフォルトTrueで`vdp_write_count=0`という不審な状態)を明示的に無効化
  しても解消せず、単独の原因ではないと判明。

**低レベルLCDCコマンドプロトコルの正しい書式を確認**(`mp/test/test_lcd.py`
90-124行目が唯一の正しい参考実装): `lcd_ctrl(0xDF)`→`lcd_write(mode)`→
`lcd_write(col)`→`lcd_write(row)`を**間に`lcd_ctrl()`を挟まず連続で**
呼び、その後`lcd_ctrl(0xDE)`でデータモードに切り替える(`lcd_ctrl()`は
呼ぶたびにコマンドバッファをリセットするため、途中で挟むと生データとして
誤書き込みされる)。これを誤って診断に時間を費やした。

**次回の有力な調査候補**:
1. `modlcd_controller.c`の`mod_lcd_setup_display()`(ESP32版)が
   `spi_bus_add_device()`を1回の起動で複数回(オフセット(0,0)での自動
   セットアップ時と、`render_to_display(40,40)`等の初回呼び出し時)
   呼んでおり、`spi_bus_remove_device()`が一度も呼ばれていない —
   2回目の呼び出しが静かに壊れている/古いハンドルが残っている可能性。
2. `lcd_render_to_display()`内の`spi_device_polling_transmit()`の
   戻り値が一切チェックされていない — 静かに失敗していても検知できない。
   C側に`ESP_LOGE`/printfを仕込むには再ビルド・再フラッシュが必要。
3. 実機での再現にはROM起動は不要 — `test_stripe_vdpoff.py`パターン
   (Python側でオリーブ全画面塗り→`lcd_ctrl`/`lcd_write`でストライプ
   描画→`mark_dirty()`→`render_to_display()`)で数秒で再現可能。

### 2026-08-11: 描画が反映されない問題の根本原因を特定・修正(実機での最終確認は未完了)

前回(2026-07-29)の絞り込みを受けて調査を再開。まず`mp/pb1000.py`に残って
いた`[BISECT]`デバッグprint文(8箇所、`PB1000System.__init__`内)を削除
(クラッシュは既に根本原因特定・修正済みのため不要)。

**C側デバッグ計装を追加**(`src/lcd_controller.c`・`src/modlcd_controller.c`):
- `esp_disp_xfer()`・`lcd_render_to_display()`のESP32分岐・
  `mod_lcd_setup_display()`に、`spi_device_polling_transmit()`の戻り値
  チェックと、`display_on`/`dirty`ページ範囲/`spi_inst`ポインタ/転送
  バイト内容などを出力する`mp_printf(&mp_plat_print, ...)`呼び出しを追加。
  (**注**: 最初`printf()`で実装したところ実機で一切出力されなかった —
  ESP-IDFの`printf()`はMicroPythonのTinyUSB CDC出力とは別経路に向かう
  ことがあるため、Python側の`print()`と同じ出力経路である
  `mp_printf(&mp_plat_print, ...)`に切り替える必要があった。`py/mpprint.h`
  のインクルードが必要。)
- 実機再現用テストスクリプトを`mp/test/test_lcd_cardputer.py`として追加
  (旧`test_lcd.py`のPB-1000/ILI9341版をCardputer/ST7789向けに移植。
  ベゼル描画+"PB-1000 OK!"のVRAM書き込み+`render_to_display()`という
  最小再現ケース)。

**根本原因が判明**: 上記デバッグ計装を仕込んでビルドし直しても、実機で
一切`[lcd_c]`ログが出力されなかった(`mod_lcd_setup_display()`の冒頭は
無条件でprintするはずなのに何も出ない)。バイナリを直接調査
(`strings micropython.bin | grep '[lcd_c]'`)したところ、**該当文字列が
一切含まれていない**ことが判明 — つまりこのビルドで一度も正しく
リンクされていなかった。

`compile_commands.json`で`lcd_controller.c`のコンパイルコマンドを比較した
ところ、**同一ファイルが2つの異なるCMakeターゲットから2回コンパイル
されており、片方にだけ`-DESP_PLATFORM`が付いていない**ことを発見:
- `esp-idf/main`(ESP-IDFの`main`コンポーネントとしてのビルド)→
  `-DESP_PLATFORM`あり → 正しいESP32 SPI実装がコンパイルされる
- トップレベルの`micropython.elf`ターゲット(QSTR抽出等でMicroPython
  ビルドシステムが汎用的に使う経路)→ **`-DESP_PLATFORM`なし** →
  `lcd_controller.c`の`#else`分岐(unix/headless向けの
  no-opスタブ実装)がコンパイルされる

実際に最終`micropython.elf`をnm/objdumpで確認したところ、
**`lcd_render_to_display`のアドレスに埋め込まれていたのは
`entry a1,32` / `retw.n`だけ(何もしないスタブ)** — 静的ライブラリ側
(`esp-idf/main`側)には正しい実装が別途存在するが、リンカが直接
コンパイルされたオブジェクト(スタブ版)の方を優先して採用しており、
静的ライブラリ側の実装は一度もリンクされていなかった。

これは2026-07-29時点で疑われていた「`spi_bus_add_device()`の二重呼び出し」
「`spi_device_polling_transmit()`の戻り値未チェック」等の仮説がすべて
的外れだった理由も説明する — **実機で動いていたのはSPI通信すら発生しない
完全なno-op関数であり、`is_dirty`/`is_display_on`/VRAM内容が全て「正常」
に見えるのに画面に一切反映されない、という観測結果と完全に整合する**。

**適用した修正**(`src/micropython_esp32.cmake`): `hd61700_lib`
INTERFACEターゲットに`target_compile_definitions(... ESP_PLATFORM)`を
無条件で追加。このcmakeファイルはESP32専用(ヘッダコメント参照)なので、
安全にどちらのコンパイル経路でも`ESP_PLATFORM`が定義されるようになり、
どちらのオブジェクトがリンクされても正しい実装になる。

修正後、クリーンビルド(`rm -rf build-M5STACK_CARDPUTER`が必要 —
インクリメンタルビルドがGDrive FUSEマウントのmtime問題で変更を拾わない
既知の問題が今回も発生したため)して`strings`/`nm`で確認したところ、
`[lcd_c]`ログ文字列も正しい`lcd_render_to_display`の実装(SPI転送を伴う
本物のコード)もビルド成果物に含まれることを確認できた。

**未完了**: 修正版ファームウェアの実機での最終フラッシュ・動作確認が
**完了していない**。このセッションの終盤、ChromeOS Linux環境の
USBパススルー越しにCardputerとの通信が極めて不安定になり(DTR/RTS
自動リセット失敗、転送途中での応答停止、`/dev/ttyACM0`への書き込み自体が
タイムアウトするなど、電源再投入・USB共有再承認を繰り返しても改善せず)、
実機での動作確認を断念してこのセッションを終了した。ビルド成果物自体は
`/home/flex/projects/micropython/ports/esp32/build-M5STACK_CARDPUTER/`
(このマシンのローカルのみ、GDriveには存在しない)に生成済みで、
中身は`strings`/`nm`で検証済み(正しい実装がリンクされている)。

**次回セッションで行うこと**:
1. (別PC/別環境で再開する場合)ESP-IDF v5.5.2 と MicroPython
   チェックアウト(`ports/esp32/boards/M5STACK_CARDPUTER/`一式:
   mpconfigboard.h/cmake, manifest.py, pins.csv, board.json/md,
   sdkconfig.partition_only, sdkconfig.coredump_only)を新環境に
   再構築する必要がある — これらはGoogle Driveにミラーされておらず、
   元セッションのローカルチェックアウトにのみ存在する。
2. `rm -rf build-M5STACK_CARDPUTER`からクリーンビルド
   (`src/micropython_esp32.cmake`の`USER_C_MODULES`パスを指定、本ガイド
   冒頭のビルド手順参照)。
3. `strings build-M5STACK_CARDPUTER/micropython.elf | grep '\[lcd_c\]'`
   で計装文字列が含まれることを確認してからフラッシュ(含まれない場合は
   クリーンビルドをやり直す)。
4. 実機に書き込み、`mp/test/test_lcd_cardputer.py`を
   `mpremote connect <port> run mp/test/test_lcd_cardputer.py`で実行し、
   物理画面に"PB-1000 OK!"のテキストとベゼルが表示されるか目視確認。
   同時に`[lcd_c] render: ...`ログが出力されることを確認(出力されない
   場合はまだ古いビルドが動いている可能性が高い)。
5. 表示が正常に反映されれば、この描画バグは解決。反映されない場合は、
   出力される`[lcd_c]`ログ(`spi_inst`ポインタ、`display_on`、
   転送エラーコード、`buf_idx`、送信バイト内容など)を元に次の切り分けを
   行う。
6. ChromeOS環境でのUSB通信が引き続き不安定な場合、素のLinux環境
   (ChromeOSのLinuxコンテナ越しではない)や別マシンでの書き込みを
   検討する。

### 2026-08-20: 実機でCALモード到達 — 「描画されない」問題の真因はROM未配置だった

前回(2026-08-19〜20)のセッションで、電源投入(POR)ハングをBluetooth無効化
(`sdkconfig.no_bt`)で解消し、続けて`ESP_PLATFORM`未定義によるLCD描画
no-opスタブ問題も修正した。実機書き込み後、画面上半分に`_color_bg_on`
(オリーブ/黄緑)の矩形が表示されたまま変化しない状態でこのセッションを
開始した。

**切り分け**: `main_cardputer.py`に一時デバッグ計装を追加
(`_dbg_last_pc_ms`/`_dbg_pc_seen` — 1秒ごとに`system.pc`と、その1秒間に
観測した distinct PC の集合を出力)。結果、PCが毎秒0x0000〜0xFFFF全域を
ほぼ均等なストライドで規則的に周回し、**その周回パターン自体が秒ごとに
寸分違わず繰り返される**ことが判明 — 特定アドレスでの完全ハングではなく、
「終端条件を満たせない全域スキャン」を延々リトライしている状態だった。

**真因**: mpremote(Windows直結・COM7)で起動ログの先頭から取得したところ、
`ROM load error (/roms/rom0.bin): [Errno 2] ENOENT` /
`ROM load error (/roms/rom1.bin): [Errno 2] ENOENT`
が出ていた。**BIOS ROM自体が実機のどこにも配置されておらず、CPUは空
(ゼロ初期化)メモリを実行していただけ**だった。これまでのLCD/Bluetooth
修正はすべて正しく機能しており、無関係だった。`main_boot.py`の
`load_default_roms()`はパスを`/roms/rom0.bin`・`/roms/rom1.bin`に固定
決め打ちしている(profile非依存)が、Cardputerの microSD は`/sd`に
マウントされる(内蔵flashの"vfs" FATパーティション、1MB、`partitions.csv`
参照、がルート`/`)ため、GDriveの`roms/rom0.bin`・`roms/rom1.bin`を
`mpremote fs cp`で内蔵flash側`/roms/`にコピーする必要がある。

**教訓**: WSL経由の`usbipd`ブリッジは相変わらず不安定
([[wsl-usbip-flakiness]]参照)だが、**Windows側で直接`mpremote connect
COM7`を使う分には安定して動作した**(今回の起動ログ全文取得・ROM転送
とも成功)。今後シリアルログや`fs cp`が必要な場面では、まずWindows
ネイティブmpremoteを試すこと。

**結果**: ROM配置後、実機でCALモードのカーソル表示・キー入力受付まで
到達(**実機での初回起動成功**)。ただし新たに、カーソル表示位置のずれ
と文字表示の乱れが確認された(下記で解決)。

### 2026-08-20(続き): カーソル位置ずれ・文字表示の乱れの原因は scale/x_offset 未設定

上記のROM配置後に見つかった「カーソル位置がずれ、文字表示が崩れる」
問題を追加調査。`hd61700.set_call_hook`等の既存デバッグ計装では原因
特定に至らなかったため、`modhd61700.c`に一時的な計装を追加して切り分け:

1. `main_cardputer.py`に1秒ごとの`system.pc`スナップショット計装を追加 —
   CPUが完全にハングしているのではなく、広いアドレス範囲を継続的に
   実行し続けていることを確認(ハングではなく描画側の問題と判明)。
2. `hd61700.lcd_get_write_log()`(既存API、16バイトのみ)では
   `lcd_ctrl()`と`lcd_write()`を区別できず解析が困難だったため、両方を
   `[type,value]`ペアで記録する`hd61700.lcd_get_evt_log()`/
   `lcd_clear_evt_log()`(128→1024バイトに拡張)を新規追加。
3. キー入力直後にVRAM/LCDC通信を1.5秒分キャプチャしたところ、「A」の
   グリフ(`7e 09 09 09 7e 00`、ビット反転後)がDRAW_BITIMAGEモードで
   正しい位置(chip0, x=0, y=0)に正しく書き込まれていることを確認 —
   **VRAMへの描画ロジック自体は正常**、その後のカーソル点滅も正しい
   位置(x=6)で動作していた。それでも実機の物理画面は崩れたまま
   だったため、バグは`lcd_render_to_display()`のVRAM→物理LCD転送側
   (座標/スケール計算)にあると判明。

**根本原因**: `lcd_controller.h`の`LCD_WIDTH`は192(PB-1000の2チップ
分、96+96列)。`main_boot.py`の`default_scale = 2.0 if dw>=480 else 1.5`
はCardputer追加前に書かれたヒューリスティックで、240px幅の狭い画面を
想定しておらず`else`分岐の1.5が適用される。`192 * 1.5 = 288px`は
Cardputerの物理LCD(240x135)の横幅を優に超えており、`disp_set_window()`
に渡す描画ウィンドウのX範囲が画面外まで指定される。ST7789コントローラ
側でこの超過分がどう扱われるか(行末で次行の先頭に折り返す等)により、
各ページ(行)の描画が右にずれて連鎖する「階段状の崩れ」として観測された
— CONTRAST/USER_CHAR_DEFコマンドの3バイト長解釈も精査したが実際の
挙動には影響しておらず、こちらは無関係な誤読(将来的にはUSER_CHAR_DEF
(0x0B)がcommand_length()で3バイト固定長として扱われている点も、本来
「ヘッダ2バイト+データモードでグリフ8バイト」という別プロトコルの
可能性があり、要検証だが今回の症状の直接原因ではなかった)。

実は`mp/pb1000_cardputer.ini`には最初から`scale = 1.0`・`x_offset = 24`・
`y_offset = 20`という正しい値がコメント付きで用意されていた
(「Cardputerの物理LCDは240x135と小さいため、Pico版のデフォルト
scale(1.5〜2.0)では横幅に収まらない。1.0を推奨」)。しかしこの
iniファイルはファイル冒頭の指示通り`/pb1000.ini`として実機にコピー
する必要があるのに、今回の実機では未配置だった(`config.py`は
`/pb1000.ini`または`/sd/pb1000.ini`を探すが、どちらにも見つからず
ビルトインデフォルトにフォールバックしていた)。

**適用した修正**: `mpremote fs cp pb1000_cardputer.ini :pb1000.ini`で
配置。**実機で文字が正しく表示されることを確認、解決**。

**教訓**:
- Cardputer実機セットアップの際は、ROMファイル(`/roms/rom0.bin`・
  `rom1.bin`)と設定ファイル(`/pb1000.ini`)の両方を内蔵flashまたは
  SDカードに配置する必要がある — どちらか一方でも欠けると、それぞれ
  「ROM未配置→空メモリ実行」「設定未配置→scale超過で描画崩壊」という
  分かりやすい症状にならず、CPU/LCDCレベルの深い調査を要する紛らわしい
  症状(前者は「PCが全域を彷徨い続ける」、後者は「文字が階段状に崩れる」)
  として現れた。次回セットアップ時はまずこの2ファイルの配置を確認する。
- `main_boot.py`の`default_scale`ヒューリスティック(`dw>=480 → 2.0,
  else → 1.5`)はCardputerの240px幅を考慮していないため、config未配置
  時のデフォルトとしては依然危険。config配置を前提にせず安全側に倒す
  なら、`dw`に応じた3段階以上の判定への修正が望ましい(未着手)。
- `hd61700.lcd_get_evt_log()`/`lcd_clear_evt_log()`(ctrl/write混在
  トレース)は`lcd_get_write_log()`より診断能力が高く、今回のように
  「VRAMは正しいが画面がおかしい」を「LCDCコマンド解釈の問題」と
  「VRAM→物理LCD転送の問題」に切り分けるのに有効だった。恒久的な
  デバッグAPIとして`modhd61700.c`に残してある。

### 2026-12-21: 仮想 FDD を独立実装に置き換え、ヒープ削減を Pico 2 版から移植(実機未確認)

Pico 2 版の 2026-08-22〜11-14 の変更のうち、次のものを取り込んだ。編集前の
`mp/`・`src/`・`esp32_board_backup/` は `backup/20261221_before_fdd_heap/` に置いてある。

**仮想 FDD(MD-100)**: `mp/md100_dos.py`・`mp/fdd_protocol.py` を削除し、Pico 2 版の
`mp/md100_volume.py`・`mp/md100_link.py` に置き換えた。旧実装は、ライセンスの明示がない
Piotr Piatek 氏の PB-1000 エミュレータのコードを移植したもので、Pico 2 版では 2026-11-14 に
機能仕様からの書き直しに置き換えられている。ディスクイメージの形式は変わらない。

- `pb1000.py`: `Md100Link`・`Md100Volume` を使うよう変更。呼び出しの対応は
  `open()`→`reset()`、`close()`→`shutdown()`、`transfer()`→`exchange()`、
  `attach_dos()`+`fdd_open()`→`attach()`。`emulator_menu.py` の vFDD OFF も `shutdown()` に変更。
- `fdd_storage.py`・`ext/bank_loader.py`・`ext/vram_loader.py` を Pico 2 版に差し替え。
  `ext/` の 2 ファイルの差は新しい FDD 層の API に合わせた部分だけ。
- `mp/test/` の旧テスト(`test_fdd_protocol.py`・`test_md100_dos.py`)を、Pico 2 版の
  `test_md100_volume.py`・`test_md100_link.py` に置き換えた(PC の CPython で全件成功)。
  既存の `disks/disk1.img` のファイル一覧と、ファイルの読み出しも新しい実装で確認した。
- APPEND で最終レコードの 1 バイトが欠ける不具合、範囲外セクタのエラー処理も直る。

**ヒープ削減**:

- `pb1000.py` の `load_rom()` から `keep_copy` を、`configure_virtual_fdd()` から
  `_ensure_rom_copies()` を削除。仮想 FDD が有効だと ROM(最大約 57KB)を Python 側にも
  持ち続けていたが、これを読む箇所はなかった(C 側が自分の静的バッファにコピーしている)。
- `st7789_cardputer.py`: `write_cmd()`・`set_window()`・`fill_rect()` が呼ぶたびに作っていた
  バッファ(コマンドバイト、座標の `struct.pack()`、1KB の塗りつぶしバッファ)を、使い回す
  バッファに変更。PC 上の偽の SPI で、変更前とまったく同じバイト列が送られることを確認した。
- `mp/draw_text.py` を追加(Pico 2 版から HDMI 部分を除いて移植)し、`boot_session.py`・
  `disk_select_ui.py`・`emulator_menu.py`・`setup_menu.py` それぞれの文字描画を置き換えた。
  `boot_session.py`・`disk_select_ui.py` は文字列の長さに比例したバッファ(1 行最大約 3.8KB)を
  毎回確保していた。
- `main_runtime.py` を Pico 2 版に差し替え(メインループの bound method をキャッシュ)。
- `pb1000.py`: RS-232C/FDD の I/O 経路で `getattr(self, ..., False)` している 3 つのフラグを
  `__init__` で初期化(`__getattr__` を経由して毎回例外メッセージを作らないように)。ステータス
  バーの 5x7 フォント辞書をモジュール定数 `_STATUS_FONT` に移し、同じメッセージを 2 回描いて
  いた処理を 1 回にした。
- `boards/M5STACK_CARDPUTER/manifest.py`(当時は `esp32_board_backup/` の下): `md100_link.py`・`md100_volume.py`・
  `draw_text.py` を追加し、`md100_dos.py`・`fdd_protocol.py` を外した。

この時点ではファームウェアを作り直していない(翌 12-22 にビルド、下記)。ファームウェアを作り直さずに
試すための `.mpy` を `deploy_mpy/20261221/` に置いた(使い方は同じフォルダの `README.md`)。

**取り込まなかったもの**: `hasattr` の撤去は `.mpy` を小さくするための変更で、モジュールを
フラッシュに組み込んでいる Cardputer ではヒープにほぼ効かない。`keymap.map` 形式は C 側の
`get_key_label()` が必要で、ファームウェアの作り直しを伴うため後回しにした。

### 2026-12-22: asus-c202sa にビルド環境を作り、ファームウェアを作り直した(実機未確認)

ESP-IDF v5.5.2 と MicroPython v1.28.0 で、12-21 の変更を含むファームウェアをビルドした。
手順は「ビルド手順」の節。成果物は `~/projects/hd61700_cardputer/out/`(Drive の `firmware/` は
8/21 のまま)。8/21 のファームウェアと比べると:

- パーティションテーブル: バイト単位で同一。
- ブートローダー・アプリのイメージヘッダ: どちらも DIO、4MB、40MHz で同じ。
- フラッシュに組み込んだモジュール: `md100_link`・`md100_volume`・`draw_text` が入り、
  `fdd_protocol`・`md100_dos` は入っていない。NimBLE も入っていない。
- アプリのサイズ: 1,742,928 → 1,662,272 バイト。

ボード定義の控え(`boards/`。当時の名前は `esp32_board_backup/`)に足りなかったものが 3 つあり、追加した。どれも 8/21 の
ビルド PC 上だけで変更され、バックアップに戻されていなかったと考えられる:

1. `sdkconfig.no_bt`(Bluetooth オフ)と、`mpconfigboard.h` の `MICROPY_PY_BLUETOOTH (0)`。
   sdkconfig だけ切ると、MicroPython の NimBLE バインディングがコンパイルされて
   `host/ble_hs.h` がないエラーになる(`mpconfigboard.h` の変更は別セッション)。
2. `partitions.csv` の `vfs` 行(fat、0x210000、1MB)。ないとファイルシステムがなく、
   ROM や `pb1000.ini` を置けない。
3. `sdkconfig.flash40m`: v1.28.0 の `ESP32_GENERIC_S3/sdkconfig.board` は 80MHz だが、8/21 の
   イメージは 40MHz なので合わせた。80MHz を試すなら `mpconfigboard.cmake` から外す。

書き込みは `firmware_cardputer_full.bin` を 0x0 に(ROM やディスクイメージは vfs に残る。
パーティション配置が 8/21 と同じため):

```bash
python -m esptool --chip esp32s3 --port /dev/ttyACM0 -b 460800 write_flash \
  0x0 ~/projects/hd61700_cardputer/out/firmware_cardputer_full.bin
```

デバイスのファイルシステムに `deploy_mpy/20261221/` の `.mpy` を置いている場合は消すこと
(ファイルシステム上のモジュールが、組み込んだ新しいモジュールより優先される)。
`ext/` はファームウェアに組み込んでいないので、本体やプロファイルの `ext/` に
`bank_loader.py`・`vram_loader.py` を置いている場合は、新しい版(`mp/ext/`)に差し替えること。
旧版は削除した `md100_dos` を import する。

## 未着手

- 2026-12-21 の変更(上記)の実機確認: 仮想 FDD でのファイルの読み書き、メニュー・プロファイル
  選択・F1 設定メニューの文字表示、起動直後と RAM 読み込み後の `gc.mem_free()`
- `keymap.map` 形式への移行(Pico 2 版 2026-10-17、C 側の `get_key_label()` が必要)
- `main_cardputer.py` は `_pio_uart_eof_pending` を処理していない(Pico 版 `main.py` では
  RS-232C で EOF を受けたときの自動 BREAK に使っている)

- `command_length()`でUSER_CHAR_DEF(0x0B)が3バイト固定長として扱われて
  いる点の要検証(実際のROMプロトコルは「ヘッダ2バイト+データモードで
  グリフ8バイト」の可能性があり、今回の主症状には影響しなかったが
  別の描画不具合の潜在原因になり得る)
- `main_boot.py`の`default_scale`ヒューリスティックがCardputerの240px
  幅を考慮していない(config未配置時にscale超過で描画が崩れる — 今回は
  config配置で回避したが、根本的なフォールバック値の見直しが望ましい)
- タッチ (非搭載)・ジョイスティック (非搭載)・NTP/WiFi の
  `main_cardputer.py` への統合
- `funckey_bar.py` (タッチUI) 自体は使っていない (Fn+6/Fn+7 で代替済み)
  が、ソース自体の削除・整理はまだ行っていない
- Cardputer ADV 実機での検証
- 間欠的クラッシュの原因特定・解消(2026-07-27時点でも未解決、窓は
  `reset()`〜`set_key_debug()` 間まで絞り込み済み)
