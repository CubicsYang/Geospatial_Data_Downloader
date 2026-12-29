# Geospatial_Data_Downloader
A simple python script to download geospatial data from the internet. These scripts are designed to download data from the following sources:
- DEM
  - [COPERNICUS DEM](https://panda.copernicus.eu/panda)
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
# Example usage
## Download single-source DEM
```python
# using Opentopography.py
south, north, west, east = 50, 50.1, 14.35, 14.6
globaldem_downloader = Opentopography_downloader(dem_type='globaldem')
#'SRTMGL1', 'SRTMGL3', 'SRTMGL1_E', 'AW3D30', 'AW3D30_E', 'SRTM15Plus', 'NASADEM', 'COP30','COP90', 'EU_DTM', 'GEDI_L3', 'GEBCOIceTopo', 'GEBCOSubIceTopo'
globaldem_downloader.download_global_DEM(south, north, west, east, datasetName='SRTMGL1')
```
## Download multi-source DEM
```python
# using Opentopography.py
south, north, west, east = 50, 50.1, 14.35, 14.6
#['SRTMGL1', 'SRTMGL3', 'SRTMGL1_E', 'AW3D30', 'AW3D30_E', 'SRTM15Plus', 'NASADEM', 'COP30','COP90', 'EU_DTM', 'GEDI_L3', 'GEBCOIceTopo', 'GEBCOSubIceTopo']
globaldem_downloader = Opentopography_downloader(dem_type='globaldem')
globaldem_downloader.download_global_DEMs(south, north, west, east)
```
## Download USGS DEM
```python
# using Opentopography.py
south, north, west, east = 40.234, 40.24, -105.234, -105.223

Your_API_Key = 'Your_API_Key'
usgsdem_downloader = Opentopography_downloader(dem_type='usgsdem',api_key=f'{Your_API_Key}')
# batch download
# ['USGS30m', 'USGS10m', 'USGS1m']
usgsdem_downloader.download_usgs_DEMs(south, north, west, east)
# single download
# 'USGS30m', 'USGS10m', 'USGS1m'
usgsdem_downloader.download_usgs_DEM(south, north, west, east, datasetName='USGS10m')
```
## Download GEM-15 DSM and DTM
Version 1.1 is the default, its tiles are found through the [STAC catalog](https://storage.googleapis.com/climate-and-sustainability/gem-15_v1.1.0/stac/catalog.json), no account or API key needed.
```python
# using GEM15.py
south, north, west, east = -4.35, -4.30, 15.25, 15.30
downloader = GEM15Downloader(output_dir='output')
# only the bounding box, DSM and DTM
downloader.download_gem15(south, north, west, east, clip=True)
# whole 1x1 degree tiles, bare-earth model only ('dsm', 'dtm', 'dem' is an alias of 'dtm')
downloader.download_gem15(south, north, west, east, products='dtm')
# version 2.0.0, see the note below
GEM15Downloader(output_dir='output', version='2.0.0').download_gem15(south, north, west, east, clip=True)
```
or from the command line:
```bash
python DEM_downloader/demo.py --source gem15 --dataset dem --clip --south -4.35 --north -4.30 --west 15.25 --east 15.30
# add --version 2.0.0 for the new version
```
- One GeoTIFF per tile and product, in the local UTM zone. Heights are in metres, above the EGM2008 geoid (EPSG:3855) in v1.1, nodata is NaN.
- The DSM has 5 bands: `dsm`, `dsm_percentile_5`, `dsm_percentile_50`, `dsm_percentile_95`, `dsm_std`. A whole tile is typically ~800 MB (DTM ~170 MB).
- Not covered in v1.1: Russia, China, Mongolia, Greenland and Antarctica. Water, snow and ice are masked.
- v2.0.0 adds 740 tiles, among others in Mongolia and Greenland (mainland China is still missing). As of 2026-12-29 it is in Google's bucket without STAC catalog or documentation, so tiles are found by listing the bucket, the vertical datum is not confirmed and files may still change. Heights differ from v1.1, do not mix the versions.
- License: CC-BY 4.0, with the attribution "This dataset is produced by Google".
## Download Google Map Tiles
```python
# using GoogleMap.py
left, top = 14.35, 50.1
right, bottom = 14.6, 50
google_map_downloader.download_google_satellite(left, top, right, bottom, zoom=12, max_workers=4, merge=True)
```
# Acknowledgement
Thanks for the following sources for providing the data:
- [OpenTopography](https://opentopography.org/)
- [GEM-15](https://eartharxiv.org/repository/view/16034/) (This dataset is produced by Google)
- [Google Map](https://www.google.com/maps)