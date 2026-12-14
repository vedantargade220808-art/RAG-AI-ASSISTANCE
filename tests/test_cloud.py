import importlib
from contextlib import closing
import json
import os
import sqlite3
import subprocess
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'library'))
import cloudflare_ai as ai
import cloud_quota as quotas
import cloud_retrieval as search


class SQLiteQuota(quotas.DailyQuota):
    """Execute the exact D1 SQL locally with SQLite, retaining the same state across instances."""
    def __init__(self, path):
        super().__init__()
        self.path = path

    def query(self, sql, params=()):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute(sql, tuple(str(value) for value in params))]


class CloudPipelineTests(unittest.TestCase):
    def test_snapshot_metadata_and_retrieval(self):
        status = search.index_status()
        self.assertEqual((status['lectureCount'], status['passageCount']), (2000, 62541))
        lectures, _, _ = search.snapshot()
        lecture = lectures[0]
        path = search.PUBLIC / 'lectures' / lecture['lecture_id']
        vector = np.fromfile(path.with_suffix('.i8'), dtype=np.int8).reshape(-1, 1024)[10]
        hits, _, videos = search.retrieve('machine learning', vector, subject=lecture['subject'], with_videos=True)
        self.assertEqual(len(hits), 5)
        self.assertTrue(all(row['url'] and row['time'] and row['source_license'] and row['chunk_id'] for row in hits))
        self.assertIn(lecture['lecture_id'], {row['lecture_id'] for row in hits})
        with self.assertRaises(ValueError): search.retrieve('bad', [1,2,3])

    def test_quota_persists_and_limits_both(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(quotas, 'SECRET', 'x'*40), patch.object(quotas, 'GLOBAL_LIMIT', 3), patch.object(quotas, 'USER_LIMIT', 2):
            path = Path(tmp) / 'quota.sqlite3'
            quota = SQLiteQuota(path)
            self.assertTrue(quota.reserve('192.0.2.1')[0])
            self.assertTrue(quota.reserve('192.0.2.1')[0])
            quota = SQLiteQuota(path)
            self.assertFalse(quota.reserve('192.0.2.1')[0])
            self.assertTrue(quota.reserve('192.0.2.2')[0])
            self.assertFalse(quota.reserve('192.0.2.3')[0])
            self.assertEqual(quota.usage('192.0.2.2')['remainingGlobal'], 0)
            with closing(sqlite3.connect(path)) as connection, connection:
                data = connection.execute('select clients from vedantix_daily').fetchone()[0]
                self.assertNotIn('192.0.2.', data)

    def test_provider_rest_shapes_and_errors(self):
        client_type = httpx.Client
        def response(request):
            self.assertEqual(request.headers['Authorization'], 'Bearer test-only')
            body = json.loads(request.content)
            if request.url.path.endswith('/embeddings'):
                self.assertEqual(body['model'], ai.EMBED_MODEL)
                return httpx.Response(200, json={'data':[{'embedding':[1.0]*1024}]})
            self.assertEqual(body['max_completion_tokens'], ai.MAX_OUTPUT_TOKENS)
            if ai.MODEL == '@cf/google/gemma-4-26b-a4b-it':
                self.assertEqual(body['chat_template_kwargs'], {'enable_thinking': False})
            return httpx.Response(200, headers={'content-type':'text/event-stream'}, text='data: {"choices":[{"delta":{"content":"Evidence [1]."},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
        with patch.object(ai, 'ACCOUNT_ID', 'test-account'), patch.object(ai, 'TOKEN', 'test-only'), patch.object(ai.httpx, 'Client', lambda **kwargs: client_type(transport=httpx.MockTransport(response), **kwargs)):
            self.assertEqual(len(ai.embed('question')), 1024)
            self.assertEqual(''.join(ai.stream_generate('question', [])), 'Evidence [1].')
        with self.assertRaises(ai.CloudQuotaExceeded): ai.check(httpx.Response(429))
        with self.assertRaises(ai.CloudUnavailable): ai.check(httpx.Response(500))

    def test_render_uses_ingress_address_for_quota(self):
        import website.app as server
        with patch.object(server, 'TRUST_PROXY', True), patch.dict(os.environ, {'RENDER': 'true'}):
            with server.app.test_request_context(headers={'True-Client-Ip': '192.0.2.10'}, environ_base={'REMOTE_ADDR': '10.0.0.1'}):
                self.assertEqual(server.client_address(), '192.0.2.10')
            with server.app.test_request_context(headers={'True-Client-Ip': 'invalid, 192.0.2.10'}, environ_base={'REMOTE_ADDR': '10.0.0.1'}):
                self.assertEqual(server.client_address(), '10.0.0.1')
        with patch.object(server, 'TRUST_PROXY', False), server.app.test_request_context(headers={'True-Client-Ip': '192.0.2.10'}, environ_base={'REMOTE_ADDR': '10.0.0.1'}):
            self.assertEqual(server.client_address(), '10.0.0.1')

    def test_mock_cloud_end_to_end_and_restart(self):
        import website.app as server
        lectures, _, _ = search.snapshot()
        vector = np.fromfile(search.PUBLIC / 'lectures' / (lectures[0]['lecture_id'] + '.i8'), dtype=np.int8).reshape(-1, 1024)[10].tolist()
        with tempfile.TemporaryDirectory() as tmp, patch.object(quotas, 'SECRET', 'y'*40), patch.object(quotas, 'GLOBAL_LIMIT', 2), patch.object(quotas, 'USER_LIMIT', 1), patch.object(server, 'EMBEDDINGS_VERIFIED', True), patch.object(ai, 'ready', return_value=True), patch.object(ai, 'available_models', return_value={ai.EMBED_MODEL, ai.MODEL}), patch.object(quotas, 'configured', return_value=True), patch.object(ai, 'embed', return_value=vector), patch.object(server, 'stream_generate', return_value=(value for value in ['Verified fixture [1].'])):
            server.health_cache = (0, None)
            server.limiter = server.RateLimiter()
            with patch.object(quotas, 'quota', SQLiteQuota(Path(tmp) / 'quota.sqlite3')):
                client = server.app.test_client()
                self.assertTrue(client.get('/api/health').json['ready'])
                result = client.post('/api/chat', json={'q':'machine learning','subject':lectures[0]['subject']}, headers={'Accept':'application/x-ndjson'}, environ_base={'REMOTE_ADDR':'192.0.2.10'})
                frames = [json.loads(line) for line in result.data.splitlines()]
                self.assertEqual(frames[-1]['type'], 'result')
                self.assertEqual(len(frames[-1]['sources']), 5)
                self.assertEqual(frames[-1]['answer'], 'Verified fixture [1].')
                self.assertEqual(client.post('/api/chat', json={'q':'another question'}, environ_base={'REMOTE_ADDR':'192.0.2.10'}).status_code,429)
            with patch.object(quotas, 'quota', SQLiteQuota(Path(tmp) / 'quota.sqlite3')):
                self.assertEqual(client.post('/api/chat', json={'q':'restart'}, environ_base={'REMOTE_ADDR':'192.0.2.10'}).status_code,429)
                self.assertEqual(client.get('/.env').status_code,404)
                self.assertEqual(client.get('/library/cloudflare_ai.py').status_code,404)
            server.health_cache = (0, None)
            server.clear_usage_cache()

    @unittest.skipUnless(importlib.util.find_spec('chromadb'), 'Local Chroma dependencies are optional in cloud-only environments')
    def test_local_requests_have_no_daily_or_minute_cap(self):
        script = """from website import app as server
server.retrieve = lambda *a, **kw: ([], 0, [])
def generate(*a, **kw):
    yield 'local answer'
server.stream_generate = generate
client = server.app.test_client()
assert client.get('/api/usage').json == {'enabled':False}
for _ in range(12):
    answer = client.post('/api/chat', json={'q':'local question'})
    assert answer.status_code == 200, answer.json
"""
        subprocess.run([sys.executable, '-c', script], cwd=ROOT, env={**os.environ,'VEDANTIX_MODE':'local'}, check=True, timeout=45)

    def test_input_budget(self):
        sources = [{'title':'source','time':'1:00','text':'अ'*3000} for _ in range(5)]
        history = [{'role':'user','content':'x'*10000} for _ in range(6)]
        messages = ai.messages_for('test', sources, history)
        self.assertLessEqual(sum(len(m['content'].encode()) for m in messages), ai.MAX_INPUT_BYTES)
        self.assertLessEqual(ai.reservation_cost() * min(100, ai.DAILY_NEURONS//ai.reservation_cost()), ai.DAILY_NEURONS)

    def test_cloud_app_no_local_model_import(self):
        with patch.dict(os.environ, {'VEDANTIX_MODE':'cloud'}):
            import vedantix_config
            importlib.reload(vedantix_config)
            import website.app as server
            client = server.app.test_client()
            self.assertEqual(client.get('/healthz').status_code, 200)
            self.assertEqual(client.get('/api/health').json['mode'], 'cloud')
            self.assertEqual(client.post('/api/chat', json={'q':'test'}).status_code, 503)
            self.assertFalse('chromadb' in sys.modules)
            self.assertEqual(client.post('/api/chat', json={'q':''}).status_code, 400)
            self.assertEqual(client.get('/sitemap.xml').status_code,404)
            with patch.dict(os.environ, {'RENDER_EXTERNAL_URL':'https://test.example'}):
                self.assertIn(b'https://test.example/assistant.html', client.get('/sitemap.xml').data)
                self.assertIn(b'https://test.example/sitemap.xml', client.get('/robots.txt').data)


if __name__ == '__main__': unittest.main()
