"""Moved to geodl.core.http, this file only keeps old imports working"""
import os
import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from geodl.core.http import DownloadError, DownloadResult, download_file, download_files, download_many, print_summary
