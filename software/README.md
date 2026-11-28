# SortLah operator app

A local interface prototype for the SortLah turn-and-tilt waste sorter. Based on the team's [Rev D blueprint](https://claude.ai/artifact/Tbv3Y7CW6SN8hegNoSHxak).

## Open the app

Double-click **Start SortLah.command**, or run:

```sh
.venv/bin/python server.py
```

Run these commands from `software/`. On a fresh clone, create the environment first with `python3 -m venv .venv`.

Open **http://127.0.0.1:5173/**. Install the Python API dependencies with `.venv/bin/python -m pip install -r requirements.txt`. Node is only needed for the optional JavaScript and browser tests; there is no frontend build step. The interface and Demo lab work offline; actual photo identification requires internet access to Tuas AI.

## USB sorting

The operator page defaults to **Auto identify** and **Auto sort**. Connect USB, start the desired camera and save the empty tray view once before placing items. Interruptions disarm sorting; manual capture/review remains available.

See [ESP32_INTEGRATION.md](ESP32_INTEGRATION.md). Connect the ESP32 in Connections, calibrate the empty tray on Camera, and identify a settled single-item capture. Click **Sort live result**, or enable both **Auto identify with Tuas** and **Auto sort live items**. The supplied firmware protocol is used at 115200 baud.

## What works now

- Camera-first operator page with actual photo upload, object identification through Tuas AI, suggested destination and connection status. Live webcam preview, movable inspection area, empty-view calibration, local change/stillness detection and cropped captures are available for desk testing.
- Eight local sample images with recorded recognition results. The sample picker sends only the selected image, never expected labels or filenames.
- Separate **Demo lab** page for the virtual tray, simulator, vision pipeline, counters and hand-sensor test. Demo state never populates the operator camera page.
- Scripted cycles for a can, bottle, paper and tissue.
- Numbered item boxes, stage progression, destination highlighting and session totals.
- Pause/resume and a simulated hand interlock. Mixed and uncertain loads are held before movement.
- Activity log with destination filtering, CSV export and session reset.
- Workflow guide and connection status. The provider selection saves a preference only.
- Expandable inspection tray, keyboard-accessible controls and reduced-motion support.

The default page is `/#camera`. Open `/#demo` for the simulator; `/#workflow` contains the explanatory guide. Activity and connection settings remain separate. The larger text is shared across all views.

**The Camera page uses real Tuas image requests; Demo lab remains simulated.** Uploaded photos go through the local Python backend, which keeps the key out of browser code. Uploaded user photos are not saved by the server. Camera permission is requested only when you click Start webcam; audio is disabled. USB control is now available from Connections. It starts disconnected, with Auto identify and Auto sort selected by default. Only a current calibrated single-item capture can move the tray; uploaded, sample and manual saved photos remain recognition tests. Local detection/capture stays in the browser until you identify a capture or enable Auto identify with Tuas. Use Sort live result to execute a fresh accepted decision, or enable Auto sort live items for subsequent captures. Demo counts, times and potential deposits do not establish recognition accuracy, deposit eligibility, refunds, bin fullness or servo operation. Demo bin bars show the share of completed simulated sorts, not physical capacity.

Session activity is in memory and clears on reload. Only the provider preference is saved in browser local storage. Reset session preserves that preference.

## Remaining physical validation

1. Test the implemented webcam on your desk, then mount the final camera and calibrate it against the real empty tray. Adjust sensitivity using representative lighting and real item arrivals.
2. Validate occupancy, stillness, scene-change rejection and clearance on the physical setup. This version compares pixels; it has no local hand detector or multiple-object boxes. Numbered boxes in Demo lab are scripted graphics.
3. Expand the verified Tuas image integration with independently labelled real tray photos and measure recognition, holds and latency. The current eight development fixtures are not a representative accuracy benchmark.
4. Upload the updated ESP32 sketch and follow [USB integration setup](ESP32_INTEGRATION.md). Test Deposit, Recyclables and General on the mounted tray.
5. Validate the real IR interlock, Stop, camera clearance and USB failure handling on the physical mechanism. The simulator interlock is separate.
6. Mixed-item tracking, peel separation, automatic unsticking and bin-fullness sensors remain later stages.

