import requests
import os
import sys
import geopandas as gpd
from shapely.geometry import box
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
import Utils.download_util as download_util

class FABDEMDownloader:
    
    def __init__(self, output_dir=r'output', tile_index_path=None):
        self.base_url = 'https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/'
        self.session = requests.Session()
        self.output_dir = output_dir
        project_root = os.path.join(os.path.dirname(__file__), '..')
        self.tile_index_path = tile_index_path or os.path.join(project_root, 'Assets', 'FABDEM_v1-2_tiles.geojson')
        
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
        results = download_util.download_files(urls, self.output_dir, max_workers=max_workers, session=self.session)
        download_util.print_summary(results)
        return results

    # Backward-compatible alias
    def download_FABDEM(self, south, north, west, east):
        return self.download_fabdem(south, north, west, east)


# Backward-compatible class alias
FABDEM_downloader = FABDEMDownloader
