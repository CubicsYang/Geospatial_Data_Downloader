"""Moved to geodl.sources.gem15, this file only keeps old imports working"""
import os
import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from geodl.sources.gem15 import GEM15Downloader
