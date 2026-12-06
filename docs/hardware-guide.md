# Wiring tutorial: 3 motors + piezo sensor

The build is: **Raspberry Pi 3B+**, **2 x L9110S** motor boards, **3 x N20 motors**, and a **piezo film** under the pill bowl that "hears" each pill land and the cup being picked up. The film needs only two resistors on the breadboard. Everything is powered from the Pi's one micro-USB supply. The phone app does the rest: schedule, prescriptions, label scanning and in-app alerts.

Wire one step, run its test, and only move on when it passes. Each test only needs the parts wired so far.

**How a dose works (what all of this adds up to):**
1. At a scheduled time the motor turns the disc and a pill drops into the cup. The piezo under the cup **hears it land**: that confirms the pill (no thump = "Nothing came out", not counted).
2. The buzzer beeps, the app shows *"Time for your pills"* and the LCD shows *"Pills ready"*.
3. After a **2-second cool-off** (the pill rolling, the motor coasting), **any vibration on the piezo = the cup was picked up = taken**. Tapping *I took it* in the app does the same.
4. Not picked up after **5 min**: a reminder beep. After **20 min**: the **buzzer alarm** starts, the app turns red and the LCD flashes *TAKE YOUR PILLS!*. The alert repeats every 10 min. After **60 min** it's logged as **not taken**.
5. Between doses the LCD shows the next dose and any container that's **low**; a red LED lights while one is low.

For a class demo, the app's **Admin panel** (step 15) can skip time ahead and fake the sensor inputs.

> **Golden rules**
> 1. **Unplug the Pi's power before moving any wire.**
> 2. **5 V and 3.3 V never touch each other.** Use separate breadboard rails and label them with tape.
> 3. Dummy pills only (candy). This is a class prototype.

**How to read pin numbers:** the Pi header has two numbering systems. **Physical pin** = position on the header (1–40). **GPIO** = the name the code uses. The tables give both. To see your board's layout, run `pinout` on the Pi.

Full pin chart: [pi3-pinout.webp](pi3-pinout.webp). It is drawn with the board turned sideways, so pin 1 is bottom-right. Or hold the Pi with the header along the top and the USB ports on the right:

```
 top row (edge):     2  4  6  8 10 12 14 ... 38 40
 bottom row:         1  3  5  7  9 11 13 ... 37 39      USB ports →
```

---

## Step 0: Software (once)

On the Pi, in the `100-project` folder:

```bash
git pull
```
```bash
./install.sh
```

