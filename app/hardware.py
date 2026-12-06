"""Hardware drivers. The app only talks to hardware through a Driver.

  sim  - SimulatedDriver: no hardware, everything is logged (default)
  gpio - GpioDriver: L9110S motors (timed moves) + piezo drop sensor,
         which also notices the cup being picked up
         (optional extras: speaker, "I took it" button)

Switch with PILL_DRIVER=gpio in data/pill.env after calibrating each motor
with `python3 tools/hw_test.py calibrate left|centre|right`.
"""
import json
import logging
import os
import sys
import threading
import time

import config

log = logging.getLogger("hardware")

CAL_FILE = os.path.join(config.DATA_DIR, "calibration.json")

# beep patterns: list of (on_seconds, off_seconds)
PATTERNS = {
    "dose": [(0.15, 0.1)] * 3,
    "reminder": [(0.15, 0.1)] * 2,
    "error": [(0.8, 0.1)],
    "test": [(0.2, 0.15)] * 2,
    "alarm": [(0.12, 0.08)] * 4 + [(0, 0.6)],
}


class DispenseError(Exception):
    """Raise this when the hardware fails (motor stall, jam, driver error...)."""


# ------------------------------------------------------------ calibration
def load_calibration():
    try:
        with open(CAL_FILE) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _write_calibration(cal):
    os.makedirs(config.DATA_DIR, exist_ok=True)
    tmp = CAL_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cal, f, indent=2)
    os.replace(tmp, CAL_FILE)


def save_calibration(key, value):
    """Save a whole calibration entry, e.g. key "piezo" with a dict."""
    cal = load_calibration()
    cal[key] = value
    _write_calibration(cal)


def save_motor_cal(pill_id, seconds_per_rev=None, degrees=None):
    """Update one motor's speed (seconds per full turn) and/or its move angle."""
    cal = load_calibration()
    entry = cal.get(pill_id, {})
    if seconds_per_rev is not None:
        entry["seconds_per_rev"] = round(float(seconds_per_rev), 4)
    if degrees is not None:
        entry["degrees"] = round(float(degrees), 1)
    cal[pill_id] = entry
    _write_calibration(cal)
    return entry


def motor_cal(pill):
    """This motor's {"seconds_per_rev": float|None, "degrees": float} (calibration file wins over config.py)."""
    entry = load_calibration().get(pill["id"], {})
    return {"seconds_per_rev": entry.get("seconds_per_rev"),
            "degrees": entry.get("degrees", pill["hw"].get("degrees", 360))}


def move_seconds(pill):
    """How long to run this container's motor for one dispense."""
    c = motor_cal(pill)
    if not c["seconds_per_rev"]:
        raise DispenseError(f"{pill['id']} motor not calibrated: run tools/hw_test.py calibrate")
    secs = c["seconds_per_rev"] * c["degrees"] / 360
    if not 0 < secs <= config.MOTOR_MAX_SECONDS:
        raise DispenseError(f"{pill['id']}: move of {secs:.2f}s is outside the safety limit "
                            f"({config.MOTOR_MAX_SECONDS}s, MOTOR_MAX_SECONDS in config.py)")
    return secs


# ------------------------------------------------------- low-level helpers
def make_motor(pill):
    from gpiozero import Motor
    hw = pill["hw"]
    return Motor(forward=hw["motor_ia"], backward=hw["motor_ib"], pwm=True)


def run_motor(motor, seconds, reverse=False):
    """Soft-start the motor, run for `seconds` in total, then always stop.
    Returns how long it really ran.

    Precise on purpose: the disc's angle IS the run time. A sleeping thread can
    wake up late while the app is busy (web requests, the LCD, sensors), so it
    sleeps until just before the end, then watches the clock for the last bit,
    with Python's thread switching made faster while the motor runs."""
    go = motor.backward if reverse else motor.forward
    switch = sys.getswitchinterval()
    sys.setswitchinterval(0.0005)
    start = time.monotonic()
    deadline = start + seconds
    try:
        ramp = min(config.MOTOR_SOFTSTART, seconds)
        steps = 5
        for k in range(steps):
            go(0.4 + 0.6 * (k + 1) / steps)
            time.sleep(ramp / steps)
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            if left > 0.03:
                time.sleep(left - 0.02)       # most of the way: sleep
            # last ~20 ms: spin, so the stop can't be late
    finally:
        motor.stop()
        sys.setswitchinterval(switch)
    return time.monotonic() - start


