"""16x2 character LCD (1602A, HD44780 controller) in 4-bit mode, write-only.

Wiring: docs/hardware-guide.md step 12. RW is tied to GND so the LCD never
drives its 5 V logic back into the Pi's 3.3 V pins; the Pi's 3.3 V outputs are
enough for the LCD's inputs. D0-D3 are not used.
"""
import time

import config

DATA = ("d4", "d5", "d6", "d7")


class Lcd:
    def __init__(self, pins=None, device=None):
        pins = pins or config.LCD_PINS
        if device is None:
            from gpiozero import DigitalOutputDevice as device
        self.p = {k: device(v) for k, v in pins.items()}
        time.sleep(0.05)                     # LCD power-up
        for nib in (0x3, 0x3, 0x3, 0x2):     # reset into 4-bit mode
            self._nibble(nib)
            time.sleep(0.005)
        for cmd in (0x28, 0x0C, 0x06):       # 2 lines 5x8, display on, cursor moves right
            self.command(cmd)
        self.clear()

    def _nibble(self, n):
        for i, k in enumerate(DATA):
            self.p[k].value = (n >> i) & 1
        self.p["e"].on()
        time.sleep(0.000001)
        self.p["e"].off()
        time.sleep(0.0001)                   # commands need 37 us

    def _byte(self, b, rs):
        self.p["rs"].value = rs
        self._nibble(b >> 4)
        self._nibble(b & 0x0F)

    def command(self, b):
        self._byte(b, 0)

    def clear(self):
        self.command(0x01)
        time.sleep(0.002)                    # clear needs 1.5 ms

    def write(self, line, text):
        """Show `text` on line 0 or 1, cut or padded to 16 characters."""
        self.command(0x80 | (0x40 if line else 0x00))
        for ch in str(text)[:16].ljust(16):
            self._byte(ord(ch) if 32 <= ord(ch) < 127 else ord("?"), 1)

    def close(self):
        for d in self.p.values():
            d.close()
