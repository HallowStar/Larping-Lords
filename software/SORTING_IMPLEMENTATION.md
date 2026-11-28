# Section 7 sorting algorithm

**USB integration update:** Single-item SORT decisions can now execute through `hardware.py` and `controller.js`. See [ESP32_INTEGRATION.md](ESP32_INTEGRATION.md) for setup and the current boundary. The software-first implementation record below predates this addition. Recognition responses still report `hardware_command_sent=false` because recognition does not actuate; the separate hardware API records command submission and completion.

## Software requirements and status

1. **Validated scene and per-item observations — implemented.** Tuas receives the photo and returns item types plus visible emptiness, cleanliness, liquids/food, contamination, uncertainty, valuables, burning and hands. Responses are validated; item counts and primary/list identity must agree. No verified deposit eligibility is inferred.
2. **Calibrated region count — implemented for automatic captures.** A local thresholded background mask is split into connected regions, with small components filtered. N=max(regions, AI count). Manual/file-photo tests leave region count unknown rather than pretending an empty reference exists. Segmentation is approximate, not semantic object detection.
3. **Ordered rule engine — implemented.** WAIT for hands/movement; burning alarm; valuable take-back; fault fallback; empty ignore; no-AI fallback; battery/vape removal alert; individual bin rules; same-bin groups; overlap/missing-region/count checks; mixed-load peel plan; target-full fallback. Generic unresolved hazards also produce an operator alert. Inputs with insufficient evidence use General rather than claiming eligibility.
4. **Destination versus execution state — implemented.** A tissue may have General destination and WAIT status if a hand is visible. Hold is for valuables or a pending peel plan rather than a blanket uncertainty bin.
5. **Explanation in the camera UI — implemented.** Shows destination, action status, selected rule and alerts; unavailable/invalid AI answers are explicitly labelled as fallbacks. No guessed identification is shown for them.
6. **Changed-scene handling — implemented with a limit.** Automatic captures are invalidated after change; a settled scene may be captured again once. Further changes require clearance/manual intervention, preventing unlimited API calls. Manual snapshots remain valid as saved-photo tests. The stable-clear rearming step refreshes the background reference.
7. **Peel and completion logic — software plans implemented; execution pending.** A plan records the 20-degree limit, container-only continuation, immediate leveling if other items move, no-movement abort, and remaining-item destination rule. A separate post-sort planner returns COMPLETE, up to two planned shakes, or ALERT. These do not track objects, read tilt or operate hardware.
8. **Tests — implemented.** Rule order, evidence requirements, multi-item groups, overlap, counts, fallback, hazards/valuables, fullness and shake plans are tested. Local region counting is tested on controlled separated regions. Browser tests cover the existing capture/recognition pipeline and bounded recapture. Physical mounted-tray validation is still required.

## Original hardware backlog (before USB integration)

- ESP32 transport with command IDs and acknowledgements.
- Real hand/flame/fullness/fault inputs from a trusted controller adapter.
- Rotate/tilt/level execution, actual angle feedback and hard interlocks.
- Object-specific motion tracking during peeling and confirmation that containers dropped; this also requires further software work once physical footage and the controller interface are available.
- Empty-tray verification tied to movement completion, physical shake sequence and alerts.
- Test and approve the blueprint's hazard/fault policies on the actual mechanism before enabling actuation.

All decisions remain advisory, `hardware_command_sent=false`, with physical checks explicitly unverified. Browser-supplied JSON cannot spoof physical sensor readings. The software does not dispose of burning objects, batteries or valuables. Camera faults currently stop the live preview; the engine's physical fault/fullness rules are tested planning inputs awaiting a controller adapter.

## Exact changes and backups

Existing files backed up before modification: `vision.py`, `server.py`, `app.js`, `webcam.js`, `detector.js`, `README.md`, `tests/test_vision.py`, and `scripts/test_webcam.mjs`. Backups: `.backups/sorting-20261128T122829/`.

- New `sorting.py`: ordered decision engine, typed context and post-sort planner.
- `vision.py`: per-item schema/prompt, consistency validation, explicit unavailable/invalid-AI fallback and engine integration.
- `server.py`: accepts only a validated image-derived blob count from the browser; sensor inputs are reserved for a future trusted adapter.
- `detector.js`: connected-region count helper and reference refresh after stable clearance.
- `webcam.js`: captures region evidence for automatic photos; bounded recapture after scene changes.
- `app.js`: sends context, displays action/rule/alerts and explicit no-AI fallback; preserves phone, upload and manual capture paths.
- New `tests/test_sorting.py`; updated vision/browser tests and a connected-region test in `tests/detector.test.js` (its original content was recovered from the exact patch and saved in the backup folder after the edit).
- Documentation: README and this checklist. SDK, model, `.env`, phone bridge and dependencies unchanged.

A live Tuas tissue photo check identified tissue and returned General/SORT under rule same_bin in 1.94 seconds. Saved result: `outputs/sorting-live-tissue.json`. This single photo is not an accuracy benchmark. Historical recognition reports and Demo lab are unchanged and are not evidence of this new rule engine's physical sorting performance.


## Final verification

- 24 Python tests passed, including ordered rules, schema/endpoint handling, explicit no-AI fallback and rejection of browser-invented physical sensors.
- 20 JavaScript tests passed, including controlled connected-region counting and existing detector/demo/phone selection tests.
- 16 browser integration checks passed using synthetic video and mock recognition, including automatic recapture after scene changes, manual uploads, phone bridge selection and cleanup. Evidence: `outputs/webcam-browser-tests.json`.
- Actual running-server HTTP recognition, with blob_count=1, identified the tissue and returned General/SORT, N=1, in 1.811 seconds. Evidence: `outputs/sorting-http-tissue.json`. The separate direct-client tissue test returned the same routing in 1.94 seconds.
- Server restarted to load the Python changes and remains on http://127.0.0.1:5173/. Frontend JavaScript syntax checks passed. No layout redesign or new dependency was needed.

These are software and small fixture checks, not end-to-end robot validation or a representative model-accuracy benchmark.
