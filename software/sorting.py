"""Ordered blueprint rules. Plans and alerts only; never actuates hardware."""
from pydantic import BaseModel, ConfigDict, Field


class SortingContext(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    blob_count: int | None = Field(default=None, ge=0, le=20)
    moving: bool = False
    hand_sensor: bool | None = None
    flame_sensor: bool | None = None
    camera_fault: bool = False
    servo_fault: bool = False
    deposit_full: bool | None = None
    recyclables_full: bool | None = None


def item_route(item):
    """Explain the evidence gate as well as the destination."""
    kind = item['kind']
    reasons = [reason for flag, reason in (
        ('uncertain', 'Material, identity or condition is uncertain.'),
        ('liquid_visible', 'Liquid is visible.'),
        ('food_visible', 'Food residue is visible.'),
        ('visibly_contaminated', 'Visible contamination prevents a clean recycling route.'),
    ) if item.get(flag)]
    if item.get('uncertain') and item.get('uncertainty_reason'):
        reasons.append(item['uncertainty_reason'])
    category = 'general'
    if reasons:
        return dict(kind=kind, category=category, reasons=reasons)
    if kind in {'beverage_can', 'plastic_drink_bottle'}:
        if item.get('empty_visible'):
            category = 'deposit'
            reasons = ['Drink container visibly appears empty; deposit eligibility is unverified.']
        else:
            reasons = ['An empty drink container was not visually established.']
    elif kind in {'paper', 'cardboard', 'glass_bottle', 'other_plastic'}:
        if item.get('clean_dry_visible'):
            category = 'recyclables'
            reasons = ['Recyclable material appears clean and dry under the project rules.']
        else:
            reasons = ['A clean, dry condition was not visually established.']
    else:
        reasons = ['This item type uses General unless an earlier hold or alert rule applies.']
    return dict(kind=kind, category=category, reasons=reasons)


def item_bin(item):
    return item_route(item)['category']


def plan_sort(observation, context=None, *, ai_available=True):
    """First matching rule wins. Unknown sensor values never imply verification."""
    ctx = context or SortingContext()
    obs = observation or {}
    items = obs.get('items') or []
    # Compatibility for older single-item observations. Missing evidence is not
    # confirmation of emptiness/cleanliness; production prompt supplies items.
    if not items and obs.get('item_count') == 1:
        items = [dict(kind=obs.get('primary_item', 'other'), uncertain=obs.get('uncertain', True),
                      liquid_visible=obs.get('liquid_visible', False),
                      visibly_contaminated=obs.get('visibly_contaminated', False))]
    item_routing = [item_route(item) for item in items]
    routes = [item['category'] for item in item_routing]
    if obs.get('liquid_visible') or obs.get('visibly_contaminated'):
        # Conflicting global/per-item evidence must not enter a clean stream.
        routes = ['general'] * len(items)
        for item in item_routing:
            item.update(category='general', reasons=['Scene-level liquid or contamination overrides the item evidence.'])
    n = max(ctx.blob_count or 0, obs.get('item_count', 0))

    def result(rule, category, action, reason, alerts=None, **extra):
        return dict(rule=rule, category=category, action=action, reason=reason,
                    alerts=alerts or [], item_destinations=routes, item_routing=item_routing, n=n,
                    advisory_only=True, hardware_command_sent=False,
                    deposit_eligibility_verified=False,
                    hardware_checks_verified=False, **extra)

    def full_check(category, rule, reason):
        if category == 'deposit' and ctx.deposit_full or category == 'recyclables' and ctx.recyclables_full:
            return result('bin_full', 'general', 'SORT', 'Target bin is full; blueprint fallback is General.', ['empty_me'])
        return result(rule, category, 'SORT', reason)

    # Suggested category is separate from permission to move.
    if ctx.hand_sensor or ctx.moving or obs.get('hand_visible'):
        category = routes[0] if routes and len(set(routes)) == 1 else 'general'
        return result('wait', category, 'WAIT', 'Hand or movement present. Wait before taking a new sorting photo.', ['clear_hand_or_motion'])
    if ctx.flame_sensor or obs.get('burning_visible'):
        return result('burning', 'general', 'ALARM', 'Blueprint General destination with fire alarm; no movement is authorized by this software.', ['fire_alarm', 'operator_required'])
    if any(item.get('kind') in {'phone', 'wallet'} or item.get('valuable') for item in items):
        return result('valuable', 'hold', 'HOLD', 'Possible valuable: take it back.', ['take_it_back'])
    if ctx.camera_fault or ctx.servo_fault:
        return result('fault', 'general', 'FAULT', 'Blueprint General fallback; physical fail-safe remains unimplemented.', ['hardware_fault'])
    if ai_available and n == 0:
        return result('empty', 'none', 'IGNORE', 'No items. Empty-view refresh may be performed only after local stable-clear validation.')
    if not ai_available:
        return result('no_ai', 'general', 'SORT', 'No valid AI answer; blueprint fallback is General.', ['ai_unavailable'])
    if any(item.get('kind') in {'battery', 'vape'} for item in items):
        return result('battery_vape', 'general', 'ALERT', 'Blueprint General destination with remove alert; operator removal required.', ['remove_hazard', 'operator_required'])
    if obs.get('hazard_visible'):
        return result('unresolved_hazard', 'general', 'ALERT', 'Possible unspecified hazard. Review before handling.', ['operator_required'])
    if obs.get('uncertain') or obs.get('scene') == 'uncertain' or len(items) != obs.get('item_count'):
        detail = ' ' + obs['uncertainty_reason'] if obs.get('uncertainty_reason') else ''
        return full_check('general', 'uncertain', 'Uncertain or incomplete item observations; blueprint fallback is General.' + detail)
    if len(set(routes)) == 1 and len(items) == n:
        return full_check(routes[0], 'same_bin', 'All observed items have the same destination.')
    if ctx.blob_count is not None and ctx.blob_count < obs.get('item_count', 0):
        return full_check('general', 'overlap', 'Fewer local regions than AI items; mixed load may overlap.')
    if n != len(items):
        return full_check('general', 'count_mismatch', 'Local regions and item observations disagree; General fallback.')
    if 'deposit' not in routes:
        return full_check('general', 'mixed_no_container', 'Mixed destinations without an eligible container; General fallback.')
    if ctx.deposit_full:
        return result('bin_full', 'general', 'SORT', 'Deposit bin is full.', ['empty_me'])
    if ctx.blob_count is None:
        return full_check('general', 'missing_regions', 'Mixed destinations need calibrated region evidence before a peel plan; General fallback.')
    return result('mixed_peel', 'hold', 'PEEL_PLAN',
                  'Mixed separable load: peel toward Deposit requires camera tracking and hardware; plan only.',
                  ['hardware_pending'], peel_plan={
                      'target': 'deposit', 'max_angle_degrees': 20,
                      'containers_only_move': 'continue until containers drop; classify remaining items again',
                      'other_item_moves': 'level immediately; route all remaining items to General',
                      'no_motion_by_20_degrees': 'level; route all remaining items to General',
                      'remaining_destination': 'recyclables only if all remaining items are clean recyclables; otherwise general',
                  })


def post_sort_plan(*, tray_empty, shakes_done=0):
    if tray_empty:
        return {'action': 'COMPLETE', 'hardware_command_sent': False}
    return {'action': 'SHAKE_PLAN' if shakes_done < 2 else 'ALERT',
            'shakes_remaining': max(0, 2 - shakes_done), 'hardware_command_sent': False}
