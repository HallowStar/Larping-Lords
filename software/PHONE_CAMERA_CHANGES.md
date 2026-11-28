# Phone camera integration

Added explicit phone-webcam selection for Android and iPhone through a computer webcam bridge. Camo is the documented cross-platform path; an iPhone already exposed through macOS Continuity Camera can also be selected.

## Exact changes

- `index.html`: adds Use phone camera and Refresh cameras beside the existing camera controls.
- `app.js`: adds a setup dialog with official Camo downloads, instructions for both mobile platforms, and Find phone camera. Keeps manual capture available without calibration.
- `webcam.js`: refreshes camera devices, requests permission to reveal device names only when needed, releases that temporary stream, selects the exact phone camera ID and reuses the existing live pipeline. Gives setup guidance when no single phone is available instead of silently starting the laptop camera. A pending request can be cancelled; source changes reset the existing calibration/results.
- `phone-camera.js` (new): selects a single Camo source first, or a single named phone source; ambiguous or unnamed sources stay available through the standard picker rather than being guessed.
- `tests/phone-camera.test.js` (new): four device-selection tests covering Camo, iPhone/Android bridges, ambiguous candidates, audio devices and hidden IDs.
- `scripts/test_webcam.mjs`: adds browser checks for exact Camo selection, capture/identification, track cleanup and missing-phone guidance, using simulated devices/video and mocked API responses.
- `README.md`: documents installation, connection, scope and testing limits.

Existing files were backed up before modification in `.backups/phone-camera-20261128T103547/`. No server, SDK, dependencies, provider settings, API key, LAN access or motor controls were changed. No camera software was installed automatically.

## Setup still needed on the devices

Camo was not found under `/Applications` during this task. Install Camo Studio on the Mac and Camo Camera on the Android/iPhone using https://camo.com/camera, open both, connect according to Camo's setup and confirm the rear-camera preview. Then open SortLah on the laptop in Chrome, click Use phone camera → Find phone camera, and allow camera access. Multiple candidates can be chosen from Camera; Refresh cameras reloads the list.

This does not implement a direct phone-browser streaming server. It uses the phone camera made available to the operating system by Camo/Continuity/another existing bridge. It does not require the phone to access the localhost app or hold the Tuas API key.

## Validation

19 JavaScript unit tests passed. Browser test results are recorded in `outputs/webcam-browser-tests.json`; device and API responses are simulated. Physical Android and iPhone hardware, Camo installation, OS prompts and connection quality have not been validated on the user's devices.

Camo's official compatibility/setup reference: https://camo.com/camera. Existing app styling is retained; no redesign or new visual assets were introduced.
