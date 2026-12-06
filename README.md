# PillPal

PillPal is a three-pill dispenser on a Raspberry Pi with a phone web app (Flask): dispense on demand, run a daily schedule, keep a history, and track pills remaining. It runs on the Pi on `127.0.0.1` only. Reach it from your phone over Tailscale.

> **Safety: this is a class prototype. It is NOT safe for dispensing real medication to people.**

## Install / update (on the Pi)

Raspberry Pi OS (32-bit, headless is fine). Needs internet for the install only.

```bash
git clone <this repo's URL> pill-dispenser && cd pill-dispenser
```
```bash
./install.sh
```

The script installs Tesseract OCR and the Python packages into `venv/`, installs a systemd service (`pill-dispenser`) that starts on boot and restarts on crash, and checks the app answers. To update later:

```bash
git pull && ./install.sh
```

## Open it from your phone (Tailscale)

The app only listens on `127.0.0.1:5000`. If `tailscale serve` isn't already pointing at it, run once on the Pi:

```bash
sudo tailscale serve --bg 5000
```

Then open `https://<pi-name>.<your-tailnet>.ts.net/` on the phone (tailnet devices only). Check with `sudo tailscale serve status`. Never use `tailscale funnel`, because the app has no login.

## Install it as an app on your phone

PillPal is an installable web app (PWA): an icon on the home screen, full screen, no browser bars. It needs the **https://** Tailscale address (`tailscale serve`, above):

- **iPhone (Safari):** open the address, tap **Share**, then **Add to Home Screen**.
- **Android (Chrome):** *Settings → App → Install* in PillPal, or the browser menu → **Install app**.

Live data always comes from the Pi; only the app's look is saved on the phone, so it opens instantly.

## What it does

- **Home:** doses waiting in the cup with a big **I took it** button (and Skip), the next dose, refill warnings, and a *Dispense Now* button per container.
- **Schedule:** times of day, each with a container, pills per dose and days of the week. Each time fires once a day, up to 10 minutes late. Doses due together go one pill at a time.
- **Meds:** one prescription per container: name, strength, directions, pills per dose, quantity per fill, refills left, Rx number, prescriber, pharmacy. It shows pills **left**, pills **used**, **days of supply** left (worked out from the schedule) and when it runs out. *Refill* when a new bottle goes in, or *-1 / +1* to correct the count.
- **Scan label:** take a photo of the pharmacy label with the phone. The Pi reads it with OCR (Tesseract, offline) and fills the prescription form: name, strength, directions, pills per dose, quantity, refills, Rx #, prescriber, pharmacy, date. It also suggests times ("twice daily" means 08:00 and 20:00). **You review every field before saving**; nothing is scheduled without a tick. The photo is deleted right after reading. Works best on a flat, well-lit, straight-on photo of a printed label.
- **History:** every dispense, taken, skipped and not-taken dose, and problems.
- **Settings:** refill reminder time, warning threshold, the reminder/alarm/not-taken timings, sound and notifications on this phone.
- **Admin panel** (Settings > Admin), in four tabs. **Motors:** nudge a disc into line, one-turn calibration, speed and angle. **Sensor:** live meter, guided drop calibration, test the drop check. **Devices:** buzzer, LED, LCD, I2C scan, status. **Debug:** diagnostics (logs, power, memory...) and a shell unlocked with the Pi's root password. **Demo:** skip the app's clock ahead (+5 / +20 min, +1 h, next dose), fake a pill drop or a cup pickup, send sample notifications, beep or sound the buzzer, put a message on the LCD (with a live preview), see which sensors work, a *Trust the motor* override for a flaky drop sensor, and *Clear demo data*. See the guide, step 15.

### Dose reminders and alarm

When a scheduled dose drops (confirmed by the piezo hearing the pill land), the buzzer beeps, the LCD shows "Pills ready" and a notification is sent. After a 2-second cool-off, any vibration on the piezo (the cup being picked up) marks it **taken**, as does *I took it* in the app. If it isn't taken:

| After (default) | What happens |
|-----------------|--------------|
| 5 min | reminder beep + notification |
| 20 min | **buzzer alarm**, red banner on every screen, LCD flashes "TAKE YOUR PILLS!", repeated every 10 min |
| 60 min | dose logged as **not taken**, alarm off, notification |

A pickup or *I took it* stops it. All timings are in Settings.

### Refill reminders

Every day at the refill reminder time (default 18:00) the app checks each container. If it is at or below 5 pills, or the schedule says it runs out within the warning days (default 3), you get a notification. It says how many refills are left on the prescription, or to contact the prescriber if none.

### Notifications (in the app)

- **Bell:** every alert (dose ready, reminders, missed, refill, problems) lands here.
- **Red banner:** urgent ones (dose not taken, missed, container empty, hardware problem) show at the top of every screen until opened. An overdue dose is re-alerted every 10 minutes (Settings).
- **Phone pop-ups and sounds:** Settings > *This phone*. They work while the app is open in the phone's browser, so add it to the home screen and keep it open.

Times use the Pi's clock. Set the time zone with `sudo timedatectl set-timezone America/Los_Angeles`.

