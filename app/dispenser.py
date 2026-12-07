"""The dispense routine: stock check, call the hardware driver, log the result.
Only one dispense runs at a time."""
import logging
import threading

import config
from . import clock, notify, prescriptions, storage
from .hardware import DispenseError, make_driver, safe

log = logging.getLogger("dispenser")

PILLS = {p["id"]: p for p in config.PILLS}


class Dispenser:
    def __init__(self, driver=None):
        self._lock = threading.Lock()
        self._driver = driver
        self.active = None  # container id currently being dispensed

    @property
    def driver(self):
        if self._driver is None:
            self._driver = make_driver()
            self._driver.on_button = _button_pressed
        return self._driver

    def dispense(self, pill_id, source="manual", wait=False):
        """Dispense one pill. Returns {"ok", "status", "message", "remaining"}.

        status: ok | busy | empty | no_pill | error | unknown
        wait=False returns "busy" at once if another dispense is running;
        wait=True (scheduler) queues behind it."""
        pill = PILLS.get(pill_id)
        if pill is None:
            return _result(False, "unknown", "Unknown container.")
        if not self._lock.acquire(blocking=wait):
            return _result(False, "busy", "Dispenser is busy, try again in a moment.")
        try:
            self.active = pill_id
            name = prescriptions.label(pill_id)
            remaining = prescriptions.get(pill_id)["remaining"]
            if remaining <= 0:
                log_event(pill_id, source, "empty")
                notify.add("empty", f"{name} is empty", f"Could not dispense {name}: the container is empty.")
                return _result(False, "empty", f"{name} container is empty.", 0)
            try:
                dropped = self.driver.dispense_one(pill)
            except Exception as exc:  # DispenseError or anything unexpected
                if not isinstance(exc, DispenseError):
                    log.exception("dispense failed")
                log_event(pill_id, source, "error")
                safe(self.driver.beep, "error")
                notify.add("error", "Dispenser problem", f"{name}: {exc}")
                return _result(False, "error", f"Hardware error: {exc}", remaining)
            if not dropped and storage.get_settings().get("drop_override"):
                log.warning("%s: drop sensor heard nothing, counted anyway (admin override)", pill_id)
                dropped = True
            if not dropped:
                log_event(pill_id, source, "no_pill")
                return _result(False, "no_pill", f"No {name} came out. Check the container.", remaining)
            remaining = prescriptions.consume(pill_id)
            log_event(pill_id, source, "ok")
            res = _result(True, "ok", f"{name} dispensed.", remaining)
            res["checked"] = getattr(self.driver, "last_check", None)
            return res
        finally:
            self.active = None
            self._lock.release()


def exclusive(fn, wait=4.0):
    """Run a hardware job (calibration, sensor test...) while nothing else moves.
    Waits up to `wait` seconds for a job already running (e.g. the live sensor
    meter's last second) instead of failing straight away. Returns fn()'s result,
    or raises Busy."""
    d = dispenser
    if not d._lock.acquire(timeout=wait):
        raise Busy("The dispenser is busy (a dose is dropping). Try again in a moment.")
    try:
        d.active = "admin"
        return fn(d.driver)
    finally:
        d.active = None
        d._lock.release()


class Busy(Exception):
    pass


def turn(pill_id):
    """Admin calibration: one motor move only (no stock change, no drop check)."""
    d = dispenser
    pill = PILLS.get(pill_id)
    if pill is None:
        return _result(False, "unknown", "Unknown container.")
    if not d._lock.acquire(timeout=4.0):
        return _result(False, "busy", "Dispenser is busy, try again in a moment.")
    try:
        d.active = "admin"
        d.driver.turn_only(pill)
        runs = getattr(d.driver, "last_runs", {}).get(pill_id)
        msg = f"Turned once ({runs[1]:.2f} s)." if runs else "Turned once."
        return _result(True, "ok", msg)
    except Exception as exc:
        return _result(False, "error", f"Motor problem: {exc}")
    finally:
        d.active = None
        d._lock.release()


def _button_pressed():
    """Red button = "I took it" for the oldest dose waiting in the cup."""
    from . import doses   # late import: doses imports this module
    doses.take_oldest()


def log_event(pill_id, source, status, **extra):
    storage.add_history({
        "ts": clock.now().isoformat(timespec="seconds"),
        "pill": pill_id, "name": prescriptions.label(pill_id),
        "source": source, "status": status, **extra,
    })


def _result(ok, status, message, remaining=None):
    return {"ok": ok, "status": status, "message": message, "remaining": remaining}


dispenser = Dispenser()
