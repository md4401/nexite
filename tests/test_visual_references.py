import json
import tempfile
import unittest
from pathlib import Path

import discovery
import server


NAME = 'Barbearia Farol de teste'
HOME = 'https://farol.example/'


class VisualReferencesTests(unittest.TestCase):
    def test_extracts_structured_images_only_from_matching_page(self):
        schema = {'@type': 'HairSalon', 'name': NAME,
                  'address': {'addressLocality': 'Osasco'},
                  'logo': {'@type': 'ImageObject', 'url': '/marca.webp', 'name': 'Marca Farol'},
                  'image': ['/fachada.jpg', {'contentUrl': '/sala.webp', 'caption': 'Salão'}]}
        page = ('<h1>' + NAME + ' em Osasco</h1>'
                '<meta property="og:image" content="/apresentacao.jpg">'
                '<img src="/equipe.jpg" srcset="/menor.jpg 400w, /maior.jpg 1200w" alt="Equipe">'
                '<img src="/logo.png" alt="Logo Farol">'
                '<img src="http://127.0.0.1/private.jpg">'
                '<img src="javascript:alert(1)">'
                '<script type="application/ld+json">' + json.dumps(schema) + '</script>')
        parser = discovery.PageParser()
        parser.feed(page)
        self.assertIn(('/equipe.jpg', 'Equipe'), parser.images)
        self.assertIn(('/maior.jpg', 'Equipe'), parser.images)
        _, _, details, reason = discovery.extract_public_page(page, HOME, NAME, 'Osasco')
        self.assertEqual(reason, '')
        images = [detail for detail in details if detail['kind'] == 'image']
        urls = {detail['image_url'] for detail in images}
        self.assertIn(HOME + 'maior.jpg', urls)
        self.assertIn(HOME + 'marca.webp', urls)
        self.assertIn(HOME + 'apresentacao.jpg', urls)
        self.assertNotIn('http://127.0.0.1/private.jpg', urls)
        self.assertTrue(all(detail['source_url'] == HOME and detail['verified'] is False for detail in images))
        self.assertEqual(next(detail for detail in images if detail['image_url'].endswith('marca.webp'))['role'], 'logo')
        self.assertEqual(next(detail for detail in images if detail['image_url'].endswith('maior.jpg'))['alt'], 'Equipe')
        self.assertTrue(any(detail['value'].startswith(detail['image_url']) for detail in images))

        wrong_city = dict(schema, address={'addressLocality': 'Campinas'})
        page = '<script type="application/ld+json">' + json.dumps(wrong_city) + '</script><meta property="og:image" content="/wrong.jpg">'
        self.assertEqual(discovery.extract_public_page(page, HOME, NAME, 'Osasco')[2], [])
        wrong_name = '<h1>Outra Barbearia em Osasco</h1><meta property="og:image" content="/wrong.jpg">'
        self.assertEqual(discovery.extract_public_page(wrong_name, HOME, NAME, 'Osasco')[2], [])

    def test_import_keeps_visual_approval_and_bounded_unique_references(self):
        with tempfile.TemporaryDirectory() as directory:
            original_db = server.DB_PATH
            server.DB_PATH = Path(directory) / 'visual.sqlite3'
            try:
                server.init_db()
                service = discovery.DiscoveryService(server.connect, server.new_lead, server.store_lead, server.event)
                service.init()
                candidate = {
                    'name': NAME, 'sources': [{'title': NAME, 'url': HOME, 'snippet': NAME + ' em Osasco',
                                               'source': 'web', 'at': discovery.timestamp()}],
                    'facts': [], 'website_candidates': [], 'website_assessment': 'not_found',
                    'website_check_complete': True, 'assessment_label': 'Sem site', 'score': 70,
                    'maps_url': '',
                    'details': [{'kind': 'image', 'image_url': f'https://images.example/{number}.jpg',
                                 'source_url': HOME, 'alt': f'Foto {number}', 'role': 'photo'}
                                for number in range(15)] +
                               [{'kind': 'image', 'image_url': 'http://images.example/insecure.jpg',
                                 'source_url': HOME, 'role': 'photo'},
                                {'kind': 'image', 'image_url': 'http://127.0.0.1/private.jpg',
                                 'source_url': HOME, 'role': 'photo'}],
                }
                job = {'id': 'visual-job', 'city': 'Osasco', 'segment': 'Barbearias',
                       'added': 0, 'updated': 0}
                service.import_candidate(job, candidate)
                with server.connect() as db:
                    lead = server.get_lead(db, candidate['lead_id'])
                    self.assertEqual(len(lead['visual_references']), 12)
                    lead['visual'] = {'assets': [], 'selection': {'logo': '', 'cover': '', 'gallery': []}}
                    lead['content_version'] = 3
                    lead['approval'] = {'content_version': 3}
                    server.store_lead(db, lead)
                service.import_candidate(job, candidate)
                with server.connect() as db:
                    updated = server.get_lead(db, candidate['lead_id'])
                self.assertEqual(len(updated['visual_references']), 12)
                self.assertEqual(len({item['url'] for item in updated['visual_references']}), 12)
                self.assertEqual(updated['visual'], lead['visual'])
                self.assertEqual(updated['content_version'], 3)
                self.assertEqual(updated['approval'], lead['approval'])
                self.assertTrue(all(item['url'].startswith('https://') for item in updated['visual_references']))
            finally:
                server.DB_PATH = original_db


if __name__ == '__main__':
    unittest.main()
