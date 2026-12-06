"""Drop-sensor calibration from the admin panel: the same steps and maths as
`python3 tools/hw_test.py piezo-calibrate`, one button per step:

  1. quiet  - 2 s with nothing happening
  2. shake  - each motor turns briefly, compartments EMPTY (motor vibration)
  3. drop   - listen 3 s while you drop one dummy pill into the cup (repeat 3-5x)
  4. save   - threshold halfway between the loudest shake and the softest drop
"""
from .hardware import load_calibration, save_calibration

session = {}


def reset():
    session.clear()
    session.update(quiet=None, shake=None, shake_each={}, drops=[], unit=None)
    return state()


def record(step, reading, name=None):
    session["unit"] = reading["unit"]
    v = reading["value"]
    if step == "quiet":
        session["quiet"] = v
    elif step == "shake":
        session["shake_each"][name] = v
        session["shake"] = max(session["shake_each"].values())
    elif step == "drop":
        session["drops"].append(v)
    return state()


def suggestion():
    """What would be saved, plus why it may not work. None until there's enough data."""
    if not session.get("drops"):
        return None
    noise = max(x for x in (session.get("quiet"), session.get("shake"), 0) if x is not None)
    weakest = min(session["drops"])
    warn = []
    if session["unit"] == "pulses":
        if weakest == 0:
            warn.append("A drop made no pulses: the sensor isn't sensitive enough. Use a bigger resistor "
                        "across the film (2.2 MOhm) or make pills land right on the film.")
        elif weakest <= noise:
            warn.append("Motor shake makes as many pulses as a pill. Cushion the bowl (foam), tape the film's "
                        "wires down, or a smaller resistor across the film (470 kOhm).")
        value = {"min_pulses": max(1, min(weakest, noise + 1)), "shake": noise, "weakest_drop": weakest}
        good = weakest > noise
    else:
        if weakest <= noise * 1.3:
            warn.append("Can't reliably tell a pill from motor shake: mount the film where pills land, "
                        "cushion the bowl, or raise the amplifier gain.")
        value = {"threshold": round((noise + weakest) / 2, 3), "shake": round(noise, 3),
                 "weakest_drop": round(weakest, 3)}
        good = weakest > noise * 1.3
    if session.get("shake") is None:
        warn.append("Step 2 (motor shake) wasn't measured: motor vibration may count as a pill.")
        good = False
    return {"save": value, "good": good, "warnings": warn}


def state():
    return {**session, "suggestion": suggestion(), "saved": load_calibration().get("piezo")}


def save():
    sug = suggestion()
    if not sug:
        raise ValueError("Record at least one pill drop first.")
    save_calibration("piezo", sug["save"])
    return sug["save"]


reset()
