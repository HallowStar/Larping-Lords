# SortLah live-demo checklist

Use [README.md](README.md) for first-computer setup and the complete type list. Use [ESP32_INTEGRATION.md](ESP32_INTEGRATION.md) for USB commands and fault recovery.

## Before the demo

- Pull the latest repository, install dependencies, configure the computer's own TUAS_API_KEY and start the backend. Do not copy/share credentials through Git.
- Confirm the phone preview in Camo (if used), then select Camo Camera in SortLah. Fix the camera position, focus and lighting.
- Connect the ESP32's UART USB port with a data cable. Close Arduino Serial Monitor/Plotter. Select the actual USB port in Connections and wait for Ready / IR clear.
- Use 85% inspection area and Normal / 1.2% minimum area initially. Small items uses 0.8%; the numeric minimum supports 0.5–10%. Test the smallest object against empty-scene noise before lowering it further.
- Remove every test object and hand from the outline. Save empty view once and wait for Ready. Never save a reference containing an item.
- Check Auto identify and Auto sort; interruptions can disarm sorting. Keep the Camera tab active.

## Expected demonstration

| Item | Identified type | Destination |
| --- | --- | --- |
| Disposable water bottle | single_use_plastic_drink_bottle | Deposit |
| Red Bull / other drink can | metal_drink_can | Deposit |
| Printed/crumpled half-sheet | paper | Recyclables |
| Reusable plastic drink bottle | reusable_plastic_bottle | Recyclables |
| Glass bottle / jar | glass_container | Recyclables |
| Food or biscuit tin | metal_food_container | Recyclables |
| Rigid plastic food box / lid / tray | rigid_plastic_container | Recyclables |
| Shampoo / detergent bottle | household_plastic_bottle | Recyclables |
| Milk / juice carton | beverage_carton | Recyclables |
| Chips packet / bag | snack_wrapper_or_plastic_bag | General |
| Tissue / napkin | tissue_or_napkin | General |
| MRT card | transit_card | General |
| Ceramic mug | unknown, with actual item_name | General |

These are type-based demo routes. Cleanliness, contents, barcode and deposit-mark visibility do not change the listed categories. Identity uncertainty defaults to General. Hands, hazards and valuables still block movement; e.g. scissors retain their name and General destination but trigger a sharp-object review.

## Physical rehearsal — still required

1. With Auto sort off, test a fresh live result for each of Deposit, Recyclables and General through Sort live result. Confirm both the actual servo motion and the bin reached. DONE replies do not prove physical delivery.
2. Enable automation and run 3–5 drop/remove cycles per destination. Put down one item, remove your hand, let it settle, wait for completion, remove any remainder and wait for Ready before the next drop. Recalibration should not be needed per item.
3. Verify that two physical items, a hand and a controller fault prevent movement. Review counts explicitly: camera regions can include shadows or fragments and are not a guaranteed object count.
4. Test Stop/recovery and USB reconnect on the real setup. Inspect the tray before retrying an uncertain movement. Reconnect/recalibrate/re-enable as required and obtain a fresh capture.
5. If motors do not move despite DONE, resolve the physical power/wiring/PWM/mechanical issue before relying on the sorter. This remains an outstanding acceptance item from the development session.

## If capture gets stuck

- **Clearance needs review:** remove hands and items; keep lighting and camera fixed. The saved empty reference is retained during rearming. Tiny isolated pixel noise is filtered, but substantial shadows/background changes can still prevent clearance. Recalibrate only when genuinely empty and the reference is wrong.
- **Small item ignored:** check Area changed against Minimum item area; lower the threshold or tighten the outline, then recalibrate empty.
- **Two regions / one AI item:** the recognised category is retained and pixel fragmentation does not block sorting. Confirmed multiple AI objects still require one-at-a-time handling.
- **Returned from another tab/view:** save a fresh empty view and check Auto sort. Keep the Camera tab active for the live run.
- **Manual fallback:** Capture now → Identify capture tests the saved photo only; it does not move the tray.

## Evidence and limits

Browser console logs capture triggered → DeepSeek label → Python bin. The Activity log shows object names, counts, evidence and movement outcomes; export CSV before refreshing if needed. Photos stay in browser session memory and are not included in CSV. The backend also logs labels and routing.

Latest offline checks: 59 Python tests and 26 JavaScript tests passed. The synthetic browser flow passed 35 checks, including unavailable-identification General fallback. Checks do not prove real-camera recognition accuracy or mechanical reliability. A live glass-bottle sample validated its added type; older sample reports use earlier policies and are historical. Local outputs/screenshots are ignored by Git and may not exist on a fresh clone.

The demonstration remains one item at a time. There is no automatic mixed-load separation, shake recovery, bin-fullness sensing or independent servo-position feedback.

Identification unavailable fallback: the backend can authorize SORT G for a fresh settled live capture with a calibrated live camera context and a ready, IR-clear controller. It never invents an AI object name/count. Photo-only, uncalibrated and stale captures remain recognition-only or paused; fragmented pixel regions do not block the fallback. Explicit safety flags from a rejected JSON response remain vetoes; a wholly unusable AI response cannot provide visual hazard verification. A browser/backend transport error without a returned decision does not permit motion.
