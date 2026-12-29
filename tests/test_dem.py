"""Offline tests, no network needed. Run from the project root: python -m unittest discover tests"""
import base64
import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [ROOT, os.path.join(ROOT, 'DEM_downloader')]

import demo
from geodl.core.http import DownloadError
from geodl.sources.copernicus import CopernicusDEMDownloader
from geodl.sources.fabdem import FABDEMDownloader
from geodl.sources.gem15 import GEM15Downloader
from geodl.sources.opentopography import OpenTopographyDownloader


class CopernicusTilesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.downloader = CopernicusDEMDownloader(output_dir=tmp.name)

    def requested_tiles(self, method, *args):
        with mock.patch('geodl.core.http.download_file') as download_file:
            getattr(self.downloader, method)(*args)
        return sorted(call.args[0].split('_COG_10_')[1].split('_DEM')[0] for call in download_file.call_args_list)

    def test_urls(self):
        name = 'Copernicus_DSM_COG_10_S05_00_E015_00_DEM'
        self.assertEqual(self.downloader.tile_url(15, -5),
                         f'https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif')
        self.downloader.resolution = 90
        name = 'Copernicus_DSM_COG_30_N05_00_W105_00_DEM'
        self.assertEqual(self.downloader.tile_url(-105, 5),
                         f'https://copernicus-dem-90m.s3.amazonaws.com/{name}/{name}.tif')

    def test_sea_tiles_are_not_failures(self):
        def download_file(url, path, **kwargs):
            if 'E014' in url:
                raise DownloadError('not found', 404)
            if 'E015' in url:
                raise DownloadError('server error', 500)

        with mock.patch('geodl.core.http.download_file', download_file):
            results = self.downloader.download_extent(14, 17, 50, 51)
        self.assertEqual([r.error.status_code if r.error else None for r in results], [500, None])

    def test_southern_hemisphere(self):
        self.assertEqual(self.requested_tiles('download_extent', 15.7, 16.3, -4.2, -3.5),
                         ['S04_00_E015_00', 'S04_00_E016_00', 'S05_00_E015_00', 'S05_00_E016_00'])

    def test_western_hemisphere(self):
        self.assertEqual(self.requested_tiles('download_extent', -105.234, -105.223, 40.234, 40.24),
                         ['N40_00_W106_00'])

    def test_extent_crossing_equator_and_prime_meridian(self):
        self.assertEqual(self.requested_tiles('download_extent', -0.5, 0.5, -0.5, 0.5),
                         ['N00_00_E000_00', 'N00_00_W001_00', 'S01_00_E000_00', 'S01_00_W001_00'])

    def test_whole_degree_edges_do_not_add_neighbours(self):
        self.assertEqual(self.requested_tiles('download_extent', 14, 15, 50, 51), ['N50_00_E014_00'])

    def test_zero_size_extent(self):
        self.assertEqual(self.requested_tiles('download_extent', 14, 14, 50, 50), ['N50_00_E014_00'])

    def test_reversed_extent_is_rejected(self):
        with self.assertRaises(ValueError):
            self.downloader.tiles_for_extent(16, 15, 0, 1)

    def test_single_point(self):
        self.assertEqual(self.requested_tiles('download_tile', -0.5, -4.2), ['S05_00_W001_00'])


class FABDEMTest(unittest.TestCase):
    def test_each_zip_is_downloaded_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            downloader = FABDEMDownloader(output_dir=tmp)
            with mock.patch('geodl.core.http.download_file') as download_file:
                downloader.download_fabdem(-4.2, -3.5, 15.7, 16.3)
                downloader.download_fabdem(-4.2, -3.5, 19.5, 20.5)
        names = [os.path.basename(call.args[1]) for call in download_file.call_args_list]
        first = 'S10E010-N00E020_FABDEM_V1-2.zip'
        self.assertEqual(names[0], first)
        self.assertCountEqual(names[1:], [first, 'S10E020-N00E030_FABDEM_V1-2.zip'])


class OpenTopographyTest(unittest.TestCase):
    BBOX = (50, 50.1, 14.35, 14.6)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        patcher = mock.patch('geodl.core.http.download_file')
        self.download_file = patcher.start()
        self.addCleanup(patcher.stop)

    def requests(self):
        return [(parse_qs(urlsplit(call.args[0]).query), os.path.basename(call.args[1]))
                for call in self.download_file.call_args_list]

    def test_global_request(self):
        downloader = OpenTopographyDownloader(api_key='key', output_dir=self.tmp)
        downloader.download_global_DEM(*self.BBOX, format='AAIGrid', datasetName='SRTMGL1')
        (query, filename), = self.requests()
        self.assertEqual(query, {'demtype': ['SRTMGL1'], 'south': ['50'], 'north': ['50.1'], 'west': ['14.35'],
                                 'east': ['14.6'], 'outputFormat': ['AAIGrid'], 'API_Key': ['key']})
        self.assertEqual(filename, 'SRTMGL1_50_50.1_14.35_14.6.asc')

    def test_usgs_batch(self):
        downloader = OpenTopographyDownloader(dem_type='usgsdem', output_dir=self.tmp)
        results = downloader.download_usgs_DEMs(*self.BBOX)
        self.assertEqual([query['datasetName'][0] for query, _ in self.requests()], ['USGS30m', 'USGS10m', 'USGS1m'])
        self.assertEqual(len(results), 3)

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            OpenTopographyDownloader(dem_type='other', output_dir=self.tmp)
        downloader = OpenTopographyDownloader(output_dir=self.tmp)
        with self.assertRaises(ValueError):
            downloader.download_global_dem(*self.BBOX, dataset_name='USGS10m')
        with self.assertRaises(ValueError):
            downloader.download_global_dem(*self.BBOX, output_format='PNG')
        self.download_file.assert_not_called()


