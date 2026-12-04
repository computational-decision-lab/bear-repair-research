"""Compatibility CLI for the optional assertion contract inside a repair sandbox."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('installed_bear_contract', HERE / 'witness_contract_v1.py')
contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contract)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['check', 'recheck', 'status'])
    parser.add_argument('witness', nargs='?')
    args = parser.parse_args()
    root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
    state = Path(tempfile.gettempdir()) / 'bear-contract-state' / hashlib.sha256(str(root).encode()).hexdigest()[:16]
    log = state / 'contracts.jsonl'
    last = json.loads(log.read_text().splitlines()[-1]) if log.exists() else None
    if args.operation == 'status':
        current = contract.legacy_module().version(root)
        print(json.dumps({'status': 'no_check' if last is None else
                          'fresh' if current == last.get('source_version_after') else 'stale',
                          'last': last, 'semantic_relevance': 'unassessed'}))
        return
    if args.operation == 'recheck':
        if last is None or not last.get('witness_sha256'):
            raise ValueError('No frozen check exists; run check first')
        witness = state / (last['witness_sha256'] + '.py')
    elif args.witness:
        witness = Path(args.witness)
    else:
        parser.error('check requires a witness path')
    print(json.dumps(contract.evaluate(root, state, witness), indent=2))


if __name__ == '__main__':
    main()
