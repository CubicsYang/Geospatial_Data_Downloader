"""Offline tests, no network needed. Run from the project root: python -m unittest discover tests"""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, ROOT)

import geodl
from geodl import cli
from geodl.core.http import DownloadError
from geodl.sources import dcm


def needs(module):
    return unittest.skipUnless(importlib.util.find_spec(module), f'{module} is not installed')


BBOX = (15.7, -4.2, 16.3, -3.5)


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name


class DownloadTest(TempDirTestCase):
    """Every source gets the bounding box in the right order and returns paths"""

    def download(self, source, **options):
        self.urls = []

        def download_file(url, path, **kwargs):
            self.urls.append(url)
            return path

        with mock.patch('geodl.core.http.download_file', download_file):
            return [os.path.basename(path) for path in geodl.download(source, BBOX, self.tmp, **options)]

    def test_copernicus(self):
        self.assertEqual(sorted(self.download('copernicus', resolution=90)),
                         [f'Copernicus_DSM_COG_30_{lat}_00_{lon}_00_DEM.tif'
                          for lat in ('S04', 'S05') for lon in ('E015', 'E016')])

    def test_fabdem(self):
        self.assertEqual(self.download('fabdem'), ['S10E010-N00E020_FABDEM_V1-2.zip'])

    def test_opentopography(self):
        with mock.patch.dict(os.environ, {'OPENTOPOGRAPHY_API_KEY': 'from-env'}):
            self.assertEqual(self.download('opentopo-global'), ['COP30_-4.2_-3.5_15.7_16.3.tif'])
            self.assertIn('/globaldem?', self.urls[0])
            self.assertIn('API_Key=from-env', self.urls[0])
            self.assertEqual(self.download('opentopo-usgs', api_key='mine'), ['USGS10m_-4.2_-3.5_15.7_16.3.tif'])
            self.assertIn('/usgsdem?', self.urls[0])
            self.assertIn('API_Key=mine', self.urls[0])

    def test_gem15(self):
        with mock.patch('geodl.sources.gem15.GEM15Downloader.download_gem15', return_value=['a.tif']) as download:
            self.assertEqual(geodl.download('gem15', BBOX, self.tmp, dataset='dem', clip=True), ['a.tif'])
        download.assert_called_once_with(-4.2, -3.5, 15.7, 16.3, products='dem', clip=True)
        with mock.patch('geodl.sources.gem15.GEM15Downloader.download_gem15', side_effect=RuntimeError('1 of 2 failed')):
            with self.assertRaises(DownloadError):
                geodl.download('gem15', BBOX, self.tmp)

    @needs('cv2')
    def test_google_tiles(self):
        name = 'geodl.sources.google_tiles.Google_Map_downloader.download_google_satellite'
        with mock.patch(name, return_value='a.tif') as download:
            self.assertEqual(geodl.download('google-tiles', BBOX, self.tmp, zoom=12), ['a.tif'])
        self.assertEqual(download.call_args.args[:5], (15.7, -3.5, 16.3, -4.2, 12))

    def test_failed_file_raises(self):
        with mock.patch('geodl.core.http.download_file', side_effect=DownloadError('server error', 500)):
            with self.assertRaises(DownloadError):
                geodl.download('copernicus', BBOX, self.tmp)

    def test_invalid_arguments(self):
        for source, options in (('nope', {}), ('fabdem', {'resolution': 30}), ('copernicus', {'resolution': 45})):
            with self.assertRaises(ValueError):
                geodl.download(source, BBOX, self.tmp, **options)

    def test_missing_optional_package_is_explained(self):
        with mock.patch.dict(sys.modules, {'cv2': None}):
            sys.modules.pop('geodl.sources.google_tiles', None)
            with self.assertRaisesRegex(ImportError, r'geodl\[imagery\]'):
                geodl.download('google-tiles', BBOX, self.tmp)


