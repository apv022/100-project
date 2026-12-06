#!/usr/bin/env python3
"""Test each hardware part as you wire it. Pins come from config.py.
Full wiring steps: docs/hardware-guide.md

Stop the app first (it may own the pins):  sudo systemctl stop pill-dispenser

  python3 tools/hw_test.py motor left          spin one motor (left / centre / right); -r reverses
  python3 tools/hw_test.py motors              spin all three, one after another
  python3 tools/hw_test.py show                every motor's angle + speed
  python3 tools/hw_test.py calibrate left      measure how fast a disc turns (or: all)
  python3 tools/hw_test.py calibrate left --set 1.33 --degrees 360   set them directly
  python3 tools/hw_test.py tune left           move, say short/far, repeat until it lands (or: all)
  python3 tools/hw_test.py step all -n 3       real dispense moves to check
  python3 tools/hw_test.py piezo               live view of the drop sensor; tap it / drop pills
  python3 tools/hw_test.py piezo-calibrate     learn motor shake vs pill drops (saves a threshold)
  python3 tools/hw_test.py dispense left       one full real dispense with the drop check
  python3 tools/hw_test.py pickup-calibrate    amplifier wiring only: learn "still" vs "picked up"; --set 0.25 sets it
  python3 tools/hw_test.py pickup              watch for pickups exactly the way the app does

  python3 tools/hw_test.py lcd-scan            find the LCD's I2C backpack (address 27 or 3F)
  python3 tools/hw_test.py lcd-pins            LCD without backpack: wiring check, one signal at a time, with the Fluke
  python3 tools/hw_test.py lcd                 LCD text, pattern and clock test

  python3 tools/hw_test.py speaker             buzzer: plays every beep pattern
  python3 tools/hw_test.py led                 red "low on pills" LED: blinks 5 times

Optional extra (not in the current build): button.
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


DIGITAL = config.PIEZO_INPUT != "ads1015"


def open_piezo():
    from app.piezo import PiezoError, open_sensor
    try:
        return open_sensor()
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


def motors_for(name):
    """"all" -> left, centre, right; otherwise just that motor."""
    if name.lower() == "all":
        return ["left", "centre", "right"]
    pill_for(name)
    return [name.lower()]


def one_move(name):
    """Do one real dispense move with the saved calibration. Returns seconds, or exits if not calibrated."""
    from app.hardware import DispenseError, make_motor, move_seconds, run_motor
    p = pill_for(name)
    try:
        secs = move_seconds(p)
    except DispenseError as e:
        sys.exit(str(e))
    m = make_motor(p)
    try:
        run_motor(m, secs)
    finally:
        m.close()
    return secs


def describe(name):
    from app.hardware import motor_cal
    c = motor_cal(pill_for(name))
    spr = c["seconds_per_rev"]
    move = f"{spr * c['degrees'] / 360:.3f} s per move" if spr else "NOT CALIBRATED"
    speed = f"{spr:.3f} s per turn" if spr else "speed unknown"
    return f"{name:6s}: {c['degrees']:g} deg per move, {speed}, {move}"


def t_show(args):
    for name in ("left", "centre", "right"):
        print(describe(name))
    print("Saved in data/calibration.json.")


def t_calibrate(args):
    """Set angle and/or speed directly, or measure the speed with a timed run."""
    from app.hardware import make_motor, run_motor, save_motor_cal
    for name in motors_for(args.motor):
        p = pill_for(name)
        if args.degrees is not None or args.set is not None:
            if args.degrees is not None and not 1 <= args.degrees <= 1080:
                sys.exit("--degrees must be between 1 and 1080")
            if args.set is not None and not 0.05 <= args.set <= 30:
                sys.exit("--set must be between 0.05 and 30 seconds per turn")
            save_motor_cal(p["id"], seconds_per_rev=args.set, degrees=args.degrees)
            print("Saved:", describe(name))
            continue
        print(f"\n== {name.upper()} ==  Draw a line on the disc edge and note where it points.")
        input(f"Press Enter to run the {name} motor for {args.seconds:g} seconds... ")
        m = make_motor(p)
        try:
            run_motor(m, args.seconds)
        finally:
            m.close()
        revs = float(input("How many turns did it make? (e.g. 1.5): ").strip())
        if revs <= 0:
            sys.exit("Must be more than 0.")
        save_motor_cal(p["id"], seconds_per_rev=args.seconds / revs)
        print("Saved:", describe(name))
    print("\nFine-tune so each move lands exactly:  python3 tools/hw_test.py tune", args.motor)


def t_tune(args):
    """Do one move, ask how it landed, nudge the speed, repeat until it's right."""
    from app.hardware import motor_cal, save_motor_cal
    for name in motors_for(args.motor):
        p = pill_for(name)
        nudge = args.nudge / 100
        last = None
        print(f"\n== {name.upper()} ==  Mark where the disc is now. Each round does one move "
              f"({motor_cal(p)['degrees']:g} deg).")
        while True:
            input("Press Enter to move... ")
            one_move(name)
            ans = input("Where did it stop?  [Enter] = perfect   s = short of the mark   "
                        "f = too far   q = quit: ").strip().lower()
            if ans in ("", "q"):
                break
            if ans not in ("s", "f"):
                print("Type s, f, q or just Enter.")
                continue
            if last and ans != last:
                nudge /= 2               # overshot the right value: smaller steps now
            last = ans
            spr = motor_cal(p)["seconds_per_rev"]
            spr *= (1 + nudge) if ans == "s" else (1 - nudge)
            save_motor_cal(p["id"], seconds_per_rev=spr)
            print(f"  -> {'longer' if ans == 's' else 'shorter'} by {nudge * 100:.1f}%. "
                  f"Put the disc back on the mark (by hand is fine), then go again.")
        print("Saved:", describe(name))


