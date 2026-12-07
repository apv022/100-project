"""Admin > Debug: diagnostics and the root-password shell."""
import os
import tempfile
import unittest

os.environ["PILL_DRIVER"] = "sim"
import config  # noqa: E402

from app import debug  # noqa: E402
from app.app import create_app  # noqa: E402

H = {"X-PillPal": "1"}


class DebugTest(unittest.TestCase):
    def setUp(self):
        config.DATA_DIR = tempfile.mkdtemp()
        self.c = create_app(start_scheduler=False).test_client()
        debug._tokens.clear()
        debug._fails.clear()
        self.real_check = debug.check_password
        debug.check_password = lambda account, pw: pw == "right-pass"
        self.real_euid = debug.os.geteuid
        debug.os.geteuid = lambda: 1000            # the app runs as a normal user on the Pi

    def tearDown(self):
        debug.check_password = self.real_check
        debug.os.geteuid = self.real_euid

    def test_refuses_when_running_as_root(self):
        debug.os.geteuid = lambda: 0
        r = self.post({"password": "right-pass"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("root", r.get_json()["error"])

    def post(self, body, headers=H):
        return self.c.post("/api/admin/debug", json=body, headers=headers)

    def test_other_websites_are_refused(self):
        self.assertEqual(self.post({"diagnostic": "uptime"}, headers={}).status_code, 403)
        bad = {"X-PillPal": "1", "Origin": "https://evil.example"}
        self.assertEqual(self.post({"diagnostic": "uptime"}, headers=bad).status_code, 403)

    def test_diagnostics(self):
        info = self.c.get("/api/admin/debug").get_json()
        self.assertIn("logs", [d["name"] for d in info["diagnostics"]])
        r = self.post({"diagnostic": "uptime"}).get_json()
        self.assertEqual(r["code"], 0)
        self.assertIn("load", r["output"])
        self.assertEqual(self.post({"diagnostic": "rm -rf /"}).status_code, 404)

    def test_shell_needs_the_password(self):
        self.assertEqual(self.post({"cmd": "echo hi", "token": "x"}).status_code, 403)
        self.assertEqual(self.post({"password": "nope"}).status_code, 403)
        token = self.post({"password": "right-pass"}).get_json()["token"]
        r = self.post({"cmd": "echo hello from $(whoami)", "token": token}).get_json()
        self.assertEqual(r["code"], 0)
        self.assertIn("hello from", r["output"])
        r = self.post({"cmd": "exit 3", "token": token}).get_json()
        self.assertEqual(r["code"], 3)
        self.post({"lock": True, "token": token})
        self.assertEqual(self.post({"cmd": "echo hi", "token": token}).status_code, 403)

    def test_lockout_after_wrong_passwords(self):
        for _ in range(debug.LOCKOUT_TRIES):
            self.post({"password": "nope"})
        r = self.post({"password": "right-pass"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("Too many", r.get_json()["error"])

    def test_restart_and_update_need_the_password(self):
        restarts = []
        real = debug.restart_soon
        self.addCleanup(setattr, debug, "restart_soon", real)
        debug.restart_soon = lambda delay=1.5: restarts.append(delay)
        self.assertEqual(self.post({"restart": True, "token": "x"}).status_code, 403)
        token = self.post({"password": "right-pass"}).get_json()["token"]
        r = self.post({"restart": True, "token": token}).get_json()
        self.assertTrue(r["restarting"])
        self.assertEqual(len(restarts), 1)
        self.assertEqual(self.post({"update": True, "token": "x"}).status_code, 403)

    def test_sudo_gets_the_password_without_it_being_logged(self):
        token = self.post({"password": "right-pass"}).get_json()["token"]
        # stand-in for sudo: show that the askpass helper hands over the password
        r = self.post({"cmd": 'echo sudo-test; "$SUDO_ASKPASS"; echo "$SUDO_ASKPASS" > /tmp/claude-0/askpass-path',
                       "token": token}).get_json()
        self.assertIn("right-pass", r["output"])
        path = open("/tmp/claude-0/askpass-path").read().strip()
        self.assertFalse(os.path.exists(path))                      # helper removed afterwards
        with self.assertLogs("debug", "WARNING") as logs:
            self.post({"cmd": "echo sudo again", "token": token})
        self.assertFalse(any("right-pass" in m for m in logs.output))

    def test_timeout(self):
        config.SHELL_TIMEOUT = 1
        token = self.post({"password": "right-pass"}).get_json()["token"]
        r = self.post({"cmd": "sleep 5", "token": token}).get_json()
        self.assertEqual(r["code"], 124)
        config.SHELL_TIMEOUT = 60


if __name__ == "__main__":
    unittest.main()
