# Hardware guide v6 (revision of the v5 visual build manual)

This revises the *v5 visual assembly manual (27 Nov 2026)*. The v5 pin tables are **correct**: every BCM/physical pin pair was checked, and no pin is used twice. The power and ground rules are also right. What changes below: a bench test you can do right now, a few corrections, and simplifications that cut parts and risk. Anything not mentioned here stays as v5 says.

> Class prototype. Dummy pills only. Power off before moving any wire.

## Team decisions (29 Nov)

- **No index switches.** Each dispense turns the disc a fixed angle (`degrees` per container in `config.py`, default 90). The angle comes from timing: each motor's speed is calibrated once. Trade-off: no position feedback, so small errors add up over many cycles. If a disc drifts, re-align it by hand or re-run calibration.
- **One power supply.** The Pi's micro-USB supply also powers both L9110S boards (Pi pin 2, 5 V to driver VCC). To keep the Pi from dipping, motors **never run at the same time** and each one **soft-starts** (ramps up over 0.25 s).
- The motor buffer (AHCT244) is **not needed**: the L9110S switches fine from the Pi's 3.3 V at 5 V VCC (tested).

Sections 2.1, 2.2, 2.4 and 2.8 below were written before these decisions; where they disagree, the decisions win.

---

## 1. Bench test now: spin one motor (Pi powered from a laptop)

**Key fact:** GPIO pins only send the on/off *signal* (3.3 V, a few mA). They cannot power a motor. Motor current comes from the L9110S **VCC** pin, so the driver board needs its own power connection or nothing will turn.

### Quick-test wiring (one motor, unloaded, short runs only)

| From | To | Note |
|------|----|------|
| Pi physical pin 2 (5 V) | DUAL board **VCC** | quick test only: laptop USB is weak |
| Pi physical pin 6 (GND) | DUAL board **GND** | |
| Pi physical pin 12 (GPIO18) | DUAL **A-IA** | |
| Pi physical pin 37 (GPIO26) | DUAL **A-IB** | |
| LEFT motor red + blue | DUAL **Motor A** green block | |

**Better, if you have it:** 4 x AA in a holder. Battery + goes to driver VCC, battery - goes to driver GND, *and* driver GND goes to Pi pin 6. In that case **do not** connect Pi 5 V to VCC: two positive supplies must never touch.

Leave the AHCT244 buffer out for this test. Pi pin goes straight to driver IA/IB, with the existing 10 kohm pull-downs.

### Run it (on the Pi)

```bash
sudo systemctl stop pill-dispenser
```
```bash
python3 tools/motor_test.py left -s 2
```
```bash
vcgencmd get_throttled
```

`left` = GPIO18/26, `centre` = GPIO4/7, `right` = GPIO8/9. Add `-r` to reverse. `get_throttled` should say `throttled=0x0`. Anything else means the Pi's supply sagged: stop and use the battery option.

If CENTRE or RIGHT gives "pin in use": GPIO7/8/9 are SPI pins. Run `sudo raspi-config` > Interface Options > SPI > **No**, then reboot.

### It didn't spin: multimeter ladder

Run `python3 tools/motor_test.py left -s 20` (20 s of steady signal). Black probe on GND, then measure in this order. The first step that fails is your problem.

| # | Measure | Expect | If wrong |
|---|---------|--------|----------|
| 1 | Pi pin 12 (GPIO18) | ~3.3 V | wrong pin, or script error: read its output |
| 2 | Driver A-IA pin | ~3.3 V | jumper or breadboard strip problem |
| 3 | Driver VCC | ~5 V | driver not powered (see wiring above) |
| 4 | Across the Motor A green block | ~VCC (5 V) | driver isn't switching on 3.3 V: **this is when you need the AHCT244 buffer** (section 2.2) |
| 5 | Step 4 OK but motor still | | loose motor lead in the green block, or the motor is stuck |

---

## 2. Corrections and simplifications to v5

### 2.1 Motor power: the buck-boost regulator is optional

N20 "6 V" motors and the L9110S (rated about 2.5–12 V) can run **directly from 4 x AA**: about 6 V with fresh alkalines, 4.8 V with NiMH. That removes the 6-cell pack and the Pololu buck-boost for a class prototype. Keep the **switch + fuse** and the bulk capacitor. Use v5's 6-cell + regulator only if speed must stay constant as the batteries drain.

### 2.2 AHCT244 motor buffer: test before you build it

v5 adds a 5 V buffer because a 3.3 V signal *may* not count as HIGH for some L9110S variants. That's a fair worry, but measure first. If step 4 of the ladder reads ~VCC when the Pi drives IA directly, with the motor supply you'll actually use, skip the buffer. If it doesn't, build it exactly as v5 Ref 09 says (that pin table is correct).

### 2.3 LCD: the second buffer is usually unnecessary

With RW tied to GND (v5 does this), the LCD never sends 5 V back to the Pi. Most HD44780 modules accept 3.3 V as HIGH on a 5 V supply, so try wiring the Pi straight to RS/E/D4–D7 first. Easier still: a **PCF8574 I2C backpack** puts the LCD on the existing I2C bus and frees six GPIO pins.

### 2.4 Position sensing: 3 switches, no MCP23017

v5 uses HOME + INDEX per disc (6 switches) through an MCP23017. **If each disc has one pocket**, one marker per revolution is both "home" and "index", so one switch per disc is enough. Wire them directly:

