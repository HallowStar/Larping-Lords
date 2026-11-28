# Computer vision → ESP32 sorting

The laptop runs the existing Tuas vision model and routing rules. The ESP32 runs the two servos and IR interlock. USB serial connects them; Wi-Fi is not required.

## Set up

1. Upload `../hardware/firmware/sortlah_esp32/sortlah_esp32.ino` using ESP32S3 Dev Module with Espressif core 3.x or newer. This is the supplied sketch with periodic IR state reports, a STATUS query, and sensor sampling before movement commands. Calibration settings in flash are preserved.
2. Connect the ESP32's **UART USB** port to the laptop with a data cable. Close Arduino Serial Monitor so Python can open the port.
3. From the repository root, enter `software/`, install dependencies, then start the app:

   ```sh
   cd software
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   .venv/bin/python server.py
   ```

4. Open http://127.0.0.1:5173/. In **Connections → ESP32 controller**, click **Refresh ports**, choose the ESP32 port, then **Connect USB**. On macOS this is typically `/dev/cu.usbserial…`, `/dev/cu.usbmodem…` or `/dev/cu.wchusbserial…`. Wait for **Ready · IR clear**.
5. On **Camera**, start the mounted tray camera, place the inspection outline over the tray, and save the empty view while the tray is clear. Recalibrate whenever the camera or inspection area moves.

The old sketch reports HAND only on changes. Reupload the updated sketch: the bridge requires a fresh HAND report and will not infer that silence means clear.

## First sort

1. For a manual first check, uncheck **Auto sort live items** (automatic operation is selected by default). Place one item on the tray and move your hand clear of the IR sensor and camera inspection area.
2. Wait for the settled automatic capture. Click **Identify capture** (or enable **Auto identify with Tuas**).
3. Review the destination, then click **Sort live result** while that same item remains still. The button is enabled only for a current, calibrated, single-region capture with an accepted single-item SORT decision and a ready controller.
4. Wait for the firmware completion reply. Activity records **Movement complete**. The detector then waits for a sustained clear view before rearming. If an item sticks, remove it; there is no automatic shake sequence.

For subsequent automatic operation, enable **Auto identify with Tuas** and **Auto sort live items**. Both controls are selected by default on a new page. Initial USB connection, camera start and an explicitly saved empty reference are still required. Enabling Auto sort never executes an old result. It switches off on a controller fault, disconnection, stopping the camera, leaving Camera, or hiding the page.

Uploaded photos, sample images and **Capture now** saved photos are recognition tests, even with USB connected. They cannot prove that the saved item is still on the tray. Physical sorting uses the calibrated settled captures. Mixed loads, hands, valuables, alarms, hazards, missing/invalid AI answers and peel plans do not receive movement tickets. Uncertain but valid single-item SORT results can still route to General under the existing rules.

## Bin mapping

| Vision destination | USB command | Firmware reply |
| --- | --- | --- |
| Deposit candidate | `SORT D` | `DONE SORT D` |
| Recyclables | `SORT R` | `DONE SORT R` |
| General | `SORT G` | `DONE SORT G` |

The working servo angles, GPIO pins and D/R/G motion sequences are unchanged. Use the existing `CAL` commands in Arduino Serial Monitor, with the app disconnected, if a destination or tilt direction needs adjustment. A Deposit candidate is not verified refund eligibility.

## Interruption and recovery

**Stop / level tray** cancels the active sort and sends `STOP`. The firmware's IR interlock also applies to leveling: it waits while blocked and resumes after the hand clears. Stop is a software command, not a power cutoff.

Only one command may be active. The bridge requires a fresh heartbeat and IR state, plus one second of clear IR. An IR interruption during sorting sends STOP, records an error, and requires disconnect/reconnect before another sort. Resets, serial errors, unexpected replies, heartbeat loss (4 s), and motion timeout (20 s) also block further sorting. Never retry an uncertain movement automatically. Clear/check the tray, disconnect/reconnect USB, and take a fresh capture. The HTTP client also attempts STOP if its submission/completion response is lost.

USB unplugging can prevent STOP from reaching the board. The firmware can finish an already queued movement independently. Opening the port can reset an ESP32 and return servos to their startup pose. Existing firmware interlocks are prototype controls, not a certified safety system.

