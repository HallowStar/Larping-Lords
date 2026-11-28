# Webcam and automatic capture

Implemented for desk testing before the camera is mounted above the tray.

## Modified files

- `app.js`: connects webcam captures to the existing Tuas photo endpoint, preserves file uploads and Demo lab, discards late replies for invalidated captures, and updates camera help/navigation.
- `index.html`: adds an opt-in live preview, camera picker, movable inspection outline, calibration/pause/capture controls, detection settings, local capture review and optional automatic identification.
- `styles.css`: responsive preview, outlined inspection area and controls using the existing app palette and type.
- `README.md`: current setup, desk-testing procedure, detector behaviour and limits, test commands and next physical integration steps.
- `.taste-skill/`: generated visual-check records. The existing operator layout and unmodified skill assets are retained.

## New files

- `detector.js`: browser-local colour/background comparison, motion, stable calibration, stillness timer, single-item latch and clear-view rearming. No trained object detector is involved.
- `webcam.js`: camera permission/device lifecycle, region controls, local 160×120 analysis at 5 fps, JPEG crop capture (at most 1280px), opt-in automatic recognition and scene-change invalidation.
- `tests/detector.test.js`: nine meaningful offline state/metric tests.
- `scripts/test_webcam.mjs`: thirteen headless Chrome integration checks using synthetic video and mocked API responses; zero API billing and no access to the real webcam.
- `outputs/webcam-browser-tests.json`: generated browser-check evidence.
- `shots/webcam-test-1440.png`: live synthetic-video test screenshot; its recognition response is explicitly a stub.
- `shots/webcam-controls-*.png`: responsive page screenshots.
- `WEBCAM_CHANGES.md`: this record.

## Backup and configuration

All existing source/document files changed in this task were first copied to `.backups/webcam-20261128T015727Z/`. Existing visual reports/gate state were also copied there before rerunning visual checks. The user's `.env`, API client, model, billing UUID handling, backend, other provider preferences and dependencies were not changed.

The local server remains at `http://127.0.0.1:5173/`. Reload the Camera page to load the new JavaScript; no server restart is needed for these static files.

## Behaviour and limits

- Camera access starts only after Start webcam; no audio. Uploaded photos release an active camera. Stop, disconnection, page close and cancellation of a pending permission request clean up streams.
- Save a stable empty reference (about 1.2 seconds), then wait about 1.4 seconds for an item to settle. Clear the area for about one second to rearm; a 2.5-second minimum capture cooldown also applies.
- Cropped captures stay in memory locally by default. Identify capture or enabling Auto identify with Tuas sends a photo through the existing backend. Manual Capture now does not send automatically.
- A latched item is not resent continuously; failed requests do not automatically retry. Changed scenes invalidate captures/results and discard late responses. Hidden tabs and other views suspend automation and require recalibration on return.
- Pixel change detection does not identify hands or prove the tray is safe. A stationary hand/person, shadows, noise and low-contrast objects can affect it. Test with a clear desk area, fixed camera and steady lighting. Final tray mounting/calibration and physical tests remain necessary.
- Suggestions remain advisory. No USB, motors, real rewards or multiple-object tracking were added.

## Verification

- 15 JavaScript tests (nine detector and six existing demo tests) passed.
- 14 existing Python tests passed.
- Browser integration checks exercise native fake-camera permission, controlled-video calibration, movement/stillness, crop dimensions, local-only default, single automatic calls and rearming, invalidation during requests, API failure, pause/view changes, denied/cancelled permissions, stream cleanup and the existing upload path. All 13 browser integration checks passed with zero browser errors. Full results are in `outputs/webcam-browser-tests.json`.
- Physical webcam/tray performance and real-camera API classification have not been measured by these synthetic browser checks. The earlier real-photo Tuas tests are unchanged.

Visual-check results are recorded below after inspection. No landing-page redesign is part of this camera-testing change.

## Visual verification

`GATE: OPEN 24 (rounds used up)`. The retained app layout does not meet Taste's marketing-page hero/container rules. The detailed report lists every finding in `.taste-skill/WEBCAM_REPORT.md`. Overflow, collisions, tap size, contrast, intermediate-width sweep and the 320px narrow walk pass. Desktop/mobile screenshots were inspected; live camera performance on the final device remains unmeasured. No skill assets were modified or checks bypassed.

## Manual photo testing adjustment

Manual Capture now saves a photo that remains eligible for identification when the live item moves. Scene-change invalidation remains enabled for automatic captures. Moving/resizing the inspection outline, stopping the camera or leaving the view still resets the capture. Updated the browser check to verify manual captures survive live movement; corrected its demo-count assertion to read the accessible numeric value rather than the animated digit reel. Backups: `.backups/manual-capture-20261128T101938/`.
