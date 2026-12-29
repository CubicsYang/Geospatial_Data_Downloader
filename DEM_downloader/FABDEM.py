"""Moved to geodl.sources.fabdem, this file only keeps old imports working"""
import os
import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from geodl.sources.fabdem import FABDEMDownloader, FABDEM_downloader
