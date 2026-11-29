# SortLah operator app

A local camera and USB-control app for the SortLah turn-and-tilt sorter. The original [Rev D blueprint](https://claude.ai/artifact/Tbv3Y7CW6SN8hegNoSHxak) provides project context; the current demo behavior is documented here.

## First setup after cloning

Run from `software/`. Python 3.13 was used for validation; there is no frontend build step. Node is optional and used for JavaScript/browser tests.

### macOS / Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
# Edit .env and set TUAS_API_KEY to your own key.
.venv/bin/python server.py
```

### Windows PowerShell

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set TUAS_API_KEY to your own key.
.venv\Scripts\python.exe server.py
```

Create `.env` only if it does not already exist. Keep the key private; do not commit it. Restart the backend after changing the key. It can also be supplied through the `TUAS_API_KEY` environment variable, which takes precedence.

Open **http://127.0.0.1:5173/#camera** in Chrome. On macOS, subsequent starts can use **Start SortLah.command**. Stop the server with Ctrl+C in its terminal. If port 5173 is occupied, stop the previous server or use `server.py --port 5174` and open the matching localhost URL.

After an existing checkout is updated with `git pull`, rerun dependency installation if requirements changed, restart the backend, refresh the browser and calibrate the empty camera view. Reloading clears session capture history; export it first if needed.

## Live-demo setup

1. Connect the phone as a computer webcam, if using one. In Camo Studio, select the phone's rear camera and confirm its preview. Keep Camo running. SortLah's **Use phone camera** dialog has setup guidance; **Refresh cameras** updates the camera picker. A laptop webcam also works. No microphone is requested.
2. Connect the ESP32's UART USB port with a data cable. Close Arduino Serial Monitor and Serial Plotter. In **Connections**, refresh ports, choose the actual ESP32 USB device and connect. Do not select `cu.debug-console` or Bluetooth ports. Wait for **Ready / IR clear**. See [ESP32_INTEGRATION.md](ESP32_INTEGRATION.md).
3. On **Camera**, select and start the intended webcam. Fix its position and lighting. Keep the full item inside the green inspection outline and keep moving background props outside it.
4. Default inspection size is **85%**, with **Normal = 1.2% minimum item area**. **Small items = 0.8%**, **Ignore more noise = 2.5%**. The numeric minimum is adjustable from 0.5–10%. Lower it only enough to detect the smallest demo object without empty-scene false triggers.
5. Clear the outlined area and click **Save empty view**. Keep it still during roughly 1.2 seconds of calibration. The operator must confirm that the reference is genuinely empty.
6. Auto identify and Auto sort are selected by default on a new page. After a fault, disconnection, camera stop or tab/view interruption, check and deliberately re-enable Auto sort if it was disarmed. Keep the Camera tab active during operation.
7. Place **one item**, move your hand away and let it settle. The detector waits about 1.4 seconds of stillness, then captures and sends the cropped image to Tuas. API latency varies. An accepted current single-item result can sort when the ESP32 is ready.
8. Wait for completion, remove any remaining item, and wait for **Ready** before the next drop. Rearming requires a stable clear view for about one second and a 2.5-second capture cooldown after the request/cycle finishes. Do not swap objects without an empty interval.

Do not save an empty view between every item. Save a new reference after moving the camera/outline, changing detection settings, returning from a tab/view interruption, or correcting an actually wrong reference. Never calibrate with an item present.

## Current categories

DeepSeek identifies foreground objects and reports `item_name`, `item_type`, object count, visible evidence and safety flags. It is instructed to ignore floors, grain/seams, walls, shadows, fixed cables and other scene background. Python chooses the destination using these lists:

| Destination | `item_type` | Examples |
| --- | --- | --- |
| Deposit | `single_use_plastic_drink_bottle` | Disposable water, soft-drink, tea, juice and sports-drink bottles |
| Deposit | `metal_drink_can` | Energy-drink, soft-drink and beer cans |
| Recyclables | `reusable_plastic_bottle` | Durable refillable plastic drink bottles |
| Recyclables | `paper` | Printed/crumpled sheets, newspapers, flyers, magazines |
| Recyclables | `cardboard` | Boxes and paperboard |
| Recyclables | `glass_container` | Glass bottles and jars |
| Recyclables | `metal_food_container` | Food cans and biscuit tins |
| Recyclables | `rigid_plastic_container` | Food boxes, lids, trays and rigid packaging |
| Recyclables | `household_plastic_bottle` | Shampoo and detergent bottles |
| Recyclables | `beverage_carton` | Milk and juice cartons |
| General | `snack_wrapper_or_plastic_bag` | Chips packets, flexible wrappers and bags |
| General | `tissue_or_napkin` | Tissues, napkins and paper towels |
| General | `transit_card` | MRT / EZ-Link cards |
| General | `unknown` | Any unsupported type or unresolved object identity |

This is the team's **type-based demo policy**. Cleanliness, remaining contents, deposit marks and barcode visibility do not change these listed destinations. Visible condition is still reported. Actual uncertainty about identity/material defaults to General. The app does not certify real deposit eligibility or recycling acceptance.

A recognised unsupported object keeps its real name, e.g. **Ceramic mug**, with routing type `unknown` and category General. **Unknown object** is used when identity cannot be resolved. Hazards and valuables still require review: scissors/sharp objects, batteries, vapes, electronics, fire and chemicals must not be automatically disposed of merely because their material matches a type. Hands wait; valuables hold.

## Classification versus permission to move

The displayed category does not itself authorize a motor command. Movement requires a valid current calibrated capture, one AI item when identification is available, a fresh single-use decision token, USB readiness and clear sensor checks.

The readout shows AI item count and, when they disagree, camera region count. Camera regions are changed pixel patches, not verified physical objects. One reusable bottle plus two or more local regions retains **Recyclables** and can sort; pixel-region counts are informational and do not veto a single identified item. Mixed categories hold for review. Multiple AI items never receive automatic movement permission, even if they have the same destination. If the backend returns identification unavailable for a current settled live capture with a calibrated camera context, the app may issue a General-only fallback token. The IR, USB, freshness, one-use and expiry checks still apply. Photo-only, uncalibrated and stale captures cannot use it. The number of pixel patches does not gate this fallback. Positive hand/hazard/valuable flags in a rejected JSON answer still veto movement. During a fully unusable AI answer, visual identity/hazard verification is unavailable; physical IR remains required. Browser/backend transport failure without a returned decision does not authorize movement.

| Category | Command | Firmware sequence |
| --- | --- | --- |
| Deposit | `SORT D` | Level, turn toward Deposit, tip, return level |
| Recyclables | `SORT R` | Level, turn toward Recyclables, tip, return level |
| General | `SORT G` | Tip toward General on the current turn position, return level |

`DONE SORT D/R/G` confirms firmware sequence completion, not actual servo position, item clearance or delivery into the correct bin.

## Capture behavior and troubleshooting

The local detector compares the live area with the explicitly saved empty reference and checks frame-to-frame stillness. It compensates bounded global exposure/contrast changes and filters tiny disconnected pixel noise. It **does not replace the reference during rearming**. Real objects and substantial local changes remain visible to the check. A changed automatic scene can receive one bounded recapture after settling; it is not continuously resent.

| Symptom | Check / recovery |
| --- | --- |
| Small object does not trigger | Compare Area changed with Minimum item area; lower the threshold or tighten the outline. Recalibrate while empty after settings changes. |
| Clearance needs review while empty | Remove hands, keep the camera/lighting fixed and check for moving props/shadows. If the reference is wrong, save a genuinely empty one. Noise filtering reduces false warnings but cannot correct a moved camera. |
| Save an empty view after returning to the tab | Tab/view interruptions suspend automation and reset calibration. Save an empty view and re-enable Auto sort if needed. |
| Detection paused | Resume detection, then wait for Ready. |
| Two regions for one object | Pixel regions are informational; one AI-identified object can sort even with multiple regions. Keep the entire object inside the outline and wait for stillness. |
| No ESP32 heartbeat / cannot open port | Choose the actual USB serial port, close Arduino Serial Monitor/Plotter and check the data cable. Disconnect/reconnect after faults. |
| IR blocked / HAND 1 | The ESP32 reports an occupied opening; movement is blocked. Confirm HAND 0 and Ready before retrying. |
| DONE reply but no visible servo motion | Check physical servo power, common ground, signal connections and calibration. DONE is not motion feedback. |
| Tuas error or missing key | Check the local key and network, then restart the backend if configuration changed. No automatic paid retry is performed. |

**Capture now**, uploads and sample photos are recognition-only fallbacks. They do not authorize physical sorting. To test a reviewed physical sort, disable Auto sort and use **Sort live result** on a fresh settled automatic capture that still passes the live checks.

## Logs, API and project files

- Browser console logs capture triggered → DeepSeek label → Python bin. The existing Activity log includes names, counts, routing evidence and movement outcome; it supports CSV export and photo previews. Activity is in memory and clears on reload. Photos are not included in CSV.
- Tuas uses `https://cloud.tuas.ai/v1`, model `deepseek-v4.1-flash`, thinking disabled and structured JSON. `vision.py` validates responses; `sorting.py` contains routing. Item names are separate from enum types. Legacy outer result fields remain compatible.
- `webcam.js` owns media/capture; `detector.js` owns occupancy/stillness; `app.js` renders results; `controller.js` and `hardware.py` handle USB decisions. `simulation.js` is the separate scripted Demo lab.
- Only the selected cropped image is sent for recognition. Images are normalized to JPEG with EXIF removed, at most 1280px. Input limits are 8 MiB and 16 megapixels. No raw continuous video stream is sent to DeepSeek.
- The backend listens on loopback and accepts one recognition request at a time. Keys stay in the backend. Each new model request has a fresh billing UUID; photo calls do not retry automatically. Provider-picker preferences do not change the current backend model.
- The app does not persist uploaded photos on the server. `.env`, `.venv`, `outputs` and `shots` are ignored by Git. Local test reports/screenshots mentioned in older notes may not exist after cloning.

## Checks and demo acceptance

From `software/`, on macOS/Linux:

```sh
.venv/bin/python -m unittest discover -s tests
npm test
# With server.py running and Google Chrome installed:
node scripts/test_webcam.mjs
```

Windows: use `.venv\Scripts\python.exe` for Python commands. The browser script accepts `CHROME_PATH` and `SORTLAH_TEST_URL` environment variables. Defaults are macOS Chrome and `http://127.0.0.1:5173`.

Latest software verification: **59 Python tests, 26 JavaScript tests**. The synthetic browser flow passed **35 checks**, including the unavailable-identification General fallback. These checks mock video/model/controller behavior and do not prove live-camera accuracy or physical delivery. A live glass-bottle sample validated its new Recyclables type; development samples are not an accuracy benchmark.

Complete [DEMO_CHECKLIST.md](DEMO_CHECKLIST.md) before presenting: repeated one-item cycles in all three destinations, rearming without recalibration per item, and hand/count/fault holds. Earlier servo nonmovement remains an unresolved physical acceptance item. Hardware firmware changes were excluded from the demo software push.

Other `*_CHANGES.md`, `SORTING_IMPLEMENTATION.md`, `VISION_ROUTING_IMPROVEMENTS.md` and dated reports describe earlier stages; their old policies, defaults and test counts are historical. This README, the demo checklist and the USB guide describe the current behavior.
