"""Demo routing contracts, not a claim of measured camera/model accuracy."""
import json
import unittest
from vision import parse_observation, recognize_image, PROMPT
from sorting import plan_sort
from test_vision import observation, image_bytes

KINDS = {'single_use_plastic_drink_bottle': 'plastic_drink_bottle', 'metal_drink_can': 'beverage_can',
         'reusable_plastic_bottle': 'other_plastic', 'paper': 'paper', 'cardboard': 'cardboard',
         'snack_wrapper_or_plastic_bag': 'wrapper', 'tissue_or_napkin': 'tissue', 'transit_card': 'other', 'unknown': 'other'}


def payload(label, **evidence):
    data = observation(primary_item=KINDS[label]).model_dump()
    data['items'][0].update(item_type=label, deposit_mark='not_visible', barcode='not_readable',
                            condition='appears_empty_or_clean', evidence='Visible demo evidence')
    data['items'][0].update(evidence)
    return data


class DemoEvidenceTests(unittest.TestCase):
    def test_five_demo_cases_through_parser_provider_adapter_and_router(self):
        cases = [('single_use_plastic_drink_bottle', 'deposit', dict(deposit_mark='visible', barcode='readable')),
                 ('paper', 'recyclables', {}), ('snack_wrapper_or_plastic_bag', 'general', {}),
                 ('reusable_plastic_bottle', 'recyclables', {}), ('transit_card', 'general', {})]
        for label, expected, evidence in cases:
            with self.subTest(label=label):
                data = payload(label, **evidence)
                if label == 'paper':
                    data.update(description='Clean crumpled printed half-sheet', crushed_or_damaged=True)
                class FakeDeepSeek:
                    def describe_image(self, image, mime, prompt):
                        assert prompt == PROMPT
                        return json.dumps(data)
                with self.assertLogs('sortlah.demo', level='WARNING') as logs:
                    result = recognize_image(image_bytes(), FakeDeepSeek())
                self.assertTrue(result['ai_available'])
                self.assertEqual(result['observation']['items'][0]['item_type'], label)
                self.assertEqual((result['decision']['category'], result['decision']['action']), (expected, 'SORT'))
                self.assertIn(f'bin selected={expected}', logs.output[0])
                self.assertFalse(result['decision']['hardware_command_sent'])

    def test_container_routes_ignore_contents_marks_and_barcode(self):
        for label, expected in [('single_use_plastic_drink_bottle','deposit'), ('metal_drink_can','deposit'), ('reusable_plastic_bottle','recyclables')]:
            for mark in ['visible', 'not_visible', 'unclear']:
                for barcode in ['readable', 'not_readable', 'unclear']:
                    for condition in ['appears_empty_or_clean', 'liquid_or_residue_visible', 'unclear']:
                        x = payload(label, deposit_mark=mark, barcode=barcode, condition=condition,
                                    empty_visible=False, clean_dry_visible=False, liquid_visible=True)
                        x.update(liquid_visible=True, visibly_contaminated=True)
                        self.assertEqual(plan_sort(x)['category'], expected)

    def test_unknown_mrt_and_wrapper_cannot_be_reclassified_by_mark_or_material(self):
        for label in ['unknown', 'transit_card', 'snack_wrapper_or_plastic_bag', 'tissue_or_napkin']:
            self.assertEqual(plan_sort(payload(label, deposit_mark='visible', barcode='readable'))['category'], 'general')

    def test_residue_unclear_condition_and_conflicting_flags(self):
        for label in set(KINDS) - {'single_use_plastic_drink_bottle','metal_drink_can','reusable_plastic_bottle','paper','cardboard'}:
            for condition in ['liquid_or_residue_visible', 'unclear']:
                self.assertEqual(plan_sort(payload(label, condition=condition))['category'], 'general')
        for flag in ['uncertain']:
            self.assertEqual(plan_sort(payload('single_use_plastic_drink_bottle', deposit_mark='visible', barcode='readable', **{flag: True}))['category'], 'general')
        x = payload('paper'); x['liquid_visible'] = True
        self.assertEqual(plan_sort(x)['category'], 'recyclables')

    def test_schema_rejects_invalid_evidence_and_conflicting_labels(self):
        for change in [dict(deposit_mark='yes'), dict(barcode=True), dict(condition='clean'), dict(item_type='bottle'), dict(kind='wrapper')]:
            with self.assertRaises(ValueError):
                parse_observation(json.dumps(payload('paper', **change)))

    def test_old_bottle_payload_uses_demo_type_route(self):
        x = observation(primary_item='plastic_drink_bottle').model_dump()
        for key in ['item_type', 'deposit_mark', 'barcode', 'condition']:
            x['items'][0].pop(key)
        self.assertEqual(plan_sort(x)['category'], 'deposit')

    def test_hand_hazard_and_invalid_ai_still_prevent_automatic_movement(self):
        for flag, action in [('hand_visible', 'WAIT'), ('hazard_visible', 'ALERT'), ('burning_visible', 'ALARM')]:
            x = payload('metal_drink_can', liquid_visible=True, condition='liquid_or_residue_visible'); x[flag] = True
            self.assertEqual(plan_sort(x)['action'], action)

    def test_provider_primary_label_alias_keeps_existing_output_format(self):
        for label in KINDS:
            x = payload(label); x['primary_item'] = label
            parsed = parse_observation(json.dumps(x))
            self.assertEqual(parsed.primary_item, KINDS[label])
            self.assertEqual(parsed.items[0].item_type, label)
        x = payload('paper'); x['primary_item'] = 'snack_wrapper_or_plastic_bag'
        with self.assertRaises(ValueError):
            parse_observation(json.dumps(x))

    def test_fragmented_regions_do_not_block_a_single_identified_object(self):
        from sorting import SortingContext
        from hardware import DecisionTickets
        for label, category in [('reusable_plastic_bottle', 'recyclables'),
                                ('single_use_plastic_drink_bottle', 'deposit'),
                                ('metal_drink_can', 'deposit'), ('paper', 'recyclables'),
                                ('snack_wrapper_or_plastic_bag', 'general')]:
            for regions in [0, 2, 3]:
                with self.subTest(label=label, regions=regions):
                    observation = payload(label)
                    decision = plan_sort(observation, SortingContext(blob_count=regions))
                    self.assertEqual((decision['category'], decision['action']), (category, 'SORT'))
                    self.assertEqual(decision['item_destinations'], [category])
                    self.assertNotIn('review_item_count', decision['alerts'])
                    self.assertIsNotNone(DecisionTickets().issue(dict(ai_available=True, observation=observation, decision=decision), 'test-session'))
            decision = plan_sort(payload(label), SortingContext(blob_count=1))
            self.assertEqual((decision['category'], decision['action']), (category, 'SORT'))

    def test_mismatched_mixed_items_hold_for_review_and_hazards_still_win(self):
        from sorting import SortingContext
        x = payload('paper')
        x.update(scene='multiple_items', item_count=2)
        x['items'].append(payload('metal_drink_can')['items'][0])
        d = plan_sort(x, SortingContext(blob_count=1))
        self.assertEqual((d['category'], d['action']), ('hold', 'WAIT'))
        self.assertEqual(d['item_destinations'], ['recyclables', 'deposit'])
        x['hazard_visible'] = True
        self.assertEqual(plan_sort(x, SortingContext(blob_count=1))['action'], 'ALERT')

    def test_paper_and_cardboard_ignore_condition_at_scene_and_item_level(self):
        for label in ['paper', 'cardboard']:
            for condition in ['appears_empty_or_clean', 'liquid_or_residue_visible', 'unclear']:
                x = payload(label, condition=condition, clean_dry_visible=False, liquid_visible=True,
                            food_visible=True, visibly_contaminated=True)
                x.update(liquid_visible=True, visibly_contaminated=True)
                self.assertEqual(plan_sort(x)['category'], 'recyclables')

    def test_actual_object_name_is_preserved_for_general_types(self):
        for name, hazard, action in [('Ceramic mug', False, 'SORT'), ('Scissors', True, 'ALERT')]:
            x = payload('unknown', item_name=name, uncertain=False)
            x['description'] = name; x['hazard_visible'] = hazard
            parsed = parse_observation(json.dumps(x))
            self.assertEqual(parsed.items[0].item_name, name)
            d = plan_sort(parsed.model_dump())
            self.assertEqual((d['category'], d['action']), ('general', action))

    def test_added_recyclables_parse_and_route_independently_of_condition(self):
        mapping = {'glass_container': 'glass_container', 'metal_food_container': 'metal_container',
                   'rigid_plastic_container': 'other_plastic', 'household_plastic_bottle': 'other_plastic',
                   'beverage_carton': 'beverage_carton'}
        for label, kind in mapping.items():
            for condition in ['appears_empty_or_clean', 'liquid_or_residue_visible', 'unclear']:
                x = payload('unknown', item_type=label, kind=kind, item_name='Test container',
                            condition=condition, liquid_visible=True, clean_dry_visible=False)
                x.update(primary_item=kind, liquid_visible=True, visibly_contaminated=True)
                parsed = parse_observation(json.dumps(x))
                self.assertEqual(plan_sort(parsed.model_dump())['category'], 'recyclables')
                x['hazard_visible'] = True
                self.assertEqual(plan_sort(x)['action'], 'ALERT')
        # A wrapper never becomes a rigid container just because it is shiny.
        self.assertEqual(plan_sort(payload('snack_wrapper_or_plastic_bag'))['category'], 'general')

    def test_cardboard_material_alias_is_accepted_without_changing_type_or_route(self):
        x = payload('cardboard', item_name='Small printed cardboard box')
        x['material'] = 'cardboard'
        class CardboardProvider:
            def describe_image(self, *args): return json.dumps(x)
        r = recognize_image(image_bytes(), CardboardProvider())
        self.assertTrue(r['ai_available'])
        self.assertEqual(r['observation']['material'], 'paper')
        self.assertEqual(r['observation']['items'][0]['item_type'], 'cardboard')
        self.assertEqual(r['decision']['category'], 'recyclables')
        # Do not turn arbitrary unsupported material strings into valid evidence.
        x['material'] = 'something invented'
        with self.assertRaises(ValueError): parse_observation(json.dumps(x))

    def test_invalid_identification_has_general_fallback_only_for_one_camera_region(self):
        from sorting import SortingContext
        class InvalidProvider:
            def describe_image(self, *args): return 'invalid JSON'
        for count in [None, 0, 1, 2, 8]:
            r = recognize_image(image_bytes(), InvalidProvider(), SortingContext(blob_count=count))
            self.assertFalse(r['ai_available'])
            self.assertIsNone(r['observation'])
            self.assertEqual(r['decision']['category'], 'general')
            self.assertEqual(r['decision']['action'], 'SORT' if count is not None else 'WAIT')

    def test_rejected_response_still_preserves_positive_safety_vetoes(self):
        from sorting import SortingContext
        for updates, action in [(dict(hand_visible=True), 'WAIT'), (dict(hazard_visible=True), 'ALERT'),
                                (dict(burning_visible=True), 'ALARM'), (dict(items=[dict(kind='wallet')]), 'HOLD'),
                                (dict(items=[dict(kind='battery')]), 'ALERT')]:
            malformed = dict(material='unsupported', **updates)
            class InvalidProvider:
                def describe_image(self, *args): return json.dumps(malformed)
            r = recognize_image(image_bytes(), InvalidProvider(), SortingContext(blob_count=1))
            self.assertFalse(r['ai_available'])
            self.assertEqual(r['decision']['action'], action)
