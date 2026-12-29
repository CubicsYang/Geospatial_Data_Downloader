"""Download geospatial data from public sources, see geodl.sources for the list"""
from geodl.core.bbox import BBox
from geodl.core.http import DownloadError
from geodl.sources import SOURCES, download

__version__ = '0.1.0'
__all__ = ['BBox', 'DownloadError', 'SOURCES', 'download']
