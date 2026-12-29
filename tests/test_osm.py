"""Offline tests, no network needed. Run from the project root: python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest
from unittest import mock

import geopandas as gpd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, ROOT)

try:
    import networkx as nx
    from geodl.sources import osm_roads
except ImportError as e:
    raise unittest.SkipTest(f'osm-roads is not installed: {e}')


class RoadsTest(unittest.TestCase):
    def test_nodes_and_edges_are_saved(self):
        graph = nx.MultiDiGraph(crs='EPSG:4326')
        graph.add_node(1, x=36.8, y=-1.3)
        graph.add_node(2, x=36.9, y=-1.2)
        graph.add_edge(1, 2, osmid=[7, 8], highway=['primary', 'secondary'], name=['A', 'B'], length=1.0)
        graph.add_edge(2, 1, osmid=9, highway='primary', name='A', length=1.0)
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(osm_roads.ox, 'graph_from_bbox', return_value=graph) as get:
                nodes, edges = osm_roads.download((36.8, -1.3, 36.9, -1.2), tmp, network_type='drive')
            self.assertEqual(get.call_args.args, ((36.8, -1.3, 36.9, -1.2),))
            self.assertEqual(len(gpd.read_file(nodes)), 2)
            saved = gpd.read_file(edges).sort_values('u')
        self.assertEqual(list(saved['highway']), ['primary', 'primary'])
        self.assertEqual(list(saved['name']), ['A; B', 'A'])
        self.assertEqual(list(saved['osmid']), [7, 9])


if __name__ == '__main__':
    unittest.main()
