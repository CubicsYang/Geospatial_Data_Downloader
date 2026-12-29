"""Shared download layer used by all downloaders in this project."""
import os
import re
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from tqdm import tqdm

# (seconds to connect, seconds to wait between two received chunks)
DEFAULT_TIMEOUT = (10, 60)
DEFAULT_RETRIES = 3
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_RETRY_WAIT = 60
CHUNK_SIZE = 64 * 1024

# error is None on success, otherwise a DownloadError
DownloadResult = namedtuple('DownloadResult', ['url', 'path', 'error'])


class DownloadError(Exception):
    """A file could not be downloaded. status_code is None if there was no HTTP response."""

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def fetch(url, read, session=None, timeout=DEFAULT_TIMEOUT, retries=DEFAULT_RETRIES, **request_kwargs):
    """Request a URL and return read(response)

    Connection problems (also while reading) and the status codes in RETRY_STATUS_CODES
    are retried with increasing waits.

    Args:
        url (str): URL to request
        read (callable): given the streamed requests.Response of a successful request, returns the result
        session (requests.Session): session to reuse connections
        timeout (number or tuple): passed to requests
        retries (int): number of extra attempts after the first one
        **request_kwargs: passed to requests, e.g. headers

    Raises:
        DownloadError: if the request failed
    """
    get = (session or requests).get
    for attempt in range(retries + 1):
        retry_after = None
        try:
            with get(url, stream=True, timeout=timeout, **request_kwargs) as response:
                if response.status_code == 200:
                    return read(response)
                error = DownloadError(f"HTTP {response.status_code} for {_redact(url)}: {_error_text(response)}",
                                      response.status_code)
                if response.status_code not in RETRY_STATUS_CODES:
                    raise error
                retry_after = response.headers.get('Retry-After')
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as e:
            error = DownloadError(f"{type(e).__name__} for {_redact(url)}: {_redact(str(e))}")
        except requests.RequestException as e:
            # "from None": the original message may contain an API key
            raise DownloadError(f"{type(e).__name__} for {_redact(url)}: {_redact(str(e))}") from None
        if attempt < retries:
            time.sleep(_retry_wait(attempt, retry_after))
    raise error


def download_file(url, output_path, session=None, is_complete=os.path.exists, **fetch_kwargs):
    """Download one file

    The data is written to '<output_path>.part' and renamed once complete, so output_path
    never holds a partial file.

    Args:
        url (str): file URL
        output_path (str): where to save the file; missing directories are created
        session (requests.Session): session to reuse connections
        is_complete (callable): given output_path, tells if it was already downloaded and can be kept
        **fetch_kwargs: passed to fetch, e.g. timeout, retries or headers

    Returns:
        str: output_path

    Raises:
        DownloadError: if the file could not be downloaded
    """
    if not is_complete(output_path):
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        fetch(url, lambda response: _save(response, output_path), session=session, **fetch_kwargs)
    return output_path


def download_many(jobs, max_workers=4, session=None, **download_kwargs):
    """Download several files in parallel threads

    A failed file does not stop the others.

    Args:
        jobs (iterable): (url, output_path) pairs
        max_workers (int): number of parallel downloads
        **download_kwargs: passed to download_file

    Returns:
        list: one DownloadResult per distinct output_path, in the order of jobs
    """
    # two threads must never write the same file
    jobs = list({path: (url, path) for url, path in jobs}.values())
    own_session = session is None
    if own_session:
        session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(pool_maxsize=max_workers)
        session.mount('http://', adapter)
        session.mount('https://', adapter)

    def run(job):
        url, path = job
        try:
            download_file(url, path, session=session, **download_kwargs)
            return DownloadResult(_redact(url), path, None)
        except DownloadError as e:
            return DownloadResult(_redact(url), path, e)

    executor = ThreadPoolExecutor(max_workers)
    try:
        futures = [executor.submit(run, job) for job in jobs]
        with tqdm(total=len(jobs)) as pbar:
            for future in as_completed(futures):
                future.result()  # stop at unexpected errors such as a full disk
                pbar.update(1)
        return [future.result() for future in futures]
    finally:
        # on Ctrl+C or an unexpected error, do not start the remaining downloads
        executor.shutdown(cancel_futures=True)
        if own_session:
            session.close()


def download_files(urls, output_dir, **kwargs):
    """Download files into output_dir, named after the last part of each URL. See download_many."""
    return download_many([(url, os.path.join(output_dir, url.split('/')[-1])) for url in urls], **kwargs)


def print_summary(results, max_errors=10):
    """Print how many downloads succeeded and why the others failed"""
    errors = [result.error for result in results if result.error]
    print(f"{len(results) - len(errors)} of {len(results)} files are ready")
    for error in errors[:max_errors]:
        print(f"Failed: {error}")
    if len(errors) > max_errors:
        print(f"... and {len(errors) - max_errors} more failures")


def paths_or_raise(results):
    """Return the paths of a list of DownloadResult, or raise DownloadError if any of them failed"""
    errors = [result.error for result in results if result.error]
    if errors:
        raise DownloadError(f"{len(errors)} of {len(results)} files failed, run again to download only those. "
                            f"First error: {errors[0]}")
    return [result.path for result in results]


def _save(response, output_path):
    part_path = output_path + '.part'
    try:
        size = 0
        with open(part_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                f.write(chunk)
                size += len(chunk)
        # not every requests/urllib3 version notices a connection that was closed too early
        expected = response.headers.get('Content-Length')
        if expected and not response.headers.get('Content-Encoding') and size != int(expected):
            raise requests.ConnectionError(f"received {size} of {expected} bytes")
        os.replace(part_path, output_path)
    except BaseException:
        if os.path.exists(part_path):
            os.remove(part_path)
        raise


def _retry_wait(attempt, retry_after):
    if retry_after and retry_after.isdigit():
        return min(int(retry_after), MAX_RETRY_WAIT)
    return min(2 ** attempt, MAX_RETRY_WAIT)


def _error_text(response):
    """The start of the error page, which often explains the problem"""
    try:
        body = next(response.iter_content(chunk_size=300), b'')
    except requests.RequestException:
        body = b''
    return _redact(' '.join(body.decode('utf-8', 'replace').split())) or response.reason


def _redact(text):
    return re.sub(r'(?i)((?:api_?key|token|username|password)=)[^&\s]+', r'\1***', text)
