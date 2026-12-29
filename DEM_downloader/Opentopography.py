import requests
import os
import sys
from urllib.parse import urlencode
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
import Utils.download_util as download_util

FILE_EXTENSIONS = {'GTiff': 'tif', 'HFA': 'img', 'AAIGrid': 'asc'}
# The server prepares the whole DEM before it sends the first byte
TIMEOUT = (10, 600)

class OpenTopographyDownloader:
    """
    A class to download Digital Elevation Models (DEMs) from OpenTopography.
    Attributes:
    -----------
    dem_type : str
        The type of DEM to download ('globaldem' or 'usgsdem').
    datasetName_list : list
        List of available datasets for the specified DEM type.
    base_url : str
        Base URL for the OpenTopography API.
    session : requests.Session
        Session object for making HTTP requests.
    api_key : str
        API key for accessing the OpenTopography API.
    output_dir : str
        Directory to save the downloaded DEM files.
    The single-dataset methods return the path of the file and raise DownloadError on failure.
    The multi-dataset methods return a list with one DownloadResult per dataset.
    Methods:
    --------
    __init__(self, api_key='demoapikeyot2022', dem_type='globaldem', output_dir=r'output'):
        Initializes the downloader with the specified API key, DEM type, and output directory.
    get_datasetName_list(self):
        Returns the list of available datasets for the specified DEM type.
    file_format_extension_mappping(self, format):
        Maps the specified file format to its corresponding file extension.
    download_global_DEM(self, south, north, west, east, format='GTiff', datasetName='COP30'):
        Downloads a global DEM for the specified bounding box and dataset name.
    download_usgs_DEM(self, south, north, west, east, format='GTiff', datasetName='USGS10m'):
        Downloads a USGS DEM for the specified bounding box and dataset name.
    download_global_DEMs(self, south, north, west, east, format='GTiff', datasetNames=['COP30', 'SRTMGL1', 'SRTMGL3']):
        Downloads multiple global DEMs for the specified bounding box and dataset names.
    download_usgs_DEMs(self, south, north, west, east, format='GTiff', datasetNames=['USGS30m', 'USGS10m', 'USGS1m']):
        Downloads multiple USGS DEMs for the specified bounding box and dataset names.
    """
    
    def __init__(self, api_key='demoapikeyot2022', dem_type='globaldem', output_dir=r'output'):
        self.dem_type = dem_type
        if dem_type == 'globaldem':
            datasetName_list = ['SRTMGL1', 'SRTMGL3', 'SRTMGL1_E', 'AW3D30', 'AW3D30_E', 'SRTM15Plus', 'NASADEM', 'COP30','COP90', 'EU_DTM', 'GEDI_L3', 'GEBCOIceTopo', 'GEBCOSubIceTopo']
            self.datasetName_list = datasetName_list
            self.base_url = 'https://portal.opentopography.org/API/globaldem'
        elif dem_type == 'usgsdem':
            datasetName_list = ['USGS30m', 'USGS10m', 'USGS1m']
            self.datasetName_list = datasetName_list
            self.base_url = 'https://portal.opentopography.org/API/usgsdem'
        else:
            raise ValueError("Invalid DEM type, please choose 'globaldem' or 'usgsdem'")
        self.session = requests.Session()
        self.api_key = api_key
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def get_dataset_name_list(self):
        return self.datasetName_list

    # Backward-compatible alias
    def get_datasetName_list(self):
        return self.get_dataset_name_list()
    
    def file_format_extension_mapping(self, output_format):
        if output_format not in FILE_EXTENSIONS:
            raise ValueError(f"Output format {output_format} not supported, choose from {list(FILE_EXTENSIONS)}")
        return FILE_EXTENSIONS[output_format]
    
    # Backward-compatible alias (keeps original typo)
    def file_format_extension_mappping(self, format):
        return self.file_format_extension_mapping(format)
        
    def _job(self, south, north, west, east, output_format, dataset_name):
        """Return the (url, output_path) of a request"""
        if dataset_name not in self.datasetName_list:
            raise ValueError(f"Dataset {dataset_name} not supported, choose from {self.datasetName_list}")
        file_extension = self.file_format_extension_mapping(output_format)
        query = urlencode({
            'demtype' if self.dem_type == 'globaldem' else 'datasetName': dataset_name,
            'south': south, 'north': north, 'west': west, 'east': east,
            'outputFormat': output_format, 'API_Key': self.api_key})
        filename = f"{dataset_name}_{south}_{north}_{west}_{east}.{file_extension}"
        return f"{self.base_url}?{query}", os.path.join(self.output_dir, filename)

    def _download_one(self, *job_args):
        url, output_path = self._job(*job_args)
        download_util.download_file(url, output_path, session=self.session, timeout=TIMEOUT)
        print(f"DEM is ready at {output_path}")
        return output_path

    def _download_several(self, south, north, west, east, output_format, dataset_names):
        jobs = [self._job(south, north, west, east, output_format, name) for name in dataset_names]
        # one at a time, the API limits the request rate
        results = download_util.download_many(jobs, max_workers=1, session=self.session, timeout=TIMEOUT)
        download_util.print_summary(results)
        return results

    def download_global_dem(self, south, north, west, east, output_format='GTiff', dataset_name='COP30'):
        return self._download_one(south, north, west, east, output_format, dataset_name)

    # Backward-compatible alias
    def download_global_DEM(self, south, north, west, east, format='GTiff', datasetName='COP30'):
        return self.download_global_dem(south, north, west, east, output_format=format, dataset_name=datasetName)

    def download_global_dems(self, south, north, west, east, output_format='GTiff', dataset_names=('COP30', 'SRTMGL1', 'SRTMGL3')):
        return self._download_several(south, north, west, east, output_format, dataset_names)

    # Backward-compatible alias
    def download_global_DEMs(self, south, north, west, east, format='GTiff', datasetNames=('COP30', 'SRTMGL1', 'SRTMGL3')):
        return self.download_global_dems(south, north, west, east, output_format=format, dataset_names=datasetNames)

    def download_usgs_dem(self, south, north, west, east, output_format='GTiff', dataset_name='USGS10m'):
        return self._download_one(south, north, west, east, output_format, dataset_name)

    # Backward-compatible alias
    def download_usgs_DEM(self, south, north, west, east, format='GTiff', datasetName='USGS10m'):
        return self.download_usgs_dem(south, north, west, east, output_format=format, dataset_name=datasetName)

    def download_usgs_dems(self, south, north, west, east, output_format='GTiff', dataset_names=('USGS30m', 'USGS10m', 'USGS1m')):
        return self._download_several(south, north, west, east, output_format, dataset_names)

    # Backward-compatible alias
    def download_usgs_DEMs(self, south, north, west, east, format='GTiff', datasetNames=('USGS30m', 'USGS10m', 'USGS1m')):
        return self.download_usgs_dems(south, north, west, east, output_format=format, dataset_names=datasetNames)

if __name__ == "__main__":
    south, north, west, east = 50, 50.1, 14.35, 14.6
    globaldem_downloader = OpenTopographyDownloader(dem_type='globaldem')
    globaldem_downloader.download_global_dems(south, north, west, east)
    globaldem_downloader.download_global_dem(south, north, west, east, dataset_name='SRTMGL1')
    south, north, west, east = 40.234, 40.24, -105.234, -105.223
    Your_API_Key = 'Your_API_Key'
    usgsdem_downloader = OpenTopographyDownloader(dem_type='usgsdem',api_key=f'{Your_API_Key}')
    usgsdem_downloader.download_usgs_dems(south, north, west, east)
    usgsdem_downloader.download_usgs_dem(south, north, west, east, dataset_name='USGS10m')


# Backward-compatible class alias
Opentopography_downloader = OpenTopographyDownloader
    