The ordered software engine now implements the supplied Section 7 rules as advisory plans. Uncertain items fall back to General, valuables hold, and hand/motion conditions wait separately from the suggested destination. Mixed-load peeling is a hardware-pending plan. The USB bridge can execute single-item SORT decisions and confirm firmware completion. Camera clearance is required before the next automatic capture; servo position and deposit eligibility are not independently verified.

## Project files

- `index.html`, `styles.css`: interface and responsive layout.
- `app.js`: rendering, navigation, session activity and UI interactions.
- `webcam.js`: media lifecycle, inspection-area controls, cropped captures, optional automatic API flow and stale-result rejection.
- `detector.js`: local background/motion comparison and single-item capture state machine.
- `simulation.js`: isolated demo cycle state machine; future hardware/API code should not be added here.
- `server.py`: loopback-only interface server, bounded photo-recognition endpoint and USB APIs.
- `hardware.py`, `controller.js`: serial connection, real sensor state, single-use decisions, completion handling and operator controls.
- `ESP32_INTEGRATION.md`: firmware upload, connection and physical test instructions.
- `vision.py`: image preparation, validated model observations and advisory routing rules.
- `assets/`: locally served fonts and unmodified Taste Skill motion assets.

## Verification

```sh
npm test
```

Tests cover routing, hand holds, pause/resume, mixed-load holds, duplicate starts and cancellation. Design verification details are in `.taste-skill/REPORT.md`.

## Tuas AI client and text smoke test

The Python backend now has a standalone Tuas client using the official OpenAI SDK. It reads `TUAS_API_KEY` from the process environment or the project's `.env` file; an existing environment value takes precedence. The key stays out of browser code. Existing GLM/DeepSeek UI preferences are preserved. This standalone test does not connect the camera page to an API or verify image support.

Configuration:

- Base URL: `https://cloud.tuas.ai/v1`
- Model: `deepseek-v4.1-flash`
- Each new `TuasAI.complete()` call sends a fresh UUID in `Idempotency-Key`. SDK retries retain the same key for that logical request.

Install and test:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
# Set TUAS_API_KEY locally in .env, or export it in this terminal.
.venv/bin/python scripts/test_tuas.py
```

The smoke test sends exactly `Say hello`, prints the reply and elapsed time, and disables automatic retries. It does not print the API key. Keep `.env` private; it is ignored by Git and blocked by the local static server. `.env.example` contains only an empty field.

Files: `tuas_client.py` implements the client; `scripts/test_tuas.py` runs the live test. `requirements.txt` pins the direct dependencies and `requirements-lock.txt` captures the installed environment. Run the offline request/header tests with:

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_tuas_client.py' -v
```

Pre-change backups of README and Git ignore rules are in `.backups/tuas-20261128T012605Z/`. The user's `.env` file was read but not modified or copied.

## Photo recognition

Rigid plastic recognition now has clearer material/condition instructions and per-item routing reasons. The supplied clear-plastic example exposed both phone confusion and background-object counting. See [recognition improvements and evaluation limits](VISION_ROUTING_IMPROVEMENTS.md). Genuine uncertainty still falls back to General; the category rules were preserved.

Open `/#camera`, click **Upload photo**, or choose **Or try a sample photo**. JPEG, PNG and WebP inputs are supported up to 8 MiB and 16 megapixels. The backend normalizes orientation, removes EXIF, and resizes to at most 1280px before sending actual image pixels to `deepseek-v4.1-flash` through Tuas. Model replies must match a strict observation schema before local rules suggest a destination. Credentials, expected labels and filenames are not included in the model prompt.

