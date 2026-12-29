"""Moved to geodl.core.tiles and geodl.core.raster, this file only keeps old imports working"""
import os
import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from geodl.core.raster import CoordProjector, ProjectionDefiner
from geodl.core.tiles import CoordTransformer
