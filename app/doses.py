"""Scheduled doses waiting to be taken, with reminder -> alarm -> "not taken"
escalation. A dose is confirmed by the "I took it" button, or automatically when
the piezo hears the cup being picked up. No pickup = reminder, alarm, not taken."""
import uuid
from datetime import datetime

import config
from . import clock, notify, prescriptions, storage
from .dispenser import dispenser, log_event
from .hardware import safe


def _all():
    return storage.read("doses", [])


def pending():
    return [d for d in _all() if d["state"] == "pending"]


def create(cid, qty_requested, qty_dispensed, schedule_id=None, now=None):
    now = now or clock.now()
    d = {"id": uuid.uuid4().hex[:10], "pill": cid, "name": prescriptions.label(cid),
         "schedule_id": schedule_id, "ts": now.isoformat(timespec="seconds"),
         "qty_requested": qty_requested, "qty": qty_dispensed,
         "state": "pending" if qty_dispensed else "failed", "level": 0, "resolved_at": None}

    def add(lst):
        lst.insert(0, d)
        del lst[config.DOSE_LIMIT:]
    storage.update("doses", [], add)
    return d


def _set(dose_id, **fields):
    out = {}

    def f(lst):
        for d in lst:
            if d["id"] == dose_id:
                d.update(fields)
                out["d"] = d
    storage.update("doses", [], f)
    return out.get("d")


def resolve(dose_id, state, now=None, source="dose"):
    """state: taken | skipped | not_taken. Returns the dose or None."""
    now = now or clock.now()
    d = next((x for x in _all() if x["id"] == dose_id), None)
    if not d or d["state"] != "pending":
        return None
    d = _set(dose_id, state=state, resolved_at=now.isoformat(timespec="seconds"))
    log_event(d["pill"], source, state, qty=d["qty"])
    _update_alarm()
    return d


def take_oldest(now=None):
    """Mark the oldest waiting dose as taken (the red button). Returns it or None."""
    waiting = pending()
    return resolve(waiting[-1]["id"], "taken", now) if waiting else None


def picked_up(now=None, source="pickup"):
    """The piezo felt the cup being picked up (or the admin panel faked it):
    every waiting dose counts as taken. Returns the doses resolved."""
    now = now or clock.now()
    waiting = pending()
    for d in waiting:
        resolve(d["id"], "taken", now, source=source)
    if waiting:
        names = ", ".join(sorted({d["name"] for d in waiting}))
        notify.add("info", "Dose picked up", f"The cup was picked up: {names} marked as taken.", now)
    return waiting


def alarm_active():
    return any(d["level"] >= 2 for d in pending())


def _update_alarm():
    drv = dispenser.driver
    safe(drv.alarm_on) if alarm_active() else safe(drv.alarm_off)
    safe(drv.watch_cup, bool(pending()))     # listen for a pickup only while doses wait


def check(now=None):
    """Escalate doses that haven't been taken. Called by the scheduler loop."""
    now = now or clock.now()
    s = storage.get_settings()
    drv = dispenser.driver
    waiting = pending()
    if waiting and safe(drv.cup_state) == "empty":
        picked_up(now)
        waiting = []
    # With the pickup sensor working, say why we're nagging.
    nobody = "No pickup detected: " if getattr(drv, "cup_sensor", False) else ""
    for d in waiting:
        age = (now - datetime.fromisoformat(d["ts"])).total_seconds() / 60
        name, at = d["name"], d["ts"][11:16]
        if age >= s["missed_after_min"]:
            resolve(d["id"], "not_taken", now)
            notify.add("missed", "Dose not taken", f"{nobody}{name} from {at} was not taken.", now)
        elif age >= s["alarm_after_min"] and d["level"] < 2:
            _set(d["id"], level=2, last_alert=now.isoformat(timespec="seconds"))
            notify.add("alarm", "Take your pills!", f"{nobody}{name} has been waiting since {at}.", now)
        elif d["level"] >= 2 and s["renotify_min"] and d.get("last_alert"):
            since = (now - datetime.fromisoformat(d["last_alert"])).total_seconds() / 60
            if since >= s["renotify_min"]:      # still not taken: send it again
                _set(d["id"], last_alert=now.isoformat(timespec="seconds"))
                notify.add("alarm", "Take your pills!", f"{nobody}{name} is still waiting since {at}.", now)
        elif age >= s["remind_after_min"] and d["level"] < 1:
            _set(d["id"], level=1)
            safe(drv.beep, "reminder")
            notify.add("reminder", "Reminder", f"{nobody}{name} is still in the cup.", now)
    _update_alarm()
