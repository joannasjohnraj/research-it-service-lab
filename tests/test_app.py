"""Integration checks against a real HTTP server and a temporary SQLite database."""
from contextlib import closing
import importlib.util
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

spec = importlib.util.spec_from_file_location('tracker', Path(__file__).parents[1] / 'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        app.DB_PATH = Path(self.temp.name) / 'tracker.sqlite3'
        app.initialize()
        self.server = app.ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def get(self, path='/'):
        with urlopen(self.base + path, timeout=5) as response:
            return response.status, response.read().decode()

    def post(self, path, values):
        request = Request(self.base + path, data=urlencode(values).encode())
        with urlopen(request, timeout=5) as response:
            return response.read().decode()

    def sample(self):
        return dict(csrf=app.CSRF_TOKEN, title='<script>alert(1)</script>', requester='Demo researcher',
                    category='Storage access', priority='High', description='Need 10 GB for sample research data.')

    def test_request_lifecycle_filter_and_persistence(self):
        page = self.post('/requests', self.sample())
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', page)
        self.assertNotIn('<script>alert(1)</script>', page)
        self.post('/requests/1/status', dict(csrf=app.CSRF_TOKEN, status='Resolved'))
        self.assertIn('REQ-0001', self.get('/?status=Resolved')[1])
        self.assertNotIn('REQ-0001', self.get('/?status=Open')[1])
        app.initialize()  # A new application startup must not reset stored requests.
        with app.connect() as db:
            self.assertEqual(db.execute('SELECT status FROM requests').fetchone()[0], 'Resolved')

    def test_validation_and_csrf(self):
        for changed, expected in [({'csrf': 'wrong'}, 403), ({'title': ' '}, 400),
                                  ({'category': 'Invalid'}, 400), ({'description': 'x' * 2001}, 400)]:
            values = self.sample()
            values.update(changed)
            with self.assertRaises(HTTPError) as error:
                self.post('/requests', values)
            self.assertEqual(error.exception.code, expected)
            error.exception.close()
        with self.assertRaises(HTTPError) as error:
            self.post('/requests/999/status', dict(csrf=app.CSRF_TOKEN, status='Resolved'))
        self.assertEqual(error.exception.code, 400)
        error.exception.close()

    def test_database_backup_and_restore(self):
        self.post('/requests', self.sample())
        target = Path(self.temp.name) / 'backup.sqlite3'
        app.backup(target)
        with self.assertRaises(ValueError):
            app.backup(target)
        with app.connect() as db:
            db.execute('DELETE FROM requests')
        with closing(sqlite3.connect(target)) as source, app.connect() as destination:
            source.backup(destination)
        self.assertIn('REQ-0001', self.get()[1])
        with app.connect() as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_release_identity(self):
        status, response = self.get('/version')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(response), {'version': app.APP_VERSION})
        self.assertIn('Release ' + app.e(app.APP_VERSION), self.get()[1])

    def test_health_endpoints_and_database_failure(self):
        self.assertEqual(self.get('/healthz')[0], 200)
        self.assertEqual(self.get('/readyz')[0], 200)
        with app.connect() as db:
            db.execute('DROP TABLE requests')
        self.assertEqual(self.get('/healthz')[0], 200)
        with self.assertRaises(HTTPError) as error:
            self.get('/readyz')
        self.assertEqual(error.exception.code, 503)
        error.exception.close()


if __name__ == '__main__':
    unittest.main()
