# Rigid plastic recognition improvement — 28 November 2026

The supplied category screenshot defines Recyclables as clean, dry paper, card, glass and other plastics. The user confirmed the photographed transparent foreground article is another rigid plastic object. The existing rules already route `other_plastic` with supported clean/dry condition to Recyclables. Genuine uncertainty and contamination still use General. The Claude artifact link could not be retrieved, so this change follows the supplied category screenshot and existing project rules.

## Diagnosis and changes

The original prompt labelled a fresh run of the supplied photo as a **phone**, triggering **Hold**. This differs from the user's observed General result; that earlier raw model response was unavailable, so its exact trigger cannot be established.

`vision.py` now distinguishes molded plastic articles from actual phones, clarifies the clean/dry appearance requirement, and distinguishes scratches/reflections from contamination. It also distinguishes printed paper/card from rigid plastic so fixing one category does not intentionally bias all rectangular objects toward plastic. Unknown product names alone do not imply routing uncertainty. Phone/valuable protection, contaminated loads and genuinely unclear materials retain their existing handling.

The model now supplies a short uncertainty explanation. `sorting.py` returns per-item material routing explanations, including missing cleanliness evidence, liquid/food, uncertainty and scene-level contamination overrides. `app.js` shows those reasons and keeps them with the capture's history/export. Prompt version `2026-11-28-material-evidence-v3` is included in recognition responses. Explanations do not override flags or authorize movement. No image-specific filename/pixel shortcut was added.

## Live checks

| Check | Result |
| --- | --- |
| Original prompt, one full-photo call | Phone → Hold |
| Final prompt, three full-photo calls | Rigid plastic each time; Recyclables twice, mixed-load General once |
| Final prompt, three tighter-crop calls | One rigid plastic item → Recyclables three times |
| Existing paper fixture | Paper → Recyclables |
| Existing tissue fixture | Tissue → General |
| Existing wrapper fixture | Wrapper → General |

The remaining full-photo General result counted an additional transparent fragment at the left edge. Its per-item result for the main rigid plastic was Recyclables, but the second item used General, triggering the existing mixed-load rule. The diagnostic crop was `(110, 0, 565, 280)` in the supplied 640×360 image; it excluded the left edge. No saved camera ROI or source photo was changed.

These are small prompt-development checks on a known example and existing fixtures, not held-out accuracy or a reliability estimate. The interim v2 prompt still had material/uncertainty errors; its report is retained rather than reporting only successful calls. The tissue's final destination matched General, but one model response still expressed uncertainty about a background region. Image interpretation remains imperfect.

Evidence:

- `outputs/plastic-before.json`: original-prompt response.
- `outputs/plastic-after.json`, `outputs/plastic-prompt-evaluation.json`: interim v2 development checks.
- `outputs/plastic-prompt-v3-evaluation.json`: final prompt, full photo and existing fixtures.
- `outputs/plastic-tight-roi-evaluation.json`: final prompt, tighter crop.

No hardware was actuated by these checks.

Software verification passed: **40 Python tests, 20 JavaScript tests and 28 browser checks**, including routing explanations in recognition/history export, uncertainty preservation, actual-phone holds and the existing USB execution controls. The local server was restarted with the updated prompt; refresh the app to load the updated explanation display.

## Improve the physical test

1. Put a plain, matte background under the actual tray, keep the camera fixed, and use even lighting to reduce reflections on clear plastic.
2. Set the inspection area to the tray, excluding the keyboard, cables and surrounding desk. Include all objects actually on the tray; never crop away a real second waste item just to get a preferred result.
3. Save a fresh empty view and repeat with clean/dry rigid plastics, paper/card, glass, drink containers, tissues and wrappers. Include dirty/wet and ambiguous examples, plus real valuables as non-actuating recognition tests.
4. Build an independently labelled set from the mounted camera with different items, angles and lighting. Keep prompt-development examples separate from held-out evaluation. Track material identification, item count, cleanliness, destination and action separately; correct bin alone can hide a wrong material prediction.
5. If errors remain frequent after framing and prompt improvements, evaluate a stronger vision model on that same set before changing providers. A second review for uncertain cases can improve coverage but adds cost and latency; never auto-accept its output without preserving scene freshness and the existing hardware checks.
