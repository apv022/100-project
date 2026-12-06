# PillPal end-to-end test plan

Run this on the finished build: Pi in its case, all parts wired, real-looking dummy pills in all three containers. Work top to bottom. Each test lists **what to do** and **what must happen**. Note every failure in the results table at the end, with what you saw.

You need: the Pi powered and on Wi-Fi, a phone on the tailnet with PillPal open (add it to the home screen), and this page.

> Dummy pills only. Watch the device for every test that moves a motor.

---

## 0. Setup (once)

On the Pi:

```bash
sudo timedatectl set-timezone America/Los_Angeles
```
```bash
timedatectl
```

The second command must show `Time zone: America/Los_Angeles (PST, -0800)` (PDT in summer; the same zone switches by itself) and `System clock synchronized: yes`.

```bash
cd ~/100-project && git pull && ./install.sh
```
```bash
grep PILL_ data/pill.env
```

The last command must include `PILL_DRIVER=gpio` (plus the buzzer settings if you use a passive buzzer).

Phone: **Settings → Admin & demo panel → Hardware status**:

| Line | Must say |
|------|----------|
| Driver | Real (GPIO) |
| Drop sensor | On (if Off, *Why off* says what to fix) |
| Pickup sensor | On |
| Buzzer | On |
| LCD (card above) | Connected |

Admin → **Clear demo data**, so the history only has this test's results. Make sure demo time is **off**: no yellow "demo time" in the header; if there is, tap *Back to real time*.

---

## 1. Parts, one at a time

| # | Do | Must happen |
|---|----|-------------|
| 1.1 | Admin → Motors: line each disc up (±3° / ±15°), then **Turn once**, compartments **empty**, a marker line on each disc | each disc makes exactly one turn and stops on its line. Off? Tap *Short* or *Too far* and turn again until it lands |
| 1.1b | Admin → Sensor → **Calibrate drop detection** (Quiet, Motor shake, 3–5 Pill drops, Save), then **Test** each container with pills in | *Drop check on*; each test says **Pill detected ✓**; with a container empty it says *No pill detected* |
| 1.2 | Admin → Devices → Buzzer: every pattern | each one sounds, quiet in between |
| 1.3 | Admin → Devices → LCD: type `Hello` / `PillPal`, **Show**; then **Blink** the LED | the LCD shows it for 8 s, then goes back; the LED blinks |
| 1.3b | Phone: install PillPal (README, *Install it as an app*) and open it from the home screen | opens full screen with the PillPal icon |
| 1.4 | Tap the cup/film lightly while nothing is waiting | nothing happens (the pickup sensor only listens while a dose waits) |

---

## 2. Prescriptions and label scanning

| # | Do | Must happen |
|---|----|-------------|
| 2.1 | Meds → **Scan label** on container A with a real printed pharmacy label (flat, good light) | "Check the label" opens with name, strength, directions, pills per dose, quantity, refills filled. Note every wrong or empty field |
| 2.2 | Fix any wrong field, leave the schedule switch on, **Save** | the card shows the medication; Schedule lists the suggested times |
| 2.3 | Repeat for B and C (or **Edit** by hand) | all three containers named, with the right "pills left" |
| 2.4 | Scan a blurry or tilted photo on purpose | it warns, and nothing is saved until you press Save |

---

## 3. A real scheduled dose (real time, no demo time)

Schedule → **Add a time** 2 minutes from now for container A, 1 pill. Wait.

| # | Must happen at the dose time |
|---|------------------------------|
| 3.1 | motor A makes one turn and **one** pill drops into the cup |
| 3.2 | the buzzer beeps; the phone shows *Time for your pills* (bell + Home "In the cup now") |
| 3.3 | the LCD shows **Pills ready / 1x <name>** |
| 3.4 | Meds: A's *left* went down by 1, *used* up by 1 |
| 3.5 | wait 3 s, then **lift the cup** | the dose is marked taken within a few seconds; Home clears; LCD goes back to "Next ..." |
| 3.6 | History | *Dropped* then *Taken · picked up* for A |

---

## 4. Dose not taken: reminder, buzzer alarm, missed

Admin → **Next dose** (jumps demo time to the next dose; it drops for real). **Don't touch the cup.**

