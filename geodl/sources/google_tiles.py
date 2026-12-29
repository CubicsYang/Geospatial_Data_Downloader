import os

import cv2 as cv
import numpy as np
import urllib3

from geodl.core import http
from geodl.core import raster
from geodl.core.bbox import BBox
from geodl.core.tiles import CoordTransformer

# the tile server is used without certificate check, see get_tiles
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def _is_image(path):
    """True if path is a JPEG or PNG file (older versions could save error pages as tiles)"""
    if not os.path.exists(path):
        return False
    with open(path, 'rb') as f:
        return f.read(8).startswith((b'\xff\xd8\xff', b'\x89PNG'))

class Google_Map_downloader:
    """
    A class to download Google Map satellite imagery tiles and merge them into a single image.
    Attributes:
        map_type (str): The type of map to download. Default is 'satellite'.
        output_dir (str): The directory to save the downloaded tiles. Default is 'output'.
        base_url (str): The base URL for downloading satellite tiles.
    Methods:
        __init__(map_type='satellite', output_dir=r'output'):
            Initializes the downloader with the specified map type and output directory.
        get_tile(x, y, zoom=16):
            Downloads a single tile at the specified x, y coordinates and zoom level.
            Returns True on success, False on failure.
        get_tiles(x1, y1, x2, y2, zoom=16, max_workers=4):
            Downloads multiple tiles in the specified range using a pool of threads.
            Tiles that are already in output_dir are not downloaded again.
            Returns the number of tiles that failed.
        _merge_projection_tiles(x1, y1, x2, y2, zoom=16):
            Merges the downloaded tiles into a single image and georeferences it in EPSG:3857.
            Returns the path of the GeoTIFF.
        download_google_satellite(left, top, right, bottom, zoom=16, max_workers=4, merge=True):
            Downloads and optionally merges Google satellite tiles for the specified bounding box.
            Returns the path of the GeoTIFF, or None if merge is False.
    """
    def __init__(self,  map_type='satellite', output_dir=r'output'):
        self.map_type = map_type
        self.output_dir = output_dir
        if map_type == 'satellite':
            self.base_url = 'http://0pn.cn/maps/vt?lyrs=s'
        else:
            raise ValueError("Invalid map type, please choose 'satellite'")
    
    def _tile_job(self, x, y, zoom):
        """Return the (url, output_path) of a tile"""
        return (f"{self.base_url}&x={x}&y={y}&z={zoom}",
                os.path.join(self.output_dir, str(zoom), str(x), f'{y}.png'))

    def get_tile(self, x, y,zoom=16):
        return self.get_tiles(x, y, x, y, zoom, max_workers=1) == 0

    def get_tiles(self, x1, y1, x2, y2, zoom=16, max_workers=4):
        jobs = [self._tile_job(x, y, zoom) for x in range(x1, x2 + 1) for y in range(y1, y2 + 1)]
        results = http.download_many(jobs, max_workers=max_workers, is_complete=_is_image, verify=False)
        http.print_summary(results)
        return sum(1 for result in results if result.error)

    def _merge_projection_tiles(self, x1, y1, x2, y2, zoom=16):
        rows = []
        for x in range(x1, x2 + 1):
            row = []
            for y in range(y1, y2 + 1):
                image_path = os.path.join(self.output_dir, str(zoom), str(x), f'{y}.png')
                tile = cv.imread(image_path)
                if tile is None:
                    raise FileNotFoundError(f"tile is missing or not an image: {image_path}")
                row.append(tile)
            rows.append(row)
        img = np.hstack([np.vstack(row) for row in rows])
        png_path = os.path.join(self.output_dir, f'Google_Satellite_{zoom}.png')
        tif_path = os.path.join(self.output_dir, f'Google_Satellite_{zoom}.tif')
        cv.imwrite(png_path, img)
        raster.ProjectionDefiner('epsg:3857', png_path, tif_path, x1, y1, x2 + 1, y2 + 1, zoom=zoom).define_projection()
        return tif_path

    def download_google_satellite(self, left, top, right, bottom, zoom=16, max_workers=4,merge=True):
        x1, y1 = CoordTransformer.lonlat2xyz(left, top, zoom)
        x2, y2 = CoordTransformer.lonlat2xyz(right, bottom, zoom)

        failed = self.get_tiles(x1, y1, x2, y2, zoom, max_workers)
        if failed and merge:
            raise http.DownloadError(
                f"{failed} tiles are missing, so nothing was merged. Run again to download only the missing tiles.")
        merged = self._merge_projection_tiles(x1, y1, x2, y2, zoom) if merge else None
        print("Download completed")
        return merged


def download(bbox, output_dir='output', zoom=16, max_workers=4):
    """Download satellite tiles and merge them into one GeoTIFF in EPSG:3857

    Args:
        bbox (BBox or tuple): (west, south, east, north) in degrees
        zoom (int): each level has 4 times as many tiles as the one before

    Returns:
        list: path of the GeoTIFF
    """
    bbox = BBox.of(bbox)
    downloader = Google_Map_downloader(output_dir=output_dir)
    return [downloader.download_google_satellite(bbox.west, bbox.north, bbox.east, bbox.south, zoom, max_workers)]
