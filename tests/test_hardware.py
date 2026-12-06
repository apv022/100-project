"""GpioDriver (motors, drop sensor, optional button) against gpiozero's mock pins."""
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta

os.environ["PILL_DRIVER"] = "sim"
import config  # noqa: E402

try:
    from gpiozero import Device
    from gpiozero.pins.mock import MockFactory, MockPWMPin
except ImportError:  # pragma: no cover
    Device = None


class FakePiezo:
    """Stands in for the ADS1015: idles at 1.65 V, jumps by `bump` volts while bumping."""

    def __init__(self, bump=0.0, fail=False):
        self.bump, self.fail, self.bumping = bump, fail, False

    def volts(self):
        if self.fail:
            raise OSError("I2C gone")
        return 1.65 + (self.bump if self.bumping else 0.0)

    def baseline(self, seconds=0.2):
        return 1.65

    def close(self):
        pass


@unittest.skipIf(Device is None, "gpiozero not installed")
class GpioDriverTest(unittest.TestCase):
    def setUp(self):
        config.DATA_DIR = tempfile.mkdtemp()
        config.MOTOR_SOFTSTART = 0.01
        config.DROP_WAIT = 0.05
        config.BUTTON_PIN = 14
        Device.pin_factory = MockFactory(pin_class=MockPWMPin)
        from app import hardware
        self.hw = hardware
        hardware.CAL_FILE = os.path.join(config.DATA_DIR, "calibration.json")
        self.drv = hardware.GpioDriver()          # no piezo calibration yet -> no drop check

    def tearDown(self):
        config.BUTTON_PIN = None
        self.drv.close()
        Device.pin_factory.reset()

    def test_needs_calibration(self):
        with self.assertRaises(self.hw.DispenseError):
            self.drv.dispense_one(config.PILLS[0])

    def test_timed_move_from_calibration(self):
        self.hw.save_motor_cal("pill1", 0.1)            # 360 deg -> 0.1 s
        t = time.monotonic()
        self.assertTrue(self.drv.dispense_one(config.PILLS[0]))
        self.assertAlmostEqual(time.monotonic() - t, 0.1, delta=0.05)
        self.assertFalse(self.drv.motors["pill1"].is_active)   # always stopped afterwards

    def test_per_motor_degrees(self):
        self.hw.save_motor_cal("pill1", 0.4, degrees=90)  # 90 deg -> 0.1 s
        self.assertAlmostEqual(self.hw.move_seconds(config.PILLS[0]), 0.1)
        self.hw.save_motor_cal("pill1", seconds_per_rev=0.8)   # keeps degrees
        self.assertAlmostEqual(self.hw.move_seconds(config.PILLS[0]), 0.2)
        self.assertEqual(self.hw.motor_cal(config.PILLS[1])["degrees"], 360)   # config default

    def test_safety_cap(self):
        self.hw.save_motor_cal("pill1", 1000)
        with self.assertRaises(self.hw.DispenseError):
            self.drv.dispense_one(config.PILLS[0])

    def _with_piezo(self, piezo, bump_during_move):
        self.hw.save_motor_cal("pill1", 0.4)
        self.drv.piezo, self.drv.threshold = piezo, 0.3
        real_run = self.hw.run_motor

        def run(motor, secs, reverse=False):
            piezo.bumping = bump_during_move
            real_run(motor, secs, reverse)
            piezo.bumping = False
        self.hw.run_motor = run
        try:
            return self.drv.dispense_one(config.PILLS[0])
        finally:
            self.hw.run_motor = real_run

    def test_drop_detected(self):
        self.assertTrue(self._with_piezo(FakePiezo(bump=0.6), True))

    def test_motor_shake_alone_is_not_a_pill(self):
        self.assertFalse(self._with_piezo(FakePiezo(bump=0.1), True))

    def test_sensor_failure_is_an_error(self):
        with self.assertRaises(self.hw.DispenseError):
            self._with_piezo(FakePiezo(fail=True), False)

    def test_pickup_marks_cup_empty_but_not_during_dispense(self):
        from app.piezo import PickupWatcher
        config.PICKUP_SETTLE, config.PICKUP_WINDOW, config.PICKUP_MIN_HITS = 0.1, 0.5, 3
        pz = FakePiezo(bump=0.5)
        self.drv.pickup.close()
        self.drv.pickup = PickupWatcher(pz, 0.2)
        self.hw.save_motor_cal("pill1", 0.4)
        self.assertTrue(self.drv.cup_sensor)
        self.drv.watch_cup(True)
        time.sleep(0.3)
        self.assertIsNone(self.drv.cup_state())            # sitting still

        real_run = self.hw.run_motor

        def run(motor, secs, reverse=False):               # motor shake + pill landing
            pz.bumping = True
            real_run(motor, secs, reverse)
            pz.bumping = False
        self.hw.run_motor = run
        try:
            self.drv.dispense_one(config.PILLS[0])
        finally:
            self.hw.run_motor = real_run
        time.sleep(0.3)
        self.assertIsNone(self.drv.cup_state())            # the dispense isn't a pickup

        pz.bumping = True                                  # someone lifts the cup
        time.sleep(0.3)
        pz.bumping = False
        self.assertEqual(self.drv.cup_state(), "empty")
        self.assertIsNone(self.drv.cup_state())            # reported once

        self.drv.watch_cup(False)                          # no doses waiting: deaf
        pz.bumping = True
        time.sleep(0.3)
        pz.bumping = False
        self.assertIsNone(self.drv.cup_state())

    def _knock(self, pulses):
        pin = Device.pin_factory.pin(config.PIEZO_PIN)
        for _ in range(pulses):
            pin.drive_high()
            pin.drive_low()
        time.sleep(0.05)

    def test_gpio_piezo_counts_pulses_for_drop_check(self):
        self.assertIsNotNone(self.drv.pickup)              # gpio wiring: pickup needs no calibration
        self.assertIsNone(self.drv.piezo)                  # drop check needs piezo-calibrate first
        self.drv.close()
        self.hw.save_calibration("piezo", {"min_pulses": 3})
        self.hw.save_motor_cal("pill1", 0.2)
        self.drv = self.hw.GpioDriver()
        self.assertEqual(self.drv.min_pulses, 3)
        real_run = self.hw.run_motor
        for pulses, expect in ((5, True), (1, False)):
            self.hw.run_motor = lambda m, secs, reverse=False, n=pulses: (real_run(m, secs), self._knock(n))
            try:
                self.assertEqual(self.drv.dispense_one(config.PILLS[0]), expect)
            finally:
                self.hw.run_motor = real_run

    def test_admin_tools_on_real_driver(self):
        """The admin panel's jobs: listen, jog, live calibration reload, test drop."""
        import threading
        self.hw.save_motor_cal("pill1", 0.2)
        knocks = threading.Timer(0.05, lambda: self._knock(4))
        knocks.start()
        r = self.drv.listen(0.3)
        self.assertEqual((r["unit"], r["value"]), ("pulses", 4))
        t = time.monotonic()
        self.drv.jog(config.PILLS[0], 90)                          # 90 deg of a 0.2 s turn
        self.assertLess(time.monotonic() - t, 0.2)
        self.assertIsNone(self.drv.piezo)
        self.assertIsNone(self.drv.test_drop(config.PILLS[0]))     # no drop check yet: just turns
        self.hw.save_calibration("piezo", {"min_pulses": 2})
        self.assertTrue(self.drv.reload_drop_check())              # no restart needed
        self.assertEqual(self.drv.min_pulses, 2)
        real_run = self.hw.run_motor
        self.hw.run_motor = lambda m, secs, reverse=False: (real_run(m, secs), self._knock(3))
        try:
            self.assertTrue(self.drv.test_drop(config.PILLS[0]))
        finally:
            self.hw.run_motor = real_run

    def test_gpio_piezo_pickup(self):
        from app.piezo import DigitalPiezo
        config.PICKUP_SETTLE, config.PICKUP_WINDOW, config.PICKUP_MIN_HITS = 0.0, 0.5, 3
        pz = self.drv._pz
        self.assertIsInstance(pz, DigitalPiezo)
        self.drv.watch_cup(True)
        time.sleep(0.1)
        self._knock(4)                                     # one knock: rings, but in one go
        time.sleep(0.2)
        self.assertIsNone(self.drv.cup_state())
        for _ in range(6):                                 # cup lifted: knocks spread over time
            self._knock(2)
            time.sleep(0.03)
        time.sleep(0.1)
        self.assertEqual(self.drv.cup_state(), "empty")

    def test_active_low_buzzer(self):
        self.assertEqual((config.SPEAKER_PIN, config.SPEAKER_KIND, config.SPEAKER_ACTIVE_LOW), (6, "active", True))
        pin = Device.pin_factory.pin(config.SPEAKER_PIN)
        self.assertEqual(pin.state, 1)                     # quiet = HIGH for the MH-FMD
        seen = []
        real_sleep = self.hw.time.sleep
        self.hw.time.sleep = lambda s: seen.append(pin.state)
        try:
            self.hw.play(self.drv.speaker, "test")
        finally:
            self.hw.time.sleep = real_sleep
        self.assertIn(0, seen)                             # LOW while beeping
        self.assertEqual(pin.state, 1)                     # quiet again afterwards

    def test_button_calls_handler(self):
        hits = []
        self.drv.on_button = lambda: hits.append(1)
        pin = Device.pin_factory.pin(config.BUTTON_PIN)
        pin.drive_low()
        time.sleep(0.1)
        pin.drive_high()
        time.sleep(0.05)
        self.assertEqual(hits, [1])


