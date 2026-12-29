import os

import osmnx as ox
import requests

from geodl.core.bbox import BBox
from geodl.core.http import DownloadError

if int(ox.__version__.split('.')[0]) < 2:
    # older versions expect the bounding box in another order and would return a wrong area
    raise ImportError(f"osmnx 2 or newer is needed, found {ox.__version__}")


def download(bbox, output_dir='output', network_type='all'):
    """Download the OpenStreetMap road network inside a bounding box

    Args:
        bbox (BBox or tuple): (west, south, east, north) in degrees
        network_type (str): 'all', 'drive', 'walk' or 'bike', see osmnx

    Returns:
        list: paths of the GeoPackages with the nodes and the edges
    """
    bbox = BBox.of(bbox)
    extent = (bbox.west, bbox.south, bbox.east, bbox.north)
    name = '_'.join(map(str, extent))
    return _download(lambda: ox.graph_from_bbox(extent, network_type=network_type), output_dir, name, network_type)


def download_place(place, output_dir='output', network_type='all'):
    """Like download, but for a place name such as 'Nairobi, Kenya'"""
    name = place.replace(',', '').replace(' ', '_').replace('/', '_')
    return _download(lambda: ox.graph_from_place(place, network_type=network_type), output_dir, name, network_type)


def _download(get_graph, output_dir, name, network_type):
    try:
        graph = get_graph()
    except requests.RequestException as e:
        raise DownloadError(f"OpenStreetMap request failed: {e}") from e
    nodes, edges = ox.graph_to_gdfs(graph)
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for kind, gdf in (('nodes', nodes), ('edges', edges)):
        path = os.path.join(output_dir, f"osm_{network_type}_{name}_{kind}.gpkg")
        _without_lists(gdf.reset_index()).to_file(path, driver='GPKG')
        paths.append(path)
    return paths


def _without_lists(gdf):
    """GeoPackage has no list type. Merged road segments have lists: keep the first road
    class, id and direction, and join the values of other columns."""
    for column in gdf.columns.drop(gdf.geometry.name):
        if gdf[column].map(lambda value: isinstance(value, list)).any():
            if column in ('highway', 'osmid', 'reversed'):
                gdf[column] = gdf[column].map(lambda value: value[0] if isinstance(value, list) else value)
            else:
                gdf[column] = gdf[column].map(
                    lambda value: '; '.join(map(str, value)) if isinstance(value, list) else value)
    return gdf