Image requests disable thinking for short structured answers using the documented [DeepSeek thinking parameter](https://api-docs.deepseek.com/guides/thinking_mode/), with the [standard image content format](https://api-docs.deepseek.com/guides/vision/). The initial structured pilot had three empty final replies; disabling thinking and allowing up to 2048 output tokens resolved those failures in the subsequent fixture run. No automatic retries are used for photo requests; every new request has a fresh billing UUID.

Final fixture run: **8/8 object types matched reviewed labels**, median **1.39 seconds** (approximately 1.23–1.78 seconds per request). These fixtures were inspected and used during development, so this is a smoke test rather than held-out accuracy. Tissue/wrapper desk photos came from the existing Hackathon project; the source-only examples are credited to [TrashNet](https://github.com/garythung/trashnet). `samples/vision/manifest.json` records provenance and hashes. A blank generated control is explicitly identified as synthetic. Original files remain unchanged.

The UI and HTTP endpoint were also exercised live: wrapper → General, paper → Recyclables, and tissue → General. Suggestions stay advisory. Crushed containers, uncertain results, mixed loads, hands or hazards hold for review. A Deposit candidate is not a verification of emptiness, accepted barcode/mark or refund eligibility. This earlier photo test did not validate webcam occupancy or motion tracking. The webcam integration below adds synthetic-video tests; final physical tray detection, a full sorting cycle and actuation still need validation.

Reports: `outputs/vision-results.json`, `outputs/vision-report.html`, `outputs/vision-http-test.json`; browser recognition screenshot: `shots/vision-recognition-live.jpg`.

```sh
.venv/bin/python scripts/test_vision.py --samples
.venv/bin/python scripts/test_vision.py --image /absolute/path/photo.jpg --output outputs/single-photo.json
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
```

The server accepts one identification at a time, rejects other browser origins, validates image bytes before calling Tuas, and returns no accepted decision on provider errors, invalid observations or timeouts. Existing provider preferences remain available; the photo endpoint currently uses the requested Tuas configuration. Changing `.env` after the server has loaded its key requires restarting it.

Pre-change backups for this integration are in `.backups/vision-20261128T013209Z/`. See `VISION_CHANGES.md` for the complete change list.


## Webcam and automatic capture (desk testing)

1. Open `http://127.0.0.1:5173/?v=webcam#camera` in Chrome. Click **Start webcam** and allow camera access. The app uses the standard [getUserMedia API](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia) on localhost; no microphone is requested. A connected phone must already appear as a laptop webcam to be selectable.
2. Point the camera at a clear patch of your desk and keep the laptop/camera fixed. The final overhead tray mount is not needed for this test. Drag the green inspection outline onto that patch (or focus the outline and use arrow keys). Expand **Detection settings** to resize it or adjust sensitivity. Keep your face outside the outline.
3. With the outlined area empty, click **Save empty view**. It needs about 1.2 seconds of stable frames. The program cannot establish that you saved a genuinely empty surface; check it yourself.
4. Place one item inside the outline and move your hand away. The local detector waits for roughly **1.4 seconds of stillness**, sampled at 5 fps, then shows a cropped capture. Auto identify is on by default and sends each new settled capture to Tuas. Uncheck it for local-only captures and click **Identify capture** for manual identification. Manual **Capture now** also works before calibration and requires an explicit Identify capture click.
5. Remove the item. A stable clear view for about one second and a 2.5-second minimum cooldown rearms detection after the current request finishes. It does not continuously resend an item that stays in place. API failures require an explicit retry or a new clear/item cycle.

Detection is background change plus frame motion, not object classification or a hand-safety mechanism. Noise, shadows, a stationary hand, a person entering the outline, low-contrast waste or camera movement can cause false or missed captures. Uniform exposure/colour changes are compensated; large nonuniform changes hold. Try steady lighting, Normal sensitivity first, then Small items or Ignore more noise. Changing the inspection area, sensitivity or camera requires a fresh empty view. Never calibrate with an item already there.

The API sees only the selected cropped area. Recognition results are invalidated when that area materially changes after capture; late replies are discarded. This is a best-effort pixel check, not a physical interlock. Leaving the Camera view or hiding the tab suspends automation and requires recalibration on return. Stop camera, uploads, page close and device disconnection release media tracks; cancelling a pending camera request also releases a stream granted later. Pausing detection keeps the preview on. No video or camera captures are saved by the app/server.

Tests: 9 detector tests, 6 existing demo tests, 14 existing Python tests, and 13 browser integration checks. Browser checks use Chrome's fake device and a controlled canvas video with mocked recognition replies: calibration, motion/stillness, cropped capture dimensions, local-only default, one automatic request per item, clearance, stale-result rejection, API failures, view changes, permission denial/cancellation, stream cleanup and upload regression. They make **zero paid API calls** and do not validate your physical webcam or real tray accuracy. Existing real Tuas photo results remain in the preceding section.

```sh
npm test
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
# With the local server already running and Chrome installed:
node scripts/test_webcam.mjs
```

Browser check output: `outputs/webcam-browser-tests.json`; synthetic-video screenshot: `shots/webcam-test-1440.png`. See `WEBCAM_CHANGES.md` for exact changes and backups.


## Android and iPhone cameras

Click **Use phone camera** on the laptop's Camera page. The setup dialog links to the official [Camo Camera downloads and guide](https://camo.com/camera), covering Camo Studio on macOS/Windows and Camo Camera on Android/iOS. Install both apps, connect the phone according to Camo's prompts (start with a USB data cable), choose its rear camera and verify the feed in Camo Studio. Keep the apps running, then click **Find phone camera** in SortLah and grant Chrome camera permission. No Tuas key is needed on the phone.

SortLah explicitly selects one Camo camera if present. An available iPhone/Continuity Camera or named Android webcam bridge can also be selected. If several sources match, the app asks you to choose from the existing Camera picker. **Refresh cameras** reloads devices after connecting. The normal laptop webcam and photo uploads remain available.

This is integration with a phone exposed as a computer webcam, not a direct phone-browser/Wi-Fi streaming server. Camo must be installed and paired separately; phone support alone does not install its apps, drivers or OS permissions. Compatible iPhones already exposed through macOS Continuity Camera can be selected directly. The app remains on localhost and does not expose the API key or server to the network.

After connecting: **Capture now → Identify capture** works without empty-view calibration. Automatic detection still needs a fixed phone and an empty reference from its view. Changing cameras resets calibration and prior results. Automatic AI requests are not enabled just by connecting.

Device selection is verified with simulated devices/video, including the exact Camo device ID, capture/recognition reuse, stop cleanup and missing-phone guidance. This is not a physical Android/iOS validation. See `PHONE_CAMERA_CHANGES.md` for exact changes and backups.


## Ordered sorting software (Section 7)

`sorting.py` is the deterministic decision engine. `vision.py` asks Tuas for validated per-item observations (including visible emptiness/cleanliness, food/liquid, valuables, batteries/vapes and burning). The engine evaluates the provided rule order and returns a rule, category, action, alerts and per-item destinations. Deposit still means a candidate; visual emptiness is not a refund/barcode verification. Missing evidence for emptiness or cleanliness cannot confirm Deposit/Recyclables.

Automatic webcam captures also supply a calibrated connected-region count through `sorting_context.blob_count`; N is the greater of this count and AI count. File uploads/manual captures have no trusted empty baseline and leave the count unknown. Blob counts are approximate and may fragment or merge touching items. Mixed-bin peel planning requires matching calibrated counts; otherwise the engine falls back to General. Same-bin groups can share a destination. Hand-visible tissue now suggests General with action WAIT, rather than categorizing tissue as Hold.

Valid images with no usable AI answer produce an explicitly labelled General fallback, without inventing an observation. Invalid images, invalid context, missing local API configuration and browser/server transport failures remain errors. The browser cannot claim that physical hand/flame/fullness/fault sensors were checked; those inputs exist only for a future trusted controller adapter. Hazard destinations reflect the supplied blueprint but are operator alerts and do not authorize disposal or motion.

An invalidated automatic capture can be retaken once after the scene settles, with no simultaneous requests. Continued changes require a clear/new cycle or manual capture. A sustained locally clear view refreshes the empty reference when the detector rearms. Manual photos retain their saved-photo testing behaviour. Post-sort shake/alert and mixed-load peel branches are callable plans only: no object-specific motion tracking, tilt-angle feedback, actual shaking, fullness measurement or physical completion checks are implemented.

Historical photo reports above predate this ordered rule update and are not measurements of its new routing. A fresh live tissue check returned General/SORT in 1.94s; evidence: `outputs/sorting-live-tissue.json`. See `SORTING_IMPLEMENTATION.md` for the requirement checklist, exact changes, tests and hardware boundary.

### Capture activity

Manual and automatic camera captures appear immediately in Activity log, with a saved photo preview. Identification updates the same row with the item, advisory destination, request duration and outcome; uploads are logged too. Failed and discarded requests stay visible without an accepted destination. Capture history is independent of demo counts and the demo reset.

The latest 100 captures are kept in browser memory for the current page session. Reloading the page clears them. Clear captures releases the saved photos; Export CSV includes event details but does not embed photos. Click a photo thumbnail to inspect the saved image. Stopping or recalibrating the camera preserves the historical entry.

Demo evidence rules, calibration and remaining physical checks: [DEMO_CHECKLIST.md](DEMO_CHECKLIST.md).
