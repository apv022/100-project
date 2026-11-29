#!/usr/bin/env python3
"""Spin one DC motor through an H-bridge driver (L9110S, DRV8833, L298N...).

Each motor uses TWO Pi pins: the driver's A/B (IA/IB, IN1/IN2) inputs.

  python3 tools/motor_test.py left               # named motor (pins from the build guide)
  python3 tools/motor_test.py 17 27              # spin 2 s forward
  python3 tools/motor_test.py 17 27 --reverse    # other direction
  python3 tools/motor_test.py 17 27 -s 5 -p 0.6  # 5 s at 60% speed
  python3 tools/motor_test.py BOARD11 BOARD13    # physical pin numbers instead of GPIO numbers

Plain numbers are GPIO (BCM) numbers, e.g. 17 = GPIO17 = physical pin 11.
Ctrl+C stops the motor. Run with the system python3, not the app's venv.
"""
import argparse
import sys
import time

# Motor pins (BCM IA, IB) from docs/hardware-guide.md / build guide Ref 09.
NAMED = {"left": ("18", "26"), "centre": ("4", "7"), "center": ("4", "7"), "right": ("8", "9")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pin_a", help="left / centre / right, or the pin wired to the driver's IA input")
    ap.add_argument("pin_b", nargs="?", help="pin wired to the driver's IB input (omit with a motor name)")
    ap.add_argument("-s", "--seconds", type=float, default=2.0, help="how long to spin (default 2)")
    ap.add_argument("-p", "--speed", type=float, default=1.0, help="0.1 to 1.0 (default 1.0 = full)")
    ap.add_argument("-r", "--reverse", action="store_true", help="spin the other way")
    args = ap.parse_args(argv)

    if args.pin_b is None:
        if args.pin_a.lower() not in NAMED:
            ap.error("give a motor name (left, centre, right) or two pins")
        args.pin_a, args.pin_b = NAMED[args.pin_a.lower()]
    if not 0.1 <= args.speed <= 1.0:
        ap.error("--speed must be between 0.1 and 1.0")
    if not 0 < args.seconds <= 30:
        ap.error("--seconds must be between 0 and 30")

    try:
        from gpiozero import Motor
    except ImportError:
        sys.exit("gpiozero is missing. Install it with:\n  sudo apt install -y python3-gpiozero python3-lgpio")

    pin = lambda p: int(p) if p.isdigit() else p   # "17" -> 17, "BOARD11" stays text
    # Full speed = plain on/off (steady voltage, easy to check with a multimeter).
    motor = Motor(forward=pin(args.pin_a), backward=pin(args.pin_b), pwm=args.speed < 1.0)
    way = "reverse" if args.reverse else "forward"
    print(f"Spinning {way} at {int(args.speed * 100)}% for {args.seconds:g} s "
          f"(A={args.pin_a}, B={args.pin_b}). Ctrl+C to stop.")
    try:
        run = motor.backward if args.reverse else motor.forward
        run(args.speed) if args.speed < 1.0 else run()
        time.sleep(args.seconds)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        motor.stop()
        motor.close()
    print("Done.")


if __name__ == "__main__":
    main()
