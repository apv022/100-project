"""Flask app: serves the UI and a small JSON API."""
import logging
import re
import uuid
from datetime import datetime

from flask import Flask, jsonify, render_template, request

import config
from . import clock, doses, notify, ocr, prescriptions, scheduler, storage
from .dispenser import PILLS, dispenser, log_event
from .display import display
from .hardware import safe

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
ALL_DAYS = list(range(7))


def _err(msg, code=400):
    return jsonify(error=msg), code


def _containers(schedule, settings):
    out = []
    for cid, rx in prescriptions.get_all().items():
        c = PILLS[cid]
        out.append({"id": cid, "color": c["color"], "label": prescriptions.label(cid, rx),
                    "rx": rx, "remaining": rx["remaining"], "used": rx["used"],
                    **prescriptions.supply(cid, rx, schedule, settings)})
    return out


def _entry_from(body, existing=None):
    """Validate a schedule entry from request JSON. Returns (entry, error)."""
    entry = dict(existing or {"id": uuid.uuid4().hex[:8], "enabled": True, "last_run": None,
                              "qty": None, "days": ALL_DAYS})
    t = body.get("time", entry.get("time"))
    pill = body.get("pill", entry.get("pill"))
    if not isinstance(t, str) or not TIME_RE.match(t):
        return None, "Time must look like 08:30."
    if pill not in PILLS:
        return None, "Choose one of the containers."
    qty = body.get("qty", entry.get("qty"))
    if qty is None:
        qty = prescriptions.get(pill)["dose_qty"]
    if not isinstance(qty, int) or isinstance(qty, bool) or not 1 <= qty <= 10:
        return None, "Pills per dose must be 1 to 10."
    days = body.get("days", entry.get("days", ALL_DAYS))
    if (not isinstance(days, list) or not days
            or any(not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6 for d in days)):
        return None, "Choose at least one day."
    entry.update(time=t, pill=pill, qty=qty, days=sorted(set(days)))
    if "enabled" in body:
        entry["enabled"] = bool(body["enabled"])
    if existing and t != existing.get("time"):
        entry["last_run"] = None  # a changed time may fire again today
    return entry, None


def _clean_settings(body):
    out = {}
    if "refill_reminder_time" in body:
        if not isinstance(body["refill_reminder_time"], str) or not TIME_RE.match(body["refill_reminder_time"]):
            return None, "Reminder time must look like 18:00."
        out["refill_reminder_time"] = body["refill_reminder_time"]
    for k, lo, hi in (("refill_warn_days", 0, 60), ("remind_after_min", 1, 240),
                      ("alarm_after_min", 1, 480), ("missed_after_min", 5, 1440)):
        if k in body:
            v = body[k]
            if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
                return None, f"{k} must be {lo} to {hi}."
            out[k] = v
    if "renotify_min" in body:
        v = body["renotify_min"]
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 240:
            return None, "Resend interval must be 0 (off) to 240 minutes."
        out["renotify_min"] = v
    if "drop_override" in body:
        out["drop_override"] = bool(body["drop_override"])
    merged = {**storage.get_settings(), **out}
    if not merged["remind_after_min"] < merged["alarm_after_min"] < merged["missed_after_min"]:
        return None, "Reminder must come before the alarm, and the alarm before 'not taken'."
    return out, None


