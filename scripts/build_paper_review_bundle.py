#!/usr/bin/env python3
"""Prepare a new private review archive from explicit, content-limited sources."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ROUNDS = [
    ('initial_interfaces', 'development_analysis.json', 'architecture_development_v2'),
    ('interface_smoke_120s', 'smoke_v2_analysis.json', 'architecture_v2_smoke'),
    ('native_tools', 'native_v2_analysis.json', 'architecture_v2_native'),
    ('diagnostic_smoke_120s', 'smoke_v3_analysis.json', 'architecture_v3_smoke'),
    ('guarded_e4b', 'guarded_v4_analysis.json', 'architecture_v4_guarded'),
    ('guarded_12b', 'development_12b_v1_analysis.json', 'architecture_12b_v1'),
    ('staged_e4b', 'sequential_v1_analysis_v2.json', 'architecture_sequential_v1'),
    ('staged_12b', 'sequential_12b_v1_analysis.json', 'architecture_12b_sequential_v1'),
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--include-witness', action='store_true')
    parser.add_argument('--execution-audits', action='store_true')
    parser.add_argument('--phase-budgets', action='store_true')
    parser.add_argument('--include-contract', action='store_true')
    parser.add_argument('--real-check-replay', type=Path)
    parser.add_argument('--additional-round', nargs=3, action='append', default=[],
                        metavar=('NAME', 'ANALYSIS_BASENAME', 'DATA_DIRECTORY'))
    parser.add_argument('--figures', nargs='+', default=['definition_coverage.png', 'sequential_12b_v1.png'])
    parser.add_argument('--label', default='v2')
    args = parser.parse_args()
    if args.phase_budgets and not args.execution_audits:
        raise ValueError('Phase-budget reproduction requires the execution audits')
    args.revision = args.revision.resolve()
    if args.output.exists():
        raise FileExistsError('Preserve earlier review archives')
    payload = {}
    provenance = {}

    def record(path):
        provenance[str(path.relative_to(ROOT))] = digest(path)

    def add(name, path):
        if path.is_symlink() or not path.is_file():
            raise ValueError('Expected a regular allowlisted file: ' + str(path))
        payload[name] = path.read_bytes()
        record(path)

    measurements = {'rounds': [], 'representation': {}, 'qualification': {}}
    expected = {'rounds': {}, 'representation': {}, 'qualification': {}}
    rounds = list(ROUNDS)
    if args.include_witness:
        rounds.append(('source_bound_witness', 'witness_v2_analysis.json', 'architecture_witness_v2'))
    for name, analysis_name, directory in args.additional_round:
        if (Path(analysis_name).name != analysis_name or Path(directory).name != directory
                or not analysis_name.endswith('.json') or name in {r[0] for r in rounds}):
            raise ValueError('Additional round needs unique label and local basenames')
        rounds.append((name, analysis_name, directory))
    for name, analysis_name, directory in rounds:
        analysis_path = ROOT / 'results/architecture_v1' / analysis_name
        manifest_path = ROOT / 'data' / directory / 'run_manifest.json'
        analysis, manifest = json.loads(analysis_path.read_text()), json.loads(manifest_path.read_text())
        if not analysis['review_complete'] or analysis['manifest_sha256'] != digest(manifest_path):
            raise ValueError('Only completely reviewed, hash-bound rounds may enter the snapshot')
        rows = [{key: row[key] for key in ['instance_id', 'policy', 'status', 'patch_chars', 'executed_runtime_operations',
                                           'agent_phase_seconds_including_setup']} for row in analysis['rows']]
        contrasts = [{'name': key, 'control': val['control'], 'candidate': val['candidate']} for key, val in analysis['pairwise'].items()]
        measurements['rounds'].append({'name': name, 'model': manifest['plan']['model'],
                                        'per_task_seconds': manifest['plan']['per_task_seconds'],
                                        'seed': manifest['plan']['seed'], 'policies': manifest['plan']['policies'],
                                        'task_ids': [t['instance_id'] for t in manifest['plan']['tasks']],
                                        'rows': rows, 'contrasts': contrasts,
                                        'recorded_cost_policies': [p for p, val in analysis['aggregates'].items()
                                                                   if 'total_observed_agent_seconds_including_setup' in val]})
        expected['rounds'][name] = {'aggregates': analysis['aggregates'],
                                  'comparisons': {key: val['analysis']['repair_comparison'] for key, val in analysis['pairwise'].items()}}
        record(analysis_path)
        record(manifest_path)

    if args.execution_audits:
        measurements['execution'] = {'staged': {}, 'witness': {}}
        expected['execution'] = {'staged': {}, 'witness': {}}
        for label, filename in [('e4b', 'sequential_v1_workflow_activation.json'),
                                ('12b', 'sequential_12b_v1_workflow_activation.json')]:
            path = ROOT / 'results/architecture_v1' / filename
            audit = json.loads(path.read_text())
            fields = ['instance_id', 'policy', 'trace_present', 'trace_sha256',
                      'draft_phase_observed', 'verify_phase_observed']
            measurements['execution']['staged'][label] = [{k: row[k] for k in fields}
                                                         for row in audit['records']]
            expected['execution']['staged'][label] = {
                p: {k: row[k] for k in ['assigned', 'traces_present',
                                        'draft_phase_observed', 'verify_phase_observed']}
                for p, row in audit['totals'].items()}
            record(path)
        path = ROOT / 'results/architecture_v1/witness_v2_execution_analysis_v4.json'
        audit = json.loads(path.read_text())
        if not audit['all_assigned_traces_reviewed']:
            raise ValueError('Incomplete witness execution audit')
        fields = ['instance_id', 'policy', 'external_status', 'raw_result_sha256', 'trace_sha256',
                  'installer_calls', 'helper_check_calls', 'helper_status_queries',
                  'agent_phase_seconds_including_setup']
        measurements['execution']['witness']['records'] = [{k: row[k] for k in fields}
                                                           for row in audit['records']]
        expected['execution']['witness'] = audit['aggregates']
        record(path)

        if args.phase_budgets:
            measurements['execution']['phase_budget'] = {}
            expected['execution']['phase_budget'] = {}
            for label in ['e4b', '12b']:
                path = ROOT / ('results/architecture_v1/sequential_' + label + '_phase_budget_v1.json')
                budget = json.loads(path.read_text())
                fields = ['instance_id', 'policy', 'raw_result_sha256', 'trace_sha256', 'phases',
                          'configured_task_seconds', 'remaining_at_first_observed_verifier_event_s',
                          'session_timeout_recorded']
                measurements['execution']['phase_budget'][label] = [
                    {key: row[key] for key in fields} for row in budget['records']]
                expected['execution']['phase_budget'][label] = budget['summary']
                record(path)

    audit_root = ROOT / 'results/evidence_audit'
    per_task_path = audit_root / 'per_task.json'
    task_fields = ['instance_id', 'repo', 'graph_present', 'all_reference_modules_represented', 'changed_module_hit_at_10']
    measurements['representation']['per_task'] = [{k: row[k] for k in task_fields} for row in json.loads(per_task_path.read_text())]
    record(per_task_path)
    measurements['representation']['snapshots'] = []
    for name in ['source_snapshot.json', 'fastapi_14479_source_snapshot.json']:
        path = audit_root / name
        snapshot = json.loads(path.read_text())
        measurements['representation']['snapshots'].append({'instance_id': snapshot['instance_id'],
            'coverage': {kind: {key: snapshot['coverage'][kind][key] for key in ['source_definitions', 'ids_present_in_graph']}
                         for kind in ['class', 'sync_function', 'async_function']}})
        record(path)
    summary_path = audit_root / 'summary.json'
    summary = json.loads(summary_path.read_text())
    expected['representation'] = {'overall': {'tasks': summary['overall']['tasks'], 'graphs': summary['overall']['tasks_with_graph'],
        'all_changed_modules_represented': summary['overall']['tasks_with_all_reference_modules_represented'],
        'changed_module_hit_at_10': summary['overall']['changed_module_hits']['10']},
        'by_repository': {repo: {'tasks': val['tasks'], 'changed_module_hit_at_10': val['changed_module_hits']['10']} for repo, val in summary['by_repo'].items()},
        'two_snapshot_coverage': {'class': {'source_definitions': 198, 'ids_present_in_graph': 198},
                                 'sync_function': {'source_definitions': 809, 'ids_present_in_graph': 798},
                                 'async_function': {'source_definitions': 139, 'ids_present_in_graph': 0}}}
    record(summary_path)
    qualification_path = ROOT / 'results/architecture_v1/public_qualifications_v1.json'
    qualification = json.loads(qualification_path.read_text())
    measurements['qualification'] = {'environment_sha256': qualification['environment_sha256'],
        'tasks': {task: {key: row[key] for key in ['eligible', 'reason']} for task, row in qualification['tasks'].items()}}
    summary_path = ROOT / 'results/architecture_v1/public_qualification_summary_v1.json'
    summary = json.loads(summary_path.read_text())
    expected['qualification'] = {key: summary[key] for key in ['tasks', 'qualified', 'reasons']}
    expected['qualification']['by_repository_prefix'] = {repo: {'qualified': val.get('qualified', 0), 'ineligible': val.get('ineligible', 0)}
                                                        for repo, val in summary['by_repository_prefix'].items()}
    record(qualification_path)
    record(summary_path)

    if args.real_check_replay:
        path = args.real_check_replay.resolve()
        replay = json.loads(path.read_text())
        if replay['schema'] != 'bear-check/real-replay-summary/v1':
            raise ValueError('Unknown replay summary schema')
        measurements['real_check_replay'] = replay['records']
        expected['real_check_replay'] = replay['summary']
        add('real_check_replay_summary.json', path)

    add('paper/kaggle_writeup.md', args.revision / 'kaggle_writeup.md')
    add('paper/bear_paper.pdf', args.revision / 'manuscript/bear_paper.pdf')
    add('paper/bear_latex_source.zip', args.revision / 'manuscript/bear_latex_source.zip')
    add('reproduce.py', ROOT / 'resources/reproduce_evidence.py')
    add('audit_tools/workflow_activation.py', ROOT / 'scripts/workflow_activation.py')
    add('audit_tools/check_request_audit.py', ROOT / 'scripts/check_request_audit.py')
    add('LICENSE', ROOT / 'LICENSE')
    add('witness_diagnostics_v2.zip', ROOT / 'artifacts/bear_witness_diagnostics_v2.zip')
    if args.include_contract:
        add('bearcheck_0_3_3.zip', ROOT / 'artifacts/bearcheck_0_3_3.zip')
        add('diagnostic_comparison.json', ROOT / 'results/evidence_contract_v1/conformance_v1.json')
        add('diagnostic_plan.json', ROOT / 'configs/evidence_contract_conformance_v1.json')
        add('diagnostic_remote_verification.json', ROOT / 'results/evidence_contract_v1/remote_v1_verified.json')
    for name in args.figures:
        if Path(name).name != name or not name.endswith('.png'):
            raise ValueError('Figure must be an allowlisted local PNG basename')
        add('paper/figures/' + name, args.revision / 'figures' / name)
    payload['measurements.json'] = (json.dumps(measurements, indent=2) + '\n').encode()
    payload['expected.json'] = (json.dumps(expected, indent=2) + '\n').encode()
    payload['source_provenance.json'] = (json.dumps(provenance, indent=2) + '\n').encode()
    payload['README.md'] = f'''# BEAR paper review snapshot {args.label}

Private, versioned review materials; not a public release or a submitted Writeup.

Run with Python 3.10 or newer, without external dependencies:

    python reproduce.py

This checks every allowlisted payload hash, recomputes all {len(rounds)} architecture
rounds' counts/reported costs/paired statistics, and checks the 129-task representation
and evaluation-qualification arithmetic against canonical derived results.
The bundled rounds contain {sum(len(r['rows']) for r in measurements['rounds'])} assignments.
The original nine development rounds reuse six issues; prospective cohorts, when
included, are separate rounds with their full registered denominators. Repeated
assignments are not independent tasks. Positive development differences do not
establish general superiority.

The inputs are content-limited derived measurements. No problem statements,
reference patches, external tests, model weights, raw agent traces, official
source repositories, credentials, or cached packages are included. Reproducing
arithmetic does not independently verify the source observations or rerun the
models. Source record hashes permit linking an authorized private audit to
this snapshot; hashes alone are not open-data access.

For a data-free executable example, extract witness_diagnostics_v2.zip and
follow its README. Its eleven subprocess fixtures exercise mechanical source
provenance and freshness, not repair performance or semantic relevance.
audit_tools contains two standalone JSON/ATIF audit utilities. Run --help;
they require your own run_manifest/request logs or traces in the documented
layout, and contain no private traces. Reported phase activation and valid
tool delivery are not proof of useful verification.

When present, bearcheck_0_3_3.zip adds an installable API/CLI, versioned schema,
and a one-command offline rerun (`python reproduce.py`) of all 64 designed
diagnostic cases, seven subprocess checks, demo and packaged-CLI integration.
All known semantic counterexamples and unsupported valid checks remain visible.
This independently executable resource does not establish general diagnostic
accuracy, repair gains, outside adoption or a public release. Phase-budget
aggregates, when included, reproduce observed event timing and token arithmetic;
the first recorded verifier event is not its exact start time.

When real_check_replay_summary.json is present, the arithmetic rerun includes
every registered retrospective check invocation and its unsupported shapes,
judgments and measured costs. It does not rerun the private checks or distribute
their bodies. All ten invocations are exposed development data: four reused
issues and eight unique scripts, with zero supported shapes and no improved
outer judgment. Synthetic conformance must not conceal this coverage failure.

The paper's original sources are cited in its References. Diagnostic code is
Apache-2.0-licensed; competition data and third-party models are not redistributed.
Do not attach private experimental kernels as public Writeup resources.
'''.encode()
    manifest = {'created_utc': datetime.now(timezone.utc).isoformat(),
                'files': {name: {'bytes': len(value), 'sha256': hashlib.sha256(value).hexdigest()} for name, value in payload.items()},
                'scope': 'Private review snapshot. Derived arithmetic and standalone diagnostics, not a model rerun or public release.'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, value in payload.items():
            archive.writestr(name, value)
        archive.writestr('bundle_manifest.json', json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'archive': str(args.output), 'payload_files': len(payload), 'bytes': args.output.stat().st_size,
                      'sha256': digest(args.output)}, indent=2))


if __name__ == '__main__':
    main()
