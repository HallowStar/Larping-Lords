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


DEPOSIT_TYPES = frozenset({'single_use_plastic_drink_bottle', 'metal_drink_can'})
RECYCLABLE_TYPES = frozenset({'reusable_plastic_bottle', 'paper', 'cardboard', 'glass_container',
                              'metal_food_container', 'rigid_plastic_container', 'household_plastic_bottle', 'beverage_carton'})
LEGACY_TYPES = {'beverage_can': 'metal_drink_can', 'plastic_drink_bottle': 'single_use_plastic_drink_bottle',
                'paper': 'paper', 'cardboard': 'cardboard', 'glass_bottle': 'glass_container',
                'glass_container': 'glass_container', 'metal_container': 'metal_food_container', 'beverage_carton': 'beverage_carton'}


def item_route(item):
    """Demo destination follows the identified type, not appearance/contents."""
    kind = item['kind']
    label = item.get('item_type') or LEGACY_TYPES.get(kind, 'unknown')
    if item.get('uncertain'):
        return dict(kind=kind, category='general', reasons=[
            'Item identity or safe handling is uncertain.', item.get('uncertainty_reason') or 'Review the object identity.'])
    category = 'deposit' if label in DEPOSIT_TYPES else 'recyclables' if label in RECYCLABLE_TYPES else 'general'
    return dict(kind=kind, category=category, reasons=[
        'Demo type-based route; cleanliness, contents, deposit mark and barcode do not affect the category.'
        if category != 'general' else 'Item type is outside the Deposit and Recyclables lists; General.'])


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
    # One validated AI object is not multiple objects just because pixels fragment.
    n = 1 if ai_available and obs.get('item_count') == 1 else max(ctx.blob_count or 0, obs.get('item_count', 0))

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
    if any(item.get('kind') in {'battery', 'vape'} for item in items):
        return result('battery_vape', 'general', 'ALERT', 'Blueprint General destination with remove alert; operator removal required.', ['remove_hazard', 'operator_required'])
    if obs.get('hazard_visible'):
        return result('unresolved_hazard', 'general', 'ALERT', 'Possible unspecified hazard. Review before handling.', ['operator_required'])
    if not ai_available:
        if ctx.blob_count is not None:
            return result('no_ai', 'general', 'SORT',
                          'Identification unavailable; route the settled live capture to General.',
                          ['ai_unavailable', 'general_fallback'])
        return result('no_ai', 'general', 'WAIT',
                      'Identification unavailable. Save an empty view and use a settled live capture before sorting.',
                      ['ai_unavailable', 'calibration_required'])
    if obs.get('uncertain') or obs.get('scene') == 'uncertain' or len(items) != obs.get('item_count'):
        detail = ' ' + obs['uncertainty_reason'] if obs.get('uncertainty_reason') else ''
        return full_check('general', 'uncertain', 'Uncertain or incomplete item observations; blueprint fallback is General.' + detail)
    if len(items) > 1 and ctx.blob_count is not None and ctx.blob_count != obs.get('item_count', 0):
        # Region counts gate movement, not material classification. Shadows and
        # fragmented foreground can create extra regions; overlapping items can
        # create too few. Neither proves a different waste category.
        category = routes[0] if routes and len(set(routes)) == 1 else 'hold'
        rule = 'overlap' if ctx.blob_count < obs.get('item_count', 0) and len(items) > 1 else 'count_mismatch'
        return result(rule, category, 'WAIT',
                      f'Camera detected {ctx.blob_count} regions; DeepSeek identified {obs.get("item_count", 0)} items. '
                      'Classification retained; sorting paused. Isolate one item, check the inspection area and take a fresh capture.',
                      ['review_item_count'])
    if len(set(routes)) == 1 and len(items) == n:
        return full_check(routes[0], 'same_bin', 'All observed items have the same destination.')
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
