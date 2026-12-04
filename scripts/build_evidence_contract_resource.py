#!/usr/bin/env python3
"""Build an explicit allowlist for the offline assertion-contract study."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Preserve all previous resource versions')
    names = ['architecture/witness_ledger_v4.py', 'architecture/assertion_contract.py',
             'architecture/witness_contract_v1.py', 'examples/assertion_contract_demo.py',
             'scripts/run_evidence_conformance.py', 'tests/test_assertion_contract.py',
             'configs/evidence_contract_conformance_v1.json', 'LICENSE',
             'results/evidence_contract_v1/conformance_v1.json']
    files = {name: (ROOT / name).read_bytes() for name in names}
    files['README.md'] = (ROOT / 'docs/EVIDENCE_CONTRACT_V1.md').read_bytes()
    files['CITATION.cff'] = (ROOT / 'resources/evidence_contract_v1/CITATION.cff').read_bytes()
    files['architecture/bear_witness_settings.json'] = b'{"compare_baseline": true}\n'
    manifest = {'created_utc': datetime.now(timezone.utc).isoformat(),
                'resource_version': '0.3.0', 'model_calls': 0,
                'scope': 'Private review artifact; designed related diagnostic cases, no repair superiority or public-release claim.',
                'files': {name: {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
                          for name, data in sorted(files.items())}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(name, data)
        archive.writestr('manifest.json', json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'path': str(args.output), 'payloads': len(files),
                      'bytes': args.output.stat().st_size,
                      'sha256': hashlib.sha256(args.output.read_bytes()).hexdigest()}, indent=2))


if __name__ == '__main__':
    main()