| Switch | Pi (BCM / physical) | Wiring |
|--------|---------------------|--------|
| LEFT index | GPIO10 / 19 | COM to GND, NO to pin (internal pull-up) |
| CENTRE index | GPIO11 / 23 | same |
| RIGHT index | GPIO15 / 10 | same (serial console must be off, see 2.9) |

That drops the MCP23017, 3 switches, 6 pull-ups and their brackets. Keep v5's MCP23017 design only if a disc has several pockets.

### 2.5 The speaker already exists

v5 says "no speaker is in your confirmed inventory", but the parts order included a **piezo speaker (Lee PID 4963, 4 kHz)**. Driven with a 4 kHz signal from a GPIO pin, it gives the app's beep and alarm. Wire it to **GPIO16 (physical 36)** and GND. GPIO16 is keypad column 2, but keys 2/5/8/0 aren't used by the planned A/B/C/#/* controls, so leave that keypad column unconnected. For a louder sound, route it through a spare AHCT244 channel (inputs 15/17, outputs 5/3) at 5 V.

### 2.6 Drop sensor (piezo film): highest risk, keep it last

The film + MCP6002 + ADS1015 circuit in v5 Build 7–11 is reasonable, but it is the part most likely to eat time: calibration, and telling motor vibration apart from a real drop. Do it **after** the motors and index switches work. If it can't be tuned reliably in time, a fallback is an IR break-beam across the chute on a digital pin. The app treats "no drop seen" as uncertain either way.

### 2.7 RTC is optional

The Pi has to be online for Tailscale anyway, so it gets the time from the network. Skip the DS1307 unless you need offline demos. If you fit it, v5's 3.3 V I2C warning stands.

### 2.8 Power for the final build

A laptop USB port (0.5–0.9 A) is fine for bench tests only. The Pi 3B+ wants a **5 V, 2.5 A** supply or a 3 A power bank, as v5 says.

### 2.9 Before enabling serial pins

Disable the serial console (`raspi-config` > Interface Options > Serial Port > login shell **No**, hardware **No**). The button is on GPIO14 and an index switch is on GPIO15. Keep SPI off (GPIO7/8/9 are motors). Enable I2C.

---

## 3. Pin map v6 (BCM / physical)

| Function | Pins |
|----------|------|
| LEFT motor IA / IB | GPIO18 / 12, GPIO26 / 37 |
| CENTRE motor IA / IB | GPIO4 / 7, GPIO7 / 26 |
| RIGHT motor IA / IB | GPIO8 / 24, GPIO9 / 21 |
| Index switches L / C / R | GPIO10 / 19, GPIO11 / 23, GPIO15 / 10 |
| Speaker | GPIO16 / 36 |
| Red button | GPIO14 / 8 |
| I2C (ADS1015 for piezo, optional RTC/LCD backpack) | GPIO2 / 3, GPIO3 / 5 |
| LCD RS, E, D4–D7 (parallel) | GPIO17 / 11, 27 / 13, 22 / 15, 23 / 16, 24 / 18, 25 / 22 |
| Keypad rows R1–R4 | GPIO5 / 29, 6 / 31, 13 / 33, 19 / 35 |
| Keypad columns C1, C3, C4 (C2 unused) | GPIO12 / 32, 20 / 38, 21 / 40 |

Motor pins are also stored in `config.py` (each container's `hw` dict) for the software driver.

## 4. Test every component

Stop the app first so it doesn't hold the pins, then work down the list. Each test prints what you should see.

```bash
sudo systemctl stop pill-dispenser
```

| # | Command | Pass when |
|---|---------|-----------|
| 1 | `python3 tools/hw_test.py motors` | left, centre, right each turn, one after another |
| 2 | `python3 tools/hw_test.py calibrate left` (then `centre`, `right`) | mark the disc, press Enter, count the turns, type the number |
| 3 | `python3 tools/hw_test.py step left -n 4` | 4 x 90 deg = exactly one full turn back to the mark (adjust with `calibrate left --set <s/rev>`) |
| 4 | `python3 tools/hw_test.py speaker` | five different beep patterns (speaker + on GPIO16, - on GND) |
| 5 | `python3 tools/hw_test.py button` | each press prints once (button between GPIO14 and GND) |
| 6 | `python3 tools/hw_test.py lcd` | "Pill dispenser" + "LCD OK" (adjust the contrast pot if blank) |
| 7 | `python3 tools/hw_test.py keypad` | each key you press is printed (2/5/8/0 aren't wired) |
| 8 | `python3 tools/hw_test.py piezo` | idle ~1.65 V; a dropped dummy pill prints HIT, motor-only running doesn't |

For the button, disable the serial console first (section 2.9). For the piezo test, enable I2C (`sudo raspi-config` > Interface Options > I2C) and check `i2cdetect -y 1` shows `48`.

## 5. Switch the app to real hardware

After steps 1–5 pass:

```bash
echo "PILL_DRIVER=gpio" >> data/pill.env
```
```bash
./install.sh
```

The installer restarts the app. The SIM badge disappears, and Dispense Now and scheduled doses now move the real motors. The speaker beeps at dose time and sounds the alarm if a dose isn't taken. The red button marks the oldest waiting dose as taken. LCD, keypad and piezo are tested by `hw_test.py` but **not used by the app yet**. To go back to simulation, delete that line from `data/pill.env` and restart the app.
