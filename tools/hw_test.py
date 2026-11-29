#!/usr/bin/env python3
"""Test each hardware part as you wire it. Pins come from config.py.
Full wiring steps: docs/hardware-guide.md

Stop the app first (it may own the pins):  sudo systemctl stop pill-dispenser

  python3 tools/hw_test.py motor left          spin one motor (left / centre / right); -r reverses
  python3 tools/hw_test.py motors              spin all three, one after another
  python3 tools/hw_test.py calibrate left      time how fast a disc turns (saves it)
  python3 tools/hw_test.py step left -n 4      do real dispense moves (uses calibration)
  python3 tools/hw_test.py piezo               live view of the drop sensor; tap it / drop pills
  python3 tools/hw_test.py piezo-calibrate     learn motor shake vs pill drops (saves a threshold)
  python3 tools/hw_test.py dispense left       one full real dispense with the drop check

Optional extras (not in the current build): speaker, button, lcd.
Run with the system python3 (not the app's venv). Ctrl+C stops any test.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402

NAMES = {"left": "pill1", "centre": "pill2", "center": "pill2", "right": "pill3"}
PILLS = {p["id"]: p for p in config.PILLS}


def need_gpiozero():
    try:
        import gpiozero  # noqa: F401
    except ImportError:
        sys.exit("gpiozero is missing:\n  sudo apt install -y python3-gpiozero python3-lgpio")


def pill_for(name):
    if name.lower() not in NAMES:
        sys.exit("Motor must be left, centre or right.")
    return PILLS[NAMES[name.lower()]]


def open_piezo():
    from app.piezo import Piezo, PiezoError
    try:
        return Piezo()
    except PiezoError as e:
        sys.exit(f"Drop sensor problem: {e}")


# ------------------------------------------------------------------ motors
def spin(name, seconds, reverse=False):
    from app.hardware import make_motor, run_motor
    p = pill_for(name)
    print(f"{name:6s} (GPIO {p['hw']['motor_ia']}/{p['hw']['motor_ib']}): "
          f"spinning {'backward' if reverse else 'forward'} {seconds:g} s")
    m = make_motor(p)
    try:
        run_motor(m, seconds, reverse=reverse)
    finally:
        m.close()


def t_motor(args):
    spin(args.name, args.seconds, args.reverse)
    print("Didn't move? See 'If a motor doesn't spin' in docs/hardware-guide.md.")


def t_motors(args):
    for name in ("left", "centre", "right"):
        spin(name, args.seconds, args.reverse)
        time.sleep(0.5)          # one motor at a time
    print("Each motor should have turned in turn.")


def t_calibrate(args):
    from app.hardware import make_motor, run_motor, save_calibration
    p = pill_for(args.motor)
    if args.set:
        save_calibration(p["id"], args.set)
        print(f"Saved: {args.motor} = {args.set:g} s per turn.")
        return
    print(f"Calibrating {args.motor}. Put a marker line on the disc edge and remember where it points.")
    input(f"Press Enter to run the motor for {args.seconds:g} seconds... ")
    m = make_motor(p)
    try:
        run_motor(m, args.seconds)
    finally:
        m.close()
    revs = float(input("How many full turns did it make? (e.g. 2.5): ").strip())
    if revs <= 0:
        sys.exit("Must be more than 0.")
    spr = args.seconds / revs
    save_calibration(p["id"], spr)
    deg = p["hw"].get("degrees", 90)
    print(f"Saved: {spr:.3f} s per turn. One dispense ({deg} deg) = {spr * deg / 360:.3f} s.")
    print(f"Check it:  python3 tools/hw_test.py step {args.motor} -n {round(360 / deg)}")


def t_step(args):
    from app.hardware import DispenseError, make_motor, move_seconds, run_motor
    p = pill_for(args.motor)
    try:
        secs = move_seconds(p)
    except DispenseError as e:
        sys.exit(str(e))
    deg = p["hw"].get("degrees", 90)
    m = make_motor(p)
    try:
        for k in range(args.n):
            print(f"move {k + 1}/{args.n}: {deg} deg ({secs:.3f} s)")
            run_motor(m, secs)
            time.sleep(1.0)
    finally:
        m.close()
    print(f"The disc should have turned {deg * args.n} deg in total.")
    print("Went too far?  calibrate", args.motor, "--set <SMALLER number>")
    print("Not far enough? calibrate", args.motor, "--set <BIGGER number>   (current value: data/calibration.json)")


# ----------------------------------------------------------------- piezo
def t_piezo(args):
    pz = open_piezo()
    try:
        base = pz.baseline(0.5)
        print(f"Idle level: {base:.3f} V  (should be 1.5-1.8 V; 0 or 3.3 V = wiring problem)")
        print(f"Watching {args.seconds:g} s. Tap the sensor or drop a dummy pill. Ctrl+C to stop.")
        end = time.monotonic() + args.seconds
        last = 0.0
        while time.monotonic() < end:
            d = pz.volts() - base
            now = time.monotonic()
            if abs(d) > args.threshold and now - last > 0.3:
                last = now
                print(f"  HIT  {d:+.3f} V  {'#' * min(40, int(abs(d) * 40))}")
    except KeyboardInterrupt:
        pass
    finally:
        pz.close()


def t_piezo_calibrate(args):
    from app.hardware import make_motor, run_motor, save_calibration
    pz = open_piezo()
    try:
        base = pz.baseline(0.5)
        print(f"Idle level {base:.3f} V.")
        if not 1.2 < base < 2.1:
            sys.exit("Idle level should be about 1.65 V. Fix the sensor board first (guide step 6).")
        quiet = pz.peak(2.0, base)
        print(f"1/3  Background noise: {quiet:.3f} V")

        print("2/3  Motor shake. Compartments must be EMPTY. Each motor turns briefly...")
        input("     Press Enter to start. ")
        shake = quiet
        for name in ("left", "centre", "right"):
            from app.piezo import Recorder
            rec = Recorder(pz)
            rec.start()
            m = make_motor(pill_for(name))
            try:
                run_motor(m, 0.6)
            finally:
                m.close()
            time.sleep(0.3)
            top = rec.stop()
            shake = max(shake, top)
            print(f"     {name:6s} shake: {top:.3f} V")
            time.sleep(0.3)

        print(f"3/3  Pill drops. Drop one dummy pill into the bowl, the way it falls from the chute, {args.drops} times.")
        hits = []
        for k in range(args.drops):
            input(f"     Drop {k + 1}/{args.drops}: press Enter, then drop the pill within 3 seconds. ")
            top = pz.peak(3.0, base)
            hits.append(top)
            print(f"     drop peak: {top:.3f} V")
    except KeyboardInterrupt:
        sys.exit("\nCancelled, nothing saved.")
    finally:
        pz.close()

    weakest = min(hits)
    print(f"\nLoudest motor/background: {shake:.3f} V   weakest pill drop: {weakest:.3f} V")
    if weakest <= shake * 1.3:
        print("Can't reliably tell a pill from motor shake. Fixes: mount the film so the pill lands on it,")
        print("cushion the bowl from the frame (foam/rubber), or raise the amplifier gain (R5).")
        if input("Save anyway? (y/N) ").strip().lower() != "y":
            sys.exit("Nothing saved.")
    threshold = round((shake + weakest) / 2, 3)
    save_calibration("piezo", {"threshold": threshold, "shake": round(shake, 3), "weakest_drop": round(weakest, 3)})
    print(f"Saved drop threshold {threshold:.3f} V. Next: python3 tools/hw_test.py dispense left")


def t_dispense(args):
    from app.hardware import DispenseError, GpioDriver
    p = pill_for(args.motor)
    drv = GpioDriver()
    try:
        if drv.piezo is None:
            print("Note: drop sensor not active (not calibrated or not found): the pill isn't checked.")
        ok = drv.dispense_one(p)
        print("PILL DETECTED" if ok else "NO PILL DETECTED (empty compartment, jam, or threshold too high)")
    except DispenseError as e:
        print("ERROR:", e)
    finally:
        drv.close()


# ---------------------------------------------------------------- extras
def t_speaker(args):
    from app.hardware import make_speaker, play
    if config.SPEAKER_PIN is None:
        sys.exit("No speaker fitted (SPEAKER_PIN is None in config.py).")
    s = make_speaker()
    try:
        for pattern in ("test", "dose", "reminder", "error", "alarm"):
            print("pattern:", pattern)
            play(s, pattern)
            time.sleep(0.6)
    finally:
        s.close()


def t_button(args):
    from gpiozero import Button
    if config.BUTTON_PIN is None:
        sys.exit("No button fitted (BUTTON_PIN is None in config.py).")
    b = Button(config.BUTTON_PIN, pull_up=True, bounce_time=0.05)
    count = [0]

    def pressed():
        count[0] += 1
        print(f"  pressed ({count[0]})")
    b.when_pressed = pressed
    print(f"Press the button (GPIO{config.BUTTON_PIN}) for {args.seconds:g} s.")
    try:
        time.sleep(args.seconds)
    except KeyboardInterrupt:
        pass
    finally:
        b.close()


class Lcd:
    """Minimal HD44780 16x2 driver, 4-bit mode, write-only (RW tied to GND)."""

    def __init__(self, pins):
        from gpiozero import DigitalOutputDevice
        self.p = {k: DigitalOutputDevice(v) for k, v in pins.items()}
        time.sleep(0.05)
        for nib in (0x3, 0x3, 0x3, 0x2):
            self._nibble(nib)
            time.sleep(0.005)
        for cmd in (0x28, 0x0C, 0x06):
            self._byte(cmd, 0)
        self._byte(0x01, 0)
        time.sleep(0.002)

    def _nibble(self, n):
        for i, k in enumerate(("d4", "d5", "d6", "d7")):
            self.p[k].value = (n >> i) & 1
        self.p["e"].on()
        time.sleep(0.000001)
        self.p["e"].off()
        time.sleep(0.0001)

    def _byte(self, b, rs):
        self.p["rs"].value = rs
        self._nibble(b >> 4)
        self._nibble(b & 0x0F)

    def write(self, line, text):
        self._byte(0x80 | (0x40 if line else 0x00), 0)
        for ch in text[:16].ljust(16):
            self._byte(ord(ch) if ord(ch) < 128 else ord("?"), 1)

    def close(self):
        for d in self.p.values():
            d.close()


def t_lcd(args):
    lcd = Lcd(config.LCD_PINS)
    try:
        lcd.write(0, "Pill dispenser")
        lcd.write(1, time.strftime("LCD OK  %H:%M:%S"))
        print("The LCD should show 'Pill dispenser' / 'LCD OK'. Blank: turn the contrast pot.")
        time.sleep(args.seconds)
    finally:
        lcd.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="test", required=True)
    s = sub.add_parser("motor")
    s.add_argument("name")
    s.add_argument("-s", "--seconds", type=float, default=2.0)
    s.add_argument("-r", "--reverse", action="store_true")
    s = sub.add_parser("motors")
    s.add_argument("-s", "--seconds", type=float, default=1.0)
    s.add_argument("-r", "--reverse", action="store_true")
    s = sub.add_parser("calibrate")
    s.add_argument("motor")
    s.add_argument("-s", "--seconds", type=float, default=3.0, help="test run length (default 3)")
    s.add_argument("--set", type=float, help="skip the test and save this many seconds per turn")
    s = sub.add_parser("step")
    s.add_argument("motor")
    s.add_argument("-n", type=int, default=4, help="number of moves (default 4)")
    s = sub.add_parser("piezo")
    s.add_argument("-s", "--seconds", type=float, default=30.0)
    s.add_argument("-t", "--threshold", type=float, default=0.1)
    s = sub.add_parser("piezo-calibrate")
    s.add_argument("--drops", type=int, default=5)
    s = sub.add_parser("dispense")
    s.add_argument("motor")
    sub.add_parser("speaker")
    for name, default in (("button", 20.0), ("lcd", 10.0)):
        sub.add_parser(name).add_argument("-s", "--seconds", type=float, default=default)
    args = ap.parse_args(argv)
    if args.test not in ("piezo",):
        need_gpiozero()
    {"motor": t_motor, "motors": t_motors, "calibrate": t_calibrate, "step": t_step,
     "piezo": t_piezo, "piezo-calibrate": t_piezo_calibrate, "dispense": t_dispense,
     "speaker": t_speaker, "button": t_button, "lcd": t_lcd}[args.test](args)


if __name__ == "__main__":
    main()
