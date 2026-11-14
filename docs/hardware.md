# Hardware guide

How the Typhoon Sand Table is wired, powered, calibrated and brought up. Written so that a beginner can rebuild it: we were beginners too.

<p align="center">
  <img src="media/build_breadboard.jpg" width="32%" alt="Breadboard with Arduino and drivers">
  <img src="media/build_motor.jpg" width="32%" alt="NEMA 17 stepper motor of the printer">
  <img src="media/build_kit.jpg" width="32%" alt="Motor cables and A4988 drivers from the kit">
</p>

## Principle

```text
 laptop ──USB──► Arduino Mega ──STEP/DIR/EN (5 V logic)──► A4988 ×3 ──coil current──► NEMA 17 ×3
                                                             ▲
                                     15 V power supply ──────┘ (VMOT only)
```

The Arduino only produces 5 V logic pulses. The A4988 is the power stage: it switches the 15 V motor current, so no extra transistors are needed. One `STEP` pulse = one microstep; `DIR` sets the direction; `EN` low = motors energised.

## Pin map

| Signal | Arduino Mega pin | Driver(s) |
|---|---|---|
| X STEP | D2 | X |
| X DIR | D3 | X |
| Y STEP | D4 | Y1 **and** Y2 (in parallel) |
| Y DIR | D5 | Y1 **and** Y2 (in parallel) |
| ENABLE | D8 | all three |
| 5 V / GND | 5V / GND | VDD / GND of all three |

The gantry axis has **two motors**, one at the front and one at the back. Driving only one of them makes the gantry twist and stall. Driver Y2 therefore shares STEP, DIR and EN with Y1, so both always make exactly the same steps. No firmware change is needed. If Y2 pushes the wrong way, swap one coil pair on Y2.

## Every driver

| A4988 pin | Connect to |
|---|---|
| VMOT / GND (power side) | 15 V / GND of the power supply, **100 µF ≥ 25 V electrolytic capacitor** across them, close to the driver |
| VDD / GND (logic side) | Arduino 5 V / GND |
| RESET ↔ SLEEP | bridged with a short wire |
| MS1, MS2, MS3 | 5 V → 1/16 microstep |
| 1A / 1B, 2A / 2B | one motor coil pair each |

**Common ground:** GND of the power supply and GND of the Arduino must be connected.

**Current limit:** with an `R100` sense resistor, I = Vref / 0.8. We set Vref ≈ 0.6 V (≈ 0.75 A), measured between the potentiometer and GND with USB on and the motor supply off. Moving a magnet and a light puck needs far less than the motor's rated 1.5 A, and the drivers stay cool.

## Power rules

| When | Do |
|---|---|
| Switching on | USB first → upload firmware → then plug in the 15 V supply |
| Switching off | Unplug the 15 V supply first → then USB |
| Changing any wire | Always unplug the 15 V supply first. Hot-plugging a motor destroys the A4988. |
| Smell, smoke, very hot part | Pull the 15 V supply |

The 15 V supply never goes to the Arduino barrel jack. The Arduino lives on USB.

## Bring-up, step by step

1. **Find the coil pairs** of each motor: multimeter on Ω, a pair reads about 2–3 Ω, wires of different coils read open. Alternatively, short two wires and turn the shaft by hand: a pair makes it noticeably harder to turn.
2. **Set Vref** on each driver (see above).
3. **`firmware/tests/diagnose`**: one full step every 0.5 s with a log line per step. A correctly wired motor ticks in one direction; crossed coils make it jitter in place.
4. **`firmware/tests/all_axes`**: X one turn forward and back, then Y half a turn. Check that Y1 and Y2 move the gantry in the same direction.
5. **`firmware/typhoon_sand_table`**: the real firmware. Open the Serial Monitor at 115200 baud, send `M115`, expect `FIRMWARE_NAME:TyphoonSandTable`, then try `G92 X50 Y50` and `G1 X60 F1500`.
6. **`firmware/tests/stop`**: disables all drivers, for when you want silence.

Upload with the Arduino IDE (board "Arduino Mega or Mega 2560") or:

```bash
arduino-cli compile --fqbn arduino:avr:mega --upload -p /dev/cu.usbmodemXXXX firmware/typhoon_sand_table
```

## Calibration

1. Command a 200 mm move, measure it with a ruler, scale `STEPS_PER_MM_X/Y` in the firmware. Ours: X 88.9, Y 82.1 steps/mm at 1/16 microstep.
2. Jog to both ends to find the usable travel, enter it as `X_MAX/Y_MAX` (firmware) and `PLATE_W/H` (`app/app.py`). Ours: 280 × 315 mm.
3. Origin: the carriage pushed against the front-left stops is `X −5 / Y −7` (`STOP_GAP_X/Y`), so 0/0 sits just off the stops. Directions seen from the operator side: X+ right, Y+ back.
4. Lay the tray, put the carriage in the start corner and measure where the puck centre sits on the tray. Enter it as `TRAY_AT` in `app/app.py`. If the drawn lines sit beside the printed coast, shift `TRAY_AT`.
5. The app saves the last confirmed position to `app/position.json` after every move, so a restart continues where it stopped. Only if the carriage was moved by hand: push it into the start corner and start with `--corner`.

## The map and the puck

- **Map tray** (`hardware/stl/japan_map_part1-4.stl`): 505 × 505 mm, 5 mm floor, 20 mm rim, land raised 2 mm with vertical edges, Mercator ≈ 16.3 mm per degree. Printed in four parts.
- **Puck** (`hardware/stl/ufo_puck_9.5x9.5x7_10deg.stl`): Ø 44.9 mm with a straight 10° chamfer, so it climbs the 2 mm coastline step instead of catching on it. Print upside down, 0.1 mm layers, sand the chamfer smooth.
  Generate other sizes: `python3 tools/ufo_puck.py --magnet 9.5x9.5x7 --angle 8 10 12` (block magnet) or `--magnet d8x3` (round magnet).
- **Lid** (`hardware/stl/ufo_lid_satellite.stl`): a typhoon seen from a satellite, four cloud bands winding counter-clockwise around an open eye. `python3 tools/ufo_lid.py`.
- **Magnets**: 9.5 × 9.5 × 3 mm neodymium blocks. Under the tray a taped 2 × 2 tower on the carriage (it pulls through about 10 mm of foam and the 5 mm tray floor), on top a single stack of the same magnets in the puck.

## Lessons learned (the expensive way)

| Symptom | Cause / fix |
|---|---|
| Motors only buzz and get hot | The old printer's wiring harness had crossed coils and loose pins. Plug fresh 4-wire motor cables straight onto the motors. |
| Rough, rattling motion | Full step at 50–250 steps/s sits in the NEMA 17 resonance band → 1/16 microstep (MS1–3 to 5 V). Also make sure EN is driven, not floating. |
| Gantry jerks or stalls | Only one of the two Y motors connected. Wire Y2 in parallel. |
| Nothing moves, 0 V on the rails | Short circuit: a GND wire in the + rail. The supply shuts down. |
| Capacitor gets hot or pops | Inserted the wrong way round. The light stripe marks **minus**. |
| Puck loses the magnet on the coast | Lower `DRAW_F`, keep the sand at about 1 mm in the sea and none on the land. |
