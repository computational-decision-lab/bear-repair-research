#!/usr/bin/env python3
"""Prepare an allowlisted standalone diagnostic archive without publishing it."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--version',choices=[1,2],type=int,default=1)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Preserve the earlier artifact')
    names = (['architecture/witness_ledger_v3.py','examples/witness_demo.py',
        'tests/test_witness_ledger.py','LICENSE'] if args.version==1 else
        ['architecture/witness_ledger_v4.py','examples/witness_demo_v2.py',
         'tests/test_witness_resource_v2.py','LICENSE'])
    files = {name:(ROOT/name).read_bytes() for name in names}
    readme='docs/WITNESS_RESOURCE.md' if args.version==1 else 'docs/WITNESS_RESOURCE_V2.md'
    files['README.md'] = (ROOT/readme).read_bytes()
    if args.version==2:
        files['CITATION.cff']=(ROOT/'resources/witness_v2/CITATION.cff').read_bytes()
    files['architecture/bear_witness_settings.json'] = b'{"compare_baseline": true}\n'
    manifest = {'created_utc':datetime.now(timezone.utc).isoformat(),
        'name':'BEAR witness diagnostics','artifact_version':args.version,
        'helper_version':3 if args.version==1 else 4,
        'scope':'Private review artifact; source-bound diagnostic fixtures, not evidence of model repair advantage.',
        'files':{name:{'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)} for name,data in sorted(files.items())}}
    files['manifest.json'] = (json.dumps(manifest,indent=2)+'\n').encode()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(args.output,'w',zipfile.ZIP_DEFLATED) as archive:
        for name,data in sorted(files.items()):
            archive.writestr(name,data)
    with zipfile.ZipFile(args.output) as archive:
        for name,item in manifest['files'].items():
            actual = archive.read(name)
            assert hashlib.sha256(actual).hexdigest() == item['sha256'] and len(actual) == item['bytes']
    print(json.dumps({'archive':str(args.output),'payload_files':len(manifest['files']),
        'bytes':args.output.stat().st_size,'sha256':hashlib.sha256(args.output.read_bytes()).hexdigest()}))


if __name__=='__main__':
    main()