def t_step(args):
    for name in motors_for(args.motor):
        print(f"\n{describe(name)}")
        for k in range(args.n):
            secs = one_move(name)
            print(f"  move {k + 1}/{args.n} done ({secs:.3f} s)")
            time.sleep(1.0)
        from app.hardware import motor_cal
        deg = motor_cal(pill_for(name))["degrees"]
        if deg % 360 == 0:
            print(f"  The {name} disc should land back on its mark after every move.")
        else:
            print(f"  The {name} disc should have turned {deg * args.n:g} deg in total.")
    print("Off? Run:  python3 tools/hw_test.py tune <motor>")


# ----------------------------------------------------------------- piezo
def t_piezo(args):
    pz = open_piezo()
    if DIGITAL:
        return _piezo_pulses(pz, args.seconds)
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


def _piezo_pulses(pz, seconds):
    """Live view for the gpio-wired piezo: each knock is a burst of pulses."""
    print(f"Piezo on GPIO{config.PIEZO_PIN}. Pin is {'HIGH (check wiring: should idle LOW)' if pz.dev.value else 'LOW (good)'}.")
    print(f"Watching {seconds:g} s. Tap the film or drop a dummy pill. Ctrl+C to stop.")
    try:
        end = time.monotonic() + seconds
        last = pz.pulses()
        while time.monotonic() < end:
            time.sleep(0.3)
            n = pz.pulses()
            if n != last:
                print(f"  HIT  {n - last:3d} pulses  {'#' * min(40, n - last)}")
                last = n
    except KeyboardInterrupt:
        pass
    finally:
        pz.close()


def _count(pz, seconds):
    start = pz.pulses()
    time.sleep(seconds)
    return pz.pulses() - start


