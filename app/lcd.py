"""16x2 character LCD (1602A, HD44780 controller), write-only, 4-bit mode.

Two ways to wire it (config.LCD_TYPE), docs/hardware-guide.md step 12:

  "i2c"  (default) a PCF8574T "I2C backpack" soldered to the LCD's 16 pins:
         4 wires (GND, VCC, SDA, SCL). The backpack's knob sets the contrast.
  "gpio" the LCD's own pins straight to 6 Pi pins (config.LCD_PINS), RW to GND.
"""
import time

import config

DATA = ("d4", "d5", "d6", "d7")
I2C_ADDRESSES = (0x27, 0x3F)   # PCF8574T / PCF8574AT factory addresses


class LcdError(Exception):
    pass


class _Hd44780:
    """The LCD controller's commands; subclasses only say how a nibble gets there."""

    def _start(self):
        time.sleep(0.05)                     # LCD power-up
        for nib in (0x3, 0x3, 0x3, 0x2):     # reset into 4-bit mode
            self._nibble(nib, 0)
            time.sleep(0.005)
        for cmd in (0x28, 0x0C, 0x06):       # 2 lines 5x8, display on, cursor moves right
            self.command(cmd)
        self.clear()

    def _nibble(self, n, rs):
        raise NotImplementedError

    def _byte(self, b, rs):
        self._nibble(b >> 4, rs)
        self._nibble(b & 0x0F, rs)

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


class GpioLcd(_Hd44780):
    """LCD pins straight to the Pi: RS, E, D4-D7 (RW tied to GND)."""

    def __init__(self, pins=None, device=None):
        pins = pins or config.LCD_PINS
        if device is None:
            from gpiozero import DigitalOutputDevice as device
        self.p = {k: device(v) for k, v in pins.items()}
        self._start()

    def _nibble(self, n, rs):
        self.p["rs"].value = rs
        for i, k in enumerate(DATA):
            self.p[k].value = (n >> i) & 1
        self.p["e"].on()
        time.sleep(0.000001)
        self.p["e"].off()
        time.sleep(0.0001)                   # commands need 37 us

    def close(self):
        for d in self.p.values():
            d.close()


class I2cLcd(_Hd44780):
    """PCF8574T backpack. Its 8 outputs: P0=RS P1=RW P2=E P3=backlight P4-P7=D4-D7."""

    RS, EN, LIGHT = 0x01, 0x04, 0x08

    def __init__(self, addr=None, bus=None):
        if bus is None:
            from .piezo import PiezoError, _smbus
            try:
                bus = _smbus()(config.LCD_I2C_BUS)
            except PiezoError as e:
                raise LcdError(str(e))
            except Exception as e:
                raise LcdError(f"I2C bus {config.LCD_I2C_BUS} not available ({e}). See guide step 12.")
        self.bus = bus
        self.light = self.LIGHT
        self.addr = addr or config.LCD_I2C_ADDR or find(bus)
        if self.addr is None:
            raise LcdError("no LCD found at 0x27 or 0x3F. Check SDA/SCL (often swapped) and power, "
                           "then: python3 tools/hw_test.py lcd-scan")
        self._start()

    def _out(self, v):
        self.bus.write_byte(self.addr, v | self.light)

    def _nibble(self, n, rs):
        v = (n << 4) | (self.RS if rs else 0)
        self._out(v)
        self._out(v | self.EN)               # each I2C write takes ~0.1 ms: long enough
        self._out(v)

    def backlight(self, on):
        self.light = self.LIGHT if on else 0
        self._out(0)

    def close(self):
        try:
            self.bus.close()
        except Exception:
            pass


def find(bus):
    """The first LCD backpack address that answers, or None."""
    for a in I2C_ADDRESSES:
        try:
            bus.read_byte(a)
            return a
        except OSError:
            pass
    return None


def open_lcd():
    """The LCD the way config.LCD_TYPE says it is wired."""
    return GpioLcd() if config.LCD_TYPE == "gpio" else I2cLcd()