## Testing the whole thing

**`docs/e2e-test-plan.md`**: the end-to-end checklist for the finished build. It covers parts, label scanning, a real scheduled dose, the not-taken alarm, manual dispense, failures, stock and refills, reboot, a reliability run and a 2-minute demo.

## Hardware

Build: 3 x N20 motors on 2 x L9110S boards, a piezo film sensor wired straight to GPIO5 with two resistors, a 16x2 LCD (I2C), an MH-FMD buzzer and a red low-stock LED, all powered by the Pi. (An amplifier version, MCP6002 + ADS1015, is in the guide's appendix.) **Step-by-step wiring, with a test after each step: `docs/hardware-guide.md`.**

- **Tests:** `python3 tools/hw_test.py motor left | motors | show | calibrate | tune | step | piezo | piezo-calibrate | dispense | pickup-calibrate | pickup | lcd-scan | lcd | lcd-pins | speaker | led`. Use `all` with calibrate, tune and step to do all three motors.
- **Real mode:** `PILL_DRIVER=gpio` in `data/pill.env`, then `./install.sh`. Motors make timed moves (each motor's angle and speed are calibrated separately and saved in `data/calibration.json`), one at a time with a soft start. The piezo confirms each pill; if no drop is heard, the app reports "Nothing came out" and doesn't count it. While a dose waits, the piezo also listens for the cup being **picked up**: that marks the dose taken. No pickup = the usual reminder, alarm and *not taken* alerts.
- **LCD:** shows the next dose, "Pills ready" / "TAKE YOUR PILLS!", and a LOW screen for each container running low (the red LED lights too; the LCD's backlight can't change colour). Runs automatically with `PILL_DRIVER=gpio`.
- **Driver code:** `app/hardware.py` (`GpioDriver`), `app/piezo.py`, `app/lcd.py`, `app/display.py` (what the LCD shows).

## Config

Everything is in `config.py`: pill names, colours, container capacity, port, scheduler timing. Environment overrides, in `data/pill.env` on the Pi: `PILL_PORT`, `PILL_HOST`, `PILL_DRIVER`, `PILL_DATA_DIR`.

## Develop on a laptop

```bash
python3 -m venv venv && venv/bin/pip install -r requirements.txt
```
```bash
venv/bin/python -m app.app
```

Open http://127.0.0.1:5000. Run the tests with `venv/bin/python -m unittest`. For label scanning, install Tesseract (`sudo apt install tesseract-ocr` or `brew install tesseract`).

## Layout

| Path | Purpose |
|------|---------|
| `install.sh` | one-shot installer and updater |
| `config.py` | all settings |
| `app/app.py` | Flask routes and JSON API |
| `app/dispenser.py` | dispense routine: stock check, driver call, history |
| `app/hardware.py` | hardware drivers: simulated, and the real one (motors, drop check) |
| `app/lcd.py` | 16x2 LCD on the front (1602A with PCF8574T I2C board, or 6 GPIO pins): guide step 12 |
| `app/piezo.py` | piezo sensor (GPIO pin, or ADS1015 over I2C): pill drops and cup pickups |
| `app/prescriptions.py` | prescriptions, pill counts, days of supply, refill reminders |
| `app/doses.py` | doses waiting to be taken: reminder, alarm, not taken |
| `app/notify.py` | in-app notifications |
| `app/clock.py` | the app's clock (demo time can run ahead) |
| `app/display.py` | what the LCD shows, and the low-stock LED |
| `app/ocr.py` | label scanning: Tesseract OCR and the label parser |
| `app/scheduler.py` | background schedule checker |
| `app/storage.py` | JSON files with safe writes (temp file then rename) |
| `app/templates`, `app/static` | the UI (Alpine JS bundled locally, works offline) |
| `data/` | JSON data (schedule, prescriptions, doses, history, notifications, settings, calibration) and the optional `pill.env`, git-ignored |
| `deploy/` | systemd unit template |
| `docs/hardware-guide.md` | step-by-step wiring tutorial and tests |
| `tools/hw_test.py` | test each hardware part, calibrate motors and the drop sensor |

## Troubleshooting

- **Phone shows 502:** Tailscale works but the app isn't running. Check `systemctl status pill-dispenser` and `journalctl -u pill-dispenser -e`.
- **Phone can't resolve `*.ts.net`:** turn off Secure DNS / DoH in the phone's browser.
- **Install failed:** check the internet connection and run `./install.sh` again (safe to repeat).
- **Wrong times:** set the Pi's timezone (see above).
- **Label scan got fields wrong:** fix them in the form before saving. Retake the photo closer, flat and well lit, with no glare. Handwriting won't work. *Text read from the label* in the form shows what OCR saw.
- **Scan says OCR not installed:** run `./install.sh` again, or `sudo apt install tesseract-ocr`.
- **No phone pop-ups:** they only work while the app is open in the phone's browser; check Settings > This phone.
- **History says "Hardware error: GPIO driver not implemented yet":** `DRIVER` is set to `gpio` before the driver is written. Set it back to `sim`.
