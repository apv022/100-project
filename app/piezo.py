"""Piezo drop sensor: film -> MCP6002 amplifier -> ADS1015 ADC on I2C.

The amplifier idles at about 1.65 V. A pill hitting the film makes the voltage
jump up/down briefly. We record the biggest jump away from the idle level
during a dispense; above the calibrated threshold = a pill dropped.
"""
import logging
import threading
import time
from collections import deque

import config

log = logging.getLogger("piezo")

VOLTS_PER_STEP = 0.002          # ADS1015 at the +/-4.096 V range
CONFIG_CONTINUOUS = [0x42, 0xE3]  # A0 vs GND, +/-4.096 V, continuous, 3300 samples/s, comparator off


class PiezoError(Exception):
    pass


def _smbus():
    try:
        from smbus2 import SMBus
    except ImportError:
        try:
            from smbus import SMBus
        except ImportError:
            raise PiezoError("I2C library missing: sudo apt install -y python3-smbus2")
    return SMBus


class Piezo:
    def __init__(self, addr=None, bus=1):
        self.addr = addr or config.ADS1015_ADDR
        try:
            self.bus = _smbus()(bus)
            self.bus.write_i2c_block_data(self.addr, 0x01, CONFIG_CONTINUOUS)
        except PiezoError:
            raise
        except Exception as e:
            raise PiezoError(f"no ADS1015 at 0x{self.addr:02x} on I2C bus {bus} ({e}). "
                             "Is I2C enabled and the board wired? Try: i2cdetect -y 1")
        self._lock = threading.Lock()
        time.sleep(0.02)

    def volts(self):
        with self._lock:
            hi, lo = self.bus.read_i2c_block_data(self.addr, 0x00, 2)
        raw = ((hi << 8) | lo) >> 4
        if raw > 2047:
            raw -= 4096
        return raw * VOLTS_PER_STEP

    def baseline(self, seconds=0.3):
        vals = []
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            vals.append(self.volts())
        return sum(vals) / len(vals)

    def peak(self, seconds, base=None):
        """Biggest |jump| from the idle level over `seconds`."""
        base = self.baseline() if base is None else base
        top = 0.0
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            top = max(top, abs(self.volts() - base))
        return top

    def close(self):
        try:
            self.bus.close()
        except Exception:
            pass


class Recorder:
    """Records the biggest jump in a background thread while the motor runs."""

    def __init__(self, piezo):
        self.piezo = piezo
        self.top = 0.0
        self.error = None
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self.base = self.piezo.baseline(0.2)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        try:
            while not self._stop.is_set():
                self.top = max(self.top, abs(self.piezo.volts() - self.base))
        except Exception as e:   # I2C dropped out mid-dispense
            self.error = e

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=1)
        if self.error:
            raise PiezoError(f"drop sensor stopped responding: {self.error}")
        return self.top


class PickupWatcher:
    """Listens for the cup being picked up while a dose is waiting.

    Lifting the cup off the film makes a long wobble, so we need several
    samples over the threshold within PICKUP_WINDOW seconds (a single tap or
    click isn't enough). It stays deaf while a motor runs and for PICKUP_SETTLE
    seconds after, so pills landing and the motor's shake never count."""

    SAMPLE_GAP = 0.002   # ~300 samples/s: enough for a pickup, light on the Pi's CPU

    def __init__(self, piezo, threshold):
        self.piezo = piezo
        self.threshold = threshold
        self.picked = False
        self._armed = threading.Event()
        self._busy = threading.Event()
        self._closed = threading.Event()
        self._quiet_until = 0.0
        self._thread = threading.Thread(target=self._run, name="pickup", daemon=True)
        self._thread.start()

    def arm(self, on):
        """Start (doses waiting) or stop (none waiting) listening."""
        if on and not self._armed.is_set():
            self.picked = False
            self._armed.set()
        elif not on:
            self._armed.clear()
            self.picked = False

    def hold(self):
        """A dispense is starting: ignore the sensor."""
        self._busy.set()

    def release(self):
        """The dispense is done: listen again after the pill settles."""
        self._quiet_until = time.monotonic() + config.PICKUP_SETTLE
        self._busy.clear()

    def take(self):
        """True once per detected pickup."""
        picked, self.picked = self.picked, False
        return picked

    def _deaf(self):
        return (not self._armed.is_set() or self._busy.is_set() or self.picked
                or time.monotonic() < self._quiet_until)

    def _run(self):
        base, hits, failing = None, deque(), False
        while not self._closed.is_set():
            if self._deaf():
                base = None
                hits.clear()
                self._closed.wait(0.05)
                continue
            try:
                if base is None:
                    base = self.piezo.baseline(0.2)
                    continue
                v = self.piezo.volts()
                failing = False
            except Exception as e:
                if not failing:
                    log.error("pickup sensor read failed: %s", e)
                failing, base = True, None
                self._closed.wait(5)
                continue
            now = time.monotonic()
            if abs(v - base) >= self.threshold:
                hits.append(now)
                while hits and now - hits[0] > config.PICKUP_WINDOW:
                    hits.popleft()
                if len(hits) >= config.PICKUP_MIN_HITS and not self._deaf():
                    log.info("cup picked up (%.3f V from idle)", abs(v - base))
                    self.picked = True
            time.sleep(self.SAMPLE_GAP)

    def close(self):
        self._closed.set()
        self._thread.join(timeout=1)
