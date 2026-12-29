import math
import os
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
import Utils.download_util as download_util

class CopernicusDEMDownloader:
    """Download Copernicus DEM tiles (GLO-30 / GLO-90) from the public AWS buckets over HTTPS"""

    def __init__(self, output_dir=r"output", resolution=30, save_path=None, resolutions=None):
        if save_path is not None:
            output_dir = save_path
        if resolutions is not None:
            resolution = resolutions

        os.makedirs(output_dir, exist_ok=True)
        self.output_dir = output_dir
        self.resolution = int(resolution)
        # Backward-compatible attributes
        self.save_path = self.output_dir
        self.resolutions = self.resolution

    def tile_url(self, lon, lat):
        """URL of the tile whose south-west corner is at (lon, lat), both whole degrees"""
        c_lon = f"{'W' if lon < 0 else 'E'}{abs(lon):03d}"
        c_lat = f"{'S' if lat < 0 else 'N'}{abs(lat):02d}"
        # the number in the tile name is the resolution in arc seconds * 10
        name = f"Copernicus_DSM_COG_{self.resolution // 3}_{c_lat}_00_{c_lon}_00_DEM"
        return f"https://copernicus-dem-{self.resolution}m.s3.amazonaws.com/{name}/{name}.tif"

    def _download_tiles(self, tiles, max_workers):
        urls = [self.tile_url(lon, lat) for lon, lat in tiles]
        results = download_util.download_files(urls, self.output_dir, max_workers=max_workers)
        # tiles without any land do not exist
        found = [r for r in results if not (r.error and r.error.status_code == 404)]
        if len(found) < len(results):
            print(f"{len(results) - len(found)} tiles are not in the dataset (usually open sea)")
        download_util.print_summary(found)
        return found

    def download_tile(self, lon, lat):
        """Get Copernicus Dem by lon and lat

        Args:
            lon (number): longitude
            lat (number): latitude

        Returns:
            list: DownloadResult of the tile, empty if it is not in the dataset
        """
        # Tiles are named after their south-west corner, so round down (not toward zero)
        return self._download_tiles([(math.floor(lon), math.floor(lat))], max_workers=1)

    @staticmethod
    def tiles_for_extent(lon_min, lon_max, lat_min, lat_max):
        """List the (lon, lat) south-west corners of the 1-degree tiles covering an extent

        A tile that only touches the east or north edge of the extent is not included.
        An extent with no width or height still yields the tile containing it.
        """
        if lon_min > lon_max or lat_min > lat_max:
            raise ValueError("lon_min/lat_min must not be greater than lon_max/lat_max")
        west, south = math.floor(lon_min), math.floor(lat_min)
        east = max(math.ceil(lon_max), west + 1)
        north = max(math.ceil(lat_max), south + 1)
        return [(lon, lat) for lon in range(west, east) for lat in range(south, north)]

    def download_extent(self, lon_min, lon_max, lat_min, lat_max, max_workers=4):
        """Get Copernicus Dems by extent 

        Args:
            lon_min (number): 
            lon_max (number): 
            lat_min (number): 
            lat_max (number):
            max_workers (int): number of parallel downloads

        Returns:
            list: one DownloadResult per tile that is in the dataset
        """
        return self._download_tiles(self.tiles_for_extent(lon_min, lon_max, lat_min, lat_max), max_workers)

    # Backward-compatible aliases
    def get_remote_file(self, lon, lat):
        return self.download_tile(lon, lat)

    def get_remote_file_batch(self, lon_min, lon_max, lat_min, lat_max):
        return self.download_extent(lon_min, lon_max, lat_min, lat_max)

if __name__ == "__main__":
    downloader = CopernicusDEMDownloader()
    # downloader.get_remote_file(39, 1)
    downloader.download_extent(14.35, 14.6, 50, 50.1)
    # downloader.get_remote_file_batch(-9, 9, -90, 90)
