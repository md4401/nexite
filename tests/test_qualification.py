import copy
import unittest

from qualification import evaluate


def lead(**changes):
    value = {
        'name': 'Barbearia Horizonte', 'city': 'Osasco - SP', 'segment': 'Barbearias',
        'demo': False, 'archived': False, 'website_state': 'social_only',
        'research_evidence': 'Consulta manual: Google e redes sociais.',
        'facts': [
            {'field': 'name', 'value': 'Barbearia Horizonte', 'source': 'https://horizonte.example', 'verified': True},
            {'field': 'address', 'value': 'Rua das Flores, 100, Osasco', 'source': 'https://horizonte.example', 'verified': True},
            {'field': 'services', 'value': 'Corte masculino', 'source': 'https://horizonte.example', 'verified': True},
        ],
    }
    value.update(changes)
    return value


class QualificationTests(unittest.TestCase):
    def test_fixture_business_qualifies_without_mutation(self):
        record = lead()
        before = copy.deepcopy(record)
        result = evaluate(record)
        self.assertTrue(result['eligible_for_preview'], result['issues'])
        self.assertEqual((result['confirmed_count'], result['pending_count']), (3, 0))
        self.assertEqual(record, before)

    def test_demo_archived_unknown_site_and_incomplete_site_evidence_block(self):
        for changes in (
            {'demo': True}, {'archived': True}, {'website_state': 'unknown'},
            {'website_state': 'not_found', 'research_evidence': ''},
            {'website_state': 'exists'},
        ):
            with self.subTest(changes=changes):
                self.assertFalse(evaluate(lead(**changes))['eligible_for_preview'])

    def test_conflicts_use_only_confirmed_normalized_values(self):
        record = lead(facts=lead()['facts'] + [
            {'field': 'phone', 'value': '(11) 99999-1234', 'verified': True},
            {'field': 'phone', 'value': '11 99999 1234', 'verified': True},
            {'field': 'phone', 'value': '11 98888-7777', 'verified': False},
            {'field': 'address', 'value': 'RUA DAS FLORES 100 OSASCO', 'verified': True},
            {'field': 'address', 'value': 'Av. Outra, 2', 'verified': False},
        ])
        result = evaluate(record)
        self.assertNotIn('phone', result['conflicts'])
        self.assertNotIn('address', result['conflicts'])
        self.assertEqual(result['pending_count'], 2)
        record['facts'].append({'field': 'phone', 'value': '(11) 33333-2222', 'verified': True})
        self.assertIn('phone', evaluate(record)['conflicts'])

    def test_identity_and_pilot_scope_are_checked(self):
        record = lead(name='Osasco - SP')
        record['facts'][0]['value'] = 'Osasco - SP'
        result = evaluate(record)
        self.assertFalse(result['eligible_for_preview'])
        self.assertTrue(any('genérico' in issue for issue in result['issues']))
        self.assertFalse(evaluate(lead(city='São Paulo - SP'))['eligible_for_preview'])
        self.assertFalse(evaluate(lead(segment='Pet shops'))['eligible_for_preview'])
        wrong_name = lead()
        wrong_name['facts'][0]['value'] = 'Barbearia Estação'
        self.assertFalse(evaluate(wrong_name)['eligible_for_preview'])

    def test_cross_source_suggestions_remain_unconfirmed(self):
        record = lead(facts=lead()['facts'] + [
            {'field': 'phone', 'value': '(11) 95555-0000', 'source': 'https://maps.example/place/1'},
            {'field': 'phone', 'value': '11 95555 0000', 'source': 'https://social.example/profile'},
        ])
        result = evaluate(record)
        self.assertEqual(result['confirmed_count'], 3)
        self.assertEqual(result['pending_count'], 2)
        suggestion = result['corroborated_suggestions'][0]
        self.assertFalse(suggestion['verified'])
        self.assertEqual(suggestion['source_count'], 2)
        self.assertEqual(next(row for row in result['coverage'] if row['field'] == 'phone')['status'], 'suggested')


if __name__ == '__main__':
    unittest.main()