## Implementation

- `POST /api/recognize` remains non-actuating. A live result can include an opaque 30-second, single-use `actuation_token` bound to the current USB session. Photo results have no ticket. The browser chooses no motor command or bin.
- `POST /api/hardware/sort` consumes that server-held decision and checks the live controller state before writing. Submission is separate from completion; recognition's `hardware_command_sent=false` describes recognition only.
- `GET /api/hardware` returns ports, connection/sensor state and the last 20 commands. Other POST endpoints are `/connect`, `/disconnect`, and `/stop`. State-changing endpoints require local Origin/Host and the app's custom request header.
- IDs are local to the bridge. The supplied firmware has no command IDs or acceptance ACK on the wire; this implementation permits one outstanding command and requires its exact DONE reply. PONG is not completion. Fault recovery requires a new connection, which invalidates older tickets. STOP also invalidates older tickets.
- Browser pixel checks establish freshness; physical sensor readings come from USB, not browser-provided sorting context. There is no cryptographic camera attestation. Firmware completion reports sequence execution, not actual servo feedback or confirmed item delivery.
- Camera clearance gates the next capture; automatic shaking, mixed peeling, bin fullness and independent angle feedback remain unimplemented. Optional flame reports are handled only if that sensor is configured in firmware.

Serial transport uses bounded read/write timeouts and newline buffering per the [pySerial API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html).

## Verification

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
npm test
# With server.py running on 5173 and Google Chrome installed:
node scripts/test_webcam.mjs
```

The hardware tests cover routing, one command at a time, exact completion, IR freshness/interruption, reset/error handling, timeout, heartbeat loss, partial writes, STOP, ticket expiry/reuse, local HTTP validation and photo exclusion. A POSIX pseudo-terminal exercises the actual pySerial reader with fragmented firmware replies. Browser tests use synthetic video and simulated controller/API responses; they do not call the paid model or actuate hardware.

Verified on 28 November 2026: **37 Python tests, 20 JavaScript tests and 27 browser checks passed**. JavaScript syntax checks passed. Browser evidence is saved to `outputs/webcam-browser-tests.json`; camera screenshots are in `shots/esp32-camera-test.png` and `shots/webcam-test-1440.png`. The local server is running with USB disconnected.

Physical acceptance is still needed: test each destination with a small item, IR blockage before and during movement, Stop, a stuck item, USB unplug/reset and rearming after clearance. No ESP32 serial port was present during development, and the Arduino toolchain was unavailable, so the updated sketch has not been compiled or flashed here.

## Demo automatic defaults

The operator page selects Auto identify and Auto sort by default. Opening the page does not access the camera or move servos: connect USB, start the desired camera, position it over the empty tray and save the empty reference first. Each new stable single-item scene is then captured, identified and sorted automatically when the IR/controller checks allow it. A fresh unchanged decision can wait briefly for IR to clear and then execute; expired or changed captures cannot. Stop, controller faults/disconnection, leaving a running camera page or stopping/changing camera disarm sorting and require deliberate resumption.

Manual Capture now, Identify capture and Sort live result remain available for review/recovery. Uploaded and saved manual photos remain recognition-only; they never gain automatic movement permission. A live sort still needs a current calibrated capture.

Clearance now compensates bounded global exposure/contrast changes when the background has sufficient texture. It still will not learn a stationary item as an empty tray. If an unresolved change persists after a cycle, the page explicitly requests clearance review instead of silently claiming ready. If the tray is genuinely empty but the camera/background changed, save a fresh empty view. Fixed camera mounting, steady lighting and a complete physical rehearsal remain necessary.

Demo-default verification on 28 November 2026: 41 Python tests, 22 JavaScript tests and 31 synthetic browser checks passed, including default selections, retaining the selection through the first USB connection/camera start, two-item rearming, no repeat on an uncleared item, interruption disarming and a fresh pending decision executing once IR clears. The latest v6 prompt was exercised via HTTP with a tissue fixture and returned General/SORT with no movement ticket for the uploaded photo. These software checks do not replace a physical rehearsal with the final camera, lighting and mechanism. The ESP32 was unavailable for USB testing during this defaults update.
