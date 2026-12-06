"""All settings for the pill dispenser in one place."""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("PILL_DATA_DIR", os.path.join(BASE_DIR, "data"))

# Local settings for this Pi: data/pill.env (KEY=VALUE lines, e.g. PILL_DRIVER=gpio).
# The app's service loads it too; reading it here means the test tools see the
# same settings. Real environment variables win.
def _load_env_file(path):
    found = {}
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    found[k.strip()] = v.strip().strip('"').strip("'")   # last line wins, like systemd
    except OSError:
        return
    for k, v in found.items():
        os.environ.setdefault(k, v)


_load_env_file(os.path.join(DATA_DIR, "pill.env"))

# Web server: localhost only. Reach it from other devices with `tailscale serve`.
HOST = os.environ.get("PILL_HOST", "127.0.0.1")
PORT = int(os.environ.get("PILL_PORT", "5000"))

# Which hardware driver dispenses pills (see app/hardware.py):
#   "sim"  - no hardware, just logs and waits (default until the hardware is ready)
#   "gpio" - real hardware: motors, piezo, buzzer, LCD (docs/hardware-guide.md)
DRIVER = os.environ.get("PILL_DRIVER", "sim")

# One block per pill / container. `hw` is free-form settings for the hardware
# driver (pins, motor channel, sensor pin...). Fill it in when the hardware exists.
# `name` is only a fallback label; the prescription name set in the app wins.
PILLS = [
    {"id": "pill1", "name": "Container A", "color": "#ff6b6b", "capacity": 30,
     "hw": {"motor_ia": 18, "motor_ib": 26, "degrees": 360}},   # LEFT  (BCM pins, see docs/hardware-guide.md)
    {"id": "pill2", "name": "Container B", "color": "#4dabf7", "capacity": 30,
     "hw": {"motor_ia": 4, "motor_ib": 7, "degrees": 360}},     # CENTRE
    {"id": "pill3", "name": "Container C", "color": "#ffd43b", "capacity": 30,
     "hw": {"motor_ia": 8, "motor_ib": 9, "degrees": 360}},     # RIGHT (SINGLE board, channel B)
]

# ---- Hardware (BCM pin numbers; wiring in docs/hardware-guide.md) ----
# Each container's hw dict: motor_ia / motor_ib pins and the DEFAULT "degrees"
# per dispense. Each motor's own angle and speed are calibrated with
# `python3 tools/hw_test.py calibrate|tune <motor|all>` and saved in
# data/calibration.json, which overrides the default here.
PIEZO_INPUT = "gpio"      # how the piezo film is wired (docs/hardware-guide.md step 6):
                          #   "gpio"    straight to PIEZO_PIN with two resistors on the breadboard (default)
                          #   "ads1015" through the MCP6002 amplifier + ADS1015 board on I2C
PIEZO_PIN = 5             # GPIO5 = physical pin 29 (gpio wiring only)
ADS1015_ADDR = 0x48       # piezo ADC on I2C bus 1 (ads1015 wiring only)
DROP_SENSOR = True        # use the piezo to confirm each pill (needs `hw_test.py piezo-calibrate`)
DROP_WAIT = 1.0           # seconds to keep listening after the motor stops (pill falling)
PICKUP_SENSOR = True      # the piezo also notices the cup being picked up: waiting doses count as taken
                          # (needs `hw_test.py pickup-calibrate`). No pickup = the usual reminders and alarm.
PICKUP_SETTLE = 2.0       # cool-off: ignore the sensor this long after each pill drop (pill rolling, motor coasting)
PICKUP_MIN_HITS = 1       # after the cool-off, this many knocks... (1 = any vibration means taken; 3 = ignore single bumps)
PICKUP_WINDOW = 0.5       # ...within this many seconds = a pickup (one tap or bump doesn't count)
# Optional extras, not part of the current build (None = not fitted):
SPEAKER_PIN = 6           # buzzer I/O: GPIO6 = physical 31 (None = no buzzer). Guide step 13.
SPEAKER_KIND = os.environ.get("PILL_SPEAKER_KIND", "active")
                          # "active": beeps by itself when switched on (MH-FMD, the usual one)
                          # "passive": only clicks unless the Pi makes the tone (SPEAKER_FREQ)
