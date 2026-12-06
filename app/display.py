"""What the front LCD (16x2) shows, plus the red "low on pills" LED.

Priority, top wins:
  1. admin test message          (Admin > LCD, a few seconds)
  2. dispensing                  "Dispensing..."  / container
  3. a dose waiting in the cup   "Pills ready"    / "2x Metformin"
     ...not picked up in time    "TAKE YOUR PILLS!" (backlight flashes)
  4. otherwise these take turns every LCD_ROTATE seconds:
     next dose                   "Next Today 20:00" / "1x Metformin"
     each low container          "LOW: Metformin" / "3 left - refill"

The 1602A's backlight has one colour, so "low" is shown on the LOW screen and
with a red LED on LOW_LED_PIN. The same screens drive the live preview in the
admin panel, so it works in simulation too.
"""
import logging
import threading
import time

import config
from . import clock, doses, prescriptions, scheduler, storage
from .dispenser import dispenser

log = logging.getLogger("display")
W = 16


def _fit(text):
    return str(text)[:W]


def _when(at, now):
    days = (at.date() - now.date()).days
    day = "Today" if days == 0 else "Tmrw" if days == 1 else at.strftime("%a")
    return f"{day} {at.strftime('%H:%M')}"


def screens(now=None):
    """The screens to show now: (list of (line1, line2), flash_backlight, any_low)."""
    from datetime import datetime
    now = now or clock.now()
    sched = storage.get_schedule()
    settings = storage.get_settings()
    rx_all = prescriptions.get_all()
    low = [(cid, rx) for cid, rx in rx_all.items()
           if prescriptions.supply(cid, rx, sched, settings)["refill_due"]]

    if dispenser.active in rx_all:
        return [("Dispensing...", _fit(prescriptions.label(dispenser.active)))], False, bool(low)
    if dispenser.active:
        return [("Admin test", "running...")], False, bool(low)

    waiting = doses.pending()
    if waiting:
        d = waiting[-1]                                    # oldest first
        loud = d.get("level", 0) >= 2
        top = "TAKE YOUR PILLS!" if loud else "Pills ready"
        more = f" +{len(waiting) - 1}" if len(waiting) > 1 else ""
        return [(top, _fit(f"{d['qty']}x {d['name']}{more}"))], loud, bool(low)

    out = []
    nxt = scheduler.next_dose(sched, now)
    if nxt:
        at = datetime.fromisoformat(nxt["at"])
        out.append((_fit("Next " + _when(at, now)), _fit(f"{nxt['qty']}x {prescriptions.label(nxt['pill'])}")))
    else:
        out.append(("PillPal", _fit(now.strftime("%H:%M") + "  no doses")))
    for cid, rx in low:
        name = prescriptions.label(cid, rx)
        out.append((_fit("LOW: " + name), _fit(f"{rx['remaining']} left - refill")))
    return out, False, bool(low)


class Display:
    """Background thread that keeps the LCD and LED in sync with screens()."""

    def __init__(self):
        self.lines = ("", "")
        self.low = False
        self.connected = False
        self.error = None
        self.enabled = self._enabled()
        self._lcd = None
        self._led = None
        self._flash_until = 0.0
        self._flash_lines = None
        self._retry_at = 0.0
        self._led_test_until = 0.0
        self._lock = threading.Lock()

    @staticmethod
    def _enabled():
        v = str(config.LCD_ENABLED).lower()
        if v in ("1", "true", "yes", "on"):
            return True
        if v in ("0", "false", "no", "off"):
            return False
        return config.DRIVER == "gpio"

    def start(self):
        threading.Thread(target=self._loop, name="display", daemon=True).start()

    def led_test(self, seconds=4):
        """Blink the low-stock LED for a few seconds (Admin > Devices)."""
        self._led_test_until = time.monotonic() + seconds

    def show(self, line1, line2="", seconds=8):
        """Admin test message, shown for `seconds`."""
        with self._lock:
            self._flash_lines = (_fit(line1), _fit(line2))
            self._flash_until = time.monotonic() + seconds

    def status(self):
        return {"enabled": self.enabled, "connected": self.connected, "error": self.error,
                "lines": list(self.lines), "low": self.low,
                "led": config.LOW_LED_PIN is not None and self.enabled}

    # ---- hardware --------------------------------------------------------
    def _open(self):
        if self._lcd is not None or time.monotonic() < self._retry_at:
            return
        try:
            from .lcd import open_lcd
            self._lcd = open_lcd()
            self.connected, self.error = True, None
            log.info("LCD ready")
        except Exception as e:
            self._lcd, self.connected = None, False
            if self.error != str(e):
                log.warning("LCD not available (will retry every minute): %s", e)
            self.error = str(e)
            self._retry_at = time.monotonic() + 60
        if self._led is None and config.LOW_LED_PIN is not None:
            try:
                from gpiozero import LED
                self._led = LED(config.LOW_LED_PIN)
            except Exception as e:
                log.warning("low-stock LED not available: %s", e)
                self._led = False

    def _write(self, lines, backlight=True):
        if not self._lcd:
            return
        try:
            if hasattr(self._lcd, "backlight"):
                self._lcd.backlight(backlight)
            self._lcd.write(0, lines[0])
            self._lcd.write(1, lines[1])
        except Exception as e:
            log.warning("LCD write failed: %s", e)
            self.error, self.connected = str(e), False
            try:
                self._lcd.close()
            except Exception:
                pass
            self._lcd = None
            self._retry_at = time.monotonic() + 10

    # ---- loop ----------------------------------------------------------------
    def tick(self, k):
        """One update. k counts half-seconds, for rotation and flashing."""
        with self._lock:
            flash = self._flash_lines if time.monotonic() < self._flash_until else None
        if flash:
            shown, blink, low = [flash], False, self.low
        else:
            shown, blink, low = screens()
        per = max(1, int(config.LCD_ROTATE * 2))
        lines = shown[(k // per) % len(shown)]
        backlight = not (blink and k % 2)                 # alarm: flash every half second
        changed = lines != self.lines
        self.lines, self.low = lines, low
        if self.enabled:
            self._open()
            if changed or blink:
                self._write(lines, backlight)
            if self._led:
                testing = time.monotonic() < self._led_test_until
                self._led.value = (k % 2) if testing else (1 if low else 0)
        return lines

    def _loop(self):
        k = 0
        while True:
            try:
                self.tick(k)
            except Exception:
                log.exception("display update failed")
            k += 1
            time.sleep(0.5)


display = Display()
