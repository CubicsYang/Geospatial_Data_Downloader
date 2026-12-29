"""Moved to geodl.sources.google_tiles, this file only keeps old imports working"""
import os
import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from geodl.sources.google_tiles import Google_Map_downloader
