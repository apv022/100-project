"""All settings for the pill dispenser in one place."""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("PILL_DATA_DIR", os.path.join(BASE_DIR, "data"))

# Web server: localhost only. Reach it from other devices with `tailscale serve`.
HOST = os.environ.get("PILL_HOST", "127.0.0.1")
PORT = int(os.environ.get("PILL_PORT", "5000"))

# Which hardware driver dispenses pills (see app/hardware.py):
#   "sim"  - no hardware, just logs and waits (default until the hardware is ready)
#   "gpio" - real hardware, to be implemented in GpioDriver
DRIVER = os.environ.get("PILL_DRIVER", "sim")

# One block per pill / container. `hw` is free-form settings for the hardware
# driver (pins, motor channel, sensor pin...). Fill it in when the hardware exists.
# `name` is only a fallback label; the prescription name set in the app wins.
PILLS = [
    {"id": "pill1", "name": "Container A", "color": "#ff6b6b", "capacity": 30,
     "hw": {"motor_ia": 18, "motor_ib": 26, "degrees": 90}},   # LEFT  (BCM pins, see docs/hardware-guide.md)
    {"id": "pill2", "name": "Container B", "color": "#4dabf7", "capacity": 30,
     "hw": {"motor_ia": 4, "motor_ib": 7, "degrees": 90}},     # CENTRE
    {"id": "pill3", "name": "Container C", "color": "#ffd43b", "capacity": 30,
     "hw": {"motor_ia": 8, "motor_ib": 9, "degrees": 90}},     # RIGHT
]

# ---- Hardware (BCM pin numbers; wiring in docs/hardware-guide.md) ----
# Each container's hw dict: motor_ia / motor_ib pins and "degrees" = how far the
# disc turns per dispense (360 / number of pockets). Motor speed is measured
# with `python3 tools/hw_test.py calibrate left` and saved in data/calibration.json.
SPEAKER_PIN = 16          # passive piezo speaker (+) ; (-) to GND. None = no speaker
SPEAKER_FREQ = 4000       # Hz (the speaker is loudest at its rated 4 kHz)
BUTTON_PIN = 14           # red button to GND, internal pull-up. None = no button
LCD_PINS = {"rs": 17, "e": 27, "d4": 22, "d5": 23, "d6": 24, "d7": 25}
KEYPAD_ROWS = [5, 6, 13, 19]
KEYPAD_COLS = [12, None, 20, 21]   # column 2 (keys 2 5 8 0) unwired: GPIO16 is the speaker
KEYPAD_KEYS = ["123A", "456B", "789C", "*0#D"]
ADS1015_ADDR = 0x48       # piezo drop sensor ADC on I2C bus 1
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
    "alarm_after_min": 15,            # sound the alarm + notify after this long
    "missed_after_min": 60,           # give up and mark the dose "not taken" after this long
}

# Optional phone push notifications through ntfy (https://ntfy.sh or a self-hosted
# server). Example: PILL_NTFY_URL=https://ntfy.sh/some-long-random-topic
# Off by default: notification text (medication names) is sent to that server.
NTFY_URL = os.environ.get("PILL_NTFY_URL", "")

# Prescription label scanning (OCR). Needs the `tesseract` command (install.sh
# installs tesseract-ocr).
TESSERACT_CMD = os.environ.get("PILL_TESSERACT", "tesseract")
OCR_TIMEOUT = 90                 # seconds; a Pi 3 is slow
MAX_UPLOAD_MB = 12

HISTORY_LIMIT = 1000
NOTIFICATION_LIMIT = 200
DOSE_LIMIT = 500
MAX_SCHEDULE_ENTRIES = 40
