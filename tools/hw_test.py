#!/usr/bin/env python3
"""Test each hardware part on its own. Pins come from config.py.

Stop the app first (it may own the pins):  sudo systemctl stop pill-dispenser

  python3 tools/hw_test.py motors             spin left, centre, right one after another
  python3 tools/hw_test.py calibrate left     measure how fast a disc turns (saves it)
  python3 tools/hw_test.py step left [-n 5]   do real dispense moves (uses calibration)
  python3 tools/hw_test.py speaker            beep patterns
  python3 tools/hw_test.py button             print presses of the red button
  python3 tools/hw_test.py lcd                write two lines on the LCD
  python3 tools/hw_test.py keypad             print keys as you press them
  python3 tools/hw_test.py piezo              watch the drop sensor; tap it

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


# ------------------------------------------------------------------ motors
def t_motors(args):
    from app.hardware import make_motor, run_motor
    for name in ("left", "centre", "right"):
        p = pill_for(name)
        print(f"{name:6s} (GPIO {p['hw']['motor_ia']}/{p['hw']['motor_ib']}): spinning {args.seconds:g} s")
        m = make_motor(p)
        try:
            run_motor(m, args.seconds, reverse=args.reverse)
        finally:
            m.close()
        time.sleep(0.5)          # one motor at a time, with a pause
    print("Done. Each motor should have turned in turn.")


def t_calibrate(args):
    from app.hardware import make_motor, run_motor, save_calibration
    p = pill_for(args.motor)
    if args.set:
        save_calibration(p["id"], args.set)
        print(f"Saved: {args.motor} = {args.set:g} s per revolution.")
        return
    print(f"Calibrating {args.motor}. Put a tape/marker mark on the disc edge and note where it points.")
    input("Press Enter to run the motor for %g seconds... " % args.seconds)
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
    print(f"Saved: {spr:.3f} s per revolution. One dispense ({deg} deg) = {spr * deg / 360:.3f} s.")
    print("Check it with:  python3 tools/hw_test.py step %s -n 4" % args.motor)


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
    print(f"After {args.n} moves the disc should have turned {deg * args.n} deg.")
    print(f"Turned too far? Save a SMALLER number:  python3 tools/hw_test.py calibrate {args.motor} --set <s/rev>")
    print("Not far enough? Save a BIGGER number. Current value is in data/calibration.json.")


# --------------------------------------------------------------- speaker
def t_speaker(args):
    from app.hardware import make_speaker, play
    if config.SPEAKER_PIN is None:
        sys.exit("SPEAKER_PIN is None in config.py")
    s = make_speaker()
    try:
        for pattern in ("test", "dose", "reminder", "error", "alarm"):
            print("pattern:", pattern)
            play(s, pattern)
            time.sleep(0.6)
    finally:
        s.close()
    print("Heard nothing? Check + to GPIO%d, - to GND." % config.SPEAKER_PIN)


# ---------------------------------------------------------------- button
def t_button(args):
    from gpiozero import Button
    b = Button(config.BUTTON_PIN, pull_up=True, bounce_time=0.05)
    print(f"Press the red button (GPIO{config.BUTTON_PIN}). Ctrl+C to stop. Testing {args.seconds:g} s.")
    count = [0]

    def pressed():
        count[0] += 1
        print(f"  pressed ({count[0]})")
    b.when_pressed = pressed
    b.when_released = lambda: print("  released")
    try:
        time.sleep(args.seconds)
    except KeyboardInterrupt:
        pass
    finally:
        b.close()
    print(f"{count[0]} press(es). One press should count once.")


# ------------------------------------------------------------------- LCD
class Lcd:
    """Minimal HD44780 16x2 driver, 4-bit mode, write-only (RW tied to GND)."""

    def __init__(self, pins):
        from gpiozero import DigitalOutputDevice
        self.p = {k: DigitalOutputDevice(v) for k, v in pins.items()}
        time.sleep(0.05)
        for nib in (0x3, 0x3, 0x3, 0x2):       # reset into 4-bit mode
            self._nibble(nib)
            time.sleep(0.005)
        for cmd in (0x28, 0x0C, 0x06):          # 2 lines, display on, cursor moves right
            self.command(cmd)
        self.clear()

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

    def command(self, c):
        self._byte(c, 0)

    def clear(self):
        self.command(0x01)
        time.sleep(0.002)

    def write(self, line, text):
        self.command(0x80 | (0x40 if line else 0x00))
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
        print("The LCD should show 'Pill dispenser' and 'LCD OK' + the time.")
        print("Blank or solid blocks: turn the contrast pot slowly. Garbage: check D4-D7 order.")
        time.sleep(args.seconds)
    finally:
        lcd.close()


# ---------------------------------------------------------------- keypad
def t_keypad(args):
    from gpiozero import Device
    Device.ensure_pin_factory()
    f = Device.pin_factory
    rows = [f.pin(n) for n in config.KEYPAD_ROWS]
    cols = [(i, f.pin(n)) for i, n in enumerate(config.KEYPAD_COLS) if n is not None]
    for r in rows:                      # idle rows: inputs (high impedance)
        r.function = "input"
        r.pull = "floating"
    for _, c in cols:
        c.function = "input"
        c.pull = "up"
    usable = "".join(config.KEYPAD_KEYS[r][c] for r in range(4) for c, _ in cols)
    print(f"Press keys (readable: {usable}). Ctrl+C to stop. Testing {args.seconds:g} s.")
    held = set()
    end = time.monotonic() + args.seconds
    try:
        while time.monotonic() < end:
            now = set()
            for ri, r in enumerate(rows):
                r.function = "output"   # drive one row low at a time
                r.state = 0
                time.sleep(0.0005)
                for ci, c in cols:
                    if not c.state:
                        now.add(config.KEYPAD_KEYS[ri][ci])
                r.function = "input"
            if len(now) > 1:
                print("  (several keys at once: ignored)", "".join(sorted(now)))
            else:
                for k in now - held:
                    print("  key:", k)
            held = now
            time.sleep(0.03)            # also debounces
    except KeyboardInterrupt:
        pass
    finally:
        for p in rows + [c for _, c in cols]:
            p.close()


# ----------------------------------------------------------------- piezo
def t_piezo(args):
    try:
        from smbus2 import SMBus
    except ImportError:
        try:
            from smbus import SMBus
        except ImportError:
            sys.exit("I2C library missing:\n  sudo apt install -y python3-smbus2\n"
                     "and enable I2C:  sudo raspi-config > Interface Options > I2C")
    addr = config.ADS1015_ADDR
    try:
        bus = SMBus(1)
        # continuous mode, A0 vs GND, +/-4.096 V range, 3300 samples/s, comparator off
        bus.write_i2c_block_data(addr, 0x01, [0x42, 0xE3])
    except OSError as e:
        sys.exit(f"No ADS1015 at 0x{addr:02x} on I2C bus 1 ({e}). "
                 "Check wiring and run: i2cdetect -y 1")

    def volts():
        hi, lo = bus.read_i2c_block_data(addr, 0x00, 2)
        raw = ((hi << 8) | lo) >> 4
        if raw > 2047:
            raw -= 4096
        return raw * 0.002            # 2 mV per step at +/-4.096 V

    time.sleep(0.05)
    base = sum(volts() for _ in range(200)) / 200
    print(f"Idle level: {base:.3f} V (expected about 1.65 V). Tap the sensor / drop a dummy pill.")
    print(f"Watching {args.seconds:g} s; reports jumps over {args.threshold:g} V. Ctrl+C to stop.")
    end = time.monotonic() + args.seconds
    last_hit = 0.0
    peak = 0.0
    try:
        while time.monotonic() < end:
            d = volts() - base
            peak = max(peak, abs(d))
            now = time.monotonic()
            if abs(d) > args.threshold and now - last_hit > 0.3:   # 0.3 s lockout against ringing
                last_hit = now
                print(f"  HIT  {d:+.3f} V")
    except KeyboardInterrupt:
        pass
    finally:
        bus.close()
    print(f"Biggest swing seen: {peak:.3f} V. Pick a threshold between motor-only noise and real drops.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="test", required=True)
    s = sub.add_parser("motors")
    s.add_argument("-s", "--seconds", type=float, default=1.0)
    s.add_argument("-r", "--reverse", action="store_true")
    s = sub.add_parser("calibrate")
    s.add_argument("motor")
    s.add_argument("-s", "--seconds", type=float, default=3.0, help="test run length (default 3)")
    s.add_argument("--set", type=float, help="skip the test and save this many seconds per revolution")
    s = sub.add_parser("step")
    s.add_argument("motor")
    s.add_argument("-n", type=int, default=4, help="number of moves (default 4)")
    sub.add_parser("speaker")
    for name, default in (("button", 20.0), ("lcd", 10.0), ("keypad", 30.0)):
        sub.add_parser(name).add_argument("-s", "--seconds", type=float, default=default)
    s = sub.add_parser("piezo")
    s.add_argument("-s", "--seconds", type=float, default=30.0)
    s.add_argument("-t", "--threshold", type=float, default=0.15)
    args = ap.parse_args(argv)
    if args.test != "piezo":
        need_gpiozero()
    {"motors": t_motors, "calibrate": t_calibrate, "step": t_step, "speaker": t_speaker,
     "button": t_button, "lcd": t_lcd, "keypad": t_keypad, "piezo": t_piezo}[args.test](args)


if __name__ == "__main__":
    main()