Set the time zone (doses go by the Pi's clock):

```bash
sudo timedatectl set-timezone America/Los_Angeles
```

Then `sudo raspi-config`:
- **Interface Options > I2C > Yes**: the LCD screen (step 12) needs it.
- **Interface Options > SPI > No**: SPI shares pins with the motors.

Then:

```bash
sudo reboot
```

**Before every hardware test**, stop the app so it doesn't hold the pins:

```bash
sudo systemctl stop pill-dispenser
```

`./install.sh` (and a reboot) **starts the app again**, so stop it again after either. If a test says **"GPIO busy"** or "pin in use", the app is still running.

---

## Step 1: Power rails for the motor boards

| Wire from | To |
|-----------|----|
| Pi **physical 2** (5 V) | breadboard **+ rail** (red line). Tape it "5V" |
| Pi **physical 6** (GND) | breadboard **− rail** (blue line). Tape it "GND" |

Label the two L9110S boards **DUAL** (drives LEFT on channel A and CENTRE on channel B) and **SINGLE** (drives RIGHT on channel B). They're identical; the label is just so you can tell them apart.

| Wire from | To |
|-----------|----|
| DUAL **VCC** | 5V rail |
| DUAL **GND** | GND rail |
| SINGLE **VCC** | 5V rail |
| SINGLE **GND** | GND rail |

**Check:** a red LED lights on each board when the Pi is powered.

---

## Step 2: LEFT motor (DUAL board, channel A)

| Wire from | To |
|-----------|----|
| Pi **physical 12** (GPIO18) | DUAL **A-IA** |
| Pi **physical 37** (GPIO26) | DUAL **A-IB** |
| LEFT motor red + blue wires | DUAL **Motor A** green block (both in the same block; loosen the screws, insert, tighten, tug) |

Optional but recommended: a **10 kΩ resistor** from A-IA to GND and another from A-IB to GND, so the motor stays off while the Pi boots. Your six existing pull-downs do exactly this.

```bash
python3 tools/hw_test.py motor left
```

**Pass:** spins for 2 s. `motor left -r` spins the other way.

---

## Step 3: CENTRE motor (DUAL board, channel B)

| Wire from | To |
|-----------|----|
| Pi **physical 7** (GPIO4) | DUAL **B-IA** |
| Pi **physical 26** (GPIO7) | DUAL **B-IB** |
| CENTRE motor wires | DUAL **Motor B** green block |

```bash
python3 tools/hw_test.py motor centre
```

---

## Step 4: RIGHT motor (SINGLE board, channel B)

| Wire from | To |
|-----------|----|
| Pi **physical 24** (GPIO8) | SINGLE **B-IA** |
| Pi **physical 21** (GPIO9) | SINGLE **B-IB** |
| RIGHT motor wires | SINGLE **Motor B** green block |
| SINGLE **A-IA** and **A-IB** | GND rail (unused channel, kept off) |

The code doesn't care which channel is used, only which Pi pins. If you ever move the motor to channel A, move the two Pi wires to A-IA/A-IB **and** the motor to the Motor A block.

```bash
python3 tools/hw_test.py motor right
```
```bash
python3 tools/hw_test.py motors
```

The second command spins all three, one after another.

### If a motor doesn't spin

| Check | How |
|-------|-----|
| Motor itself | Fluke on **Ω**, probes on the motor's two wires (unscrewed from the block): about 5–50 Ω is good, OL = broken solder |
| Board powered | board LED on; Fluke **V** between VCC and GND reads about 5 V |
| Signal arriving | run `python3 tools/hw_test.py motor left -s 20`, then measure the IA pin to GND: about 3.3 V |
| Board output | during the same 20 s run, measure across the motor's green block: about 4–5 V. If 0, check IA/IB go to the right channel |
| "pin in use" error | SPI is still on (step 0) or the app is running (`sudo systemctl stop pill-dispenser`) |

---

## Step 5: Calibrate every motor (angle + time)

The motors have no position sensor, so each dispense is a **timed** move: run for X seconds and the disc turns Y degrees. Every motor runs at a slightly different speed, so **each one gets its own two numbers**:

| Setting | Meaning | Default |
|---------|---------|---------|
| **degrees** | how far one dispense turns the disc | **360** = one full turn: the pocket passes the hole, drops the pill and stops back at the start, away from the hole |
| **seconds per turn** | how long that motor takes for one full turn | none: must be measured |

Both are saved per motor in `data/calibration.json`. You never need to edit `config.py` for this. Use `left`, `centre`, `right`, or `all` for all three in a row.

**Do this with the compartments empty.** Stop the app first: `sudo systemctl stop pill-dispenser`.

### 5a. See where you are

```bash
python3 tools/hw_test.py show
```

This prints each motor's angle, speed and move time. A new motor shows "NOT CALIBRATED".

### 5b. Rough speed (one quick run per motor)

```bash
python3 tools/hw_test.py calibrate all
```

For each motor:
1. Draw a line on the disc edge with a marker and note where it points.
2. Press Enter. The motor runs for 2 seconds.
3. Type how many turns it made, fractions included (e.g. `1.5`).

**Shortcut** if you already know the speed. Example: 1.5 turns in 2 s = 2 ÷ 1.5 = 1.333 s per turn.

```bash
python3 tools/hw_test.py calibrate left --set 1.333
```

### 5c. Fine-tune each motor until it lands on the mark

```bash
python3 tools/hw_test.py tune all
```

For each motor it does one dispense move, then asks where it stopped:

| You type | Meaning | It then |
|----------|---------|---------|
| `s` | stopped **short** of the mark | runs a bit longer next time |
| `f` | went **too far** | runs a bit shorter next time |
| just **Enter** | landed on the mark | saves and moves on to the next motor |

Put the disc back on the mark by hand between rounds. Corrections start at 5% and halve every time you switch between `s` and `f`, so it closes in quickly. Every round is saved as you go.

### 5d. Check it holds over several moves

```bash
python3 tools/hw_test.py step all -n 3
```

Each disc should land back on its mark after every move. If one drifts, run `tune` on that motor again.

### Changing the angle (only if your disc isn't one-turn-per-pill)

```bash
python3 tools/hw_test.py calibrate centre --degrees 180
```

That one is for half a turn per pill. Then run `tune centre` again.

### 5e. Fine-tune inside the app (recommended once the app runs)

The test tool calibrates with the app stopped. The app itself is busier (web page, LCD, sensors), which can make a turn end a little late. So after switching the app to the real hardware (step 11), do a final pass **in the app**: *Settings → Admin → Motors*. Mark the disc, **Turn once**, then **Short** or **Too far** until each turn lands on the mark (1%, 2% or 5% per tap). It uses and saves the same calibration file. The app's log shows how long each turn really ran: `journalctl -u pill-dispenser | grep "motor ran"`.

### When to recalibrate

- after taking a disc or motor off and back on
- if moves start stopping short (motors slow down as parts wear or wiring changes)
- when someone reports it stopping over the hole

---

## Step 6: Piezo sensor (breadboard + GND rail)

Parts: the **piezo sensor** (flexible strip with 2 metal legs), **2 x 1 MΩ** resistors (brown-black-green), jumper wires. **Never solder onto the sensor**: push female jumper ends onto its two legs.

Pick three empty rows on the breadboard, all on the same side of the middle gap, and tape-label them **S**, **G** and **PI**. (The holes a–e in one numbered row are connected to each other.)

| Wire from | To |
|-----------|----|
| Sensor leg 1 (male end of its jumper) | row **S** |
| Sensor leg 2 (male end of its jumper) | row **G** |
| 1 MΩ resistor #1 | row **S** → row **G** |
| 1 MΩ resistor #2 | row **S** → row **PI** |
| row **G** | **GND rail** (blue line) |
| row **PI** | Pi **physical 29** (GPIO5) |

Either sensor leg can go in S or G. **Nothing goes to the 5V rail**, and **nothing goes from row S straight to the Pi**: resistor #2 protects the Pi's pin from the sensor's voltage spikes. A 100 kΩ works as resistor #2 too (anything from 100 kΩ to 1 MΩ; never less).

Pin 29: hold the Pi with the header along the top and the USB ports on the right; it's the **bottom row, 15th from the left**. See [pi3-pinout.webp](pi3-pinout.webp) (GPIO5).

```bash
python3 tools/hw_test.py piezo -s 20
```

**Pass:** says the pin is **LOW (good)**. Sensor still: nothing prints. Bend or flick the sensor with a finger: `HIT`.

---

## Step 7: If the sensor doesn't react

| Check | How |
|-------|-----|
| Always **HIGH** | resistor #1 isn't reaching row G, or row G isn't on the GND rail |
| No `HIT` when bent | sensor jumpers loose on its legs, or the male ends not in rows S and G |
| `HIT` only when bent, not when tapped flat | normal: the sensor signals when it **bends**. Step 8 mounts it so it can flex |
| Misses pills / pickups later | swap resistor #1 for **2.2 MΩ** (more sensitive) |
| Reacts to everything later | swap resistor #1 for **470 kΩ** (less sensitive) |
| "pin in use" error | the app is running: `sudo systemctl stop pill-dispenser` |

Power off before moving any wire: `sudo shutdown now`.

## Step 8: Fit the piezo film under the pill bowl

1. **Power off.** The leads are already wired in step 6. Make them long enough to reach the bowl, or extend them with jumper wires.
2. Mount the film **where pills land**, so it can bend: tape down **only the end with the pins**, and let the rest lie over a small gap or a piece of soft foam. A film taped flat to a hard surface barely reacts to a light pill.
3. **For pickups:** the cup should rest on the film (or on a thin plate on it) with foam underneath. Lifting the cup releases the weight and the film flexes back. One film can do both jobs if the pills land in the cup and the cup sits on the film.
4. Cushion the bowl from the frame with foam or rubber, so motor shake doesn't reach the film.
5. Keep the film's wires away from the motor wires, and tape them down so they don't flap.

```bash
python3 tools/hw_test.py piezo
```

**Pass:** drop a dummy pill into the bowl and you see `HIT`. Tap the table near the bowl and compare. Sitting still, there should be no HITs.

- **Pills don't register:** give the film more room to bend, or swap the 1 MΩ for 2.2 MΩ.
- **It reacts to everything:** swap the 1 MΩ for 470 kΩ, and add more foam under the bowl.

---

## Step 9: Teach it "pill vs motor shake"

Empty all three compartments first.

```bash
python3 tools/hw_test.py piezo-calibrate
```

It counts pulses with nothing happening, then while each motor runs briefly, then asks you to drop a dummy pill 5 times. It saves how many pulses mean "a pill". If it can't tell them apart, it tells you which resistor to change or to improve the mounting from step 8, then run it again.

### 9b. Check "cup picked up"

The same film also notices the cup being lifted. While a dose is waiting, a pickup marks it **taken** (History shows *Taken · picked up*). No pickup means the usual reminder, alarm and *not taken* alerts, saying "No pickup detected". The sensor is ignored while a motor runs and for a **2-second cool-off** after each drop, so dispensing never counts as a pickup. After that, **any vibration counts as taken**.

Too twitchy (a bump on the table marks it taken)? In `config.py` set `PICKUP_MIN_HITS = 3`: then it needs a few knocks within half a second, like a real lift. The cool-off length is `PICKUP_SETTLE`.

Nothing to calibrate. Check it the way the app uses it:

```bash
python3 tools/hw_test.py pickup
```

**Pass:** every pickup prints `PICKUP DETECTED`. With the default settings a firm tap does too; with `PICKUP_MIN_HITS = 3` one tap doesn't.

- **False pickups (too sensitive):** swap the 1 MΩ for 470 kΩ, cushion the bowl, tape the film's wires down.
- **Missed pickups:** swap the 1 MΩ for 2.2 MΩ, or make the cup sit directly on the film.
- To turn pickups off, set `PICKUP_SENSOR = False` in `config.py`.

---

## Step 10: Full dispense test, per container

Load each compartment with dummy pills.

```bash
python3 tools/hw_test.py dispense left
```

**Pass:** one pill drops, and it prints `PILL DETECTED`. Run it **20 times per container** and count:
- **Two pills drop:** the pocket is too big.
- **Pill drops but NO PILL DETECTED:** run `piezo-calibrate` again, mount the film so it can flex (step 8), or swap the 1 MΩ for 2.2 MΩ. During a demo you can also switch on *Trust the motor* in the Admin panel (step 15).
- **Nothing drops:** recalibrate the angle (step 5) or check the pocket fit.

---

## Step 11: Switch the app to the real hardware

```bash
echo "PILL_DRIVER=gpio" >> data/pill.env
```
```bash
./install.sh
```

Open the app on your phone. The yellow **SIM** badge is gone, and *Dispense Now* and scheduled doses move the real motors. Each pill is confirmed by the drop sensor. If no drop is heard, the app shows **"Nothing came out"** and does **not** count it. Check the cup.

**Back to simulation:** delete that line from `data/pill.env`, then run `./install.sh`.

Done testing? Start the app again (the tests needed it stopped):

```bash
sudo systemctl start pill-dispenser
```

### Alerts

- **Dose ready:** beep, notification in the app's bell, LCD "Pills ready".
- **Not picked up after 5 min:** reminder beep.
- **Not picked up after 20 min:** **buzzer alarm**, red banner on every screen, LCD "TAKE YOUR PILLS!" with the backlight flashing. Repeated every 10 min.
- **Not taken after 60 min:** logged as **not taken**, alarm stops.
- **Timings:** change them under *Settings > Reminders*.
- **Phone pop-ups and sounds:** *Settings > This phone*. These only work while the app is open in the phone's browser, so add it to the home screen and leave it open.

---

## Step 12: LCD screen (1602A with I2C board)

The screen is a **1602A** 16x2 LCD with a **PCF8574T I2C board** soldered to its 16 pins. That board turns the LCD into **4 wires**: GND, VCC, SDA, SCL. Nothing to solder.

**Once:** turn on I2C (the LCD talks over it), then reboot:

```bash
sudo raspi-config nonint do_i2c 0
```
```bash
sudo reboot
```

**Power off** (`sudo shutdown now`, unplug), then wire:

| Wire from | To |
|-----------|----|
| LCD board **GND** | **GND rail** (blue line) |
| LCD board **VCC** | **5V rail** (red line). The screen needs 5 V |
| LCD board **SDA** | Pi **physical 3** (GPIO2): bottom row, 2nd from left |
| LCD board **SCL** | Pi **physical 5** (GPIO3): bottom row, 3rd from left |

(Pi held with the header along the top and the USB ports on the right; "bottom row" is the inner row.)

> SDA and SCL are the wires most often swapped. If the scan below finds nothing, swap them.

### LCD on other pins (if physical 3/5 are taken)

Linux can run I2C in software on any two free pins. This uses **physical 16 (GPIO23) for SDA** and **physical 18 (GPIO24) for SCL**: top row, 8th and 9th from left.

```bash
echo "dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=23,i2c_gpio_scl=24" | sudo tee -a /boot/firmware/config.txt
```
```bash
sudo reboot
```

Set `LCD_I2C_BUS = 3` in `config.py`, and wire:

| Wire from | To |
|-----------|----|
| LCD board **GND** | **GND rail** |
| LCD board **VCC** | **5V rail** |
| LCD board **SDA** | Pi **physical 16** (GPIO23): top row, 8th from left |
| LCD board **SCL** | Pi **physical 18** (GPIO24): top row, 9th from left |

The tests below are the same.

**Test** (stop the app first: `sudo systemctl stop pill-dispenser`):

```bash
python3 tools/hw_test.py lcd-scan
```

**Pass:** shows `0x27` (or `0x3F`) `<- LCD backpack`.

```bash
python3 tools/hw_test.py lcd
```

**Pass:** "PillPal / LCD OK"; press Enter: "0123456789ABCDEF / abcdefghijklmnop", then a clock on line 2.

### What the LCD shows (when the app runs with `PILL_DRIVER=gpio`)

| When | Line 1 | Line 2 |
|------|--------|--------|
| A motor is turning | `Dispensing...` | the medication |
| Pills waiting in the cup | `Pills ready` | `1x Metformin` |
| ...not picked up for 20 min | `TAKE YOUR PILLS!` (backlight flashes) | `1x Metformin` |
| Otherwise, taking turns every 4 s | `Next Today 20:00` | `1x Metformin` |
| | `LOW: Metformin` (one screen per low container) | `3 left - refill` |

The screen's backlight has **one colour**, so it can't turn red: low stock gets its own LOW screen and lights the red LED from step 14. The Admin panel (step 15) shows a live copy of the screen, even without the hardware, and can put your own text on it for 8 seconds.

### If the LCD doesn't work

| What you see | Fix |
|--------------|-----|
| `I2C bus 1 not available` | I2C is off: run the two commands at the top of this step |
| Scan finds nothing | swap SDA/SCL; check VCC on the **5V** rail and GND on the GND rail |
| Found at another address | put that number in `config.py`: `LCD_I2C_ADDR = 0x20` (for example) |
| Backlight on, no letters (or solid boxes) | turn the **blue knob** on the I2C board with a small screwdriver while `lcd` runs |
| No backlight | the jumper on the I2C board's 2 pins (LED) must be on |

### 12-alt. LCD without the I2C board (6 Pi pins)

Only if your LCD has **no** PCF8574T board on the back. Set `LCD_TYPE = "gpio"` in `config.py`, solder a 16-pin header on (short ends in from the back, solder on the front), and wire:

Female ends of jumper wires go onto the LCD's header pins. Pins are counted **1 = GND** (left on the front) to **16 = BLK**.

| Wire from | To |
|-----------|----|
| LCD **1 GND** | GND rail |
| LCD **2 VDD** | 5V rail |
| LCD **3 VO** (contrast) | GND rail |
| LCD **4 RS** | Pi **physical 11** (GPIO17) |
| LCD **5 RW** | GND rail |
| LCD **6 E** | Pi **physical 13** (GPIO27) |
| LCD **7–10 D0–D3** | nothing |
| LCD **11 D4** | Pi **physical 15** (GPIO22) |
| LCD **12 D5** | Pi **physical 16** (GPIO23) |
| LCD **13 D6** | Pi **physical 18** (GPIO24) |
| LCD **14 D7** | Pi **physical 22** (GPIO25) |
| LCD **15 BLA** (backlight +) | 5V rail |
| LCD **16 BLK** (backlight −) | GND rail |

Four LCD pins go to the GND rail and two to the 5V rail: use separate holes along each line.

> **RW must go to GND.** That keeps the LCD in "listen only" mode, so it can never push its 5 V back into the Pi's 3.3 V pins. The Pi's 3.3 V signals are enough for the LCD to read.

**Contrast (no knob on this version):** VO straight to GND gives full contrast, which is normally readable on a 5 V screen. If the text is hard to read because the whole screen is too dark, put a resistor between VO and the GND rail instead of the wire: start with 1 kΩ, go up (2.2 kΩ, 4.7 kΩ) for lighter.

---

## Step 13: Buzzer (MH-FMD)

The **MH-FMD** module (3 pins: **VCC**, **I/O**, **GND**) beeps for doses, reminders, the alarm and errors. It sounds when its I/O pin is **LOW**, so two things matter:
- **VCC goes to 3.3 V, not 5 V.** On 5 V the Pi can't fully switch it off and it buzzes nonstop.
- **I/O goes to GPIO6**, which the Pi holds HIGH while booting, so it stays quiet until the app starts.

**Power off**, then wire:

| Wire from | To |
|-----------|----|
| Buzzer **VCC** | Pi **physical 1** (3.3 V): bottom row, 1st from left |
| Buzzer **GND** | **GND rail** (blue line) |
| Buzzer **I/O** | Pi **physical 31** (GPIO6): bottom row, 16th from left |

**Test** (app stopped):

```bash
python3 tools/hw_test.py speaker
```

**Pass:** quiet at first, then 5 different beep patterns with silence in between.

| What you hear | Fix |
|---------------|-----|
| Buzzes nonstop | VCC is on 5 V: move it to physical 1 (3.3 V). Or I/O is on the wrong pin |
| Nothing | I/O not on physical 31; VCC/GND loose |
| Only clicks, or very faint | probably a passive buzzer: see *Too quiet* below |

### Too quiet

1. **Peel the sticker** off the top of the round buzzer, if there is one (often says "remove seal after washing"). It muffles it a lot.
2. **Check if it's passive.** Some MH-FMD boards are the passive kind: switched on and off they only click or hiss faintly; they need the Pi to play a tone. Try:

   ```bash
   python3 tools/hw_test.py speaker --sweep
   ```

   It plays tones from 1000 to 5000 Hz. If they're **much louder** than before, it's passive. Keep the loudest number, e.g. 2500:

   ```bash
   echo "PILL_SPEAKER_KIND=passive" >> data/pill.env
   ```
   ```bash
   echo "PILL_SPEAKER_FREQ=2500" >> data/pill.env
   ```

   Run `python3 tools/hw_test.py speaker` again: every pattern should now be a clear tone. Then restart the app (`sudo systemctl restart pill-dispenser`).
3. **All tones equally faint:** it's an active buzzer on 3.3 V, which is as loud as this module safely gets on the Pi (on 5 V it can't be switched off). Point it out of the case through a hole, don't cover it.

