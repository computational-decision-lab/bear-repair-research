#!/usr/bin/env python3
"""Fetch official metadata/data with the installed Kaggle SDK; never log credentials."""
from __future__ import annotations

import argparse
import json
import os
import hashlib
import zipfile
import io
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


def client():
    from kagglesdk.kaggle_client import KaggleClient
    from kagglesdk.kaggle_env import KaggleEnv

    if not os.environ.get("KAGGLE_API_TOKEN"):
        token_path = Path.home() / ".kaggle/access_token"
        if not token_path.is_file():
            raise RuntimeError("Set KAGGLE_API_TOKEN or provide ~/.kaggle/access_token")
        os.environ["KAGGLE_API_TOKEN"] = token_path.read_text().strip()
    return KaggleClient(KaggleEnv.PROD)


def encode(obj):
    return json.loads(str(obj))


def download(api, name: str, destination: Path):
    import requests
    from kagglesdk.competitions.types.competition_api_service import ApiDownloadDataFileRequest

    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        return
    request = ApiDownloadDataFileRequest()
    request.competition_name = "gemma-4-developer-agent"
    request.file_name = quote(name, safe="")
    redirect = api.competitions.competition_api_client.download_data_file(request)
    response = requests.get(redirect.url, timeout=180)
    response.raise_for_status()
    content = response.content
    if content[:4] == b"PK\x03\x04" and not name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            candidates = [n for n in archive.namelist() if n == name or n.endswith("/" + name) or Path(n).name == Path(name).name]
            if len(candidates) != 1:
                raise ValueError(f"Unexpected members for {name}")
            content = archive.read(candidates[0])
    destination.write_bytes(content)
    print(json.dumps({"downloaded": name, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}))


def main():
    from kagglesdk.competitions.types.competition_api_service import (
        ApiListCompetitionsRequest,
        ApiListDataFilesRequest,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/official"))
    parser.add_argument("--download", nargs="*", default=[])
    parser.add_argument("--group", choices=["graphs", "embeddings"])
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.group:
        manifest = json.loads((args.output / "files.json").read_text())
        names = [f["name"] for page in manifest for f in page["files"] if f["name"].startswith(args.group + "/")]
        def fetch_one(name):
            with client() as api:
                download(api, name, args.output / name)
        with ThreadPoolExecutor(max_workers=4) as pool:
            for future in as_completed([pool.submit(fetch_one, name) for name in names]):
                future.result()
        return
    with client() as api:
        if args.download:
            for name in args.download:
                if Path(name).is_absolute() or ".." in Path(name).parts:
                    raise ValueError("Invalid file name")
                download(api, name, args.output / name)
            return
        request = ApiListCompetitionsRequest()
        request.search = "Gemma 4"
        meta = encode(api.competitions.competition_api_client.list_competitions(request))
        (args.output / "competitions.json").write_text(json.dumps(meta, indent=2) + "\n")
        for comp in meta["competitions"]:
            print(json.dumps({k: comp.get(k) for k in ["title", "deadline", "userHasEntered", "ref"]}))
        request = ApiListDataFilesRequest()
        request.competition_name = "gemma-4-developer-agent"
        request.page_size = 1000
        pages = []
        while True:
            page = encode(api.competitions.competition_api_client.list_data_files(request))
            pages.append(page)
            next_token = page.get("nextPageToken")
            if not next_token:
                break
            request.page_token = next_token
        (args.output / "files.json").write_text(json.dumps(pages, indent=2) + "\n")
        files = [file for page in pages for file in page.get("files", [])]
        print(json.dumps({"files": len(files), "total_bytes": sum(f["totalBytes"] for f in files)}))


if __name__ == "__main__":
    main()