def _piezo_calibrate_pulses(pz, args):
    from app.hardware import make_motor, run_motor, save_calibration
    try:
        quiet = _count(pz, 2.0)
        print(f"1/3  Background: {quiet} pulses in 2 s")
        print("2/3  Motor shake. Compartments must be EMPTY. Each motor turns briefly...")
        input("     Press Enter to start. ")
        shake = quiet
        for name in ("left", "centre", "right"):
            m = make_motor(pill_for(name))
            start = pz.pulses()
            try:
                run_motor(m, 0.6)
            finally:
                m.close()
            time.sleep(0.3)
            n = pz.pulses() - start
            shake = max(shake, n)
            print(f"     {name:6s} shake: {n} pulses")
        print(f"3/3  Pill drops. Drop one dummy pill into the bowl, the way it falls from the chute, {args.drops} times.")
        hits = []
        for k in range(args.drops):
            input(f"     Drop {k + 1}/{args.drops}: press Enter, then drop the pill within 3 seconds. ")
            n = _count(pz, 3.0)
            hits.append(n)
            print(f"     drop: {n} pulses")
    except KeyboardInterrupt:
        sys.exit("\nCancelled, nothing saved.")
    finally:
        pz.close()
    weakest = min(hits)
    print(f"\nMost motor/background pulses: {shake}   fewest from a pill drop: {weakest}")
    if weakest == 0:
        print("A drop made no pulses: the sensor isn't sensitive enough. Use a bigger resistor across")
        print("the film (e.g. 2.2 MOhm instead of 1 MOhm), or make pills land right on the film.")
    elif weakest <= shake:
        print("Motor shake makes as many pulses as a pill. Fixes: cushion the bowl from the frame")
        print("(foam/rubber), tape the film's wires down, or a smaller resistor across the film (470 kOhm).")
    if weakest <= shake:
        if input("Save anyway? (y/N) ").strip().lower() != "y":
            sys.exit("Nothing saved.")
    need = max(1, min(weakest, shake + 1))
    save_calibration("piezo", {"min_pulses": need, "shake": shake, "weakest_drop": weakest})
    print(f"Saved: a pill = {need}+ pulses. Next: python3 tools/hw_test.py dispense left")


def t_piezo_calibrate(args):
    from app.hardware import make_motor, run_motor, save_calibration
    pz = open_piezo()
    if DIGITAL:
        return _piezo_calibrate_pulses(pz, args)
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


def t_pickup_calibrate(args):
    from app.hardware import load_calibration, save_calibration
    if DIGITAL:
        sys.exit("Nothing to calibrate with the piezo wired straight to the Pi: the pin's logic level is the\n"
                 "threshold. Check it with: python3 tools/hw_test.py pickup\n"
                 "Too sensitive: smaller resistor across the film (470 kOhm). Missing pickups: bigger (2.2 MOhm).")
    if args.set is not None:
        save_calibration("pickup", {**load_calibration().get("pickup", {}), "threshold": round(args.set, 3)})
        sys.exit(f"Saved pickup threshold {args.set:.3f} V. Restart the app: sudo systemctl restart pill-dispenser")
    pz = open_piezo()
    try:
        base = pz.baseline(0.5)
        print(f"Idle level {base:.3f} V.")
        if not 1.2 < base < 2.1:
            sys.exit("Idle level should be about 1.65 V. Fix the sensor board first (guide step 6).")
        print("1/2  Put the cup in place with a dummy pill in it. Hands off, keep the table still.")
        input("     Press Enter, then wait 3 seconds. ")
        quiet = pz.peak(3.0, base)
        print(f"     Background noise: {quiet:.3f} V")
        print(f"2/2  Pick the cup up and put it back, like taking your pills, {args.lifts} times.")
        lifts = []
        for k in range(args.lifts):
            input(f"     Pickup {k + 1}/{args.lifts}: press Enter, then pick the cup up within 3 seconds. ")
            top = pz.peak(4.0, base)
            lifts.append(top)
            print(f"     pickup peak: {top:.3f} V")
            input("     Put the cup back, let it settle, then press Enter. ")
    except KeyboardInterrupt:
        sys.exit("\nCancelled, nothing saved.")
    finally:
        pz.close()
    weakest = min(lifts)
    print(f"\nBackground: {quiet:.3f} V   weakest pickup: {weakest:.3f} V")
    if weakest <= quiet * 1.5:
        print("Can't reliably tell a pickup from background noise. Fixes: make the cup sit directly on the")
        print("film or its plate, stop the bowl rattling, keep the film's wires taped down.")
        if input("Save anyway? (y/N) ").strip().lower() != "y":
            sys.exit("Nothing saved.")
    # A bit below halfway: the app needs several samples over it, not just the peak.
    threshold = round(quiet + (weakest - quiet) * 0.4, 3)
    save_calibration("pickup", {"threshold": threshold, "quiet": round(quiet, 3), "weakest_pickup": round(weakest, 3)})
    print(f"Saved pickup threshold {threshold:.3f} V. Check it: python3 tools/hw_test.py pickup")