def create_app(start_scheduler=True):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_MB * 1024 * 1024

    @app.errorhandler(413)
    def too_big(_):
        return _err(f"Image too large (max {config.MAX_UPLOAD_MB} MB).", 413)

    @app.get("/")
    def index():
        return render_template("index.html")

    # PWA: installable on a phone (needs HTTPS, which `tailscale serve` provides)
    @app.get("/manifest.webmanifest")
    def manifest():
        r = app.send_static_file("manifest.webmanifest")
        r.headers["Content-Type"] = "application/manifest+json"
        return r

    @app.get("/sw.js")
    def service_worker():
        r = app.send_static_file("sw.js")
        r.headers["Content-Type"] = "application/javascript"
        r.headers["Cache-Control"] = "no-cache"          # updates to the worker apply right away
        r.headers["Service-Worker-Allowed"] = "/"
        return r

    # ---- overview -----------------------------------------------------
    @app.get("/api/state")
    def state():
        now = clock.now()
        sched = sorted(storage.get_schedule(), key=lambda e: e["time"])
        settings = storage.get_settings()
        notes = notify.all_()
        return jsonify(
            driver=config.DRIVER,
            now=now.isoformat(timespec="seconds"),
            busy=dispenser.active,
            containers=_containers(sched, settings),
            schedule=sched,
            next=scheduler.next_dose(sched, now),
            pending=doses.pending(),
            alarm=doses.alarm_active(),
            unread=sum(1 for n in notes if not n["read"]),
            latest=notes[:5],
            settings=settings,
            ocr=ocr.available(),
            time_offset=clock.offset_seconds(),
            lcd=display.status(),
        )

    # ---- dispensing ---------------------------------------------------
    @app.post("/api/dispense")
    def dispense():
        pill = (request.get_json(silent=True) or {}).get("pill")
        res = dispenser.dispense(pill, source="manual", wait=False)
        if res["ok"]:
            # Same as a scheduled dose: it waits in the cup until it's picked up (or alarms).
            scheduler.deliver(pill, 1, 1, clock.now(), title="Pills dispensed")
            if res.get("checked") == "unchecked" and config.DRIVER == "gpio":
                res["message"] += " Drop sensor off: not confirmed."
        code = 200 if res["ok"] else {"busy": 409, "unknown": 404}.get(res["status"], 422)
        return jsonify(res), code

    @app.post("/api/doses/<did>/<action>")
    def dose_action(did, action):
        state = {"taken": "taken", "skip": "skipped"}.get(action)
        if not state:
            return _err("Unknown action.", 404)
        d = doses.resolve(did, state)
        return jsonify(d) if d else _err("That dose is no longer waiting.", 404)

    # ---- schedule -----------------------------------------------------
    @app.post("/api/schedule")
    def schedule_add():
        sched = storage.get_schedule()
        if len(sched) >= config.MAX_SCHEDULE_ENTRIES:
            return _err("Schedule is full.")
        entry, err = _entry_from(request.get_json(silent=True) or {})
        if err:
            return _err(err)
        sched.append(entry)
        storage.write("schedule", sched)
        return jsonify(entry), 201

    @app.put("/api/schedule/<eid>")
    def schedule_edit(eid):
        body = request.get_json(silent=True) or {}
        out = {}

        def edit(sched):
            for i, e in enumerate(sched):
                if e["id"] == eid:
                    entry, err = _entry_from(body, e)
                    out["entry"], out["err"] = entry, err
                    if entry:
                        sched[i] = entry
                    return
            out["err"] = "not found"

        storage.update("schedule", [], edit)
        if out.get("err"):
            return _err(out["err"], 404 if out["err"] == "not found" else 400)
        return jsonify(out["entry"])

    @app.delete("/api/schedule/<eid>")
    def schedule_delete(eid):
        storage.update("schedule", [], lambda s: [e for e in s if e["id"] != eid])
        return "", 204

    # ---- prescriptions ------------------------------------------------
    def _known(cid):
        return cid in PILLS

    @app.put("/api/prescriptions/<cid>")
    def rx_edit(cid):
        if not _known(cid):
            return _err("Unknown container.", 404)
        fields, err = prescriptions.clean(request.get_json(silent=True) or {})
        if err:
            return _err(err)
        return jsonify(prescriptions.update(cid, fields))

    @app.post("/api/prescriptions/<cid>/refill")
    def rx_refill(cid):
        if not _known(cid):
            return _err("Unknown container.", 404)
        body = request.get_json(silent=True) or {}
        count = body.get("count")
        if count is not None and (not isinstance(count, int) or isinstance(count, bool) or not 0 <= count <= 9999):
            return _err("Count must be 0 to 9999.")
        return jsonify(prescriptions.refill(cid, count, bool(body.get("use_refill"))))

    @app.post("/api/prescriptions/<cid>/adjust")
    def rx_adjust(cid):
        if not _known(cid):
            return _err("Unknown container.", 404)
        delta = (request.get_json(silent=True) or {}).get("delta")
        if not isinstance(delta, int) or isinstance(delta, bool) or abs(delta) > 999:
            return _err("delta must be a whole number.")
        rx = prescriptions.get(cid)
        return jsonify(prescriptions.update(cid, {"remaining": max(0, min(9999, rx["remaining"] + delta))}))

    @app.post("/api/prescriptions/<cid>/schedule")
    def rx_schedule(cid):
        """Replace this container's schedule with the given times."""
        if not _known(cid):
            return _err("Unknown container.", 404)
        body = request.get_json(silent=True) or {}
        times = body.get("times")
        if not isinstance(times, list) or not times or len(times) > 8:
            return _err("Give 1 to 8 times.")
        entries = []
        for t in times:
            e, err = _entry_from({"time": t, "pill": cid, "qty": body.get("qty"),
                                  "days": body.get("days", ALL_DAYS)})
            if err:
                return _err(err)
            entries.append(e)
        storage.update("schedule", [], lambda s: [e for e in s if e["pill"] != cid] + entries)
        return jsonify(entries), 201

    @app.post("/api/scan")
    def scan():
        f = request.files.get("image")
        if not f:
            return _err("No image uploaded.")
        try:
            text = ocr.image_to_text(f.read())
        except ocr.OcrError as e:
            return _err(str(e), 503 if "not installed" in str(e) else 422)
        result = ocr.parse_label(text)
        if not text.strip():
            result["warnings"].insert(0, "No text found. Try a closer, well-lit, straight-on photo.")
        return jsonify(text=text, **result)

    # ---- history, notifications, settings ------------------------------
    @app.get("/api/history")
    def history():
        return jsonify(storage.get_history()[:300])

    @app.get("/api/notifications")
    def notifications():
        return jsonify(notify.all_()[:100])

    @app.post("/api/notifications/read")
    def notifications_read():
        notify.mark_all_read()
        return "", 204

    @app.put("/api/settings")
    def settings_edit():
        fields, err = _clean_settings(request.get_json(silent=True) or {})
        if err:
            return _err(err)
        storage.update("settings", {}, lambda s: s.update(fields))
        return jsonify(storage.get_settings())

    @app.post("/api/test/<what>")
    def hw_test(what):
        drv = dispenser.driver
        if what == "beep":
            safe(drv.beep, "test")
        elif what == "notify":
            notify.add("info", "Test notification", "Notifications from your pill dispenser are working.")
        else:
            return _err("Unknown test.", 404)
        return "", 204


    # ---- admin / demo panel ------------------------------------------------
    def _run_tick():
        """Let the scheduler react to a time jump right away (in the background:
        a due dose may take a few seconds to dispense)."""
        import threading
        threading.Thread(target=scheduler.tick, daemon=True).start()

    @app.get("/api/admin/status")
    def admin_status():
        from .hardware import load_calibration, motor_cal
        drv = dispenser.driver
        return jsonify(
            now=clock.now().isoformat(timespec="seconds"),
            time_offset=clock.offset_seconds(),
            driver=config.DRIVER,
            drop_sensor=getattr(drv, "piezo", None) is not None,
            pickup_sensor=bool(getattr(drv, "cup_sensor", False)),
            buzzer=getattr(drv, "speaker", None) is not None or config.DRIVER == "sim",
            lcd=display.status(),
            drop_override=storage.get_settings().get("drop_override", False),
            drop_reason=getattr(drv, "drop_reason", None),
            sensor_available=bool(safe(getattr(drv, "sensor_available", lambda: False))),
            drop_cal=load_calibration().get("piezo"),
            motors={p["id"]: {**motor_cal(p), "last_run": getattr(drv, "last_runs", {}).get(p["id"])}
                    for p in config.PILLS},
        )

    @app.post("/api/admin/motor")
    def admin_motor():
        """Calibrate a motor from the app, under the app's own timing:
        turn once, or nudge its speed when the turn stops short / goes too far."""
        from .dispenser import turn
        from .hardware import motor_cal, save_motor_cal
        body = request.get_json(silent=True) or {}
        pid, action = body.get("pill"), body.get("action")
        if pid not in PILLS:
            return _err("Unknown container.", 404)
        if action == "turn":
            res = turn(pid)
            return jsonify(res), 200 if res["ok"] else 409 if res["status"] == "busy" else 422
        if action in ("longer", "shorter"):
            pct = body.get("pct", 2)
            if not isinstance(pct, (int, float)) or isinstance(pct, bool) or not 0.2 <= pct <= 10:
                return _err("pct must be 0.2 to 10.")
            spr = motor_cal(PILLS[pid])["seconds_per_rev"]
            if not spr:
                return _err("This motor isn't calibrated yet: run tools/hw_test.py calibrate first.")
            spr *= (1 + pct / 100) if action == "longer" else (1 - pct / 100)
            return jsonify(save_motor_cal(pid, seconds_per_rev=spr))
        if action == "set":
            spr, deg = body.get("seconds_per_rev"), body.get("degrees")
            if spr is not None and (not isinstance(spr, (int, float)) or isinstance(spr, bool) or not 0.05 <= spr <= 30):
                return _err("Seconds per turn must be 0.05 to 30.")
            if deg is not None and (not isinstance(deg, (int, float)) or isinstance(deg, bool) or not 1 <= deg <= 1080):
                return _err("Degrees must be 1 to 1080.")
            if spr is None and deg is None:
                return _err("Give seconds_per_rev and/or degrees.")
            return jsonify(save_motor_cal(pid, seconds_per_rev=spr, degrees=deg))
        return _err("action must be turn, longer, shorter or set.")

    def _num(body, key, lo, hi, default=None):
        v = body.get(key, default)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= v <= hi:
            raise ValueError(f"{key} must be {lo} to {hi}.")
        return v

    def _job(fn):
        """Run a hardware job exclusively; turn its problems into clean JSON errors."""
        from .dispenser import Busy, exclusive
        from .hardware import DispenseError
        try:
            return jsonify(exclusive(fn))
        except Busy as e:
            return _err(str(e), 409)
        except (DispenseError, ValueError) as e:
            return _err(str(e), 422)
        except Exception as e:      # hardware hiccup: report it, don't crash the page
            logging.getLogger("admin").exception("admin hardware job failed")
            return _err(f"Hardware problem: {e}", 500)

    @app.post("/api/admin/hw")
    def admin_hw():
        """Everything tools/hw_test.py does, from the app (the app owns the pins)."""
        body = request.get_json(silent=True) or {}
        action = body.get("action")
        pid = body.get("pill")
        pill = PILLS.get(pid)
        try:
            if action in ("spin", "jog", "measure", "step", "test_drop") and pill is None:
                return _err("Unknown container.", 404)
            if action == "spin":            # free run, seconds
                secs, rev = _num(body, "seconds", 0.05, 5), bool(body.get("reverse"))
                return _job(lambda d: d.spin(pill, secs, rev) or {"ok": True})
            if action == "jog":             # line the disc up: a few degrees either way
                deg, rev = _num(body, "degrees", 1, 90), bool(body.get("reverse"))
                return _job(lambda d: d.jog(pill, deg, rev) or {"ok": True})
            if action == "measure":         # rough speed: run N s, the user counts turns
                secs = _num(body, "seconds", 1, 5, 2)
                return _job(lambda d: d.spin(pill, secs) or {"ok": True, "seconds": secs})
            if action == "step":            # N real dispense moves, no stock change
                n = int(_num(body, "n", 1, 5, 3))

                def steps(d):
                    import time as _t
                    for k in range(n):
                        d.turn_only(pill)
                        if k < n - 1:
                            _t.sleep(1.0)
                    return {"ok": True, "n": n}
                return _job(steps)
            if action == "test_drop":       # one move with the drop check, no stock change
                def test(d):
                    found = d.test_drop(pill)
                    return {"ok": True, "detected": found,
                            "checked": getattr(d, "piezo", True) is not None}
                return _job(test)
            if action == "beep":
                from .hardware import PATTERNS
                pattern = body.get("pattern", "test")
                if pattern not in PATTERNS:
                    return _err("Unknown pattern.")
                safe(dispenser.driver.beep, pattern)
                return jsonify(ok=True)
            if action == "led":
                display.led_test(4)
                return jsonify(ok=True)
            if action == "lcd_test":
                display.show("0123456789ABCDEF", "abcdefghijklmnop", seconds=6)
                return jsonify(display.status())
            if action == "i2c_scan":
                return jsonify(_i2c_scan())
        except ValueError as e:
            return _err(str(e))
        return _err("Unknown action.", 404)

    def _i2c_scan():
        from .lcd import I2C_ADDRESSES
        from .piezo import PiezoError, _smbus
        try:
            bus = _smbus()(config.LCD_I2C_BUS)
        except PiezoError as e:
            return {"ok": False, "error": str(e), "found": []}
        except Exception as e:
            return {"ok": False, "error": f"I2C bus {config.LCD_I2C_BUS} not available ({e}). Is I2C on?", "found": []}
        found = []
        try:
            for a in range(0x03, 0x78):
                try:
                    bus.read_byte(a)
                    found.append(a)
                except OSError:
                    pass
        finally:
            bus.close()
        return {"ok": True, "found": [{"addr": f"0x{a:02X}", "lcd": a in I2C_ADDRESSES,
                                       "adc": a == config.ADS1015_ADDR} for a in found]}

    def _same_site():
        """Debug endpoints only answer PillPal's own page: a custom header forces the
        browser's cross-site check, so another website can't trigger them."""
        if request.headers.get("X-PillPal") != "1":
            return False
        origin = request.headers.get("Origin")
        return origin is None or origin.split("://", 1)[-1] == request.host

    @app.get("/api/admin/debug")
    def admin_debug_info():
        from . import debug
        return jsonify(diagnostics=[{"name": k, "title": v[0]} for k, v in debug.DIAGNOSTICS.items()],
                       account=config.SHELL_ACCOUNT, unlock_minutes=config.SHELL_UNLOCK_MINUTES)

    @app.post("/api/admin/debug")
    def admin_debug():
        from . import debug
        if not _same_site():
            return _err("Not allowed.", 403)
        body = request.get_json(silent=True) or {}
        if body.get("diagnostic"):
            try:
                return jsonify(debug.diagnostic(body["diagnostic"]))
            except KeyError:
                return _err("Unknown diagnostic.", 404)
        try:
            if "password" in body:
                return jsonify(token=debug.unlock(str(body["password"])))
            if body.get("lock"):
                debug.lock(body.get("token"))
                return jsonify(ok=True)
            if body.get("update"):
                return jsonify(title="Update", **debug.update(body.get("token")))
            if body.get("restart"):
                if not debug._valid(body.get("token")):
                    raise PermissionError("Locked: enter the password.")
                debug.restart_soon()
                return jsonify(title="Restart", output="Restarting the app: reload the page in about 10 seconds.",
                               code=0, restarting=True)
            return jsonify(debug.shell(body.get("cmd"), body.get("token")))
        except PermissionError as e:
            return _err(str(e), 403)
        except ValueError as e:
            return _err(str(e))

    @app.post("/api/admin/sensor")
    def admin_sensor():
        """Drop-sensor calibration (same steps as hw_test.py piezo-calibrate) and a live view."""
        from . import calib
        body = request.get_json(silent=True) or {}
        step = body.get("step")
        try:
            if step == "state":
                return jsonify(calib.state())
            if step == "reset":
                return jsonify(calib.reset())
            if step == "listen":            # live meter: 1 s at a time
                secs = _num(body, "seconds", 0.3, 5, 1)
                return _job(lambda d: d.listen(secs))
            if step == "quiet":
                return _job(lambda d: calib.record("quiet", d.listen(2.0)))
            if step == "shake":             # every motor, briefly; compartments empty
                def shake(d):
                    out = None
                    for p in config.PILLS:
                        reading = d.listen(0, during=lambda p=p: d.spin(p, 0.6))
                        out = calib.record("shake", reading, p["id"])
                    return out
                return _job(shake)
            if step == "drop":
                return _job(lambda d: calib.record("drop", d.listen(3.0)))
            if step == "save":
                saved = calib.save()
                on = dispenser.driver.reload_drop_check()
                return jsonify(saved=saved, active=on, state=calib.state())
        except ValueError as e:
            return _err(str(e))
        return _err("Unknown step.", 404)

    @app.post("/api/admin/time")
    def admin_time():
        body = request.get_json(silent=True) or {}
        if body.get("reset"):
            clock.reset()
        elif body.get("next_dose"):
            nxt = scheduler.next_dose(storage.get_schedule(), clock.now())
            if not nxt:
                return _err("Nothing is scheduled.")
            from datetime import timedelta
            clock.jump_to(datetime.fromisoformat(nxt["at"]) + timedelta(seconds=2))
        else:
            minutes = body.get("minutes")
            if not isinstance(minutes, (int, float)) or isinstance(minutes, bool) or not 0 < minutes <= 24 * 60:
                return _err("minutes must be 1 to 1440.")
            from datetime import timedelta
            before = clock.now()
            target = before + timedelta(minutes=minutes)
            nxt = scheduler.next_dose(storage.get_schedule(), before)
            if nxt and datetime.fromisoformat(nxt["at"]) <= target:
                # don't jump over a dose (it would be skipped): stop just after it so it fires
                clock.jump_to(datetime.fromisoformat(nxt["at"]) + timedelta(seconds=2))
                stopped = f"Stopped at the {nxt['time']} dose so it isn't skipped."
            else:
                clock.skip(minutes)
                stopped = None
            _run_tick()
            return jsonify(now=clock.now().isoformat(timespec="seconds"),
                           time_offset=clock.offset_seconds(), note=stopped)
        _run_tick()
        return jsonify(now=clock.now().isoformat(timespec="seconds"), time_offset=clock.offset_seconds())

    @app.post("/api/admin/drop")
    def admin_drop():
        """Dummy pill drop: as if the motor turned and the piezo heard the pill(s)."""
        body = request.get_json(silent=True) or {}
        pid, qty = body.get("pill"), body.get("qty", 1)
        if pid not in PILLS:
            return _err("Unknown container.", 404)
        if not isinstance(qty, int) or isinstance(qty, bool) or not 1 <= qty <= 10:
            return _err("qty must be 1 to 10.")
        got = min(qty, prescriptions.get(pid)["remaining"])
        for _ in range(got):
            prescriptions.consume(pid)
            log_event(pid, "admin", "ok")
        why = "container empty" if got < qty else ""
        dose = scheduler.deliver(pid, qty, got, clock.now(), why=why)
        return jsonify(dose), 201

    @app.post("/api/admin/pickup")
    def admin_pickup():
        """Dummy "cup picked up" vibration: every waiting dose counts as taken."""
        taken = doses.picked_up(source="pickup")
        if not taken:
            return _err("No dose is waiting in the cup.", 409)
        return jsonify(taken)

    SAMPLES = {
        "dose": ("Time for your pills", "1 x {n} is in the cup."),
        "reminder": ("Reminder", "{n} is still in the cup."),
        "alarm": ("Take your pills!", "No pickup detected: {n} has been waiting for 20 minutes."),
        "missed": ("Dose not taken", "{n} from 08:00 was not taken."),
        "refill": ("Refill {n}", "3 pills left (about 2 days). 1 refill left on the prescription."),
        "empty": ("{n} is empty", "Could not dispense {n}: the container is empty."),
        "error": ("Dispenser problem", "{n}: motor error (demo)."),
        "info": ("Dose picked up", "The cup was picked up: {n} marked as taken."),
    }

    @app.post("/api/admin/notify")
    def admin_notify():
        kind = (request.get_json(silent=True) or {}).get("kind")
        if kind not in SAMPLES:
            return _err("Unknown notification kind.", 404)
        name = prescriptions.label(config.PILLS[0]["id"])
        title, msg = SAMPLES[kind]
        return jsonify(notify.add(kind, title.format(n=name), msg.format(n=name))), 201

    @app.post("/api/admin/buzzer")
    def admin_buzzer():
        action = (request.get_json(silent=True) or {}).get("action")
        drv = dispenser.driver
        if action == "beep":
            safe(drv.beep, "dose")
        elif action == "alarm":
            for _ in range(4):                       # ~5 s of alarm, then quiet again
                safe(drv.beep, "alarm")
        else:
            return _err("action must be beep or alarm.")
        return "", 204

    @app.post("/api/admin/lcd")
    def admin_lcd():
        body = request.get_json(silent=True) or {}
        l1, l2 = str(body.get("line1", ""))[:16], str(body.get("line2", ""))[:16]
        if not (l1 or l2):
            return _err("Type something to show.")
        display.show(l1, l2, seconds=8)
        return jsonify(display.status())

    @app.post("/api/admin/clear")
    def admin_clear():
        """Start the demo fresh: clears doses, history and notifications (not prescriptions or schedule)."""
        for name in ("doses", "history", "notifications"):
            storage.write(name, [])
        storage.update("schedule", [], lambda sch: [dict(e, last_run=None) for e in sch])
        doses.check()
        return "", 204

    if start_scheduler:
        scheduler.start()
        display.start()
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    logging.info("PillPal on http://%s:%s (driver=%s, ocr=%s)",
                 config.HOST, config.PORT, config.DRIVER, ocr.available())
    create_app().run(host=config.HOST, port=config.PORT, threaded=True)
