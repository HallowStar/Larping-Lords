# Photo recognition integration

Backups of existing files were taken before modification under `.backups/vision-20261128T013209Z/`. The user's `.env` was read but never modified, copied into backups, or exposed to browser code. Existing GLM and DeepSeek choices remain available; Tuas was added as a preference without replacing stored choices.

## Modified files

- `tuas_client.py`: added image content blocks with base64 pixels, per-request UUID billing header, short non-thinking replies, bounds and empty-response rejection. Existing text method preserved.
- `server.py`: added `/api/samples` and `/api/recognize`, same-origin/custom-header checks, request bounds, one-request concurrency and safe provider errors. Retained the static server's hidden-file protection. No hardware transport added.
- `app.js`: added actual file selection and sample selection, backend requests, photo preview, result/error handling and clear/change controls. Demo state remains separate.
- `index.html`: photo controls and result fields, sample entry point, accurate connection/help text; retained other provider choices and added Tuas.
- `styles.css`: styles for the uploaded photo, controls, result note and sample picker, including mobile.
- `Start SortLah.command`: uses the existing project virtual environment when available, preserving the static fallback.
- `package.json`: start command uses the project virtual environment; existing test command preserved.
- `requirements.txt`, `requirements-lock.txt`: Pillow 13.0.0 for image validation/preparation and direct Pydantic 2.14.4 dependency for strict observations; prior SDK/dotenv versions retained.
- `.gitignore`: added generated `outputs/`; existing environment, backup and virtual-environment exclusions retained.
- `README.md`: current setup, usage, actual API behavior, evidence, limitations and provenance.

## Added files

- `vision.py`: bounded image decode/orientation/resize/metadata removal; strict observation validation; conservative advisory routing. All decisions explicitly report no hardware command and no verified deposit eligibility.
- `scripts/test_vision.py`: one-photo or fixture-batch API test; saves image hashes, model observations, suggestions, timing and object-type checks. Expected labels and filenames are not transmitted.
- `tests/test_vision.py`: ten offline image, schema, routing and endpoint tests. Together with existing SDK and demo tests, 20 automated checks pass.
- `samples/vision/01.jpg` through `08.jpg`, plus `manifest.json`: seven reviewed local trash photos and one generated blank control, with source/hash/review records. Source photos were not modified.
- `outputs/vision-results.json`: final eight-case run; all object-type checks matched, median 1.39 seconds. Development fixtures are not an independent accuracy benchmark.
- `outputs/vision-http-test.json`: actual HTTP endpoint result for tissue, General suggestion, 1.87 seconds and no motor command.
- `outputs/vision-report.html`: escaped, readable report with image thumbnails and actual recorded results.
- `shots/vision-upload-1440.png`, `shots/vision-upload-390.png`, `shots/vision-recognition-live.jpg`: interface checks and the verified live paper-recognition result.

## Validation evidence

- Initial structured pilot returned five validated answers and three empty final messages. The original pilot JSON is preserved in the backup directory.
- After setting the supported non-thinking image mode and increasing the output cap, all eight final requests returned validated observations; all eight expected primary-item types matched.
- Browser sample selection identified the noodle wrapper as Wrapper → General in 1.63 seconds.
- Browser native file upload identified the paper image as Paper → Recyclables in 1.41 seconds.
- The live backend HTTP test returned 200, Tissue → General in 1.87 seconds.
- Fourteen Python tests and six existing JavaScript tests passed. Dependency checks and app syntax checks passed; `.env` access returned HTTP 404.

No live webcam stream, motion/occupancy detection, mixed-item tracking, servo control or representative field accuracy is claimed. UI suggestions require review; physical sorting remains disconnected.
