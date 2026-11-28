# SortLah demo checks

The vision model reports identity and visible evidence. Python selects the bin; the existing controller still owns movement permission and commands. No firmware, pin, calibration or hardware transport changes were made for this update.

## Expected cases

| Item | Evidence | Destination |
| --- | --- | --- |
| Single-use plastic drink bottle | Recognisable disposable drink bottle; any contents/angle | Deposit |
| Metal drink can, including Red Bull | Recognisable drink can; any contents/angle | Deposit |
| Loosely crumpled printed half-sheet | Identified as paper/cardboard; any condition | Recyclables |
| Chips packet, including shiny foil-lined packaging | Wrapper | General |
| Reusable plastic drink bottle | Recognisable durable/refillable bottle | Recyclables |
| MRT/transit card | Transit card | General |

For identified cans and drink bottles, contents/cleanliness, deposit marks and barcode visibility do not gate the demo destination. The model still reports those visible facts honestly. This is a type-based demo policy, not verified scheme eligibility. Paper/cardboard now route by type regardless of condition; unknowns, wrappers, bags, tissues and transit cards use General. Identity uncertainty and existing hand/hazard/valuable/multiple-item movement checks remain. Invalid API responses never receive an actuation token.

## Camera calibration and automatic capture

1. Start the app and select the existing phone camera. Fix its position, focus and lighting. Close Arduino Serial Monitor before connecting the web app to USB.
2. Clear the outlined inspection area. In **Detection settings**, use the default **Normal** setting (85% inspection area, 1.2% minimum changed area); choose **Small items** for a 0.8% minimum, then **Save empty view** once. The default Normal preset is 1.2%; the minimum is also editable from 0.5–10% in the existing settings.
3. Watch **Area changed** while the tray is empty, then with the crumpled half-sheet. Set minimum area above empty-tray noise and below the paper's changed area. Save a fresh empty view after changing settings or moving the camera/outline. Below-threshold paper is treated as an empty tray, regardless of visible motion.
4. Enable Auto identify and Auto sort after any fault/disconnect has disarmed them. Place one item and remove your hand. A stable item waits 1.4 seconds before capture, followed by variable API latency. Keep the item large enough and in focus to distinguish a disposable drink bottle, reusable bottle, can or wrapper; barcode and deposit-mark visibility do not affect the demo destination.
5. Capture latches once per drop. The original empty reference is retained during sorting. After removal, a stable clear view (1 second plus capture cooldown) rearms. Remaining items or a changed background do not become a new empty reference automatically. If clearance needs review, inspect the tray/camera and recalibrate only when genuinely empty.
6. Manual Capture now is a saved-photo identification fallback; it does not grant physical sorting permission.

## Failure tracing

Browser console: `[SortLah demo] capture triggered` logs automatic/manual source, minimum area and region count. `[SortLah demo] DeepSeek label -> bin selected` logs label, condition, mark/barcode evidence, decision and image ID. The existing Activity log/export includes identification evidence and controller completion/failure. The backend console logs DeepSeek label -> Python bin, or invalid/unavailable answer. These do not prove physical motion or actual bin delivery.

## Verification scope

Automated tests cover all five requested demo items through mocked provider responses, JSON validation and Python routing; type-based container routes across all combinations of deposit mark/barcode/condition and scene-level liquid flags; conflicts, residue, hazards, hands and legacy responses. Synthetic-frame tests cover small stationary items, stillness, one capture per drop, and rearming after empty. Browser integration checks use fake video and a mock controller; no real motors are moved by the checks.

Supplemental live API checks use existing sample photos (printed paper, noodle wrapper, plastic drink bottle). These are not photos of the exact demo objects. Results are in `outputs/demo-evidence-live-check.json` in the local running app. A single-use drink bottle without a verified deposit mark now uses Deposit under the updated demo policy. Earlier live-check artifacts record the previous stricter policy and are historical.

Still required before the demo: actual marked water bottle with its barcode in focus, actual crumpled paper, actual chips packet, reusable bottle and MRT card under the mounted camera; repeated drop/remove cycles; confirmation that each category physically reaches the correct bin. The previously reported nonmoving servos remain a separate unresolved physical issue; this software update does not fix or certify motor movement.

Latest automated run: **49 Python tests, 23 JavaScript tests, 32 browser integration checks passed**. Earlier live API checks validated the label/output schema under the previous strict policy. Updated type-based routing is covered by automated fixtures, not a new physical demonstration.

Count mismatch update: image-derived region count disagreement retains a uniform identified category (for example Recyclables for one reusable bottle) and returns WAIT / review_item_count. Mixed categories hold for review. No movement token is issued until a fresh capture satisfies the existing single-item checks. Extra regions may be shadows or real objects; this change does not merge or discard them. Regression suite: 51 Python tests passed.

Current v10 lists: Deposit = metal_drink_can, single_use_plastic_drink_bottle. Recyclables = reusable_plastic_bottle, paper, cardboard. Other types default to General. Cleanliness, residue and contents do not change these type-based categories; actual identity uncertainty and hand/hazard/valuable/count checks remain. item_name carries the recognised object name independently of item_type: an unsupported ceramic mug uses unknown routing type, Ceramic mug display name, General category. Scissors similarly keep their name and General category with a sharp-hazard pause. Older condition-based notes and sample results above are historical. Latest regression run: 53 Python tests passed.

Expanded v11 Recyclables list adds glass_container (glass bottles/jars), metal_food_container (food/biscuit tins), rigid_plastic_container (food boxes/lids/trays), household_plastic_bottle (shampoo/detergent bottles), and beverage_carton (milk/juice cartons). Conditions do not gate these demo categories; identity and hazard checks remain. Latest source defaults: 85% centred inspection area; Normal 1.2% minimum at pixel threshold 24; Small items 0.8% at threshold 18; Ignore more noise 2.5% at threshold 32. Numeric minimum remains adjustable from 0.5–10%. Save a genuinely empty reference after changing settings.

Clearance noise update: presence/clearance occupancy now ignores tiny disconnected changed regions (fewer than 8 pixels at the 160x120 analysis resolution). This is much smaller than the minimum supported 0.5% item area (96 pixels). Region counting for movement still uses its original threshold. The explicitly saved reference remains unchanged during rearming. Synthetic checks cover scattered pixel noise, a coherent small item remaining in the tray, broad lighting drift and persistent local changes. This cannot eliminate false warnings caused by substantial shadows, a moved camera or a wrong reference; keep the Camera view active, lighting steady and the inspection area free of moving background props.
