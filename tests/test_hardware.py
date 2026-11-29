"""GpioDriver + red button against gpiozero's mock pins (skipped without gpiozero)."""
import os
import tempfile
import time
import unittest

os.environ["PILL_DRIVER"] = "sim"
import config  # noqa: E402

try:
    from gpiozero import Device
    from gpiozero.pins.mock import MockFactory, MockPWMPin
except ImportError:  # pragma: no cover
    Device = None


@unittest.skipIf(Device is None, "gpiozero not installed")
class GpioDriverTest(unittest.TestCase):
    def setUp(self):
        config.DATA_DIR = tempfile.mkdtemp()
        config.MOTOR_SOFTSTART = 0.01
        Device.pin_factory = MockFactory(pin_class=MockPWMPin)
        from app import hardware
        self.hw = hardware
        hardware.CAL_FILE = os.path.join(config.DATA_DIR, "calibration.json")
        self.drv = hardware.GpioDriver()

    def tearDown(self):
        self.drv.close()
        Device.pin_factory.reset()

    def test_needs_calibration(self):
        with self.assertRaises(self.hw.DispenseError):
            self.drv.dispense_one(config.PILLS[0])

    def test_timed_move_from_calibration(self):
        self.hw.save_calibration("pill1", 0.4)            # 90 deg -> 0.1 s
        t = time.monotonic()
        self.assertTrue(self.drv.dispense_one(config.PILLS[0]))
        self.assertAlmostEqual(time.monotonic() - t, 0.1, delta=0.05)
        m = self.drv.motors["pill1"]
        self.assertFalse(m.is_active)                     # always stopped afterwards

    def test_safety_cap(self):
        self.hw.save_calibration("pill1", 1000)
        with self.assertRaises(self.hw.DispenseError):
            self.drv.dispense_one(config.PILLS[0])

    def test_button_calls_handler(self):
        hits = []
        self.drv.on_button = lambda: hits.append(1)
        pin = Device.pin_factory.pin(config.BUTTON_PIN)
        pin.drive_low()
        time.sleep(0.1)
        pin.drive_high()
        time.sleep(0.05)
        self.assertEqual(hits, [1])


class ButtonDoseTest(unittest.TestCase):
    def test_take_oldest(self):
        config.DATA_DIR = tempfile.mkdtemp()
        from app import doses
        from datetime import datetime
        a = doses.create("pill1", 1, 1, now=datetime(2026, 1, 1, 8, 0))
        doses.create("pill2", 1, 1, now=datetime(2026, 1, 1, 9, 0))
        self.assertEqual(doses.take_oldest()["id"], a["id"])
        self.assertEqual(len(doses.pending()), 1)


if __name__ == "__main__":
    unittest.main()
