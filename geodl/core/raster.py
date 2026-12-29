import os
import tempfile
import warnings

import rasterio as rio
from pyproj import CRS, Transformer
from rasterio.errors import NotGeoreferencedWarning
from rasterio.merge import merge
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window

from geodl.core.tiles import CoordTransformer

## Class to transform coordinates between different coordinate systems
class CoordProjector:
    """
    A class used to project coordinates from one coordinate reference system (CRS) to another.
    Attributes
    ----------
    proj_from : pyproj.CRS
        The source coordinate reference system.
    proj_to : pyproj.CRS
        The target coordinate reference system.
    Methods
    -------
    transform_coords(x, y)
        Transforms coordinates from the source CRS to the target CRS.
        Input and output are always in (x, y) order, i.e. (lon, lat) for geographic CRSs.
    round_coords(lon, lat, decimals=0)
        Rounds the transformed coordinates to a specified number of decimal places.
    """

    def __init__(self, proj_from='epsg:3857', proj_to='epsg:4326'):
        if not proj_from.startswith('epsg:'):
            raise ValueError("proj_from must be in EPSG format, e.g. 'epsg:3857'")
        else:
            self.proj_from = CRS(proj_from)
            self.proj_to = CRS(proj_to)
            self._transformer = Transformer.from_crs(self.proj_from, self.proj_to, always_xy=True)
        
    def transform_coords(self, x, y):
        lon, lat = self._transformer.transform(x, y)
        return lon, lat

    def round_coords(self, lon, lat, decimals=0):
        lon_rounded = round(lon, decimals)
        lat_rounded = round(lat, decimals)
        return lon_rounded, lat_rounded

class ProjectionDefiner:
    """
    A class to georeference a mosaic of web map tiles.

    Web map tiles are evenly spaced in EPSG:3857 (not in latitude), so the image is always
    georeferenced in EPSG:3857 first and then reprojected if another CRS is requested.
    Attributes:
    -----------
    proj_to : str
        The projection of the output file in EPSG format (e.g., 'epsg:3857').
    input_file : str
        The path to the input file.
    output_file : str
        The path to the output file.
    left : float
        The longitude of the left boundary.
    top : float
        The latitude of the top boundary.
    right : float
        The longitude of the right boundary.
    bottom : float
        The latitude of the bottom boundary.
    Methods:
    --------
    define_projection():
        Georeferences the input file and saves it to the output file.
    """
    
    def __init__(self, proj_to, input_file, output_file, x1, y1, x2, y2,zoom):
        self.proj_to = proj_to 
        self.input_file = input_file
        self.output_file = output_file
        self.left, self.top = CoordTransformer.xyz2lonlat(x1, y1, zoom)
        self.right, self.bottom = CoordTransformer.xyz2lonlat(x2, y2, zoom)
        # (left, top, right, bottom) in EPSG:3857 metres
        self.mercator_bounds = (*CoordTransformer.xyz2mercator(x1, y1, zoom),
                                *CoordTransformer.xyz2mercator(x2, y2, zoom))
        
    def define_projection(self):
        if not self.proj_to.lower().startswith('epsg:'):
            raise ValueError("proj_to must be in EPSG format, e.g. 'epsg:3857'")
        if self.proj_to.lower() == 'epsg:3857':
            self._georeference(self.output_file)
            return
        with tempfile.TemporaryDirectory() as tmp_dir:
            mercator_file = os.path.join(tmp_dir, 'mercator.tif')
            self._georeference(mercator_file)
            with rio.open(mercator_file) as src, WarpedVRT(src, crs=self.proj_to) as vrt:
                _write_geotiff(vrt, self.output_file, vrt.crs, vrt.transform)

    def _georeference(self, output_file):
        left, top, right, bottom = self.mercator_bounds
        with warnings.catch_warnings():
            # the input is a plain image, so it is expected to have no georeference
            warnings.simplefilter('ignore', NotGeoreferencedWarning)
            with rio.open(self.input_file) as src:
                _write_geotiff(src, output_file, 'EPSG:3857',
                               from_bounds(left, bottom, right, top, src.width, src.height))


def _write_geotiff(src, output_file, crs, transform):
    profile = {'driver': 'GTiff', 'width': src.width, 'height': src.height, 'count': src.count,
               'dtype': src.dtypes[0], 'crs': crs, 'transform': transform, 'BIGTIFF': 'IF_SAFER'}
    with rio.open(output_file, 'w', **profile) as dst:
        # in strips, to bound memory
        for row in range(0, src.height, 256):
            window = Window(0, row, src.width, min(256, src.height - row))
            dst.write(src.read(window=window), window=window)


def mosaic_dems(input_files, output_path):
    """Mosaic DEMs into one single-band raster covering all inputs

    All inputs must share the same CRS. Where they overlap, the first file wins.

    Args:
        input_files (list): list of DEM files
        output_path (str): output path
    """
    # Read metadata of first file
    with rio.open(input_files[0]) as src0:
        meta = src0.meta.copy()
    data, transform = merge(input_files, indexes=[1])
    meta.update(driver='GTiff', count=1, height=data.shape[1], width=data.shape[2], transform=transform)
    with rio.open(output_path, 'w', **meta) as dst:
        dst.write(data)
    print(f"Mosaiced DEMs to {output_path}")
