import base64
import hashlib
import math
import os
import time
from urllib.parse import urljoin

import rasterio
import requests
from rasterio.errors import RasterioError
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds
from requests.adapters import HTTPAdapter
from tqdm import tqdm
from urllib3.util.retry import Retry


class GEM15Downloader:
    """
    Download GEM-15 (Google, 15 m, near-global).

    Versions:
    - '1.1': the documented release, found through its static STAC catalog.
    - '2.0.0': in the bucket since 2026-12-27, but without STAC catalog or documentation as of 2026-12-29.
      Tiles are found by listing the bucket instead, and files may still change.

    Products:
    - 'dsm': surface model, 5 bands (dsm, dsm_percentile_5, dsm_percentile_50, dsm_percentile_95, dsm_std)
    - 'dtm': bare-earth terrain model, 1 band. 'dem' is accepted as an alias.

    Tiles are 1x1 degree cells in their local UTM zone, float32 metres, nodata = NaN.
    Heights are above the EGM2008 geoid in v1.1, the datum of v2.0.0 is not documented.
    A whole DSM tile is typically ~800 MB, so use clip=True for small areas.
    """

    BUCKET_URL = 'https://storage.googleapis.com/climate-and-sustainability/'
    LIST_URL = 'https://storage.googleapis.com/storage/v1/b/climate-and-sustainability/o'
    VERSIONS = {'1.1': 'gem-15_v1.1.0', '2.0.0': 'gem-15_v2.0.0'}
    PRODUCTS = ('dsm', 'dtm')
    # Band order of the files, for versions without STAC metadata
    BANDS = {'dsm': ('dsm', 'dsm_percentile_5', 'dsm_percentile_50', 'dsm_percentile_95', 'dsm_std'), 'dtm': ('dtm',)}
    MAX_ATTEMPTS = 5
    # Let GDAL retry remote reads, and skip probing for sidecar files
    GDAL_OPTIONS = {
        'GDAL_DISABLE_READDIR_ON_OPEN': 'EMPTY_DIR',
        'GDAL_HTTP_MAX_RETRY': 5,
        'GDAL_HTTP_RETRY_DELAY': 1,
        'GDAL_HTTP_RETRY_CODES': 'ALL',
        'GDAL_NUM_THREADS': 'ALL_CPUS',
    }

    def __init__(self, output_dir=r'output', version='1.1'):
        if version not in self.VERSIONS:
            raise ValueError(f"Invalid GEM-15 version {version!r}, choose from {list(self.VERSIONS)}")
        self.version = version
        self.root = self.VERSIONS[version]
        self.output_dir = output_dir
        self.session = requests.Session()
        retry = Retry(total=5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
        self.session.mount('https://', HTTPAdapter(max_retries=retry))
        os.makedirs(output_dir, exist_ok=True)

    def search(self, south, north, west, east):
        """Return the STAC items whose 1x1 degree cell overlaps the bounding box."""
        if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
            raise ValueError(f"Invalid bounding box: south={south}, north={north}, west={west}, east={east}")

        # Names encode the south-west corner of each 10 degree group and 1 degree cell,
        # so only the matching branches of the catalog (or bucket) have to be requested.
        cells, groups = set(), set()
        for lat in range(math.floor(south), math.ceil(north)):
            for lon in range(math.floor(west), math.ceil(east)):
                cells.add(f"w{self._signed(lon)}s{self._signed(lat)}")
                groups.add(f"{self._signed(lat // 10 * 10, 'p')}_{self._signed(lon // 10 * 10, 'p')}")

        if self.version == '2.0.0':
            return [item for group in sorted(groups) for item in self._list_items(group, cells)]

        items = []
        collection_url = f"{self.BUCKET_URL}{self.root}/stac/gem-15/collection.json"
        for group_url in self._links(collection_url, 'child', groups):
            for item_url in self._links(group_url, 'item', cells):
                items.append(self._get_json(item_url))
        return items

    def _list_items(self, group, cells):
        """Build STAC-like items for the given cells of a 10 degree group from the bucket listing."""
        assets, page_token = {}, None
        while True:
            page = self._get_json(self.LIST_URL, params={
                'prefix': f"{self.root}/{group}/", 'pageToken': page_token,
                'fields': 'nextPageToken,items(name,size,md5Hash)'})
            for entry in page.get('items', []):
                # <root>/<group>/<cell>/<product>/zall/mosaic.tif
                parts = entry['name'].split('/')
                if parts[-1] == 'mosaic.tif' and parts[2] in cells:
                    assets.setdefault(parts[2], {})[parts[3]] = {
                        'href': self.BUCKET_URL + entry['name'],
                        'file:size': int(entry['size']),
                        'md5': entry.get('md5Hash'),
                        'raster:bands': [{'name': name} for name in self.BANDS[parts[3]]],
                    }
            page_token = page.get('nextPageToken')
            if not page_token:
                break

        items = []
        for cell, cell_assets in assets.items():
            west, south = (int(value.replace('m', '-')) for value in cell[1:].split('s'))
            items.append({'bbox': [west, south, west + 1, south + 1],
                          'properties': {'gem:cell_id': cell}, 'assets': cell_assets})
        return items

    def download_gem15(self, south, north, west, east, products=PRODUCTS, clip=False):
        """Download the GEM-15 tiles covering a bounding box (degrees, EPSG:4326).

        Args:
            products (str | list): 'dsm', 'dtm' (alias 'dem') or a list of them. Both by default.
            clip (bool): only read the part of each tile inside the bounding box.
        Returns:
            list: paths of the files, one per tile and product
        """
        products = self._normalize_products(products)
        items = self.search(south, north, west, east)
        if not items:
            print(f"No GEM-15 v{self.version} tiles in this area (mainland China, Russia and Antarctica, among others, are not covered)")
            return []

        assets = [(item, product) for item in items for product in products]
        if not clip:
            total_size = sum(item['assets'][product]['file:size'] for item, product in assets)
            print(f"Found {len(items)} GEM-15 v{self.version} tiles, {len(assets)} files, {total_size / 1e9:.2f} GB")

        paths, failed = [], []
        for item, product in assets:
            asset = item['assets'][product]
            name = f"GEM15_v{self.version}_{item['properties']['gem:cell_id']}_{product}"
            cell_west, cell_south, cell_east, cell_north = item['bbox']
            bounds = (max(west, cell_west), max(south, cell_south), min(east, cell_east), min(north, cell_north))
            try:
                if clip and bounds != tuple(item['bbox']):
                    path = os.path.join(self.output_dir, f"{name}_{south}_{north}_{west}_{east}.tif")
                    self._clip_asset(asset, bounds, path)
                else:
                    path = os.path.join(self.output_dir, f"{name}.tif")
                    self._download_asset(asset, path)
                paths.append(path)
            except (requests.RequestException, RasterioError, OSError) as e:
                print(f"Failed to download {name}: {e}")
                failed.append(name)

        if failed:
            raise RuntimeError(f"{len(failed)} of {len(assets)} GEM-15 files failed, rerun to retry: {', '.join(failed)}")
        return paths

    def _download_asset(self, asset, output_path):
        """Download a whole tile, resuming from a previous partial download."""
        size = asset['file:size']
        if os.path.exists(output_path) and os.path.getsize(output_path) == size:
            print(f"Already downloaded: {output_path}")
            return

        part_path = output_path + '.part'
        attempts, error = 0, None
        while attempts < self.MAX_ATTEMPTS:
            if attempts:
                time.sleep(2 ** attempts)
            done = self._file_size(part_path)
            if done > size:
                done = 0
            if done < size:
                try:
                    self._fetch(asset['href'], part_path, done, size)
                except requests.RequestException as e:
                    error = e
            received = self._file_size(part_path)
            if received == size and not self._checksum_ok(part_path, asset.get('md5')):
                # e.g. the remote file was replaced between two partial downloads
                os.remove(part_path)
                error = 'checksum mismatch'
            elif received == size:
                os.replace(part_path, output_path)
                print(f"Downloaded file to {output_path}")
                return
            # Only consecutive attempts without progress count, large tiles may be interrupted many times
            attempts = 1 if done < received < size else attempts + 1
        raise OSError(f"incomplete download, no progress after {self.MAX_ATTEMPTS} attempts ({error})")

    def _fetch(self, url, part_path, done, size):
        headers = {'Range': f'bytes={done}-'} if done else {}
        with self.session.get(url, headers=headers, stream=True, timeout=(10, 60)) as response:
            response.raise_for_status()
            if response.status_code != 206:  # the server sent the whole file
                done = 0
            with open(part_path, 'ab' if done else 'wb') as f, \
                    tqdm(total=size, initial=done, unit='B', unit_scale=True, desc=os.path.basename(part_path)[:-5]) as bar:
                for chunk in response.iter_content(chunk_size=64 * 1024):
                    f.write(chunk)
                    bar.update(len(chunk))

    def _clip_asset(self, asset, bounds, output_path):
        """Read only the pixels inside bounds (west, south, east, north) from the remote COG."""
        if os.path.exists(output_path):
            print(f"Already downloaded: {output_path}")
            return

        part_path = output_path + '.part'
        with rasterio.Env(**self.GDAL_OPTIONS), rasterio.open(asset['href']) as src:
            window = from_bounds(*transform_bounds('EPSG:4326', src.crs, *bounds), transform=src.transform)
            col_start, row_start = max(math.floor(window.col_off), 0), max(math.floor(window.row_off), 0)
            col_stop = min(math.ceil(window.col_off + window.width), src.width)
            row_stop = min(math.ceil(window.row_off + window.height), src.height)
            width, height = col_stop - col_start, row_stop - row_start

            profile = {
                'driver': 'GTiff', 'dtype': src.dtypes[0], 'nodata': src.nodata, 'count': src.count, 'crs': src.crs,
                'width': width, 'height': height,
                'transform': src.window_transform(Window(col_start, row_start, width, height)),
                'tiled': True, 'blockxsize': 512, 'blockysize': 512,
                'compress': 'deflate', 'predictor': 3, 'BIGTIFF': 'IF_SAFER',
            }
            with rasterio.open(part_path, 'w', **profile) as dst:
                for index, band in enumerate(asset['raster:bands'], start=1):
                    dst.set_band_description(index, band['name'])
                # Read in strips aligned to the source blocks, to bound memory without fetching blocks twice
                step = 2 * src.block_shapes[0][0]
                row = row_start
                while row < row_stop:
                    next_row = min((row // step + 1) * step, row_stop)
                    data = src.read(window=Window(col_start, row, width, next_row - row))
                    dst.write(data, window=Window(0, row - row_start, width, next_row - row))
                    row = next_row
        os.replace(part_path, output_path)
        print(f"Downloaded clipped file to {output_path}")

    def _get_json(self, url, params=None):
        response = self.session.get(url, params=params, timeout=(10, 60))
        response.raise_for_status()
        return response.json()

    def _links(self, url, rel, titles):
        """Absolute URLs of the links of a STAC document with the given rel and one of the titles."""
        return [urljoin(url, link['href']) for link in self._get_json(url)['links']
                if link['rel'] == rel and link.get('title') in titles]

    @staticmethod
    def _checksum_ok(path, expected):
        """Compare with the base64 MD5 of the bucket listing, STAC items have no checksum."""
        if expected is None:
            return True
        md5 = hashlib.md5()
        with open(path, 'rb') as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b''):
                md5.update(chunk)
        return base64.b64encode(md5.digest()).decode() == expected

    @staticmethod
    def _file_size(path):
        return os.path.getsize(path) if os.path.exists(path) else 0

    @staticmethod
    def _signed(value, positive=''):
        return f"m{-value}" if value < 0 else f"{positive}{value}"

    @classmethod
    def _normalize_products(cls, products):
        products = [products] if isinstance(products, str) else products
        products = ['dtm' if p.lower() == 'dem' else p.lower() for p in products]
        invalid = [p for p in products if p not in cls.PRODUCTS]
        if invalid or not products:
            raise ValueError(f"Invalid GEM-15 products {invalid}, choose from 'dsm', 'dtm' (alias 'dem')")
        return list(dict.fromkeys(products))


if __name__ == "__main__":
    south, north, west, east = -4.35, -4.30, 15.25, 15.30
    downloader = GEM15Downloader()
    downloader.download_gem15(south, north, west, east, clip=True)


def download(bbox, output_dir='output', dataset=None, clip=False, version='1.1'):
    """Download GEM-15 tiles covering a bounding box

    Args:
        bbox (BBox or tuple): (west, south, east, north) in degrees
        dataset (str): 'dsm', 'dtm' (alias 'dem'), or None for both
        clip (bool): only download the part of each tile inside the bounding box
        version (str): one of GEM15Downloader.VERSIONS

    Returns:
        list: paths of the files, one per tile and product
    """
    from geodl.core.bbox import BBox
    from geodl.core.http import DownloadError

    bbox = BBox.of(bbox)
    try:
        return GEM15Downloader(output_dir, version).download_gem15(
            bbox.south, bbox.north, bbox.west, bbox.east, products=dataset or GEM15Downloader.PRODUCTS, clip=clip)
    except (RuntimeError, requests.RequestException) as e:
        raise DownloadError(str(e)) from e