class GEM15DemoTest(unittest.TestCase):
    def test_bundled_task_runs_and_reports_success(self):
        with mock.patch('sys.argv', ['demo.py', '--task', 'kinshasa_gem15']):
            args = demo.resolve_args(demo.parse_args())
        with mock.patch.object(demo, 'GEM15Downloader') as downloader:
            self.assertTrue(demo.run_demo(args))
        call = downloader.return_value.download_gem15.call_args
        self.assertEqual(call.args, (-4.2, -3.5, 15.7, 16.3))
        self.assertTrue(call.kwargs['clip'])
        self.assertEqual(downloader.call_args.kwargs['version'], '1.1')

    def test_version_option(self):
        with mock.patch('sys.argv', ['demo.py', '--task', 'kinshasa_gem15', '--version', '2.0.0']):
            args = demo.resolve_args(demo.parse_args())
        with mock.patch.object(demo, 'GEM15Downloader') as downloader:
            demo.run_demo(args)
        self.assertEqual(downloader.call_args.kwargs['version'], '2.0.0')


class GEM15Version2Test(unittest.TestCase):
    """v2.0.0 has no STAC catalog, tiles are found by listing the bucket"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.downloader = GEM15Downloader(output_dir=self.tmp, version='2.0.0')

    @staticmethod
    def entry(cell, name):
        return {'name': f'gem-15_v2.0.0/m10_m10/{cell}/{name}', 'size': '3', 'md5Hash': 'abc'}

    def test_search_reads_all_pages_and_keeps_matching_cells(self):
        first = [self.entry(cell, f'{product}/zall/{name}') for cell in ('wm2sm5', 'wm3sm5')
                 for product in ('dsm', 'dtm') for name in ('manifest.json', 'mosaic.tif')]
        second = [self.entry('wm1sm5', 'manifest_gem-15.json')] + [
            self.entry('wm1sm5', f'{product}/zall/mosaic.tif') for product in ('dsm', 'dtm')]
        pages = {None: {'items': first, 'nextPageToken': 'next'}, 'next': {'items': second}}
        with mock.patch.object(self.downloader, '_get_json', lambda url, params: pages[params['pageToken']]):
            items = self.downloader.search(-4.5, -4.2, -1.5, -0.5)
        self.assertEqual([(item['properties']['gem:cell_id'], item['bbox']) for item in items],
                         [('wm2sm5', [-2, -5, -1, -4]), ('wm1sm5', [-1, -5, 0, -4])])
        dsm = items[0]['assets']['dsm']
        self.assertEqual(dsm['href'], 'https://storage.googleapis.com/climate-and-sustainability/'
                                      'gem-15_v2.0.0/m10_m10/wm2sm5/dsm/zall/mosaic.tif')
        self.assertEqual((dsm['file:size'], len(dsm['raster:bands'])), (3, 5))

    def test_area_without_tiles(self):
        with mock.patch.object(self.downloader, '_get_json', return_value={}):
            self.assertEqual(self.downloader.download_gem15(39.8, 40, 116.3, 116.5), [])

    def test_partial_file_of_another_release_is_discarded(self):
        content = b'new content'
        asset = {'href': 'url', 'file:size': len(content),
                 'md5': base64.b64encode(hashlib.md5(content).digest()).decode()}
        path = os.path.join(self.tmp, 'tile.tif')
        with open(path + '.part', 'wb') as f:
            f.write(b'old')

        def fetch(url, part_path, done, size):
            with open(part_path, 'ab' if done else 'wb') as f:
                f.write(content[done:])

        with mock.patch.object(self.downloader, '_fetch', side_effect=fetch) as fetch, mock.patch('geodl.sources.gem15.time.sleep'):
            self.downloader._download_asset(asset, path)
        self.assertEqual([call.args[2] for call in fetch.call_args_list], [3, 0])
        with open(path, 'rb') as f:
            self.assertEqual(f.read(), content)
        self.assertEqual(os.listdir(self.tmp), ['tile.tif'])

    def test_unknown_version(self):
        with self.assertRaises(ValueError):
            GEM15Downloader(output_dir=self.tmp, version='3')


class TaskConfigTest(unittest.TestCase):
    TASK = {'source': 'copernicus', 'south': 0, 'north': 1, 'west': 0, 'east': 1}

    def resolve(self, task, *cli_args):
        with tempfile.TemporaryDirectory() as tmp:
            config = os.path.join(tmp, 'config.json')
            with open(config, 'w') as f:
                json.dump({'tasks': {'t': task}}, f)
            with mock.patch('sys.argv', ['demo.py', '--config', config, '--task', 't', *cli_args]):
                return demo.resolve_args(demo.parse_args())

    def test_task_values_are_used(self):
        args = self.resolve({**self.TASK, 'output_dir': 'my_dir', 'resolution': 90})
        self.assertEqual((args.output_dir, args.resolution), ('my_dir', 90))

    def test_command_line_wins_over_task(self):
        args = self.resolve({**self.TASK, 'output_dir': 'my_dir', 'resolution': 90},
                            '--output-dir', 'cli_dir', '--resolution', '30')
        self.assertEqual((args.output_dir, args.resolution), ('cli_dir', 30))

    def test_defaults(self):
        args = self.resolve(self.TASK)
        self.assertEqual((args.output_dir, args.resolution), ('output', 30))

    def test_invalid_resolution_in_task(self):
        with self.assertRaises(ValueError):
            self.resolve({**self.TASK, 'resolution': 45})


if __name__ == '__main__':
    unittest.main()