The app uses it only with the real hardware (`PILL_DRIVER=gpio`, step 11). Restart the app after testing: `sudo systemctl start pill-dispenser`.

---

## Step 14: Red "low on pills" LED

Lights while any container is low (5 pills or fewer, or under 3 days left). Parts: one **red LED** and one **330 Ω** resistor (orange-orange-brown).

**Power off**, then wire:

| Wire from | To |
|-----------|----|
| Pi **physical 36** (GPIO16): top row, 18th from left | 330 Ω resistor, one end |
| 330 Ω resistor, other end | LED **long leg** (+) |
| LED **short leg** (−, flat side of the rim) | **GND rail** |

**Test** (app stopped):

```bash
python3 tools/hw_test.py led
```

**Pass:** blinks 5 times. Nothing: the LED is probably backwards, so flip it. To leave it out, set `LOW_LED_PIN = None` in `config.py`.

---

## Step 15: Admin & demo panel (in the app)

### Everything from SSH is here too

Once the app runs with the real hardware (step 11), you don't need SSH or to stop the app: *Settings → Admin & demo panel* has a button for each script. The app owns the pins, so the panel runs the job and nothing else moves meanwhile.

| SSH command | Admin panel |
|-------------|-------------|
| `hw_test.py motor left`, `motors` | Motors → **±3° / ±15°** (nudge) |
| line a disc up before calibrating | Motors → **−15° −3° +3° +15°** |
| `calibrate left` (run 2 s, count turns) | Motors → Speed & angle → **Run 2 s**, type the turns, **Save** |
| `calibrate left --set 1.33 --degrees 360` | Motors → Speed & angle → **Set directly** |
| `tune left` | Motors → **Turn once**, then **Short** / **Too far** |
| `step left -n 3` | Motors → Speed & angle → **Check: 3 turns in a row** |
| `piezo` (live view) | Sensor → **Start listening** |
| `piezo-calibrate` | Sensor → **Calibrate drop detection**: Quiet → Motor shake → Pill drops (3–5) → **Save**. It switches the drop check on with no restart |
| `dispense left` (drop check test) | Sensor → **Test · <container>** (doesn't change stock or history) |
| `pickup` | Demo → **Pill drop**, then lift the cup |
| `speaker`, `speaker --sweep` | Devices → Buzzer: every pattern. The tone sweep (finding a passive buzzer's best pitch) is SSH only |
| `led` | Devices → Low-stock LED → **Blink** |
| `lcd`, `lcd-scan` | Devices → LCD → **Test pattern**, **Scan I2C** |
| `show` | Devices → Hardware status |

Still SSH-only: `lcd-pins` (LCD without its I2C board) and `pickup-calibrate` (amplifier wiring only).

### Debug tab: diagnostics and a shell

- **Diagnostics** (always there, read-only): app log, service status, power/throttling, temperature, memory, disk, uptime, I2C devices, network, Tailscale, calibration file, `data/pill.env`, code version, clock/time zone.
- **Shell:** runs commands on the Pi, unlocked with the Pi's **root password** for 15 minutes. Root has no password on a fresh Pi OS, so set one **once** over SSH:

  ```bash
  sudo passwd root
  ```

  Commands run as the app's user (use `sudo` for root jobs), one at a time, up to 60 s, nothing interactive (`nano`, `top`; use `cat`, `tail`, `top -bn1`). Five wrong passwords lock it for 5 minutes. Every command is written to the app's log (`journalctl -u pill-dispenser | grep "web shell"`).

  **Careful:** anyone who can open PillPal (everyone on your tailnet) can *try* the password, so make it a strong one, and don't share the Pi with people you wouldn't give a root login.

### The panel

*Settings > Admin & demo panel.* Made for showing the dispenser in class, and as a backup if a sensor misbehaves. Everything here goes through the same code as the real sensors, so the app, LCD, buzzer and history react exactly as they would for real.

| Section | What it does |
|---------|--------------|
| **Demo time** | Move the app's clock ahead: +5 min, +20 min, +1 hour, or straight to the next dose. A purple chip at the top shows it's on. Skipping never jumps over a dose: it stops right at it, so the dose drops. *Back to real time* resets it |
| **Fake sensor input** | *Pill drop* = as if the motor dropped a pill and the piezo heard it (a dose starts waiting, beep, notification). *Cup picked up* = as if the piezo felt the pickup (dose taken) |
| **Trust the motor** | If the drop sensor stops hearing pills, real dispenses still count |
| **Notifications & buzzer** | Send a sample of each notification; beep or a 5-second alarm |
| **LCD** | Live copy of the screen; type two lines to show your own message |
| **Hardware status** | Which sensors are working, and each motor's calibration |
| **Clear demo data** | Removes waiting doses, history and notifications (keeps prescriptions and the schedule) |

**A 2-minute demo:**
1. Meds: scan a label (or edit a prescription). Schedule: add a time.
2. Admin: **Next dose**. The motor turns and the pill drops; in simulation it's instant. Beep, "Pills ready" on the LCD and the phone.
3. **+20 min**: the alarm buzzes, the app goes red, the LCD flashes "TAKE YOUR PILLS!".
4. Pick up the cup (or **Cup picked up**): taken, alarm off. History shows it.
5. **Back to real time.**

---

## Pin summary

| What | Physical pin | GPIO |
|------|--------------|------|
| Motor boards 5 V | 2 | – |
| Motor boards GND | 6 | – |
| LEFT motor IA / IB | 12 / 37 | 18 / 26 |
| CENTRE motor IA / IB | 7 / 26 | 4 / 7 |
| RIGHT motor IA / IB (SINGLE board, channel B) | 24 / 21 | 8 / 9 |
| Piezo sensor (through resistor #2) | 29 | 5 |
| Piezo sensor GND | GND rail | – |
| LCD I2C board SDA / SCL | 3 / 5 (or 16 / 18 with `LCD_I2C_BUS = 3`) | 2 / 3 (or 23 / 24) |
| LCD I2C board VCC / GND | 5V rail / GND rail | – |
| Buzzer I/O | 31 | 6 |
| Buzzer VCC | 1 (3.3 V) | – |
| Buzzer GND | GND rail | – |
| Red low-stock LED (through 330 Ω) | 36 | 16 |
| Red LED − | GND rail | – |

Motor pins are also in `config.py`. Optional extra for later, off by default in `config.py`: "I took it" button (GPIO14).

---

## Appendix: amplifier version of the sensor (optional)

Only if the breadboard-only sensor (step 6) can't hear pills reliably. This version measures *how hard* each knock is instead of just "knock / no knock", and can be tuned in software. It needs an **MCP6002** chip and an **ADS1015** board. Build it instead of step 6, then set `PIEZO_INPUT = "ads1015"` in `config.py`, and connect the film's two leads to **P** and **REF** (not GND). Calibrate with `piezo-calibrate` and `pickup-calibrate` (`--set 0.3` makes pickups less sensitive).

Use a **separate breadboard**, or the far end of the big one, with **its own rails**. This board runs on **3.3 V**, never 5 V.

Parts: **MCP6002** chip (8 legs), **ADS1015** board, resistors **3 x 10 kΩ, 2 x 100 kΩ, 1 x 1 MΩ, 1 x 1 kΩ**, **2 x 1N4148** diodes, **2 x 100 nF** caps, **1 x 1 µF** cap.

### A6a. Power

| Wire from | To |
|-----------|----|
| Pi **physical 1** (3.3 V) | sensor board **+ rail**. Tape it "3V3" |
| Pi **physical 9** (GND) | sensor board **− rail**. Tape it "GND" |

Push the **MCP6002** across the breadboard's centre gap, notch/dot facing left. Looking from above, pins go **1-2-3-4 along the bottom from the notch end**, then **5-6-7-8 back along the top**: pin 1 is bottom-left, pin 8 is top-left.

```
   8  7  6  5
  ┌──────────┐
  ◖ MCP6002  │      ◖ = notch / dot
  └──────────┘
   1  2  3  4
```

| Part | From | To |
|------|------|----|
| wire | chip **pin 8** | 3V3 rail |
| wire | chip **pin 4** | GND rail |
| 100 nF cap | chip **pin 8** | chip **pin 4** (keep it close to the chip) |

### A6b. Middle voltage (1.65 V)

Pick three empty breadboard columns and tape-label them **MID**, **REF** and **P**. Each is one electrical point.

| Part | From | To |
|------|------|----|
| 10 kΩ | 3V3 rail | MID |
| 10 kΩ | MID | GND rail |
| 1 µF cap | MID (**+** leg if it has one) | GND rail |
| wire | MID | chip **pin 3** |
| wire | chip **pin 1** | chip **pin 2** |
| wire | chip **pin 1** | REF |

**Check:** power up and set the Fluke to **V**, black probe on GND. **MID** and **REF** should both read about **1.65 V**. If you see 0 V or 3.3 V, recheck A6a/A6b. Power off again.

### A6c. Sensor input (protects the chip)

| Part | From | To |
|------|------|----|
| 1 MΩ | P | REF |
| 100 kΩ | P | chip **pin 5** |
| diode 1 | **plain end** on chip **pin 5** | **striped end** on REF |
| diode 2 | **plain end** on REF | **striped end** on chip **pin 5** |

The two diodes sit side by side between the same two points, facing **opposite** ways.

### A6d. Amplifier and filter

| Part | From | To |
|------|------|----|
| 100 kΩ | chip **pin 7** | chip **pin 6** |
| 10 kΩ | chip **pin 6** | REF |
| 1 kΩ | chip **pin 7** | an empty column, tape it **OUT** |
| 100 nF cap | OUT | GND rail |

---

### A7. Connect the ADS1015

Use the labels printed on the ADS1015 board:

| ADS1015 label | To |
|---------------|----|
| **VDD** (or VCC) | 3V3 rail |
| **GND** | GND rail |
| **SCL** | Pi **physical 5** (GPIO3) |
| **SDA** | Pi **physical 3** (GPIO2) |
| **ADDR** | GND rail |
| **A0** | OUT (from A6d) |

Leave A1, A2, A3 and ALRT unconnected.

```bash
i2cdetect -y 1
```

**Pass:** `48` appears in the grid. If you see nothing, check SDA/SCL (often swapped) and that I2C is enabled.

```bash
python3 tools/hw_test.py piezo -s 10
```

**Pass:** "Idle level" is about 1.65 V.
