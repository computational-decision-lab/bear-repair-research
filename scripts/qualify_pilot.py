#!/usr/bin/env python3
"""Export derived empty-patch qualification without redistributing test output."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from pilot_results import classify


def qualify(directory, version, kernel='colinwangasia/gemma-bear-empty-patch-check-20261112'):
    manifest_path = directory / 'verification_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    probes = {(p['instance_id'], p.get('control', 'empty')): p for p in
              json.loads((directory / 'no_patch_import_probes.json').read_text())}
    tasks = {}
    for path in sorted((directory / 'no_patch_results').glob('*.json')):
        row = json.loads(path.read_text())
        if row.get('agent_patch'):
            raise ValueError(f'Qualification must use an empty patch: {path.stem}')
        status = classify(row)
        probe = probes.get((path.stem, 'empty'), {})
        origin = probe.get('import_is_from_workspace')
        if origin is not True:
            reason = 'target_import_outside_workspace' if origin is False else 'import_origin_unverified'
        elif status == 'accepted':
            reason = 'empty_patch_already_passes'
        elif status == 'rejected':
            reason = 'behavioral_failure_on_workspace_source'
        else:
            reason = 'verification_unavailable'
        reference_path = directory / 'reference_patch_results' / path.name
        reference_status = None
        reference_hash = None
        if reference_path.exists():
            reference = json.loads(reference_path.read_text())
            reference_status = classify(reference)
            reference_hash = hashlib.sha256(reference_path.read_bytes()).hexdigest()
        reference_origin = probes.get((path.stem, 'reference'), {}).get('import_is_from_workspace')
        negative_valid = reason == 'behavioral_failure_on_workspace_source'
        if negative_valid:
            if reference_status != 'accepted' or reference_origin is not True:
                reason = 'reference_patch_not_verified_on_workspace_source'
            elif not manifest.get('environment_sha256'):
                reason = 'environment_fingerprint_missing'
        output = row.get('test_output') or ''
        summaries = [line for line in output.splitlines()
                     if re.search(r'\b(?:passed|failed|errors?|skipped|xfailed)\b.*\bin\s+[0-9]', line)]
        summary_line = summaries[-1] if summaries else ''
        counts = {name: sum(map(int, re.findall(r'\b([0-9]+) ' +
                                               ('errors?' if name == 'errors' else name) + r'\b', summary_line)))
                  for name in ['passed', 'failed', 'skipped', 'xfailed', 'errors']}
        missing_dependencies = sorted(set(re.findall(r'\b(ujson|orjson) must be installed\b', output)) |
                                      set(re.findall(r"ModuleNotFoundError: No module named ['\"]([^'\"]+)", output)))
        imported = probe.get('imported_module_file')
        workspace = probe.get('workspace')
        module_path = (str(Path(imported).relative_to(workspace))
                       if imported and workspace and origin else None)
        tasks[path.stem] = {
            'eligible': reason == 'behavioral_failure_on_workspace_source',
            'negative_control_valid': negative_valid,
            'reason': reason, 'empty_patch_status': status,
            'test_exit_code': row.get('test_exit_code'), 'counts': counts,
            'import_is_from_workspace': origin,
            'workspace_module_path': module_path,
            'external_module_file': imported if origin is False else None,
            'raw_result_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'reference_patch_status': reference_status,
            'reference_import_is_from_workspace': reference_origin,
            'raw_reference_result_sha256': reference_hash,
            'missing_dependencies': missing_dependencies,
        }
    return {
        'kernel': kernel,
        'version': version,
        'environment_sha256': manifest.get('environment_sha256'),
        'source_import_policy': manifest.get('source_import_policy', 'native'),
        'verification_manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        'tasks': tasks,
        'note': 'Development-backend qualification only, not agent repair performance. '
                'Fingerprint-bearing qualification also requires a passing public-reference positive control.',
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--version', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--kernel', default='colinwangasia/gemma-bear-empty-patch-check-20261112')
    args = parser.parse_args()
    result = qualify(args.directory, args.version, args.kernel)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
