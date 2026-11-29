# Camera → Python → ESP32

The laptop captures a settled object, DeepSeek reports its identity, Python chooses its category, and the existing ESP32 firmware runs the turn/tilt sequence. USB serial connects the laptop and controller; Wi-Fi is not required. Current item lists and first-computer setup are in [README.md](README.md).

## Connect

1. Use the repository's existing SortLah ESP32-S3 sketch and its configured pins/servo calibration. For an initial firmware upload, select ESP32S3 Dev Module with Espressif core 3.x or newer. The bridge requires periodic `HAND` state and `PONG` heartbeat reports; an old sketch that only reports changes is insufficient. This software update does not change or upload firmware.
2. Connect the board's UART USB port with a data cable. Close Arduino Serial Monitor and Serial Plotter. The webpage and Arduino monitor cannot share the serial port reliably.
3. Start the Python backend as described in the software README and open `http://127.0.0.1:5173/#connections`.
4. Refresh ports, select the real ESP32 USB device and click Connect USB. On macOS, its name commonly contains `usbserial`, `usbmodem` or `wchusbserial`. Do not select `cu.debug-console`, Bluetooth or an unrelated port. Reconnecting the cable may change its name; refresh the list each time.
5. Wait for Ready / IR clear. `HAND 0` means the firmware reports a clear opening; `HAND 1` means blocked. The host requires fresh reports and at least one second of clear IR before accepting a sort.
6. On Camera, start the desired camera and save a genuinely empty reference. Defaults are 85% outline and 1.2% minimum item area. Keep the Camera tab active.

Auto identify and Auto sort are selected by default on a new page, but opening the page alone does not start the camera, connect USB or move servos. After interruptions, deliberately re-enable Auto sort if it was disarmed.

## First physical check

1. Uncheck Auto sort to review the first command manually.
2. Place one item inside the outline, remove your hand, and wait for a settled automatic capture and identification.
3. Review the object name, category and counts. A physical sort requires one AI item when identification is available, a current capture and a ready controller.
4. Click Sort live result. Wait for the exact completion reply and visually confirm actual movement and the destination. A DONE reply alone is insufficient physical evidence.
5. Remove any remaining item. Wait for Ready before the next drop. Do not recalibrate after every item or swap items before the empty interval.
6. Once the physical checks pass, enable Auto identify and Auto sort for subsequent automatic cycles.

Manual Capture now, uploads and sample photos are saved-photo recognition tests and cannot actuate the tray. Multiple AI items, hands, valuables, hazards and mixed peel plans receive no movement permission. Identification unavailable can use a General-only fallback when a fresh settled live capture has a calibrated camera context; it still requires IR clear and controller readiness. Photo-only, uncalibrated and stale captures remain blocked. A valid unidentified nonhazardous single object can use General, subject to the same movement checks.

## Commands and completion

| Destination / action | USB command | Exact completion | Sequence |
| --- | --- | --- | --- |
| Deposit | `SORT D` | `DONE SORT D` | Level, turn to Deposit axis, tip, return level |
| Recyclables | `SORT R` | `DONE SORT R` | Level, turn to Recyclables axis, tip, return level |
| General | `SORT G` | `DONE SORT G` | Tip toward General on current axis, return level |
| Stop / level | `STOP` | `DONE STOP` | Cancel queued sequence and level subject to firmware IR interlock |

Communication uses 115200 baud and newline-terminated commands. `PONG` and `HAND` are sensor/heartbeat messages, not movement completion. Bin directions depend on the existing physical assembly and calibration. Deposit is the demo destination, not verified refund eligibility.

The UI's Stop / level tray is a software command, not a power cutoff. The firmware can wait while blocked by IR before completing leveling. Disconnect the app before using Arduino's existing `CAL` commands. No pin, calibration or sequence change is required for the software update.

## Failures and recovery

Only one movement command can be outstanding. The host checks a fresh heartbeat/IR state, USB session, faults and completion before accepting another command. An IR interruption during a sort sends STOP and requires recovery. Resets, serial errors, unexpected replies, heartbeat loss (4 seconds) and command timeout (20 seconds) block further sorting. Commands are never blindly retried.

To recover: inspect and clear the mechanism, disconnect/reconnect the correct USB port, wait for Ready, return to a valid calibrated camera view, re-enable Auto sort if appropriate and obtain a fresh capture. A token from before Stop/reconnect cannot be reused.

If USB is unplugged, STOP may not reach the board and a queued firmware sequence can continue. Opening a serial connection can reset an ESP32 and move it to its startup pose. These are prototype controls, not independent servo-position feedback.

If Arduino reports DONE but neither servo moves, the command reached the firmware; physical power, common ground, signal wiring, PWM and mechanical calibration still need diagnosis. Do not treat that reply as proof of a working sorter.

## API boundary

- `POST /api/recognize` classifies without actuating. A qualified live result can receive an opaque 30-second single-use token bound to the USB session. Photo-only results have no token.
- `POST /api/hardware/sort` consumes the server-held token and checks live controller readiness. The browser does not choose the bin or send arbitrary servo commands.
- `GET /api/hardware` returns available ports, current connection/sensor state and the latest 20 commands. Other hardware POST endpoints connect, disconnect and stop.
- Local Origin/Host and custom-header checks apply to state-changing requests. The browser supplies image-derived region counts only, not physical sensor values.
- Pixel freshness checks are best effort. Firmware DONE replies confirm sequence execution, not physical motion or item delivery.

Automatic shaking, mixed-load separation, bin fullness measurement and independent angle feedback remain unimplemented. Demo lab is a separate simulation, not a hardware test.

## Verification

See [README.md](README.md) for commands and current counts. Python checks include actual pySerial transport over a pseudo-terminal, fragmented replies, freshness, faults, STOP and token expiry/reuse. Browser checks use synthetic video and mock controller/model replies; they do not actuate hardware.

The remaining acceptance check is a physical rehearsal of each destination, IR blockage, Stop/recovery, disconnect/reconnect and repeated capture/clear cycles. Earlier sessions observed movement, but later servo nonmovement was reported; the final physical setup has not been confirmed fixed. Follow [DEMO_CHECKLIST.md](DEMO_CHECKLIST.md).
