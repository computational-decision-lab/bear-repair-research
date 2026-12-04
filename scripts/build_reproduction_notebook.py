#!/usr/bin/env python3
"""Create a CPU-only notebook that re-runs the audits on official inputs."""
import json
import base64
import gzip
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'kaggle/reproduce'
OUT.mkdir(parents=True,exist_ok=True)
scripts={name:(ROOT/'scripts'/name).read_text() for name in ['audit_evidence.py','audit_snapshot.py','verify_results.py']}
companion_paths = [p for directory in ['submission', 'configs', 'tests', 'scripts', 'docs', 'results/pilot']
                   for p in (ROOT/directory).rglob('*')
                   if p.is_file() and '__pycache__' not in p.parts and p.suffix in {'.py','.yaml','.json','.md','.lock'}]
companion_paths += [ROOT/name for name in ['README.md','LICENSE','THIRD_PARTY_NOTICES.md',
                    'kaggle_writeup.md','kaggle/run_experiment.py','kaggle/prepare_runtime.py',
                    'kaggle/prepare_test_runtime.py','kaggle/bootstrap_runtime.py',
                    'kaggle/run_verification.py','kaggle/configure_offline.py',
                    'kaggle/smoke/kernel-metadata.json','kaggle/smoke/runtime_check.py',
                    'kaggle/pilot/pilot.py','kaggle/pilot/kernel-metadata.json',
                    'kaggle/pilot/asset_hashes.json', 'manuscript/build_manifest.json',
                    'kaggle/verify/verify.py', 'kaggle/verify/kernel-metadata.json',
                    'kaggle/preflight/preflight.py', 'kaggle/preflight/kernel-metadata.json']]
companion_paths += [ROOT/name for name in ['kaggle/retry/retry.py', 'kaggle/retry/kernel-metadata.json']
                    if (ROOT/name).is_file()]
companion = {str(p.relative_to(ROOT)):p.read_text() for p in sorted(set(companion_paths))}
companion_encoded = base64.b64encode(gzip.compress(json.dumps(companion, ensure_ascii=False).encode(), mtime=0)).decode()
binary_paths = [ROOT/'manuscript/bear_paper.pdf', ROOT/'manuscript/bear_latex_source.zip']
binary_paths += list((ROOT/'manuscript/figures').glob('*'))
binary_assets = {str(p.relative_to(ROOT)):base64.b64encode(gzip.compress(p.read_bytes(),mtime=0)).decode()
                 for p in sorted(binary_paths) if p.is_file()}
