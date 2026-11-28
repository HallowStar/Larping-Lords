# SortLah build files

Blueprint (full design, drawings, protocol): https://claude.ai/artifact/Tbv3Y7CW6SN8hegNoSHxak
Assembly guide (step-by-step pictures): https://claude.ai/artifact/Fwm6kvZTGVopDBqE6nunfP  (pictures also in `assembly/`)
Pitch slides: https://claude.ai/artifact/YVtZEb6HPnktWk7gkyLmAu

| Folder | What | Who |
|---|---|---|
| `cad/stl/` | 3D-print files | Jaiou |
| `cad/dxf/` | Laser-cut files | Giolin |
| `firmware/` | ESP32 code | Victor |
| `sortlah-diagrams/` | Drawings + wiring (`6-wiring.png`) | Everyone |
| `cad/previews/` | Pictures of every part and sheet | Everyone |

## Getting the files
Everything is in the `hardware/` folder of this repo.

**First time:**
1. Install Git: https://git-scm.com/downloads (keep the default options).
2. Open a terminal (in VS Code: Terminal → New Terminal) and go to where you want the folder, for example `cd Documents`.
3. Run:
   ```
   git clone https://github.com/HallowStar/Larping-Lords.git
   ```
4. The files are now in `Larping-Lords/hardware/`.

**Getting new files later** (Steven keeps adding them):
```
cd Larping-Lords
git pull
```
If `git pull` complains that your local changes would be overwritten, you edited a file that also changed online. Copy anything you want to keep somewhere else, then run `git checkout -- .` and `git pull` again.

**No Git?** On the GitHub page click **Code → Download ZIP**. Download a fresh ZIP each time to get updates.

## Jaiou: 3D printing (Bambu P1S, PLA, 0.2 mm layers, 20 % infill)
1. **Print `0_fit_test.stl` first** (about 10 min). Check that the servo drops into the window, the small screws bite, and the straight servo arm sits in the groove. If anything is tight, tell Steven so the size can be adjusted.
2. Then print: `1_cap_collar` (supports: Auto, the only one that needs them), `2_tilt_bracket`, `3a_cradle_cheek_horn`, `3b_cradle_cheek_pin`, `4_sensor_clip` ×3 and `5_pivot_pin` ×2 (one spare). The files are already in the right print orientation.
3. Also needed: the servo's own small screws and the hot glue gun. The pivot is the printed `5_pivot_pin`: push it through `3b` into the bracket's slot and hot-glue it to the bracket only (the tray must still turn on it).
4. Use the **straight two-sided** white servo arm (not the cross) for the tray cradle.

## Giolin: laser cutting
1. **Cut `joint_test_A` + `joint_test_B` first** (scrap wood; see `cad/previews/joint_test_guide.png`). If the finger joints are loose or too tight, tell Steven: only one number (`KERF`) needs changing.
2. Then cut the `SHEET_*.dxf` files, one per sheet. Red = **CUT**, blue = **ENGRAVE** (light). Wood is 3 sheets of 980 × 680 (the third holds only the lid, so an offcut works); acrylic is 1 sheet.
3. **Cut the tray from opaque (white or coloured) acrylic, not clear.** The camera must see a plain background, not the bins below. If you only get clear acrylic, glue white paper under it.
4. The engraved lines show where to glue things inside (ceiling, funnel, divider top). The engraved side faces **inward**.
5. Different sheets? Tell Steven the thickness and size; the files can be regenerated quickly.

## Victor: ESP32
1. Arduino IDE → Boards Manager → install **esp32 by Espressif Systems** (version 3.x or 4.x). Board: **ESP32S3 Dev Module**. Plug into the port marked **UART**.
2. Wire it as in `sortlah-diagrams/6-wiring.png`.
3. Upload `firmware/sortlah_servo_test`. Open the Serial Monitor (115200, Newline). Both servos go to 90°. **Fit the horns while they are at 90°:** the tray level, and the bracket's tilt axis pointing straight front-to-back. The real program then turns to 45° and 135°, which are the two diagonals the bins need. Type `1` / `2` to sweep, `c` to centre. Wave a hand at the sensor: `HAND 1` / `HAND 0`.
4. Then upload `firmware/sortlah_esp32` (the real program). Try typing: `SORT D`, `SORT R`, `SORT G`, `PEEL` then `STOP`, `SHAKE`. Calibrate with `ANGLE T 90`, `ANGLE R 45`, then save with `CAL TILT_LEVEL 90`, `CAL TURN_A 45`, `CAL TURN_B 135`. `CAL SHOW` lists every setting.
5. If a sort tips into the wrong bin: `CAL FRONT_SIGN 1` (or `-1`) flips the direction.

## Caga: messages the web app sends and receives
The ESP32 talks at 115200 baud, one line per message. The full list is at the top of `firmware/sortlah_esp32/sortlah_esp32.ino`:
`SORT D|R|G`, `PEEL`, `STOP`, `LEVEL`, `SHAKE`, `LED r g b` → replies `DONE <cmd>`, `LOCKED`, `ERR …`; it also sends `HAND 1|0`, `READY`, and `PONG` every second.

## Regenerating files (if sizes change)
`cad/make_stl.py` and `cad/make_dxf.py` hold every dimension at the top. `cad/check_assembly.py` and `cad/check_bin.py` check that the tray never hits anything.
