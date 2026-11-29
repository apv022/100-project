"""In-app notifications: shown by the app's bell, banner and phone pop-ups."""
import logging
import uuid
from datetime import datetime

import config
from . import storage

log = logging.getLogger("notify")


def add(kind, title, message, now=None):
    """kind: dose | reminder | alarm | missed | refill | empty | error | info"""
    n = {"id": uuid.uuid4().hex[:10],
         "ts": (now or datetime.now()).isoformat(timespec="seconds"),
         "kind": kind, "title": title, "message": message, "read": False}

    def push(lst):
        lst.insert(0, n)
        del lst[config.NOTIFICATION_LIMIT:]
    storage.update("notifications", [], push)
    log.info("notify [%s] %s: %s", kind, title, message)
    return n


def all_():
    return storage.read("notifications", [])


def mark_all_read():
    def mark(lst):
        for n in lst:
            n["read"] = True
    storage.update("notifications", [], mark)
