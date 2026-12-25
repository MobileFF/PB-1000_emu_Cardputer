"""
Cardputer virtual RS-232C port.

The Pico build bit-bangs RS-232C via two RP2350 PIO state machines
(pio_uart.py) because its hardware UARTs are already committed to the
REPL (GP0/GP1) and the debug console (GP4/GP5). Cardputer has no such
constraint — its REPL runs over native USB CDC (see doc note in
st7789_cardputer.py's module docstring history / hardware_guide) — so a
real ESP32-S3 hardware UART peripheral (machine.UART) is used directly
instead of a software PIO implementation.

Pin availability on Cardputer is the opposite problem from the Pico
build: nearly every GPIO is already committed (LCD, microSD, keyboard
matrix, speaker/mic I2S, IR, battery ADC). The Grove/HY2.0-4P port
(G1/G2) is the only pair left, so that's what this defaults to — using
this virtual RS-232C port means giving up the Grove port's I2C use.

This class matches pio_uart.py's PioUart API (write/service_tx/
service_rx/read/any/clear_buffers/flush_rx/deinit) so pb1000.py's
existing RS-232C handling needs no changes beyond swapping which module
constructs the object.
"""
from machine import UART


class CardputerUart:
    def __init__(self, tx_pin=1, rx_pin=2, baudrate=9600):
        self._baudrate = baudrate
        self._uart = UART(1, baudrate=baudrate, tx=tx_pin, rx=rx_pin,
                          bits=8, parity=None, stop=1)
        self._rx_buffer = []
        self._rx_total = 0

    def write(self, data):
        """Write bytes to the UART TX FIFO immediately (hardware UART has
        its own FIFO, so there's no need for pio_uart.py's software
        _tx_buffer + service_tx() staging)."""
        if isinstance(data, int):
            self._uart.write(bytes([data & 0xFF]))
        else:
            self._uart.write(data)

    def service_tx(self):
        """No-op: machine.UART.write() already queues into the hardware
        FIFO synchronously. Kept for API compatibility with PioUart."""
        pass

    def service_rx(self):
        """Pull any pending bytes from the UART into the software buffer."""
        n = self._uart.any()
        if not n:
            return
        chunk = self._uart.read(n)
        if not chunk:
            return
        count = len(chunk)
        self._rx_buffer.extend(chunk)
        prev_total = self._rx_total
        self._rx_total += count
        if prev_total == 0:
            print(f"[CP_UART_RX] First data @ {self._baudrate}bps: {count}B buf={self._rx_buffer[:4]}")
        elif (self._rx_total >> 8) != (prev_total >> 8):
            print(f"[CP_UART_RX] {self._rx_total}B total")
        if 26 in chunk:
            print("[EOF Received]")
            return "[EOF Received]"

    def read(self, nbytes=1):
        self.service_rx()
        if not self._rx_buffer:
            return None
        chunk_size = min(nbytes, len(self._rx_buffer))
        result = bytearray()
        for _ in range(chunk_size):
            result.append(self._rx_buffer.pop(0))
        return bytes(result)

    def any(self):
        return len(self._rx_buffer) + self._uart.any()

    def clear_buffers(self):
        self._rx_buffer = []
        self._rx_total = 0
        while self._uart.any():
            self._uart.read(self._uart.any())

    def flush_rx(self):
        self._rx_buffer = []
        self._rx_total = 0
        while self._uart.any():
            self._uart.read(self._uart.any())

    def deinit(self):
        self._uart.deinit()
