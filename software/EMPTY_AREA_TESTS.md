# Empty-area comparison reference tests

The unchanged `detector.js` was exercised directly, with the app's default thresholds and 5 fps analysis. No API calls or changes to the operator app were made.

## Results

Five basic cases matched the intended behaviour: unchanged empty view; can added and kept still (one capture at 1.6s); moving can (capture only after it settled); removal followed by another item (two captures); uniform exposure increase (no false capture).

Four challenge cases exposed limits: tiny can crop missed (0.6% changed area, below the 2.5% threshold); low-contrast patch missed; localized shadow proxy falsely captured; shifted background falsely captured. These are fixture outcomes, not accuracy estimates or a validation benchmark. Thresholds were not tuned against these cases.

A separate 40-second, 200-frame natural-video replay yielded 100 ready, 97 moving, 2 settling and 1 scene-changed frames, with zero captures. The people kept moving through a visually selected initially empty pavement crop. Ground-truth annotations were not used, so this is a descriptive motion check, not measured detection accuracy.

## Sources and transformations

Reference: OpenCV `samples/data/vtest.avi`, used by its background-subtraction tutorial:

- https://github.com/opencv/opencv/blob/4.x/samples/data/vtest.avi
- https://docs.opencv.org/4.x/d1/dc5/tutorial_background_subtraction.html

The outdoor reference contains pedestrians, not waste. A small pavement ROI was visually selected to exclude people in its first frame; the ROI coordinates and source SHA-256 are in the generated provenance. The first decoded crop was repeated as a synthetic stable calibration prefix, then real successive frames were replayed. It is not a user tray or a representative deployment scene.

The controlled can fixture is a rectangular crop of the existing TrashNet can sample (`samples/vision/04.jpg`) pasted onto that pavement background. Its edges and photographic lighting are artificial. The shadow and low-contrast patches are illustrative synthetic changes, not authentic shadows or tissue arrivals. All composites are labelled as such in the report. No user camera or saved user photo was used.

## Files and reproduction

New scripts only:

- `scripts/prepare_empty_area_reference.py`: decodes/crops reference video through FFmpeg and prepares controlled fixtures through Pillow.
- `scripts/test_empty_area_reference.mjs`: imports the app's actual detector, records every frame/state/capture, and writes an inspectable difference mask.
- `scripts/report_empty_area_reference.py`: renders a comparison image and local HTML report.

Generated assets/reports are under `outputs/empty-area-reference/` (Git ignored). To reproduce, obtain the OpenCV source video at that directory's `vtest.avi`, then run:

```sh
.venv/bin/python scripts/prepare_empty_area_reference.py
node scripts/test_empty_area_reference.mjs
.venv/bin/python scripts/report_empty_area_reference.py
```

Read `outputs/empty-area-reference/report.html` through the local server or inspect `results.json` and `comparison.png`. Existing source/configuration files and `.env` were not changed, so no pre-existing files required backup for this task.

## Practical conclusion

The empty-reference approach works for the controlled basic flow. It still needs real empty/item/movement/removal recordings from the mounted camera, especially for small tissues, weak contrast, hands, shadows and camera vibration. An arbitrary internet empty-tray photograph is not a valid calibration reference for a different live camera scene. Use manual capture until the physical inspection area is ready for calibration.
