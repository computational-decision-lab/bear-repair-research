#!/usr/bin/env python3
"""Download paginated Kaggle outputs, optionally selecting small metadata files."""
import argparse
from fnmatch import fnmatch
from pathlib import Path

import requests

from fetch_competition import client


def fetch(kernel, destination, patterns):
    from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest
    owner, slug = kernel.split('/', 1)
    request = ApiListKernelSessionOutputRequest()
    request.user_name, request.kernel_slug, request.page_size = owner, slug, 100
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    written = []
    with client() as api:
        while True:
            response = api.kernels.kernels_api_client.list_kernel_session_output(request)
            for item in response.files:
                if not any(fnmatch(item.file_name, pattern) for pattern in patterns):
                    continue
                path = (root / item.file_name).resolve()
                if not path.is_relative_to(root):
                    raise ValueError('Output path escapes destination')
                path.parent.mkdir(parents=True, exist_ok=True)
                with requests.get(item.url, timeout=120, stream=True) as download:
                    download.raise_for_status()
                    with path.open('wb') as output:
                        for chunk in download.iter_content(1024 * 1024):
                            output.write(chunk)
                written.append(item.file_name)
            log_name = slug + '.log'
            if response.log and any(fnmatch(log_name, pattern) for pattern in patterns):
                (root / log_name).write_text(response.log)
            token = response.next_page_token
            if not token:
                break
            request.page_token = token
    print({'files_downloaded': len(written), 'destination': str(destination)})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel')
    parser.add_argument('destination', type=Path)
    parser.add_argument('--include', nargs='+', default=['*'])
    args = parser.parse_args()
    fetch(args.kernel, args.destination, args.include)