def make_speaker():
    if config.SPEAKER_PIN is None:
        return None
    high = not config.SPEAKER_ACTIVE_LOW
    if config.SPEAKER_KIND == "active":
        from gpiozero import DigitalOutputDevice
        return DigitalOutputDevice(config.SPEAKER_PIN, active_high=high, initial_value=False)
    from gpiozero import PWMOutputDevice
    return PWMOutputDevice(config.SPEAKER_PIN, active_high=high, frequency=config.SPEAKER_FREQ, initial_value=0)


def play(speaker, pattern):
    if speaker is None:
        return
    for on, off in PATTERNS.get(pattern, PATTERNS["test"]):
        if on:
            speaker.value = 1 if config.SPEAKER_KIND == "active" else 0.5
            time.sleep(on)
        speaker.value = 0
        time.sleep(off)


# ------------------------------------------------------------------ drivers
class Driver:
    name = "base"

    # --- dispensing -------------------------------------------------------
    def dispense_one(self, pill):
        """Release exactly one pill from container `pill` (dict from config.PILLS).

        Return True if a pill came out, False if a sensor is sure nothing came
        out, or raise DispenseError. Never called concurrently."""
        raise NotImplementedError

    # --- speaker ----------------------------------------------------------
    def beep(self, pattern):
        """Short sound: "dose", "reminder", "error", "test"."""

    def alarm_on(self):
        """Start a repeating alarm until alarm_off()."""

    def alarm_off(self):
        """Stop the alarm."""

    # --- sensors ----------------------------------------------------------
    def cup_state(self):
        """"empty" (dose counts as taken), "full", or None if there is no sensor."""
        return None

    def watch_cup(self, on):
        """Doses are waiting (on) or not (off): listen for the cup being picked up."""

    # True when cup_state() can report a pickup.
    cup_sensor = False

    # Set by the app: called when the red button is pressed.
    on_button = None

    def close(self):
        pass


class SimulatedDriver(Driver):
    name = "sim"

    def __init__(self):
        self.alarming = False

    drop_reason = "simulation"
    last_check = "unchecked"

    def dispense_one(self, pill):
        log.info("[sim] dispensing one pill from %s", pill["id"])
        time.sleep(config.SIM_DISPENSE_SECONDS)
        return True

    def turn_only(self, pill):
        log.info("[sim] calibration turn on %s", pill["id"])
        time.sleep(config.SIM_DISPENSE_SECONDS)

    def spin(self, pill, seconds, reverse=False):
        log.info("[sim] spin %s %.2f s%s", pill["id"], seconds, " backwards" if reverse else "")
        time.sleep(min(seconds, config.SIM_DISPENSE_SECONDS))

    def jog(self, pill, degrees, reverse=False):
        self.spin(pill, 0.1, reverse)

    def sensor_available(self):
        return True

    def listen(self, seconds, during=None):
        import random
        if during:
            during()
            return {"unit": "pulses", "value": random.randint(0, 2), "idle_high": False}
        time.sleep(min(seconds, 1.0))
        return {"unit": "pulses", "value": random.choice([0, 0, 0, 1, 6, 9]), "idle_high": False}

    def reload_drop_check(self):
        return True

    def test_drop(self, pill):
        time.sleep(config.SIM_DISPENSE_SECONDS)
        return True

    def beep(self, pattern):
        log.info("[sim] beep: %s", pattern)

    def alarm_on(self):
        if not self.alarming:
            log.info("[sim] ALARM ON")
        self.alarming = True

    def alarm_off(self):
        if self.alarming:
            log.info("[sim] alarm off")
        self.alarming = False


