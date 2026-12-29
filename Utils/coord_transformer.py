from pyproj import CRS, Transformer
import math
import os
import subprocess
import tempfile

# Half the width of the EPSG:3857 (Web Mercator) square, in metres
WEB_MERCATOR_HALF_EXTENT = math.pi * 6378137.0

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

## Class to transform coordinates between web tile index and lon/lat
class CoordTransformer:
    """
    A class used to transform geographic coordinates.

    Methods
    -------
    lonlat2xyz(lon, lat, zoom)
        Converts longitude and latitude to tile x, y coordinates at a given zoom level.

    xyz2lonlat(x, y, zoom)
        Converts tile x, y coordinates at a given zoom level to longitude and latitude.

    xyz2mercator(x, y, zoom)
        Converts tile x, y coordinates at a given zoom level to EPSG:3857 metres.
    """

    def __init__(self):
        self.transformer = CoordProjector()

    @staticmethod
    def lonlat2xyz(lon, lat, zoom):
        n = math.pow(2, zoom)
        x = ((lon + 180) / 360) * n
        y = (1 - (math.log(math.tan(math.radians(lat)) + (1 / math.cos(math.radians(lat)))) / math.pi)) / 2 * n
        return int(x), int(y)

    @staticmethod
    def xyz2lonlat(x, y, zoom):
        n = math.pow(2, zoom)
        lon = x / n * 360.0 - 180.0
        lat = math.atan(math.sinh(math.pi * (1 - 2 * y / n)))
        lat = lat * 180.0 / math.pi
        return lon, lat

    @staticmethod
    def xyz2mercator(x, y, zoom):
        tile_size = 2 * WEB_MERCATOR_HALF_EXTENT / math.pow(2, zoom)
        return x * tile_size - WEB_MERCATOR_HALF_EXTENT, WEB_MERCATOR_HALF_EXTENT - y * tile_size

class ProjectionDefiner:
    """
    A class to georeference a mosaic of web map tiles using GDAL.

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
        Raises subprocess.CalledProcessError if GDAL fails.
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
            self._georeference(self.output_file, 'GTiff')
            return
        with tempfile.TemporaryDirectory() as tmp_dir:
            vrt_file = os.path.join(tmp_dir, 'mercator.vrt')
            self._georeference(vrt_file, 'VRT')
            subprocess.run(["gdalwarp", "-q", "-overwrite", "-of", "GTiff", "-t_srs", self.proj_to.upper(),
                            vrt_file, self.output_file], check=True)

    def _georeference(self, output_file, output_format):
        subprocess.run(["gdal_translate", "-q", "-of", output_format, "-a_srs", "EPSG:3857",
                        "-a_ullr", *[repr(v) for v in self.mercator_bounds],
                        os.path.abspath(self.input_file), output_file], check=True)


# Example usage
if __name__ == "__main__":
    transformer = CoordProjector()
    x, y = 500000, 5000000  # Example coordinates in EPSG:3857
    lon, lat = transformer.transform_coords(x, y)
    print(f"Transformed coordinates: Longitude: {lon}, Latitude: {lat}")
    lon_rounded, lat_rounded = transformer.round_coords(lon, lat, 2)
    print(f"Rounded coordinates: Longitude: {lon_rounded}, Latitude: {lat_rounded}")