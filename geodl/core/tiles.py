import math

# Half the width of the EPSG:3857 (Web Mercator) square, in metres
WEB_MERCATOR_HALF_EXTENT = math.pi * 6378137.0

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
