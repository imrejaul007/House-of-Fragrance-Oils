"""Malformed request and bounded concurrent-read regression coverage."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from werkzeug.datastructures import MultiDict
from app import app


class RequestBoundaries(unittest.TestCase):
    def test_csrf_rejects_malformed_and_duplicate_forms_without_mutation(self):
        client=app.test_client()
        with client.session_transaction() as session:
            session['ops_csrf']='fixture-token'
            session['metrics_choice']='no'
        for tokens in ([], [''], ['wrong'], ['é'], ['\x00'], ['z'*129],
                       ['fixture-token','wrong'], ['fixture-token','fixture-token']):
            with self.subTest(tokens=tokens):
                data=MultiDict([('choice','yes')]+[('csrf',token) for token in tokens])
                response=client.post('/cookies/',data=data,base_url='https://localhost')
                self.assertEqual(response.status_code,400)
                self.assertEqual(response.headers['Cache-Control'],'no-store')
                with client.session_transaction() as session:
                    self.assertEqual(session['metrics_choice'],'no')
        response=client.post('/cookies/',data={'choice':'yes','csrf':'fixture-token'},
                             base_url='https://localhost')
        self.assertEqual(response.status_code,303)
        with client.session_transaction() as session:
            self.assertEqual(session['metrics_choice'],'yes')

    def test_contact_rejects_ambiguous_enquiry_tokens_before_processing(self):
        client=app.test_client()
        with client.session_transaction() as session:
            session['enquiry_tokens']=['enquiry-fixture']
        for tokens in ([], ['é'], ['z'*129], ['enquiry-fixture','wrong'],
                       ['enquiry-fixture','enquiry-fixture']):
            with self.subTest(tokens=tokens):
                response=client.post('/contact/',
                    data=MultiDict([('csrf',token) for token in tokens]),
                    base_url='https://localhost')
                self.assertEqual(response.status_code,400)
                self.assertEqual(response.headers['Cache-Control'],'no-store')
                with client.session_transaction() as session:
                    self.assertEqual(session['enquiry_tokens'],['enquiry-fixture'])

    def test_stale_csrf_session_value_fails_closed(self):
        for token in (None,42,'é','z'*129):
            client=app.test_client()
            with client.session_transaction() as session:
                session['ops_csrf']=token
            response=client.post('/cookies/',data={'choice':'yes','csrf':'fixture-token'},
                                 base_url='https://localhost')
            self.assertEqual(response.status_code,400)


@unittest.skipUnless(os.getenv('RUN_DB_TESTS')=='1' and
                     os.getenv('PGDATABASE','').endswith('_test'),'disposable DB only')
class ConcurrentReads(unittest.TestCase):
    def test_bounded_concurrent_storefront_reads(self):
        from manage import migrate
        migrate()
        paths=('/healthz','/shop/','/documents/','/faq/','/research/',
               '/api/discovery/v1/faq?limit=10')
        def load(path):
            # A fresh client for each request avoids sharing session state.
            with app.test_client() as client:
                response=client.get(path,base_url='https://localhost')
                return (path,response.status_code,response.headers.get('X-Robots-Tag',''),
                        len(response.data),
                        response.json if path in (paths[0],paths[-1]) else None)
        with patch.dict(os.environ,PUBLIC_SITE='0',AGGREGATE_METRICS='0'):
            with ThreadPoolExecutor(max_workers=3) as workers:
                rows=list(workers.map(load,paths*2,timeout=60))
        self.assertEqual(len(rows),12)
        for path,status,robots,size,data in rows:
            with self.subTest(path=path):
                self.assertEqual(status,200)
                self.assertIn('noindex',robots)
                self.assertGreater(size,0)
                self.assertLess(size,2*1024*1024)
                if path==paths[0]:
                    self.assertTrue(data['ready'])
                if path==paths[-1]:
                    self.assertLessEqual(len(data['items']),10)
