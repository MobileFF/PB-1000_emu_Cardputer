"""
Shared LCD text-drawing helper for the boot/menu UI family on Cardputer:
the profile picker (boot_session.py), the BIOS-style setup menu
(setup_menu.py), the disk hot-swap UI (disk_select_ui.py) and the EMULATOR
MENU and its split-out screens (emulator_menu*.py).

Ported from the Pico 2 version's mp/draw_text.py (without its HDMI-mirror
record_text branch -- Cardputer has no HDMI output).

Draws one 8x8 glyph cell at a time using a single fixed 128-byte buffer,
created once on first use and reused for every character and every call.
Before this, each of those four modules had its own copy, and two of them
(boot_session.py, disk_select_ui.py) allocated a buffer proportional to the
string on every call -- up to ~3.8KB for a full 240px line -- which on
Cardputer's ~90KB heap is exactly the kind of churn that fragments it. The
display driver's set_window()/write_cmd() are allocation-free too (see
st7789_cardputer.py), so drawing text no longer allocates per character.
"""


def _sw16(c):
    return ((c & 0xFF) << 8) | (c >> 8)


_buf = None  # lazily created 128-byte one-character cell, reused forever
_fb = None


def draw_text(display, x, y, text, fg, bg=0x0000):
    text = str(text)
    max_chars = max(0, (display.width - x) // 8)
    text = text[:max_chars]
    if not text:
        return
    global _buf, _fb
    if _buf is None:
        import framebuf
        _buf = bytearray(8 * 8 * 2)  # 128 B: one 8x8 character cell
        _fb = framebuf.FrameBuffer(_buf, 8, 8, framebuf.RGB565)
    buf = _buf
    fb = _fb
    bg16 = _sw16(bg)
    fg16 = _sw16(fg)
    cx = x
    for ch in text:
        fb.fill(bg16)
        fb.text(ch, 0, 0, fg16)
        display.set_window(cx, y, cx + 7, y + 7)
        display.write_data(buf)
        cx += 8
