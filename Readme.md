# Geospatial_Data_Downloader
`geodl`, a Python package and command line tool to download geospatial data from the internet. It covers the following sources:
- DEM
  - [COPERNICUS DEM](https://panda.copernicus.eu/panda)
  - [FABDEM v1.2](https://data.bris.ac.uk/data/dataset/s5hqmjcdj8yo2ibzi9b4ew3sn) (bare earth, 30 m)
  - [DCM](https://download.geoservice.dlr.de/TDM30_DCM/)
  - [SRTM](https://earthexplorer.usgs.gov/)
  - [AW3D30](https://www.eorc.jaxa.jp/ALOS/en/aw3d30/index.htm)
  - [SRTM15Plus](https://www.cgiar-csi.org/data/srtm-90m-digital-elevation-database-v4-1)
  - [NASADEM](https://lpdaac.usgs.gov/products/nasadem_hgtv001/)
  - [EU_DTM](https://land.copernicus.eu/imagery-in-situ/eu-dem/eu-dem-v1.1?tab=download)
  - [GEDI_L3](https://lpdaac.usgs.gov/products/gedi02_bv001/)
  - [GEBCO](https://www.gebco.net/)
  - [GEM-15 v1.1](https://developers.google.com/earth-engine/datasets/catalog/projects_climate-and-sustainability_assets_gem-15_v1_1) (DSM and DTM, 15 m)
- Land Use/Land Cover
  - [GLC_FCS30](https://data.casearth.cn/en/sdo/detail/64d0950d08415d6cdb033018)
- Satellite Imagery
  - [Google Map Tiles](https://www.google.com/maps)
- Street View
  - [Google Street View](https://www.google.com/streetview/)
- Road Network
  - [OpenStreetMap](https://www.openstreetmap.org/)
# Installation
Python 3.9 or newer. In the folder of this project:
```bash
pip install -e .
```
Some sources need more packages: `".[imagery]"` for Google satellite tiles, `".[svi]"` for street view, `".[osm]"` for road networks, or `".[all]"`.
# Usage
| Source | Data | Options |
|---|---|---|
| `copernicus` | Copernicus DEM | `resolution`: 30 or 90 |
| `fabdem` | FABDEM v1.2, zip files of ~2 GB per 10x10 degree block | |
| `gem15` | GEM-15 DSM and DTM | `dataset`, `clip`, `version`: 1.1 or 2.0.0 |
| `opentopo-global` | COP30, COP90, SRTMGL1, SRTMGL3, SRTMGL1_E, AW3D30, AW3D30_E, SRTM15Plus, NASADEM, EU_DTM, GEDI_L3, GEBCOIceTopo, GEBCOSubIceTopo | `dataset`, `api_key` |
| `opentopo-usgs` | USGS30m, USGS10m, USGS1m | `dataset`, `api_key` |
| `dcm` | TanDEM-X DEM Change Maps | |
| `google-tiles` | Google satellite imagery | `zoom` |
| `osm-roads` | OpenStreetMap road network | `network_type` |

The bounding box is always west, south, east, north in degrees. Files that are already in the output folder are not downloaded again, so an interrupted download can simply be repeated.
## Command line
```bash
geodl list
geodl download copernicus --bbox 15.7 -4.2 16.3 -3.5 --resolution 90 --output-dir output
geodl run kinshasa_copernicus --config DEM_downloader/task_config.json
```
## Python
```python
import geodl

paths = geodl.download('opentopo-global', (14.35, 50, 14.6, 50.1), output_dir='output', dataset='SRTMGL1')
# zip files of the 10x10 degree blocks that touch the box, ~2 GB each
paths = geodl.download('fabdem', (14.35, 50, 14.6, 50.1), output_dir='output')
# satellite tiles, merged into one GeoTIFF in EPSG:3857
paths = geodl.download('google-tiles', (14.35, 50, 14.6, 50.1), output_dir='output', zoom=12)
```
A `geodl.DownloadError` is raised if any file failed.

Street view works on points instead of a bounding box:
```python
from geodl.sources import google_svi

paths = google_svi.download([(114.1513, 22.2824)], output_dir='output/panoramas', zoom=2)
```
Helpers to mosaic DEMs, unzip files and convert coordinates are in `geodl.core`, more examples in `examples`.
## Accounts
- OpenTopography: get a free [API key](https://opentopography.org/) and set it as `OPENTOPOGRAPHY_API_KEY`. The built-in demo key is shared by everyone and usually over its daily limit.
- DCM: sign in at the [DLR server](https://download.geoservice.dlr.de/TDM30_DCM/), copy the `Cookie` request header from the developer tools of your browser and set it as `DCM_COOKIES`.
## Old scripts
The classes used to be in `DEM_downloader`, `Satellite_Imagery_downloader`, `SVI_downloader` and `Utils`. Those imports and `DEM_downloader/demo.py` still work, but new code should use `geodl`.
## GEM-15 DSM and DTM
Version 1.1 is the default, its tiles are found through the [STAC catalog](https://storage.googleapis.com/climate-and-sustainability/gem-15_v1.1.0/stac/catalog.json), no account or API key needed.
```bash
# only the bounding box, DSM and DTM
geodl download gem15 --bbox 15.25 -4.35 15.30 -4.30 --clip
# whole 1x1 degree tiles, bare-earth model only (dsm, dtm, dem is an alias of dtm)
geodl download gem15 --bbox 15.25 -4.35 15.30 -4.30 --dataset dtm
# version 2.0.0, see the note below
geodl download gem15 --bbox 15.25 -4.35 15.30 -4.30 --clip --version 2.0.0
```
- One GeoTIFF per tile and product, in the local UTM zone. Heights are in metres, above the EGM2008 geoid (EPSG:3855) in v1.1, nodata is NaN.
- The DSM has 5 bands: `dsm`, `dsm_percentile_5`, `dsm_percentile_50`, `dsm_percentile_95`, `dsm_std`. A whole tile is typically ~800 MB (DTM ~170 MB).
- Not covered in v1.1: Russia, China, Mongolia, Greenland and Antarctica. Water, snow and ice are masked.
- v2.0.0 adds 740 tiles, among others in Mongolia and Greenland (mainland China is still missing). As of 2026-12-29 it is in Google's bucket without STAC catalog or documentation, so tiles are found by listing the bucket, the vertical datum is not confirmed and files may still change. Heights differ from v1.1, do not mix the versions.
- License: CC-BY 4.0, with the attribution "This dataset is produced by Google".
# Tests
The tests need no network:
```bash
python -m unittest discover tests
```
# Acknowledgement
Thanks for the following sources for providing the data:
- [OpenTopography](https://opentopography.org/)
- [GEM-15](https://eartharxiv.org/repository/view/16034/) (This dataset is produced by Google)
- [FABDEM](https://data.bris.ac.uk/data/dataset/s5hqmjcdj8yo2ibzi9b4ew3sn) (University of Bristol)
- [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors
- [Google Map](https://www.google.com/maps) and Street View
