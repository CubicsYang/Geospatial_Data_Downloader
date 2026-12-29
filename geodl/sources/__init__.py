"""The data sources

Each module has a function download(bbox, output_dir, **options) that returns the paths of the
files and raises geodl.DownloadError if any file failed. To add a source, write such a module
and list it in SOURCES.

google_svi works on points instead of a bounding box, so it is not listed here. Import it directly.
"""
import importlib
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Source:
    module: str
    summary: str
    # option name -> arguments of argparse.add_argument
    options: dict = field(default_factory=dict)
    # name of the optional dependencies in pyproject.toml
    extra: str = None


_API_KEY = {'help': 'default: the environment variable OPENTOPOGRAPHY_API_KEY'}

# Modules are imported on first use, so the packages of unused sources need not be installed
SOURCES = {
    'copernicus': Source('copernicus', 'Copernicus DEM, 30 m or 90 m', {
        'resolution': {'type': int, 'choices': [30, 90], 'help': 'default: 30'}}),
    'fabdem': Source('fabdem', 'FABDEM v1.2, 30 m bare-earth DEM, ~2 GB per 10x10 degree block'),
    'gem15': Source('gem15', 'GEM-15, 15 m DSM and DTM', {
        'version': {'choices': ['1.1', '2.0.0'], 'help': 'default: 1.1; 2.0.0 is not officially released yet'},
        'dataset': {'choices': ['dsm', 'dtm', 'dem'], 'help': 'default: both dsm and dtm'},
        'clip': {'action': 'store_true', 'default': None, 'help': 'only the bounding box instead of whole tiles'}}),
    'opentopo-global': Source('opentopography', 'global DEMs of OpenTopography', {
        'dataset': {'help': 'for example COP30 (default), SRTMGL1, AW3D30 or NASADEM'}, 'api_key': _API_KEY}),
    'opentopo-usgs': Source('opentopography', 'USGS DEMs of OpenTopography, USA only', {
        'dataset': {'choices': ['USGS30m', 'USGS10m', 'USGS1m'], 'help': 'default: USGS10m'}, 'api_key': _API_KEY}),
    'dcm': Source('dcm', 'TanDEM-X 30 m DEM Change Maps, needs DCM_COOKIES'),
    'google-tiles': Source('google_tiles', 'Google satellite imagery', {
        'zoom': {'type': int, 'help': 'default: 16'}}, extra='imagery'),
    'osm-roads': Source('osm_roads', 'OpenStreetMap road network', {
        'network_type': {'choices': ['all', 'drive', 'walk', 'bike'], 'help': 'default: all'}}, extra='osm'),
}


def download(source, bbox, output_dir='output', **options):
    """Download data of a source for a bounding box

    Args:
        source (str): a key of SOURCES
        bbox (BBox or tuple): (west, south, east, north) in degrees
        output_dir (str): where to save the files
        **options: see SOURCES[source].options; None means the default

    Returns:
        list: paths of the files

    Raises:
        DownloadError: if any file could not be downloaded
        ValueError: for an unknown source or option, or an invalid bounding box
    """
    if source not in SOURCES:
        raise ValueError(f"Unknown source {source!r}, choose from {list(SOURCES)}")
    spec = SOURCES[source]
    options = {name: value for name, value in options.items() if value is not None}
    unknown = set(options) - set(spec.options)
    if unknown:
        raise ValueError(f"Unknown options for {source}: {sorted(unknown)}, choose from {list(spec.options)}")
    if source == 'opentopo-usgs':
        options.setdefault('dataset', 'USGS10m')
    try:
        module = importlib.import_module(f'geodl.sources.{spec.module}')
    except ImportError as e:
        if spec.extra is None:
            raise
        raise ImportError(f"{source} needs more packages ({e}). Install them with: "
                          f"pip install \"geodl[{spec.extra}]\"") from e
    return module.download(bbox, output_dir, **options)
