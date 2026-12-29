import os
import re
import time
from urllib.parse import urljoin, urlsplit

import requests

from geodl.core import http
from geodl.core.bbox import BBox

BASE_URL = 'https://download.geoservice.dlr.de/TDM30_DCM/files/'
# Pause before each file, to go easy on the server
DELAY = 1


def tile_url(lon, lat):
    """URL of the folder of the tile whose south-west corner is at (lon, lat), both whole degrees

    Only the pattern for N/E tiles from 100E is known to be right. The others follow the
    naming of the TanDEM-X products and have not been checked.
    """
    c_lat = f"{'S' if lat < 0 else 'N'}{abs(lat):02d}"
    ew = 'W' if lon < 0 else 'E'
    prefix = f"TDM1_DCM__10_{c_lat}"
    return (f"{BASE_URL}{prefix}/{prefix}{ew}{abs(lon) // 10 * 10:03d}/"
            f"{prefix}{ew}{abs(lon):03d}_FIRST1622_V01_C/")


def _read_listing(response):
    if urlsplit(response.url).hostname != urlsplit(BASE_URL).hostname:
        raise http.DownloadError("The DCM server asks for a login, the cookies are missing or expired")
    return sorted(set(re.findall(r'href="([^"]+\.tif)"', response.text)))


def download(bbox, output_dir='output', cookies=None):
    """Download the TanDEM-X 30m DEM Change Maps covering a bounding box

    Needs a free DLR account: sign in at https://download.geoservice.dlr.de/TDM30_DCM/ and
    copy the value of the Cookie request header from the developer tools of the browser.

    Args:
        bbox (BBox or tuple): (west, south, east, north) in degrees
        cookies (str): defaults to the environment variable DCM_COOKIES

    Returns:
        list: paths of the GeoTIFF files
    """
    cookies = cookies or os.environ.get('DCM_COOKIES')
    if not cookies:
        raise ValueError("DCM needs the cookies of a signed-in browser, set the environment variable DCM_COOKIES")
    headers = {'Cookie': cookies, 'Referer': 'https://download.geoservice.dlr.de', 'User-Agent': 'Mozilla/5.0'}

    results = []
    with requests.Session() as session:
        for lon, lat in BBox.of(bbox).cells():
            folder = tile_url(lon, lat)
            try:
                names = http.fetch(folder, _read_listing, session=session, headers=headers)
            except http.DownloadError as e:
                if e.status_code != 404:
                    raise
                print(f"Not in the dataset: {folder}")
                continue
            for name in names:
                url = urljoin(folder, name)
                path = os.path.join(output_dir, os.path.basename(urlsplit(url).path))
                if not os.path.exists(path):
                    time.sleep(DELAY)
                results += http.download_many([(url, path)], max_workers=1, session=session, headers=headers)
    http.print_summary(results)
    return http.paths_or_raise(results)