class DoseAlertTest(unittest.TestCase):
    def setUp(self):
        config.DATA_DIR = tempfile.mkdtemp()

    def test_take_oldest(self):
        from app import doses
        a = doses.create("pill1", 1, 1, now=datetime(2026, 1, 1, 8, 0))
        doses.create("pill2", 1, 1, now=datetime(2026, 1, 1, 9, 0))
        self.assertEqual(doses.take_oldest()["id"], a["id"])
        self.assertEqual(len(doses.pending()), 1)

    def test_alert_repeats_until_taken(self):
        from app import doses, notify
        t0 = datetime(2026, 1, 1, 8, 0)
        doses.create("pill1", 1, 1, now=t0)
        for minute in (21, 25, 31, 42):               # alarm at 20, then every 10 min
            doses.check(t0 + timedelta(minutes=minute))
        alarms = [n for n in notify.all_() if n["kind"] == "alarm"]
        self.assertEqual(len(alarms), 3)               # at 21, 31 and 42 (not 25)


if __name__ == "__main__":
    unittest.main()


class LcdTest(unittest.TestCase):
    """The LCD driver sends the right bytes, checked with fake pins."""

    def test_writes_text_in_4bit_nibbles(self):
        from app.lcd import GpioLcd as Lcd
        sent = []

        class Pin:
            def __init__(self, n):
                self.n, self.value = n, 0

            def on(self):
                if self.n == "e":   # latch: record RS + the 4 data bits on each E pulse
                    bits = sum(pins[k].value << i for i, k in enumerate(("d4", "d5", "d6", "d7")))
                    sent.append((pins["rs"].value, bits))

            def off(self):
                pass

            def close(self):
                pass
        pins = {}

        def device(gpio):
            name = {v: k for k, v in config.LCD_PINS.items()}[gpio]
            pins[name] = Pin(name)
            return pins[name]
        lcd = Lcd(device=device)
        self.assertEqual(sent[:4], [(0, 3), (0, 3), (0, 3), (0, 2)])   # 4-bit reset sequence
        sent.clear()
        lcd.write(1, "Hi")
        data = [(sent[i][1] << 4) | sent[i + 1][1] for i in range(0, len(sent), 2)]
        self.assertEqual(data[0], 0xC0)                                # line 2
        self.assertEqual(bytes(data[1:3]), b"Hi")
        self.assertEqual(len(data), 17)                                # padded to 16 chars
        self.assertTrue(all(rs == 1 for rs, _ in sent[2:]))

    def test_i2c_backpack(self):
        from app.lcd import I2cLcd

        class Bus:
            def __init__(self):
                self.out = []

            def read_byte(self, addr):
                if addr != 0x3F:
                    raise OSError("no answer")

            def write_byte(self, addr, v):
                self.out.append((addr, v))

            def close(self):
                pass
        bus = Bus()
        lcd = I2cLcd(bus=bus)
        self.assertEqual(lcd.addr, 0x3F)                    # found it
        self.assertTrue(all(v & 0x08 for _, v in bus.out))  # backlight stays on
        bus.out.clear()
        lcd.write(0, "A")
        latched = [v for _, v in bus.out if v & 0x04]       # E high = nibble read by the LCD
        data = [((latched[i] >> 4) << 4) | (latched[i + 1] >> 4) for i in range(0, len(latched), 2)]
        self.assertEqual(data[0], 0x80)                     # line 1
        self.assertEqual(data[1], ord("A"))
        self.assertTrue(latched[2] & 0x01 and not latched[0] & 0x01)   # RS: text vs command