class GpioDriver(Driver):
    """Real hardware: timed motor moves + piezo drop sensor (+ optional speaker/button).

    Motors run one at a time (the app's dispense lock) with a soft start, so
    everything can share the Pi's own 5 V supply. The piezo listens while the
    motor turns and for DROP_WAIT seconds after: a jump above the calibrated
    threshold means a pill dropped."""
    name = "gpio"

    def __init__(self):
        self.motors = {p["id"]: make_motor(p) for p in config.PILLS}
        self.piezo = None        # set = each pill is confirmed by the drop check
        self.threshold = None
        self.pickup = None       # set = the cup being picked up counts as taken
        self._pz = None
        self.min_pulses = None   # gpio-wired piezo: pulses that mean "a pill dropped"
        cal = load_calibration()
        digital = config.PIEZO_INPUT != "ads1015"
        drop = cal.get("piezo") if config.DROP_SENSOR else None
        if drop and ("min_pulses" in drop) != digital:
            drop = None              # calibrated for the other wiring
        lift = cal.get("pickup") if config.PICKUP_SENSOR else None
        if config.PICKUP_SENSOR and digital:
            lift = {"threshold": None}   # the pin's logic level is the threshold: nothing to calibrate
        self.drop_reason = None if drop else (
            "turned off in config.py (DROP_SENSOR)" if not config.DROP_SENSOR
            else "not calibrated: run python3 tools/hw_test.py piezo-calibrate")
        self.last_check = None   # "confirmed" | "missed" | "unchecked" for the last pill
        self.last_runs = {}      # container -> (wanted s, actual s) of the last motor move
        if config.DROP_SENSOR and not drop:
            log.warning("drop sensor not calibrated (tools/hw_test.py piezo-calibrate): pills are not confirmed")
        if config.PICKUP_SENSOR and not lift:
            log.warning("pickup not calibrated (tools/hw_test.py pickup-calibrate): doses need the I took it button")
        if drop or lift or config.DROP_SENSOR:      # open it even uncalibrated: the admin panel calibrates it
            from .piezo import PiezoError, PickupWatcher, open_sensor
            try:
                self._pz = open_sensor()
            except PiezoError as e:
                log.error("piezo sensor unavailable, no drop or pickup checks: %s", e)
                self.drop_reason = f"sensor not found: {e}"
            else:
                if drop:
                    self.piezo = self._pz
                    if digital:
                        self.min_pulses = drop["min_pulses"]
                    else:
                        self.threshold = drop["threshold"]
                if lift:
                    self.pickup = PickupWatcher(self._pz, lift["threshold"] or self._pz.THRESHOLD)
        self.speaker = make_speaker()
        self._sound = threading.Lock()
        self._alarm = threading.Event()
        self._alarm_thread = None
        self.button = None
        if config.BUTTON_PIN is not None:
            from gpiozero import Button
            self.button = Button(config.BUTTON_PIN, pull_up=True, bounce_time=0.05)
            self.button.when_pressed = self._pressed
        log.info("GPIO driver ready: motors %s, speaker=%s, button=%s",
                 list(self.motors), config.SPEAKER_PIN, config.BUTTON_PIN)

    def dispense_one(self, pill):
        if self.pickup:
            self.pickup.hold()        # the motor and the falling pill aren't a pickup
        try:
            return self._dispense_one(pill)
        finally:
            if self.pickup:
                self.pickup.release()

    def _dispense_one(self, pill):
        secs = move_seconds(pill)
        if self.piezo is not None and self.min_pulses is not None:
            return self._dispense_counting(pill, secs)
        rec = None
        if self.piezo:
            from .piezo import Recorder
            rec = Recorder(self.piezo)
            rec.start()
        try:
            self._move(pill, secs)
        except Exception as exc:
            if rec:
                rec._stop.set()
            raise DispenseError(f"motor error: {exc}") from exc
        if rec is None:
            self.last_check = "unchecked"
            return True                      # no sensor: a completed move counts as a pill
        time.sleep(config.DROP_WAIT)         # pill is still falling
        from .piezo import PiezoError
        try:
            top = rec.stop()
        except PiezoError as exc:
            raise DispenseError(f"{exc}. A pill may have dropped: check the cup.") from exc
        log.info("%s drop check: peak %.3f V (threshold %.3f)", pill["id"], top, self.threshold)
        self.last_check = "confirmed" if top >= self.threshold else "missed"
        return top >= self.threshold

    def _dispense_counting(self, pill, secs):
        """gpio-wired piezo: count pulses while the motor turns and the pill falls."""
        start = self.piezo.pulses()
        try:
            self._move(pill, secs)
        except Exception as exc:
            raise DispenseError(f"motor error: {exc}") from exc
        time.sleep(config.DROP_WAIT)         # pill is still falling
        n = self.piezo.pulses() - start
        log.info("%s drop check: %d pulses (need %d)", pill["id"], n, self.min_pulses)
        self.last_check = "confirmed" if n >= self.min_pulses else "missed"
        return n >= self.min_pulses

    def _move(self, pill, secs):
        t0 = time.monotonic()
        took = run_motor(self.motors[pill["id"]], secs)
        if not isinstance(took, float):
            took = time.monotonic() - t0
        self.last_runs[pill["id"]] = (round(secs, 3), round(took, 3))
        log.info("%s motor ran %.3f s (wanted %.3f s)", pill["id"], took, secs)

    def turn_only(self, pill):
        """One calibration move: motor only, no stock change, no drop check."""
        if self.pickup:
            self.pickup.hold()
        try:
            self._move(pill, move_seconds(pill))
        finally:
            if self.pickup:
                self.pickup.release()

    # --- admin panel tools (the same jobs as tools/hw_test.py) ----------------
    def spin(self, pill, seconds, reverse=False):
        """Run one motor for `seconds` (speed measuring, freeing a jam)."""
        self._quiet(lambda: run_motor(self.motors[pill["id"]], seconds, reverse))

    def jog(self, pill, degrees, reverse=False):
        """Nudge a disc by a few degrees to line it up. Uses the calibrated speed."""
        spr = motor_cal(pill)["seconds_per_rev"] or 1.33
        self.spin(pill, spr * degrees / 360, reverse)

    def _quiet(self, fn):
        """Run fn with the pickup listener deaf (motors aren't pickups)."""
        if self.pickup:
            self.pickup.hold()
        try:
            return fn()
        finally:
            if self.pickup:
                self.pickup.release()

    def sensor_available(self):
        return self._pz is not None

    def listen(self, seconds, during=None):
        """How hard the piezo was hit over `seconds` (or while `during()` runs):
        pulses for the GPIO-wired film, the biggest jump in volts for the amplifier."""
        if self._pz is None:
            raise DispenseError(self.drop_reason or "piezo sensor not available")
        from .piezo import Recorder, is_digital
        if is_digital(self._pz):
            start = self._pz.pulses()
            if during:
                self._quiet(during)
            else:
                time.sleep(seconds)
            return {"unit": "pulses", "value": self._pz.pulses() - start, "idle_high": bool(self._pz.dev.value)}
        rec = Recorder(self._pz)
        rec.start()
        if during:
            self._quiet(during)
        else:
            time.sleep(seconds)
        return {"unit": "V", "value": round(rec.stop(), 3), "idle": round(rec.base, 3)}

    def reload_drop_check(self):
        """Pick up a freshly saved drop calibration without restarting the app."""
        if self._pz is None:
            return False
        from .piezo import is_digital
        cal = load_calibration().get("piezo")
        digital = is_digital(self._pz)
        if not cal or ("min_pulses" in cal) != digital:
            return False
        self.piezo = self._pz
        if digital:
            self.min_pulses, self.threshold = cal["min_pulses"], None
        else:
            self.threshold, self.min_pulses = cal["threshold"], None
        self.drop_reason = None
        return True

    def test_drop(self, pill):
        """One real move with the drop check, without touching the stock or history."""
        ok = self._dispense_one(pill) if self.piezo is not None else None
        if ok is None:
            self.turn_only(pill)
        return ok

    # --- cup pickup ---------------------------------------------------------
    @property
    def cup_sensor(self):
        return self.pickup is not None

    def watch_cup(self, on):
        if self.pickup:
            self.pickup.arm(on)

    def cup_state(self):
        if self.pickup and self.pickup.take():
            return "empty"
        return None

    # --- sound (never blocks the caller) -----------------------------------
    def beep(self, pattern):
        threading.Thread(target=self._play, args=(pattern,), daemon=True).start()

    def _play(self, pattern):
        with self._sound:
            play(self.speaker, pattern)

    def alarm_on(self):
        if self._alarm_thread and self._alarm_thread.is_alive():
            return
        self._alarm.set()
        self._alarm_thread = threading.Thread(target=self._alarm_loop, daemon=True)
        self._alarm_thread.start()

    def _alarm_loop(self):
        while self._alarm.is_set():
            self._play("alarm")

    def alarm_off(self):
        self._alarm.clear()

    # --- button ----------------------------------------------------------
    def _pressed(self):
        log.info("red button pressed")
        if self.on_button:
            try:
                self.on_button()
            except Exception:
                log.exception("button handler failed")

    def close(self):
        self.alarm_off()
        for m in self.motors.values():
            m.stop()
            m.close()
        for dev in (self.pickup, self.speaker, self.button, self.piezo, self._pz):
            if dev is not None:
                dev.close()


DRIVERS = {"sim": SimulatedDriver, "gpio": GpioDriver}


def make_driver(name=None):
    name = name or config.DRIVER
    if name not in DRIVERS:
        raise ValueError(f"Unknown driver {name!r}; choose one of {sorted(DRIVERS)}")
    return DRIVERS[name]()


def safe(fn, *args):
    """Call a speaker/sensor method without letting a hardware error crash the app."""
    try:
        return fn(*args)
    except Exception:
        log.exception("hardware call %s failed", getattr(fn, "__name__", fn))
        return None