def t_pickup(args):
    from app.hardware import load_calibration
    from app.piezo import PickupWatcher
    cal = {"threshold": None} if DIGITAL else load_calibration().get("pickup")
    if not cal:
        sys.exit("Not calibrated yet: python3 tools/hw_test.py pickup-calibrate")
    pz = open_piezo()
    w = PickupWatcher(pz, cal["threshold"] or pz.THRESHOLD)
    what = f"Piezo on GPIO{config.PIEZO_PIN}" if DIGITAL else f"Threshold {cal['threshold']:.3f} V"
    print(f"{what}. Watching {args.seconds:g} s: pick up the cup, tap the table, "
          "drop a pill, and see which ones count. Ctrl+C to stop.")
    try:
        w.arm(True)
        end = time.monotonic() + args.seconds
        while time.monotonic() < end:
            if w.take():
                print("  PICKUP DETECTED")
                w.hold()
                w.release()      # deaf for PICKUP_SETTLE seconds, like after a dispense
                time.sleep(config.PICKUP_SETTLE)
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        w.close()
        pz.close()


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
def t_led(args):
    if config.LOW_LED_PIN is None:
        sys.exit("No LED fitted (LOW_LED_PIN is None in config.py).")
    from gpiozero import LED
    led = LED(config.LOW_LED_PIN)
    print(f"Blinking the LED on GPIO{config.LOW_LED_PIN} 5 times...")
    try:
        for _ in range(5):
            led.on()
            time.sleep(0.4)
            led.off()
            time.sleep(0.4)
    finally:
        led.close()
    print("Didn't light? Long leg (+) to the pin side, short leg to the 330 ohm resistor and GND. Try flipping it.")


def speaker_sweep():
    """Play the buzzer as a PASSIVE one at several pitches, to find the loudest."""
    from gpiozero import PWMOutputDevice
    freqs = [1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000]
    print("Playing tones (as a passive buzzer). Note which number is LOUDEST.")
    s = PWMOutputDevice(config.SPEAKER_PIN, active_high=not config.SPEAKER_ACTIVE_LOW, frequency=1000, initial_value=0)
    try:
        for f in freqs:
            s.frequency = f
            print(f"  {f} Hz")
            s.value = 0.5
            time.sleep(0.7)
            s.value = 0
            time.sleep(0.4)
    finally:
        s.close()
    print("Much louder than before? It's a passive buzzer. Make it permanent (use your loudest number):\n"
          '  echo "PILL_SPEAKER_KIND=passive" >> data/pill.env\n'
          '  echo "PILL_SPEAKER_FREQ=2500" >> data/pill.env\n'
          "then test again: python3 tools/hw_test.py speaker   (and restart the app)\n"
          "All about as faint? It's an active buzzer on 3.3 V: see guide step 13, 'Too quiet'.")


def t_speaker(args):
    from app.hardware import make_speaker, play
    if config.SPEAKER_PIN is None:
        sys.exit("No speaker fitted (SPEAKER_PIN is None in config.py).")
    if args.sweep:
        return speaker_sweep()
    s = make_speaker()
    print(f"Buzzer on GPIO{config.SPEAKER_PIN} ({config.SPEAKER_KIND}). It should be QUIET now.")
    try:
        for pattern in ("test", "dose", "reminder", "error", "alarm"):
            print("pattern:", pattern)
            play(s, pattern)
            time.sleep(0.6)
        print("Beeped each time and quiet in between: done. Buzzes nonstop: I/O wire on the wrong pin,\n"
              "or VCC on 5 V instead of 3.3 V. Only clicks or very faint: it's probably a passive one, try:\n"
              "  python3 tools/hw_test.py speaker --sweep")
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


