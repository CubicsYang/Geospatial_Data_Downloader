"""Offline tests, no network needed. Run from the project root: python -m unittest discover tests"""
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, ROOT)

from Utils.coord_transformer import CoordProjector, CoordTransformer, ProjectionDefiner
from Utils.mosaic_util import mosaic_dems
from Utils.zip_util import unzip_file


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def path(self, *names):
        return os.path.join(self.tmp, *names)


class CoordinatesTest(unittest.TestCase):
    def test_projector_returns_lon_lat(self):
        lon, lat = CoordProjector().transform_coords(500000, 5000000)
        self.assertAlmostEqual(lon, 4.4916, places=3)
        self.assertAlmostEqual(lat, 40.9163, places=3)

    def test_tile_functions_work_on_class_and_instance(self):
        for transformer in (CoordTransformer, CoordTransformer()):
            x, y = transformer.lonlat2xyz(14.35, 50.1, 12)
            left, top = transformer.xyz2lonlat(x, y, 12)
            right, bottom = transformer.xyz2lonlat(x + 1, y + 1, 12)
            self.assertTrue(left <= 14.35 < right and bottom < 50.1 <= top)

    def test_mercator_matches_pyproj(self):
        expected = CoordProjector('epsg:4326', 'epsg:3857').transform_coords(*CoordTransformer.xyz2lonlat(17, 10, 5))
        for actual, wanted in zip(CoordTransformer.xyz2mercator(17, 10, 5), expected):
            self.assertAlmostEqual(actual, wanted, places=3)


@unittest.skipUnless(shutil.which('gdal_translate') and shutil.which('gdalwarp'), 'GDAL command line tools not found')
class GeoreferenceTest(TempDirTestCase):
    """Rows 8-11 at zoom 5 span about 66N to 41N, where treating Mercator as lat/lon is far off."""
    ZOOM, X1, Y1, X2, Y2 = 5, 17, 8, 19, 12

    def check_marker(self, crs):
        # one bright line at the top of tile row 10, whose true latitude is known
        image = np.zeros((3, (self.Y2 - self.Y1) * 256, (self.X2 - self.X1) * 256), 'uint8')
        image[:, 512:514, :] = 255
        source, output = self.path('in put.png'), self.path('out put.tif')
        with rasterio.open(source, 'w', driver='PNG', width=image.shape[2], height=image.shape[1], count=3, dtype='uint8') as dst:
            dst.write(image)
        ProjectionDefiner(crs, source, output, self.X1, self.Y1, self.X2, self.Y2, self.ZOOM).define_projection()
        with rasterio.open(output) as src:
            self.assertEqual(src.crs.to_epsg(), int(crs.split(':')[1]))
            band = src.read(1)
            row = int(np.argmax(band[:, band.shape[1] // 2]))
            x, y = src.xy(row, band.shape[1] // 2, offset='ul')
            pixel = src.res[1]
        if crs != 'epsg:4326':
            _, pixel_lat = CoordProjector(crs).transform_coords(x, y - pixel)
            _, y = CoordProjector(crs).transform_coords(x, y)
            pixel = y - pixel_lat
        true_lat = CoordTransformer.xyz2lonlat(self.X1, self.Y1 + 2, self.ZOOM)[1]
        self.assertLess(abs(y - true_lat), 2 * pixel)

    def test_web_mercator(self):
        self.check_marker('epsg:3857')

    def test_reprojected_to_lat_lon(self):
        self.check_marker('epsg:4326')

    def test_gdal_failure_is_raised(self):
        definer = ProjectionDefiner('epsg:3857', self.path('missing.png'), self.path('out.tif'), 0, 0, 1, 1, 5)
        with self.assertRaises(Exception):
            definer.define_projection()


class MosaicTest(TempDirTestCase):
    def test_adjacent_tiles_are_joined(self):
        files = []
        for value, west in ((1, 15), (2, 16)):
            files.append(self.path(f'{west}.tif'))
            with rasterio.open(files[-1], 'w', driver='GTiff', width=10, height=10, count=1, dtype='float32',
                               crs='EPSG:4326', transform=from_origin(west, -3, 0.1, 0.1)) as dst:
                dst.write(np.full((1, 10, 10), value, 'float32'))
        mosaic_dems(files, self.path('mosaic.tif'))
        with rasterio.open(self.path('mosaic.tif')) as src:
            self.assertEqual((src.count, src.width, src.height), (1, 20, 10))
            np.testing.assert_allclose(src.bounds, (15, -4, 17, -3))
            data = src.read(1)
        self.assertTrue((data[:, :10] == 1).all() and (data[:, 10:] == 2).all())


class UnzipTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.zip_file = self.path('my data.v1.zip')
        with zipfile.ZipFile(self.zip_file, 'w') as archive:
            archive.writestr('a.txt', 'hello')

    def test_subfolder_is_created_in_output_dir(self):
        unzip_file(self.zip_file, self.path('out'))
        self.assertTrue(os.path.exists(self.path('out', 'my data.v1', 'a.txt')))

    def test_extract_directly(self):
        unzip_file(self.zip_file, self.path('out'), create_dir=False)
        self.assertTrue(os.path.exists(self.path('out', 'a.txt')))


if __name__ == '__main__':
    unittest.main()
