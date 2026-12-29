"""Offline tests, no network needed. Run from the project root: python -m unittest discover tests"""
import glob
import io
import json
import os
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

import requests

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, ROOT)

from geodl.core.http import DownloadError

try:
    from geodl.sources import google_svi, google_tiles
except ImportError as e:
    raise unittest.SkipTest(f'google_svi or google_tiles is not installed: {e}')

IMAGE = b'\xff\xd8\xff tile'


def make_response(status, content):
    response = requests.Response()
    response.status_code = status
    response.raw = io.BytesIO(content)
    return response


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name


class GoogleTilesTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.downloader = google_tiles.Google_Map_downloader(output_dir=self.tmp)

    def mock_get(self, **kwargs):
        return mock.patch.object(requests.Session, 'get', **kwargs)

    def saved_tiles(self, output_dir):
        return glob.glob(os.path.join(output_dir, '5', '*', '*.png'))

    def test_no_tile_is_lost_when_workers_create_the_same_directory(self):
        real_exists = os.path.exists

        def slow_exists(path):
            # widen the gap between "does it exist" and "create it"
            result = real_exists(path)
            time.sleep(0.01)
            return result

        with self.mock_get(side_effect=lambda *a, **k: make_response(200, IMAGE)), \
                mock.patch('os.path.exists', slow_exists):
            failed = self.downloader.get_tiles(0, 0, 3, 7, 5, max_workers=8)
        self.assertEqual(len(self.saved_tiles(self.tmp)), 32)
        self.assertEqual(failed, 0)

    def test_error_page_is_not_saved(self):
        with self.mock_get(side_effect=lambda *a, **k: make_response(403, b'<html>')):
            failed = self.downloader.get_tiles(0, 0, 1, 1, 5)
        self.assertEqual(self.saved_tiles(self.tmp), [])
        self.assertEqual(failed, 4)

    def test_progress_only_counts_finished_tiles(self):
        bar = mock.MagicMock(count=0)
        bar.__enter__.return_value = bar
        bar.update.side_effect = lambda n: setattr(bar, 'count', bar.count + n)
        seen = []

        def get(*args, **kwargs):
            time.sleep(0.02)
            seen.append(bar.count)
            return make_response(200, IMAGE)

        with self.mock_get(side_effect=get), mock.patch('geodl.core.http.tqdm', return_value=bar):
            self.downloader.get_tiles(0, 0, 1, 3, 5, max_workers=2)
        self.assertLess(max(seen), 8)
        self.assertEqual(bar.count, 8)

    def test_rerun_fetches_only_missing_or_broken_tiles(self):
        with self.mock_get(side_effect=lambda *a, **k: make_response(200, IMAGE)) as get:
            self.downloader.get_tiles(0, 0, 1, 1, 5)
            os.remove(os.path.join(self.tmp, '5', '0', '0.png'))
            with open(os.path.join(self.tmp, '5', '1', '1.png'), 'wb') as f:
                f.write(b'<html>error page saved by an older version')
            get.reset_mock()
            self.assertEqual(self.downloader.get_tiles(0, 0, 1, 1, 5), 0)
        self.assertEqual(get.call_count, 2)

    def test_incomplete_area_is_not_merged(self):
        with self.mock_get(side_effect=lambda *a, **k: make_response(404, b'')), \
                mock.patch.object(self.downloader, '_merge_projection_tiles') as merge:
            with self.assertRaises(DownloadError):
                self.downloader.download_google_satellite(14.35, 50.1, 14.6, 50, zoom=8)
        merge.assert_not_called()


class StreetViewTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.downloader = google_svi.Google_SVI_downloader()

    def test_missing_panorama_is_skipped(self):
        with mock.patch.object(google_svi.streetview, 'download_panorama') as download:
            self.downloader.download_panorama(None, self.tmp)
        download.assert_not_called()

    def test_output_directory_is_created(self):
        path = os.path.join(self.tmp, 'panoramas')
        with mock.patch.object(google_svi.streetview, 'download_panorama'):
            self.downloader.download_panorama(types.SimpleNamespace(id='abc'), path)
        self.assertTrue(os.path.isdir(path))

    def test_batch_accepts_panorama_without_address(self):
        pano = types.SimpleNamespace(id='abc', lat=1, lon=2, heading=0, yaw=0, pitch=0, date=None, address=None)
        with mock.patch.object(google_svi.streetview, 'find_panorama', return_value=pano), \
                mock.patch('pandas.DataFrame.to_csv'):
            self.assertEqual(self.downloader.find_panorama_batch([2], [1]), [pano])


    def test_download_near_points(self):
        pano = types.SimpleNamespace(id='abc', lat=1, lon=2, heading=0, yaw=0, pitch=0, date=None, address=None)
        found = {(1, 2): pano, (1.1, 2.1): pano, (5, 5): None}
        with mock.patch.object(google_svi.streetview, 'find_panorama', side_effect=lambda lat, lon: found[lat, lon]), \
                mock.patch.object(google_svi.streetview, 'download_panorama') as download:
            paths = google_svi.download([(2, 1), (2.1, 1.1), (5, 5)], self.tmp)
        self.assertEqual(paths, [os.path.join(self.tmp, name) for name in ('panos_metadata.csv', 'abc.jpg')])
        self.assertEqual(download.call_count, 1)
        with open(paths[0]) as f:
            self.assertEqual(len(f.readlines()), 4)


class GLCNotebookTest(TempDirTestCase):
    def run_download_cell(self, get):
        with open(os.path.join(ROOT, 'examples', 'downloaad-GLC_FCS30.ipynb'), encoding='utf-8') as f:
            cell = ''.join(json.load(f)['cells'][3]['source'])
        previous = os.getcwd()
        os.chdir(self.tmp)
        try:
            exec(cell, {'os': os, 'tqdm': types.SimpleNamespace(tqdm=iter), 'username': 'user',
                        'files': [{'id': 1, 'filename': 'a.zip'}], 'requests': types.SimpleNamespace(get=get)})
        finally:
            os.chdir(previous)

    def fake_get(self, chunks):
        response = mock.MagicMock()
        response.__enter__.return_value.iter_content = lambda chunk_size: chunks()
        return mock.Mock(return_value=response)

    def test_finished_file_is_skipped_on_second_run(self):
        get = self.fake_get(lambda: iter([b'data']))
        self.run_download_cell(get)
        self.run_download_cell(get)
        self.assertEqual(get.call_count, 1)

    def test_interrupted_file_is_downloaded_again(self):
        def interrupted():
            yield b'da'
            raise ConnectionError

        with self.assertRaises(ConnectionError):
            self.run_download_cell(self.fake_get(interrupted))
        self.run_download_cell(self.fake_get(lambda: iter([b'data'])))
        with open(os.path.join(self.tmp, 'data', 'a.zip'), 'rb') as f:
            self.assertEqual(f.read(), b'data')


if __name__ == '__main__':
    unittest.main()