LCD_PIN_NUMBERS = {"rs": 4, "e": 6, "d4": 11, "d5": 12, "d6": 13, "d7": 14}   # LCD's own pin numbers


def t_lcd(args):
    from app.lcd import LcdError, open_lcd
    try:
        lcd = open_lcd()
    except LcdError as e:
        sys.exit(f"LCD problem: {e}")
    if config.LCD_TYPE != "gpio":
        print(f"LCD found at I2C address 0x{lcd.addr:02X}.")
    try:
        lcd.write(0, "Pill dispenser")
        lcd.write(1, "LCD OK")
        print("The LCD should show:  'Pill dispenser' / 'LCD OK'")
        input("Press Enter for the pattern test. ")
        lcd.write(0, "0123456789ABCDEF")
        lcd.write(1, "abcdefghijklmnop")
        print("Now it should show:   '0123456789ABCDEF' / 'abcdefghijklmnop'")
        if config.LCD_TYPE == "gpio":
            print("Wrong or jumbled letters: two data wires are swapped -> run: python3 tools/hw_test.py lcd-pins")
        else:
            print("Nothing visible: turn the blue knob on the back with a small screwdriver.")
        end = time.monotonic() + args.seconds
        while time.monotonic() < end:
            lcd.write(1, time.strftime("Clock  %H:%M:%S"))
            time.sleep(1)
        print("Line 2 should have counted up the clock every second.")
    except KeyboardInterrupt:
        pass
    finally:
        lcd.close()


def t_lcd_scan(args):
    """List every I2C device on the LCD's bus (the LCD backpack is usually 27 or 3F)."""
    from app.lcd import I2C_ADDRESSES
    from app.piezo import PiezoError, _smbus
    try:
        bus = _smbus()(config.LCD_I2C_BUS)
    except PiezoError as e:
        sys.exit(str(e))
    except Exception as e:
        sys.exit(f"I2C bus {config.LCD_I2C_BUS} not available ({e}). Check the I2C line in "
                 "/boot/firmware/config.txt (guide step 12), then reboot.")
    print(f"Scanning I2C bus {config.LCD_I2C_BUS}...")
    found = []
    for a in range(0x03, 0x78):
        try:
            bus.read_byte(a)
            found.append(a)
        except OSError:
            pass
    bus.close()
    if not found:
        sys.exit("Nothing on the I2C bus. Check: GND, VCC on the 5V rail, SDA and SCL on the right pins "
                 "(often swapped).")
    for a in found:
        print(f"  0x{a:02X}" + ("  <- LCD backpack" if a in I2C_ADDRESSES else ""))
    if not set(found) & set(I2C_ADDRESSES):
        print(f"Not at 0x27 or 0x3F: put LCD_I2C_ADDR = 0x{found[0]:02X} in config.py")
    else:
        print("Found the LCD. Next: python3 tools/hw_test.py lcd")