SPEAKER_ACTIVE_LOW = True # MH-FMD sounds when its I/O is LOW. GPIO6 is pulled HIGH at boot, so it stays quiet.
SPEAKER_FREQ = int(os.environ.get("PILL_SPEAKER_FREQ", "4000"))   # passive only: the tone; loudest near
                          # the buzzer's resonance (find it with `hw_test.py speaker --sweep`)
BUTTON_PIN = None         # "I took it" button to GND on e.g. 14
# 16x2 LCD (1602A) on the front, guide step 12:
#   "i2c"  PCF8574T backpack: SDA = physical 3 (GPIO2), SCL = physical 5 (GPIO3). Needs I2C on.
#   "gpio" LCD pins straight to the Pi, LCD_PINS below (physical 11, 13, 15, 16, 18, 22).
LCD_TYPE = "i2c"
LCD_I2C_ADDR = None       # None = find it (0x27 or 0x3F); `hw_test.py lcd-scan` shows it
LCD_I2C_BUS = 1           # 1 = the Pi's own I2C on physical 3/5. 3 = software I2C on any two free pins
                          # (guide step 12, "LCD on other pins"), e.g. physical 16/18 (GPIO23/24)
LCD_PINS = {"rs": 17, "e": 27, "d4": 22, "d5": 23, "d6": 24, "d7": 25}
LOW_LED_PIN = 16          # red LED (+ 330 ohm) that lights when a container is low: GPIO16 = physical 36.
                          # None = no LED. The LCD's backlight is one colour, so it can't turn red itself.
LCD_ENABLED = os.environ.get("PILL_LCD", "auto")   # "auto" = with the real hardware (PILL_DRIVER=gpio); "1"/"0" force
LCD_ROTATE = 4.0          # seconds per LCD screen when several things need showing
MOTOR_SOFTSTART = 0.25    # seconds to ramp a motor up: easier on the Pi's 5 V supply
MOTOR_MAX_SECONDS = 6     # safety cap on one dispense move

LOW_STOCK_THRESHOLD = 5       # warn at or below this many pills
SIM_DISPENSE_SECONDS = 1.0    # how long a simulated dispense takes

# Scheduler
SCHEDULER_INTERVAL = 3        # seconds between schedule checks
SCHEDULE_GRACE_MINUTES = 10   # a dose later than this after its time is skipped
                              # (so a reboot at 20:00 doesn't fire an 08:00 dose)
PAUSE_BETWEEN_PILLS = 2.0     # seconds between pills that are due together

# Defaults for the Settings screen (editable in the app, stored in data/settings.json)
DEFAULT_SETTINGS = {
    "refill_reminder_time": "18:00",  # daily time to check stock and send refill reminders
    "refill_warn_days": 3,            # remind when this many days of pills or fewer are left
    "remind_after_min": 5,            # beep again if a dose hasn't been taken after this long
    "alarm_after_min": 20,            # not picked up after this long: buzzer alarm + notify
    "missed_after_min": 60,           # give up and mark the dose "not taken" after this long
    "renotify_min": 10,               # while overdue, repeat the "take your pills" alert this often
    "drop_override": False,           # admin: count a pill even if the drop sensor heard nothing
}

# Prescription label scanning (OCR). Needs the `tesseract` command (install.sh
# installs tesseract-ocr).
TESSERACT_CMD = os.environ.get("PILL_TESSERACT", "tesseract")
OCR_TIMEOUT = 90                 # seconds; a Pi 3 is slow
MAX_UPLOAD_MB = 12

# Admin > Debug. Diagnostics (fixed read-only commands) are always there. The
# shell asks for this account's Linux login password (checked with `su`):
# by default the user the app runs as (apv on the Pi).
def _app_user():
    import getpass
    try:
        return getpass.getuser()
    except Exception:
        return "apv"


SHELL_ACCOUNT = os.environ.get("PILL_SHELL_ACCOUNT") or _app_user()
SHELL_UNLOCK_MINUTES = 15     # after the right password, no need to type it again for this long
SHELL_TIMEOUT = 60            # seconds per command

HISTORY_LIMIT = 1000
NOTIFICATION_LIMIT = 200
DOSE_LIMIT = 500
MAX_SCHEDULE_ENTRIES = 40