setup='from pathlib import Path\nimport json, subprocess, sys\n'
setup+='SCRIPTS = '+repr(scripts)+'\n'
setup+="ROOT = Path('/kaggle/working/bear_reproduce')\nROOT.mkdir(parents=True, exist_ok=True)\n"
setup+="for name, source in SCRIPTS.items():\n    path = ROOT/'scripts'/name\n    path.parent.mkdir(parents=True, exist_ok=True)\n    path.write_text(source)\n"
setup+="DATA = Path('/kaggle/input/competitions/gemma-4-developer-agent')\nRESULTS = ROOT/'results'/'evidence_audit'\nassert (DATA/'tasks.jsonl').exists()\n"
cells=[]
def md(text):cells.append({'cell_type':'markdown','metadata':{},'source':text.splitlines(True)})
def code(text):cells.append({'cell_type':'code','metadata':{},'source':text.splitlines(True),'execution_count':None,'outputs':[]})
md('# BEAR: reproduce the evidence audit\n\nThis CPU-only notebook recomputes the paper’s 129-task graph audit and two source-snapshot checks from official competition inputs. It performs no model inference, training, or leaderboard submission. Changed-module hits are localization proxies, not patch-resolution scores. Runtime requires the competition input; the published outputs can be read independently.\n')
code(setup)
md('## Recompute issue-only localization and inferred module coverage\nThe retrieval function receives the problem statement and graph corpus only. Public reference changes form evaluator labels.\n')
code("subprocess.run([sys.executable, str(ROOT/'scripts/audit_evidence.py'), '--data', str(DATA), '--output', str(RESULTS)], check=True)\n")
md('## Compare source definitions with graph IDs\nThese probes cover HTTPX (`httpx`, `ahttpx`) and the selected FastAPI snapshot. A missing symbol ID does not establish that all code is absent from larger graph-node texts.\n')
code("for instance_id in ['httpx_3672', 'fastapi_14479']:\n    subprocess.run([sys.executable, str(ROOT/'scripts/audit_snapshot.py'), '--instance-id', instance_id, '--data', str(DATA), '--output', str(RESULTS)], check=True)\n")
md('## Verify the manuscript’s reported counts\nThis check aggregates newly recomputed records; it does not substitute a PASS metric for localization.\n')
code("subprocess.run([sys.executable, str(ROOT/'scripts/verify_results.py'), '--results', str(RESULTS)], check=True)\n")
md('## Companion implementation\nThe downloadable `bear_companion.zip` contains the original agent, matched control, frozen pilot configuration, analysis scripts, tests, manuscript, and derived verification-control records. It excludes raw test output and reference patches. No model weights, third-party wheels, or official raw data are redistributed. Runtime qualification and Gemma inference are separate kernels, not executed by this audit notebook. The prototype’s priorities are uncalibrated and its repair advantage is unproven.\n')
code('import hashlib, zipfile, base64, gzip\nCOMPANION = json.loads(gzip.decompress(base64.b64decode('+repr(companion_encoded)+')))\nBINARY_ASSETS = '+repr(binary_assets)+'''\nwith zipfile.ZipFile('/kaggle/working/bear_companion.zip','w',zipfile.ZIP_DEFLATED) as archive:
    for name, source in COMPANION.items():
        archive.writestr(name, source)
    for name, encoded in BINARY_ASSETS.items():
        archive.writestr(name, gzip.decompress(base64.b64decode(encoded)))
    for path in sorted(RESULTS.glob('*.json')):
        archive.write(path, 'results/evidence_audit/'+path.name)
    hashes = {name:hashlib.sha256(source.encode()).hexdigest() for name,source in COMPANION.items()}
    archive.writestr('source_hashes.json', json.dumps(hashes,indent=2))
print('Companion source files:',len(COMPANION))
print('Companion archive SHA256:',hashlib.sha256(Path('/kaggle/working/bear_companion.zip').read_bytes()).hexdigest())
''')
if 'results/pilot/public_release.json' in companion:
    md('## Recompute the reviewed pilot statistics\nThis cell recomputes the exploratory paired analysis from the released derived outcomes and qualification controls. It does not rerun model inference or independently validate patches. Raw patches and traces were reviewed separately; their hashes accompany the released records.\n')
    code('''release = json.loads(COMPANION['results/pilot/public_release.json'])
for name in ['scripts/pilot_results.py', 'scripts/analyze_pilot.py',
             release['qualification_file'], 'configs/analysis_plan.json']:
    target = ROOT/name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(COMPANION[name])
analyses = [{'paired_runs_file': release['paired_runs_file'],
             'analysis_file': release['analysis_file'],
             'recomputed_output': 'results/pilot/recomputed_paired_analysis.json'}]
analyses.extend(release.get('sensitivity_analyses', []))
for spec in analyses:
    for name in [spec['paired_runs_file'], spec['analysis_file']]:
        target = ROOT/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(COMPANION[name])
    derived_analysis = ROOT/spec['recomputed_output']
    subprocess.run([sys.executable, str(ROOT/'scripts/analyze_pilot.py'),
                    str(ROOT/spec['paired_runs_file']),
                    '--plan', str(ROOT/'configs/analysis_plan.json'),
                    '--qualification', str(ROOT/release['qualification_file']),
                    '--output', str(derived_analysis)], check=True)
    assert json.loads(derived_analysis.read_text()) == json.loads(COMPANION[spec['analysis_file']])
print('Released paired statistics reproduced exactly; external patch validity is a separate check.')
''')
md('## Provenance and interpretation\nOfficial input: https://www.kaggle.com/competitions/gemma-4-developer-agent . Methods and source: BEAR companion artifact, Apache-2.0. No API key or credential is embedded. The adaptive Gemma repair pilot is a separate experiment; this notebook supplies no evidence of an improved repair pass rate.\n')
nb={'cells':cells,'metadata':{'kernelspec':{'name':'python3','display_name':'Python 3','language':'python'},'language_info':{'name':'python'}},'nbformat':4,'nbformat_minor':5}
(OUT/'reproduce.ipynb').write_text(json.dumps(nb,indent=2)+'\n')
metadata={'id':'colinwangasia/gemma-bear-evidence-audit-reproduce', 'title':'Gemma BEAR Evidence Audit Reproduce',
          'code_file':'reproduce.ipynb','language':'python','kernel_type':'notebook','is_private':True,
          'enable_gpu':False,'enable_tpu':False,'enable_internet':False,
          'competition_sources':['gemma-4-developer-agent'],'dataset_sources':[], 'kernel_sources':[], 'model_sources':[]}
(OUT/'kernel-metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
print(json.dumps({'cells':len(cells),'gpu':False,'private':True,'bytes':(OUT/'reproduce.ipynb').stat().st_size}))