def t_lcd_pins(args):
    """Turn each LCD signal on one at a time so it can be checked with the Fluke."""
    from gpiozero import DigitalOutputDevice
    pins = {k: DigitalOutputDevice(v) for k, v in config.LCD_PINS.items()}
    print("Fluke on V, black probe on the GND rail. Red probe on the LCD pin named below.")
    print("It should read about 3.3 V. Then check a NEIGHBOURING LCD pin reads 0 V.\n")
    try:
        for name, gpio in config.LCD_PINS.items():
            for d in pins.values():
                d.off()
            pins[name].on()
            input(f"  {name.upper():3s} = LCD pin {LCD_PIN_NUMBERS[name]:2d} (from GPIO{gpio:<2d}) is ON. "
                  "Measure, then press Enter. ")
        print("\nAll 6 read 3.3 V on the right LCD pin: wiring is right. Now run: python3 tools/hw_test.py lcd")
    except KeyboardInterrupt:
        pass
    finally:
        for d in pins.values():
            d.close()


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
    s = sub.add_parser("calibrate", help="measure or set a motor's speed and angle")
    s.add_argument("motor", help="left, centre, right or all")
    s.add_argument("-s", "--seconds", type=float, default=2.0, help="test run length (default 2)")
    s.add_argument("--set", type=float, help="save this many seconds per full turn (skip the test run)")
    s.add_argument("--degrees", type=float, help="save how far one dispense turns the disc (default 360)")
    s = sub.add_parser("tune", help="fine-tune a motor until each move lands on the mark")
    s.add_argument("motor", help="left, centre, right or all")
    s.add_argument("--nudge", type=float, default=5.0, help="first correction size in %% (default 5)")
    s = sub.add_parser("step", help="do real dispense moves")
    s.add_argument("motor", help="left, centre, right or all")
    s.add_argument("-n", type=int, default=3, help="number of moves (default 3)")
    sub.add_parser("show", help="print every motor's calibration")
    s = sub.add_parser("piezo")
    s.add_argument("-s", "--seconds", type=float, default=30.0)
    s.add_argument("-t", "--threshold", type=float, default=0.1)
    s = sub.add_parser("piezo-calibrate")
    s.add_argument("--drops", type=int, default=5)
    s = sub.add_parser("dispense")
    s.add_argument("motor")
    s = sub.add_parser("pickup-calibrate")
    s.add_argument("--lifts", type=int, default=3)
    s.add_argument("--set", type=float, help="save this threshold in volts (higher = less sensitive)")
    sub.add_parser("pickup").add_argument("-s", "--seconds", type=float, default=60.0)
    sub.add_parser("speaker").add_argument("--sweep", action="store_true",
                                           help="try it as a passive buzzer at several pitches")
    sub.add_parser("led")
    for name, default in (("button", 20.0), ("lcd", 10.0)):
        sub.add_parser(name).add_argument("-s", "--seconds", type=float, default=default)
    sub.add_parser("lcd-pins")
    sub.add_parser("lcd-scan")
    args = ap.parse_args(argv)
    i2c_only = (not DIGITAL and args.test in ("piezo", "pickup", "pickup-calibrate")) or args.test == "lcd-scan" \
        or (args.test == "lcd" and config.LCD_TYPE != "gpio")
    if args.test != "show" and not i2c_only:
        need_gpiozero()
    {"motor": t_motor, "motors": t_motors, "calibrate": t_calibrate, "step": t_step,
     "tune": t_tune, "show": t_show,
     "piezo": t_piezo, "piezo-calibrate": t_piezo_calibrate, "dispense": t_dispense,
     "pickup-calibrate": t_pickup_calibrate, "pickup": t_pickup,
     "speaker": t_speaker, "led": t_led, "button": t_button, "lcd": t_lcd, "lcd-pins": t_lcd_pins, "lcd-scan": t_lcd_scan}[args.test](args)


def friendly_main():
    """Turn the common "pin already in use" crash into a clear next step."""
    try:
        main()
    except Exception as e:
        text = f"{type(e).__name__}: {e}"
        if "busy" in text.lower() or "in use" in text.lower():
            sys.exit(
                "\nA GPIO pin is already in use by another program (" + str(e) + ").\n"
                "Usually that's the app. Stop it, then run this test again:\n"
                "  sudo systemctl stop pill-dispenser\n"
                "Still busy on GPIO4? 1-Wire is on: sudo raspi-config > Interface Options > 1-Wire > No, then reboot.\n"
                "Still busy on GPIO7/8/9? SPI is on: sudo raspi-config > Interface Options > SPI > No, then reboot.")
        raise


if __name__ == "__main__":
    friendly_main()
