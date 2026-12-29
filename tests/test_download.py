"""Offline tests, no network needed. Run from the project root: python -m unittest discover tests"""
import http.server
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import requests

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, ROOT)

from geodl.core import http as geodl_http
from geodl.core.http import DownloadError, download_file, download_files, download_many, paths_or_raise

BODY = b'0123456789' * 20000


class Server(http.server.ThreadingHTTPServer):
    """Answers each path with the next step of its script; the last step repeats"""
    daemon_threads = True

    def __init__(self, scripts):
        super().__init__(('127.0.0.1', 0), Handler)
        self.scripts = scripts
        self.requests = []
        self.active = self.max_active = 0
        self.lock = threading.Lock()

    def handle_error(self, request, client_address):
        pass  # clients that time out are expected


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        server, path = self.server, self.path.split('?')[0]
        with server.lock:
            server.requests.append(path)
            script = server.scripts.get(path, ['ok'])
            step = script.pop(0) if len(script) > 1 else script[0]
            server.active += 1
            server.max_active = max(server.max_active, server.active)
        try:
            self.answer(step)
        finally:
            with server.lock:
                server.active -= 1

    def answer(self, step):
        if step == 'hang':
            time.sleep(1)
        if step == 'slow':
            time.sleep(0.1)
        status = step if isinstance(step, int) else 200
        body = BODY if status == 200 else b'reason: area too large'
        self.send_response(status)
        self.send_header('Content-Length', str(len(body)))
        if status == 429:
            self.send_header('Retry-After', '7')
        self.end_headers()
        self.wfile.write(body[:len(body) // 2] if step == 'cut' else body)

    def log_message(self, *args):
        pass


class DownloadTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.path = os.path.join(self.tmp, 'new dir', 'file.tif')
        # record the waits between retries instead of sleeping
        self.waits = []
        sleep = mock.patch.object(geodl_http, 'time', mock.Mock(sleep=self.waits.append))
        sleep.start()
        self.addCleanup(sleep.stop)
        env = mock.patch.dict(os.environ, {'NO_PROXY': '127.0.0.1', 'no_proxy': '127.0.0.1'})
        env.start()
        self.addCleanup(env.stop)

    def serve(self, **scripts):
        self.server = Server({'/' + name: script for name, script in scripts.items()})
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        return f'http://127.0.0.1:{self.server.server_port}'

    def assert_complete(self, path):
        with open(path, 'rb') as f:
            self.assertEqual(f.read(), BODY)

    def files(self):
        return sorted(name for _, _, names in os.walk(self.tmp) for name in names)


class DownloadFileTest(DownloadTestCase):
    def test_success_creates_directory_and_leaves_no_part_file(self):
        self.assertEqual(download_file(self.serve() + '/a', self.path), self.path)
        self.assert_complete(self.path)
        self.assertEqual(self.files(), ['file.tif'])

    def test_temporary_problems_are_retried(self):
        download_file(self.serve(a=[503, 'cut', 'ok']) + '/a', self.path)
        self.assert_complete(self.path)
        self.assertEqual(self.waits, [1, 2])

    def test_timeout_is_retried(self):
        download_file(self.serve(a=['hang', 'ok']) + '/a', self.path, timeout=0.3)
        self.assert_complete(self.path)
        self.assertEqual(len(self.server.requests), 2)

    def test_retry_after_header_is_respected(self):
        download_file(self.serve(a=[429, 'ok']) + '/a', self.path)
        self.assertEqual(self.waits, [7])

    def test_truncated_download_never_looks_complete(self):
        with self.assertRaises(DownloadError):
            download_file(self.serve(a=['cut']) + '/a', self.path, retries=2)
        self.assertEqual(len(self.server.requests), 3)
        self.assertEqual(self.files(), [])

    def test_permanent_error_is_not_retried(self):
        with self.assertRaises(DownloadError) as caught:
            download_file(self.serve(a=[400]) + '/a', self.path)
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual(caught.exception.status_code, 400)
        self.assertIn('area too large', str(caught.exception))
        self.assertEqual(self.files(), [])

    def test_existing_file_is_kept(self):
        url = self.serve() + '/a'
        download_file(url, self.path)
        download_file(url, self.path)
        self.assertEqual(len(self.server.requests), 1)

    def test_interruption_leaves_no_files(self):
        with mock.patch.object(requests.Response, 'iter_content', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                download_file(self.serve() + '/a', self.path)
        self.assertEqual(self.files(), [])

    def test_final_name_appears_only_when_complete(self):
        # matters if the process is killed, when no cleanup code runs
        names = []

        def chunks(response, chunk_size):
            yield BODY[:10]
            names.extend(self.files())
            yield BODY[10:]

        with mock.patch.object(requests.Response, 'iter_content', chunks):
            download_file(self.serve() + '/a', self.path)
        self.assertEqual(names, ['file.tif.part'])
        self.assert_complete(self.path)

    def test_short_body_is_detected_without_help_from_urllib3(self):
        # urllib3 1.x ends the stream silently when the connection closes too early
        with mock.patch.object(requests.Response, 'iter_content', lambda response, chunk_size: iter([BODY[:10]])):
            with self.assertRaises(DownloadError):
                download_file(self.serve() + '/a', self.path, retries=0)
        self.assertEqual(self.files(), [])

    def test_api_key_is_not_shown_in_errors(self):
        base = self.serve(a=[401])
        for url in (base + '/a?x=1&API_Key=SECRET', 'http://127.0.0.1:1/a?x=1&API_Key=SECRET'):
            with self.assertRaises(DownloadError) as caught:
                download_file(url, self.path, retries=0)
            self.assertNotIn('SECRET', str(caught.exception))
            result, = download_many([(url, self.path)], retries=0)
            self.assertNotIn('SECRET', repr(result))


class DownloadManyTest(DownloadTestCase):
    def test_one_failure_does_not_stop_the_others(self):
        base = self.serve(b=[404])
        results = download_files([f'{base}/{name}' for name in 'abc'], self.tmp)
        self.assertEqual([r.error.status_code if r.error else None for r in results], [None, 404, None])
        self.assertEqual(self.files(), ['a', 'c'])

    def test_paths_or_raise(self):
        base = self.serve(b=[404])
        results = download_files([base + '/a', base + '/b'], self.tmp)
        self.assertEqual(paths_or_raise(results[:1]), [os.path.join(self.tmp, 'a')])
        with self.assertRaisesRegex(DownloadError, '1 of 2 files failed'):
            paths_or_raise(results)

    def test_same_file_is_downloaded_once(self):
        base = self.serve()
        self.assertEqual(len(download_files([base + '/a'] * 3, self.tmp)), 1)
        self.assertEqual(self.server.requests, ['/a'])

    def test_downloads_run_in_parallel_up_to_max_workers(self):
        names = 'abcdefgh'
        base = self.serve(**{name: ['slow'] for name in names})
        download_files([f'{base}/{name}' for name in names], self.tmp, max_workers=4)
        self.assertGreater(self.server.max_active, 1)
        self.assertLessEqual(self.server.max_active, 4)


if __name__ == '__main__':
    unittest.main()
