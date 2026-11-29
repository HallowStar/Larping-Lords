import unittest
from sorting import SortingContext, plan_sort, post_sort_plan


def obs(*kinds, **extra):
    return dict(item_count=len(kinds), scene='empty' if not kinds else 'single_item' if len(kinds)==1 else 'multiple_items',
                items=[dict(kind=k, empty_visible=True, clean_dry_visible=True, **(dict(item_type='metal_drink_can', deposit_mark='visible', barcode='readable', condition='appears_empty_or_clean') if k == 'beverage_can' else {})) for k in kinds], **extra)


class SortingRulesTests(unittest.TestCase):
    def test_ordered_overrides(self):
        x=obs('wallet', hand_visible=True, burning_visible=True)
        self.assertEqual(plan_sort(x)['action'], 'WAIT')
        x['hand_visible']=False
        self.assertEqual(plan_sort(x)['rule'], 'burning')
        x['burning_visible']=False
        self.assertEqual(plan_sort(x)['rule'], 'valuable')
        self.assertEqual(plan_sort(x, SortingContext(servo_fault=True))['rule'], 'valuable')

    def test_single_routes_and_evidence(self):
        for kind, category in [('tissue','general'),('wrapper','general'),('paper','recyclables'),('other_plastic','general'),('beverage_can','deposit')]:
            result=plan_sort(obs(kind)); self.assertEqual(result['category'],category)
            self.assertFalse(result['hardware_command_sent']);self.assertFalse(result['deposit_eligibility_verified'])
        x=obs('beverage_can');x['items'][0].update(empty_visible=False, condition='unclear')
        self.assertEqual(plan_sort(x)['category'],'deposit')
        x=obs('paper');x['items'][0]['clean_dry_visible']=False
        self.assertEqual(plan_sort(x)['category'],'recyclables')
        for flag in ['uncertain']:
            x=obs('beverage_can');x['items'][0][flag]=True
            self.assertEqual(plan_sort(x)['category'],'general')

    def test_hand_is_wait_and_tissue_still_has_general_destination(self):
        x=plan_sort(obs('tissue',hand_visible=True))
        self.assertEqual((x['category'],x['action']),('general','WAIT'))

    def test_legacy_unspecified_plastic_uses_general_under_demo_policy(self):
        x = obs('other_plastic')
        self.assertEqual(plan_sort(x)['category'], 'general')
        x['items'][0]['clean_dry_visible'] = False
        missing = plan_sort(x)
        self.assertEqual(missing['category'], 'general')
        self.assertTrue(missing['item_routing'][0]['reasons'])
        for flag in ['liquid_visible', 'food_visible', 'visibly_contaminated', 'uncertain']:
            x = obs('other_plastic'); x['items'][0][flag] = True
            blocked = plan_sort(x)
            self.assertEqual(blocked['category'], 'general')
            self.assertTrue(blocked['item_routing'][0]['reasons'])
        x = obs('other_plastic', visibly_contaminated=True)
        conflict = plan_sort(x)
        self.assertEqual(conflict['item_routing'][0]['category'], 'general')
        self.assertIn('outside', conflict['item_routing'][0]['reasons'][0])

    def test_actual_phone_still_holds_even_if_it_looks_clean(self):
        decision = plan_sort(obs('phone'))
        self.assertEqual((decision['category'], decision['action']), ('hold', 'HOLD'))

    def test_uncertainty_is_explained_but_never_removed_by_explanation(self):
        x = obs('other_plastic', uncertain=True, uncertainty_reason='Material could be plastic or glass.')
        x['items'][0].update(uncertain=True, uncertainty_reason='Material could be plastic or glass.')
        decision = plan_sort(x)
        self.assertEqual(decision['category'], 'general')
        self.assertIn('plastic or glass', decision['reason'])
        self.assertIn('plastic or glass', ' '.join(decision['item_routing'][0]['reasons']))
        x['items'][0]['uncertainty_reason'] = 'Only the exact product name is unknown.'
        self.assertEqual(plan_sort(x)['category'], 'general')

    def test_hazards_and_values_have_distinct_alerts(self):
        self.assertEqual(plan_sort(obs('phone'))['alerts'],['take_it_back'])
        self.assertIn('remove_hazard',plan_sort(obs('vape'))['alerts'])
        self.assertIn('fire_alarm',plan_sort(obs('other',burning_visible=True))['alerts'])

    def test_empty_faults_and_missing_ai(self):
        self.assertEqual(plan_sort(obs())['action'],'IGNORE')
        self.assertEqual(plan_sort(obs(),SortingContext(camera_fault=True))['rule'],'fault')
        self.assertEqual(plan_sort(None,ai_available=False)['category'],'general')

    def test_count_max_same_bin_overlap_and_unknown_regions(self):
        self.assertEqual(plan_sort(obs('tissue','wrapper'))['category'],'general')
        self.assertEqual(plan_sort(obs('paper','cardboard'))['category'],'recyclables')
        self.assertEqual(plan_sort(obs('paper','beverage_can'),SortingContext(blob_count=1))['rule'],'overlap')
        self.assertEqual(plan_sort(obs('paper','beverage_can'))['rule'],'missing_regions')
        x=plan_sort(obs('paper'),SortingContext(blob_count=3))
        self.assertEqual(x['n'],1); self.assertEqual(x['category'],'recyclables'); self.assertEqual(x['action'],'SORT')
        self.assertEqual(plan_sort(obs('paper','tissue'),SortingContext(blob_count=2))['rule'],'mixed_no_container')

    def test_peel_is_a_plan_with_all_abort_branches(self):
        x=plan_sort(obs('paper','beverage_can'),SortingContext(blob_count=2))
        self.assertEqual(x['action'],'PEEL_PLAN');self.assertFalse(x['hardware_command_sent'])
        self.assertEqual(x['peel_plan']['max_angle_degrees'],20)
        self.assertIn('other_item_moves',x['peel_plan']);self.assertIn('no_motion_by_20_degrees',x['peel_plan'])

    def test_fullness_override_and_post_sort_plan(self):
        for kind,context in [('beverage_can',SortingContext(deposit_full=True)),('paper',SortingContext(recyclables_full=True))]:
            self.assertEqual(plan_sort(obs(kind),context)['rule'],'bin_full')
        self.assertEqual(post_sort_plan(tray_empty=False)['shakes_remaining'],2)
        self.assertEqual(post_sort_plan(tray_empty=False,shakes_done=2)['action'],'ALERT')
        self.assertEqual(post_sort_plan(tray_empty=True)['action'],'COMPLETE')

    def test_added_container_kinds_use_recyclables(self):
        for kind in ['glass_container', 'beverage_carton', 'metal_container']:
            x = obs(kind)
            self.assertEqual(plan_sort(x)['category'], 'recyclables')
            x['items'][0]['clean_dry_visible'] = False
            self.assertEqual(plan_sort(x)['category'], 'recyclables')
            x['items'][0].update(clean_dry_visible=True, liquid_visible=True)
            self.assertEqual(plan_sort(x)['category'], 'recyclables')
        self.assertEqual(plan_sort(obs('food_cup'))['category'], 'general')
        self.assertEqual(plan_sort(obs('metal_container', hazard_visible=True))['action'], 'ALERT')
