import os

import geopandas as gpd
import requests
from shapely.geometry import box

from geodl.core import http
from geodl.core.bbox import BBox

DEFAULT_TILE_INDEX = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'FABDEM_v1-2_tiles.geojson')


class FABDEMDownloader:
    
    def __init__(self, output_dir=r'output', tile_index_path=None):
        self.base_url = 'https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/'
        self.session = requests.Session()
        self.output_dir = output_dir
        self.tile_index_path = tile_index_path or DEFAULT_TILE_INDEX
        
        os.makedirs(output_dir, exist_ok=True)
        # read FABDEM_v1-2_tiles
        self.tile_gdf = gpd.read_file(self.tile_index_path)

    
    def download_fabdem(self, south, north, west, east, max_workers=1):
        """Download the zip files covering a bounding box

        Returns:
            list: one DownloadResult per zip file
        """
        # create a bounding box from the input coordinates
        download_bbox = gpd.GeoDataFrame(geometry=[box(west, south, east, north)], crs='EPSG:4326')
        # find the tiles that intersect with the bounding box
        intersecting_tiles = gpd.overlay(self.tile_gdf, download_bbox, how='intersection')
        # many 1-degree tiles share one 10-degree zip, so download each zip only once
        tiles_zip_names = intersecting_tiles['zipfile_name'].unique()
        urls = [f"{self.base_url}{name}" for name in tiles_zip_names]
        results = http.download_files(urls, self.output_dir, max_workers=max_workers, session=self.session)
        http.print_summary(results)
        return results

    # Backward-compatible alias
    def download_FABDEM(self, south, north, west, east):
        return self.download_fabdem(south, north, west, east)


# Backward-compatible class alias
FABDEM_downloader = FABDEMDownloader


def download(bbox, output_dir='output', max_workers=1):
    """Download the zip files covering a bounding box, about 2 GB for each 10x10 degree block

    Args:
        bbox (BBox or tuple): (west, south, east, north) in degrees

    Returns:
        list: paths of the zip files
    """
    bbox = BBox.of(bbox)
    downloader = FABDEMDownloader(output_dir)
    return http.paths_or_raise(downloader.download_fabdem(bbox.south, bbox.north, bbox.west, bbox.east, max_workers))
