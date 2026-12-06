"""Demo clock, admin panel endpoints and LCD screens."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta

os.environ["PILL_DRIVER"] = "sim"
import config  # noqa: E402

config.SIM_DISPENSE_SECONDS = 0.0
config.PAUSE_BETWEEN_PILLS = 0.0

from app import clock, display, doses, notify, prescriptions, storage  # noqa: E402
from app.app import create_app  # noqa: E402
from app.dispenser import dispenser  # noqa: E402
from app.hardware import SimulatedDriver  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        config.DATA_DIR = tempfile.mkdtemp()
        dispenser._driver = SimulatedDriver()
        self.beeps = []
        dispenser._driver.beep = self.beeps.append
        self.c = create_app(start_scheduler=False).test_client()

    def post(self, url, **body):
        return self.c.post(url, json=body)

    def wait_for(self, cond, timeout=3.0):
        """Time jumps run the scheduler in a background thread: wait for it."""
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if cond():
                return True
            time.sleep(0.02)
        return False


class ClockTest(Base):
    def test_offset_moves_app_time(self):
        real = datetime.now()
        clock.skip(90)
        self.assertAlmostEqual((clock.now() - real).total_seconds(), 5400, delta=5)
        self.assertEqual(clock.set_offset(-100), 0)          # never backwards
        clock.skip(10)
        clock.reset()
        self.assertAlmostEqual((clock.now() - datetime.now()).total_seconds(), 0, delta=1)

    def test_skip_stops_at_a_dose_instead_of_jumping_over_it(self):
        t = (clock.now() + timedelta(minutes=30)).strftime("%H:%M")
        self.post("/api/schedule", time=t, pill="pill1")
        r = self.post("/api/admin/time", minutes=120).get_json()
        self.assertIn("Stopped", r["note"])
        self.assertEqual(r["now"][11:16], t)
        self.assertTrue(self.wait_for(lambda: len(doses.pending()) == 1))   # the dose fired
        clock.reset()

    def test_jump_to_next_dose_fires_it(self):
        t = (clock.now() + timedelta(hours=3)).strftime("%H:%M")
        self.post("/api/schedule", time=t, pill="pill2", qty=2)
        self.assertEqual(self.post("/api/admin/time", next_dose=True).status_code, 200)
        self.assertTrue(self.wait_for(lambda: len(doses.pending()) == 1))
        self.assertEqual(prescriptions.get("pill2")["remaining"], 28)
        clock.reset()


class AdminTest(Base):
    def test_dummy_drop_then_pickup(self):
        r = self.post("/api/admin/drop", pill="pill1", qty=2)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()["qty"], 2)
        self.assertEqual(prescriptions.get("pill1")["remaining"], 28)
        self.assertEqual(self.beeps, ["dose"])
        self.assertEqual(notify.all_()[0]["kind"], "dose")
        r = self.post("/api/admin/pickup")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(doses.pending(), [])
        self.assertEqual(storage.get_history()[0]["status"], "taken")
        self.assertEqual(self.post("/api/admin/pickup").status_code, 409)

    def test_dummy_drop_with_too_few_pills(self):
        self.c.post("/api/prescriptions/pill1/refill", json={"count": 1})
        d = self.post("/api/admin/drop", pill="pill1", qty=3).get_json()
        self.assertEqual((d["qty"], d["qty_requested"]), (1, 3))

    def test_skip_20_minutes_sounds_the_alarm(self):
        self.post("/api/admin/drop", pill="pill1")
        clock.skip(21)
        doses.check()
        self.assertTrue(dispenser.driver.alarming)
        self.assertTrue(self.c.get("/api/state").get_json()["alarm"])
        self.post("/api/admin/pickup")
        self.assertFalse(dispenser.driver.alarming)
        clock.reset()

    def test_notifications_buzzer_lcd(self):
        for kind in ("dose", "alarm", "missed", "refill", "info"):
            self.assertEqual(self.post("/api/admin/notify", kind=kind).status_code, 201)
        self.assertEqual(self.post("/api/admin/notify", kind="nope").status_code, 404)
        self.assertEqual(self.post("/api/admin/buzzer", action="alarm").status_code, 204)
        self.assertEqual(self.beeps, ["alarm"] * 4)
        st = self.post("/api/admin/lcd", line1="Hello class", line2="demo").get_json()
        self.assertTrue(st)
        self.assertEqual(display.display.tick(0), ("Hello class", "demo"))

    def test_drop_override_counts_a_silent_drop(self):
        dispenser._driver.dispense_one = lambda pill: False      # sensor heard nothing
        self.assertEqual(self.post("/api/dispense", pill="pill1").get_json()["status"], "no_pill")
        self.c.put("/api/settings", json={"drop_override": True})
        self.assertEqual(self.post("/api/dispense", pill="pill1").get_json()["status"], "ok")

    def test_status_and_clear(self):
        st = self.c.get("/api/admin/status").get_json()
        self.assertEqual(st["driver"], "sim")
        self.assertIn("pill1", st["motors"])
        self.post("/api/admin/drop", pill="pill1")
        self.assertEqual(self.post("/api/admin/clear").status_code, 204)
        self.assertEqual((doses.pending(), notify.all_()), ([], []))


class MotorAdminTest(Base):
    def test_turn_and_nudge(self):
        from app import hardware
        hardware.CAL_FILE = os.path.join(config.DATA_DIR, "calibration.json")
        r = self.post("/api/admin/motor", pill="pill1", action="longer")
        self.assertEqual(r.status_code, 400)                          # not calibrated yet
        hardware.save_motor_cal("pill1", 1.0)
        r = self.post("/api/admin/motor", pill="pill1", action="longer", pct=2).get_json()
        self.assertAlmostEqual(r["seconds_per_rev"], 1.02)
        r = self.post("/api/admin/motor", pill="pill1", action="shorter", pct=1).get_json()
        self.assertAlmostEqual(r["seconds_per_rev"], 1.0098)
        r = self.post("/api/admin/motor", pill="pill1", action="turn")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(prescriptions.get("pill1")["remaining"], 30)  # calibration doesn't use pills
        self.assertEqual(self.post("/api/admin/motor", pill="nope", action="turn").status_code, 404)

    def test_manual_dispense_waits_for_pickup(self):
        r = self.post("/api/dispense", pill="pill3").get_json()
        self.assertEqual(r["status"], "ok")
        self.assertEqual(len(doses.pending()), 1)          # now in the cup, like a scheduled dose
        self.assertEqual(notify.all_()[0]["title"], "Pills dispensed")
        clock.skip(21)
        doses.check()
        self.assertTrue(dispenser.driver.alarming)         # alarm if it isn't picked up
        doses.picked_up()
        self.assertFalse(dispenser.driver.alarming)
        clock.reset()


class LcdScreensTest(Base):
    def test_next_dose_and_low_stock(self):
        self.c.put("/api/prescriptions/pill1", json={"name": "Metformin"})
        self.c.post("/api/prescriptions/pill1/refill", json={"count": 2})
        self.post("/api/schedule", time="20:00", pill="pill1")
        now = datetime(2026, 12, 4, 9, 0)
        shown, flash, low = display.screens(now)
        self.assertEqual(shown[0], ("Next Today 20:00", "1x Metformin"))
        self.assertEqual(shown[1], ("LOW: Metformin", "2 left - refill"))
        self.assertTrue(low)
        self.assertFalse(flash)
        self.assertTrue(all(len(a) <= 16 and len(b) <= 16 for a, b in shown))

    def test_waiting_dose_then_alarm(self):
        self.post("/api/admin/drop", pill="pill2")
        shown, flash, _ = display.screens()
        self.assertEqual(shown, [("Pills ready", "1x Container B")])
        clock.skip(21)
        doses.check()
        shown, flash, _ = display.screens()
        self.assertEqual(shown[0][0], "TAKE YOUR PILLS!")
        self.assertTrue(flash)
        clock.reset()

    def test_rotation(self):
        self.c.post("/api/prescriptions/pill1/refill", json={"count": 1})
        d = display.Display()
        d.enabled = False
        first = d.tick(0)
        later = d.tick(int(config.LCD_ROTATE * 2))
        self.assertNotEqual(first, later)


if __name__ == "__main__":
    unittest.main()