class DCMTest(TempDirTestCase):
    def download(self, listing, url=None):
        def get(session, requested, **kwargs):
            self.assertEqual(kwargs['headers']['Cookie'], 'secret')
            body = b'tif' if requested.endswith('.tif') else listing.encode()
            response = mock.MagicMock(status_code=200, headers={}, url=url or requested, text=listing)
            response.__enter__.return_value = response
            response.iter_content = lambda chunk_size: iter([body])
            return response

        with mock.patch('requests.Session.get', get), mock.patch.object(dcm, 'DELAY', 0):
            return dcm.download((100, 30, 101, 31), self.tmp, cookies='secret')

    def test_url_matches_the_original_notebook(self):
        self.assertEqual(dcm.tile_url(117, 34), 'https://download.geoservice.dlr.de/TDM30_DCM/files/TDM1_DCM__10_N34/'
                         'TDM1_DCM__10_N34E110/TDM1_DCM__10_N34E117_FIRST1622_V01_C/')

    def test_listed_files_are_downloaded(self):
        paths = self.download('<a href="../">up</a><a href="a.tif">a</a><a href="b.tif">b</a><a href="c.xml">c</a>')
        self.assertEqual(paths, [os.path.join(self.tmp, name) for name in ('a.tif', 'b.tif')])
        self.assertTrue(all(os.path.exists(path) for path in paths))

    def test_expired_login_is_an_error(self):
        with self.assertRaisesRegex(DownloadError, 'login'):
            self.download('<form>', url='https://sso.eoc.dlr.de/eoc/auth/login?service=x')

    def test_cookies_are_required(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('DCM_COOKIES', None)
            with self.assertRaises(ValueError):
                dcm.download(BBOX, self.tmp)


class CommandLineTest(TempDirTestCase):
    def run_cli(self, *arguments, **mock_arguments):
        with mock.patch.object(cli, 'download', **{'return_value': ['a.tif'], **mock_arguments}) as self.mock, \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = cli.main(arguments)
        self.output = out.getvalue() + err.getvalue()
        return code

    def test_download(self):
        code = self.run_cli('download', 'copernicus', '--bbox', '15.7', '-4.2', '16.3', '-3.5', '--resolution', '90')
        self.assertEqual(code, 0)
        self.mock.assert_called_once_with(source='copernicus', bbox=list(BBOX), output_dir='output', resolution=90)
        self.assertIn('a.tif', self.output)

    def test_failure_sets_exit_code(self):
        code = self.run_cli('download', 'fabdem', '--bbox', '0', '0', '1', '1', side_effect=DownloadError('offline'))
        self.assertEqual(code, 1)
        self.assertIn('offline', self.output)

    def test_bundled_tasks_have_valid_options(self):
        config = os.path.join(ROOT, 'DEM_downloader', 'task_config.json')
        with open(config) as f:
            tasks = json.load(f)['tasks']
        for name in tasks:
            self.assertEqual(self.run_cli('run', name, '--config', config, '--output-dir', 'mine'), 0)
            arguments = self.mock.call_args.kwargs
            self.assertEqual((arguments.pop('bbox'), arguments.pop('output_dir')), (BBOX, 'mine'))
            self.assertLessEqual(set(arguments), set(geodl.SOURCES[arguments.pop('source')].options) | {'source'})

    def test_unknown_task(self):
        config = os.path.join(self.tmp, 'c.json')
        with open(config, 'w') as f:
            f.write('{"tasks": {}}')
        self.assertEqual(self.run_cli('run', 'nope', '--config', config), 1)
        self.assertEqual(self.run_cli('run', 'nope', '--config', config + 'x'), 1)


class OldImportsTest(unittest.TestCase):
    def check(self, folder, code):
        result = subprocess.run([sys.executable, '-W', 'ignore', '-c', code], cwd=os.path.join(ROOT, folder),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_dem(self):
        self.check('DEM_downloader', 'import demo; from Copernicus import CopernicusDEMDownloader; '
                                     'from FABDEM import FABDEM_downloader; from GEM15 import GEM15Downloader; '
                                     'from Opentopography import Opentopography_downloader')

    @needs('cv2')
    def test_satellite_imagery(self):
        self.check('Satellite_Imagery_downloader', 'from Google_Map import Google_Map_downloader')

    @needs('streetlevel')
    def test_street_view(self):
        self.check('SVI_downloader', 'from Google_SVI_downloader import Google_SVI_downloader')

    def test_utils(self):
        self.check('.', 'from Utils.coord_transformer import CoordProjector, CoordTransformer, ProjectionDefiner; '
                        'from Utils.download_util import download_file; from Utils.mosaic_util import mosaic_dems; '
                        'from Utils.zip_util import unzip_file')


if __name__ == '__main__':
    unittest.main()
