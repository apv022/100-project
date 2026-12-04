"""The app's clock. Normally real time; the admin panel can push it ahead
("demo time") so a scheduled dose, the reminder and the buzzer alarm can be
shown in minutes instead of hours. The offset survives a restart until it is
reset (Admin > Back to real time)."""
from datetime import datetime, timedelta

from . import storage

MAX_OFFSET_DAYS = 30


def offset_seconds():
    return int(storage.read("state", {}).get("time_offset", 0))


def now():
    return datetime.now() + timedelta(seconds=offset_seconds())


def set_offset(seconds):
    seconds = int(max(0, min(seconds, MAX_OFFSET_DAYS * 86400)))   # demo time only moves forward
    storage.update("state", {}, lambda s: s.update(time_offset=seconds))
    return seconds


def skip(minutes):
    return set_offset(offset_seconds() + int(minutes * 60))


def jump_to(target):
    """Move demo time so that it is `target` (a datetime) now."""
    return set_offset((target - datetime.now()).total_seconds())


def reset():
    return set_offset(0)
