"""
Cardputer BEEP tone generator.

The Pico build drives BEEP with a direct PWM square wave into a piezo
speaker (modhd61700.c, RP2350 hardware/pwm.h). Cardputer's built-in
speaker (NS4168) is an I2S Class-D amp with no PWM input, so BEEP state
is generated in software here instead: hd61700.get_beep_state() (C side)
reports on/off, and CardputerBeep.service() — called once per main-loop
iteration, mirroring main_runtime.py's other per-frame service_*()
helpers — feeds a pre-rendered square-wave buffer to machine.I2S while
on. The buffer is sized to roughly one main-loop frame's worth of audio
(~pb1000.ini [emulator] frame_interval_ms) so a single write() per
iteration keeps the I2S ring buffer (ibuf) fed without blocking the CPU
emulation loop for any meaningful time (write() only blocks if ibuf is
full, and ibuf is sized with plenty of headroom above one frame).

Cardputer speaker pins (fixed hardware): BCLK=41, LRCLK(WS)=43, SDATA=42.
"""
import struct
from machine import I2S, Pin

_BCLK = 41
_WS = 43
_SDOUT = 42


class CardputerBeep:
    def __init__(self, freq_hz=1000, duty=50, sample_rate=16000):
        self._sample_rate = sample_rate
        self._i2s = I2S(
            0,
            sck=Pin(_BCLK),
            ws=Pin(_WS),
            sd=Pin(_SDOUT),
            mode=I2S.TX,
            bits=16,
            format=I2S.MONO,
            rate=sample_rate,
            ibuf=8000,
        )
        self._buf = b""
        self._on = False
        self.configure(freq_hz, duty)

    def configure(self, freq_hz, duty):
        """Rebuild the tone buffer for a new frequency/duty cycle."""
        freq_hz = max(1, int(freq_hz))
        duty = min(100, max(0, int(duty)))
        period_samples = max(2, self._sample_rate // freq_hz)
        high_samples = max(1, period_samples * duty // 100)
        amp = 12000
        cycle = [amp if i < high_samples else -amp for i in range(period_samples)]
        cycle_buf = struct.pack("<%dh" % period_samples, *cycle)
        # Repeat to roughly one 33ms main-loop frame's worth of audio.
        frame_samples = self._sample_rate // 30
        reps = max(1, frame_samples // period_samples)
        self._buf = cycle_buf * reps

    def set_on(self, on):
        self._on = on

    def service(self):
        """Call once per main-loop iteration."""
        if self._on:
            self._i2s.write(self._buf)