| # | Do | Must happen |
|---|----|-------------|
| 4.1 | wait | pill drops, beep, "Pills ready" (as in 3.1–3.3) |
| 4.2 | Admin **+5 min** | short reminder beep; notification "Reminder" |
| 4.3 | Admin **+20 min** | **buzzer alarm** keeps sounding; the app turns red with the "Take your pills!" banner; LCD flashes **TAKE YOUR PILLS!** |
| 4.4 | Admin **+20 min** again (alarm still on) | the alert repeats (new notification) |
| 4.5 | lift the cup | alarm stops within a few seconds; dose *Taken · picked up* |
| 4.6 | repeat 4.1–4.3, then **+1 hour** without lifting | alarm stops; History says **Not taken**; notification "Dose not taken" |
| 4.7 | Admin → **Back to real time** | yellow "demo time" gone |

---

## 5. Manual dispense

| # | Do | Must happen |
|---|----|-------------|
| 5.1 | Home → **Dispense** on container B | one turn, one pill; message "... dropped, sensor confirmed" (if it says *not confirmed*, the drop sensor is off: see Hardware status) |
| 5.2 | don't touch the cup, Admin **+20 min** | alarm, like 4.3 (manual pills wait for a pickup too) |
| 5.3 | tap **I took it** in the app | alarm stops; History *Taken* |

---

## 6. Things going wrong

| # | Do | Must happen |
|---|----|-------------|
| 6.1 | **Empty** container C (Meds → C: −1 until 0, or take the pills out and set *pills left* 0), Dispense C | "C container is empty", no motor move, notification *... is empty* |
| 6.2 | Put C's count back but leave the compartment physically **empty**; Dispense C | motor turns, nothing drops: **"Nothing came out"**, *left* does **not** go down |
| 6.3 | Same as 6.2, but as a scheduled dose (add a time 2 min ahead) | notification *Scheduled dose failed*; no alarm (nothing in the cup) |
| 6.4 | Admin → **Trust the motor** on, repeat 6.2 | counted as dispensed (that's the demo override). Turn it **off** again |
| 6.5 | Two containers at the **same** time (add A and B at the same minute) | they drop one after the other, ~2 s apart, both counted, both waiting |

---

## 7. Stock, refills, LED

| # | Do | Must happen |
|---|----|-------------|
| 7.1 | Meds → A: set *pills left* to 4 (−1 button) | Home shows "running low"; the **red LED** lights; the LCD shows **LOW: <name>** every other screen |
| 7.2 | Meds → **Refill** A with a pharmacy refill | count back to full, refills left −1, LED off when no container is low |
| 7.3 | Settings → Reminders: refill reminder at a time 2 min from now; set A low again; wait | notification *Refill <name>* with refills left |

---

## 8. Restart and reboot

| # | Do | Must happen |
|---|----|-------------|
| 8.1 | `sudo reboot` | within ~1 min the app is back on the phone (Tailscale URL), LCD shows "Next ...", Hardware status as in step 0 |
| 8.2 | reboot **at** a dose minute (schedule one 1 min ahead, reboot just before) | after the reboot the dose drops **once** (within 10 min of its time), never twice |
| 8.3 | a dose waiting in the cup, then reboot | after the reboot it's still waiting and still alarms on time |

---

## 9. Reliability run

For each container, 20 dispenses (Home → Dispense, a few seconds apart; refill as needed). Count:

| Container | Single drops | Double drops | Nothing dropped | Drop sensor wrong (said yes/no wrongly) |
|-----------|--------------|--------------|-----------------|------------------------------------------|
| A | | | | |
| B | | | | |
| C | | | | |

Discs drifting off their mark over the run? Re-tune in Admin → Motors.

---

## 10. Demo rehearsal (2 minutes, what the audience sees)

1. Meds: scan a label, Save (schedule set from the label).
2. Admin: **Next dose**. The motor turns, the pill drops, beep, LCD "Pills ready", phone notification.
3. **+20 min**: buzzer alarm, red app, LCD "TAKE YOUR PILLS!".
4. Lift the cup: alarm stops, History shows *Taken · picked up*.
5. **Back to real time.**

Backup if a sensor acts up mid-demo: Admin → *Pill drop* (fake drop) and *Cup picked up* (fake pickup) run the same flow.

---

## Results

| Test | Pass / fail | What happened |
|------|-------------|---------------|
| | | |
