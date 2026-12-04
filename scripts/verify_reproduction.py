#!/usr/bin/env python3
"""Compare an independently recomputed Kaggle output with local audit records."""
import argparse
import hashlib
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output-directory', type=Path, default=Path('data/reproduce_latest'))
parser.add_argument('--version', type=int, required=True)
args = parser.parse_args()
local = Path('results/evidence_audit')
remote = args.output_directory / 'bear_reproduce/results/evidence_audit'
comparisons = {}
for path in sorted(local.glob('*.json')):
    expected = json.loads(path.read_text())
    observed = json.loads((remote / path.name).read_text())
    if path.name == 'summary.json':
        expected.pop('elapsed_seconds')
        observed.pop('elapsed_seconds')
    comparisons[path.name] = expected == observed
    if not comparisons[path.name]:
        raise ValueError(f'Independent reproduction mismatch: {path.name}')
companion = args.output_directory / 'bear_companion.zip'
pilot_comparison = None
sensitivity_comparisons = {}
release_path = Path('results/pilot/public_release.json')
if release_path.exists():
    release = json.loads(release_path.read_text())
    expected_pilot = json.loads(Path(release['analysis_file']).read_text())
    observed_pilot = json.loads((args.output_directory / 'bear_reproduce/results/pilot/recomputed_paired_analysis.json').read_text())
    pilot_comparison = expected_pilot == observed_pilot
    if not pilot_comparison:
        raise ValueError('Recomputed pilot statistics mismatch')
    for spec in release.get('sensitivity_analyses', []):
        expected = json.loads(Path(spec['analysis_file']).read_text())
        observed = json.loads((args.output_directory/'bear_reproduce'/spec['recomputed_output']).read_text())
        sensitivity_comparisons[spec['analysis_file']] = expected == observed
        if expected != observed:
            raise ValueError('Recomputed sensitivity statistics mismatch')
record = {
    'kernel': 'colinwangasia/gemma-bear-evidence-audit-reproduce',
    'version': args.version, 'status': 'COMPLETE',
    'comparisons_excluding_runtime_only': comparisons,
    'excluded_fields': {'summary.json': ['elapsed_seconds']},
    'companion_archive_sha256': hashlib.sha256(companion.read_bytes()).hexdigest(),
}
if pilot_comparison is not None:
    record['derived_pilot_statistics_match'] = pilot_comparison
    record['derived_sensitivity_statistics_match'] = sensitivity_comparisons
    record['pilot_statistics_caveat'] = 'Recomputes statistics only; does not independently rerun inference or patch validation.'
Path('results/reproduction_verification.json').write_text(json.dumps(record, indent=2) + '\n')
print(json.dumps(record, indent=2))
