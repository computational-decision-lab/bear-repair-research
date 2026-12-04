"""Executed after the official offline wheelhouse bootstrap and asset staging."""
import asyncio
import concurrent.futures
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback

import litellm
import torch
from adk_submission import VllmConfig, VllmServer, discover_adapters, validate_directory
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps._configs import EventsCompactionConfig
from swegemma.models import load_tasks
from swegemma.config import EvalConfig, build_submission_limits
from swegemma.evaluate import Evaluator

ROOT = Path('/kaggle/working')
PROJECT = ROOT / 'bear_project'
DATA = Path('/kaggle/input/competitions/gemma-4-developer-agent')
sys.path.insert(0, str(PROJECT / 'scripts'))
from build_submission import build
from pilot_results import classify, summarize
from sandbox_checks import configure_source_imports, environment_identity, SOURCE_IMPORT_POLICY
from preflight_submission import preflight

pilot = json.loads((PROJECT / 'configs/pilot.json').read_text())
manifest = {
    'pilot': pilot,
    'devices': [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())],
    'versions': {n: importlib.metadata.version(n) for n in ['swegemma', 'adk-submission', 'adk-eval-core', 'google-adk', 'vllm', 'torch']},
    'tasks_sha256': hashlib.sha256((DATA / 'tasks.jsonl').read_bytes()).hexdigest(),
    'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    'python': sys.version,
    'torch_cuda_version': torch.version.cuda,
    'source_hashes': {str(path.relative_to(PROJECT)): hashlib.sha256(path.read_bytes()).hexdigest()
                      for path in sorted(PROJECT.rglob('*'))
                      if path.is_file() and '__pycache__' not in path.parts},
    'sandbox': 'official_subprocess_development_backend',
    'note': 'Six-task single-seed paired pilot, not a competition leaderboard score. No LoRA. Shared tool set. Frozen selection and priorities.'
}
manifest['source_import_policy'] = SOURCE_IMPORT_POLICY
manifest['environment_sha256'], identity = environment_identity(ROOT / 'runtime_compatibility.json')
manifest['runner_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
manifest['task_input_hashes'] = {}
for selected in pilot['tasks']:
    prefix = selected['repo'].rsplit('/', 1)[-1].lower() + '_' + selected['base_commit']
    inputs = [DATA / 'graphs' / (prefix + '.json'),
              DATA / 'embeddings' / (prefix + '.npz'),
              DATA / 'snapshots' / (selected['instance_id'] + '.tgz')]
    records = {}
    for path in inputs:
        entry = {'exists': path.is_file()}
        if path.is_file():
            digest = hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
            entry.update(sha256=digest.hexdigest(), bytes=path.stat().st_size)
        records[str(path.relative_to(DATA))] = entry
    manifest['task_input_hashes'][selected['instance_id']] = records
(ROOT / 'environment_identity.json').write_text(json.dumps(identity, indent=2))
(ROOT / 'run_manifest.json').write_text(json.dumps(manifest, indent=2))
model_name = pilot['model']
model_path = Path('/kaggle/input/models/google/gemma-4/other') / model_name / '2'
assert model_path.exists()
manifest['model_config_sha256'] = hashlib.sha256((model_path / 'config.json').read_bytes()).hexdigest()
litellm.drop_params = True
limits, gen_constraints = build_submission_limits()
for policy in ['fixed', 'bear']:
    directory = ROOT / 'agents' / policy
    build(policy, directory)
    validate_directory(directory, limits=limits)
    check = asyncio.run(preflight(directory, model_name, limits, gen_constraints))
    manifest.setdefault('agent_compilation_preflight', {})[policy] = check
    print('AGENT PREFLIGHT', policy, json.dumps(check), flush=True)
    print('VALIDATED', policy, flush=True)

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from prometheus_fastapi_instrumentator import Instrumentator
app = FastAPI()
router = APIRouter()
router.add_api_route('/health', lambda: {'ok': True}, methods=['GET'])
app.include_router(router)
Instrumentator().instrument(app)
with TestClient(app) as client:
    response = client.get('/health')
    assert response.status_code == 200, response.text
manifest['serving_dependency_smoke_passed'] = True
print('SERVING DEPENDENCIES PASSED', flush=True)

server = VllmServer(VllmConfig(
    model=str(model_path), host='127.0.0.1', port=8000,
    tool_call_parser='gemma4', reasoning_parser='gemma4',
    max_model_len=32768, dtype='bfloat16', gpu_memory_utilization=.90,
    enable_auto_tool_choice=True, enable_lora=False,
    scheduler_reserve_full_isl=False, tensor_parallel_size=4,
    startup_timeout=1200,
))


def run_sync(function, **kwargs):
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(function(**kwargs))).result()


try:
    started = time.monotonic()
    server.start()
    manifest['server_startup_seconds'] = time.monotonic() - started
    print('SERVER READY', manifest['server_startup_seconds'], flush=True)
    models = server.create_model_registry(aliases=[model_name], model_prefix='openai/', api_key='EMPTY')
    evaluators = {}
    for policy in ['fixed', 'bear']:
        directory = ROOT / 'agents' / policy
        adapters = discover_adapters(str(directory))
        config = EvalConfig(
            tasks_path=DATA / 'tasks.jsonl', snapshots_dir=DATA / 'snapshots',
            results_dir=ROOT / 'results' / policy, submission_dir=directory,
            models=models, sandbox='subprocess',
            timeout_seconds=60, verification_timeout_seconds=300,
            max_time_minutes=pilot['per_task_seconds']/60,
            max_tool_calls=pilot['max_tool_calls'], max_turns=60,
            limits=limits, generation_constraints=gen_constraints,
            adapter_manifest=adapters,
            context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
            events_compaction_config=EventsCompactionConfig(
                compaction_interval=15, overlap_size=2, token_threshold=14336, event_retention_size=5),
            graph_dir=str(DATA / 'graphs'), embeddings_dir=str(DATA / 'embeddings'),
            wheels_dir=DATA / 'wheels', verbose=False,
        )
        evaluators[policy] = Evaluator(config)
        configure_source_imports(evaluators[policy].docker)
    task_map = {t.instance_id: t for t in load_tasks(DATA / 'tasks.jsonl')}
    summaries = []
    for index, selected in enumerate(pilot['tasks']):
        policies = ['fixed', 'bear'] if index % 2 == 0 else ['bear', 'fixed']
        for policy in policies:
            instance_id = selected['instance_id']
            print('START', index + 1, policy, instance_id, flush=True)
            tick = time.monotonic()
            try:
                result = run_sync(evaluators[policy].evaluate_task,
                                  task=task_map[instance_id], task_index=index+1, total_tasks=len(pilot['tasks']))
                row = result.model_dump(exclude={'trace'})
                row['instance_id'] = instance_id
                row['resolved'] = result.resolved
                row['policy'] = policy
                row['environment_sha256'] = manifest['environment_sha256']
                row['external_wall_seconds'] = time.monotonic() - tick
                target = ROOT / 'per_run' / policy / f'{instance_id}.json'
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps(row, indent=2, default=str))
                summary = {k: row.get(k) for k in ['instance_id','policy','resolved','test_exit_code','tool_calls','duration_seconds','external_wall_seconds','error_message','environment_sha256']}
                summary['patch_chars'] = len(result.agent_patch or '')
                summary['status'] = classify(row)
                summary['harness_resolved'] = result.resolved
                if summary['status'] not in {'accepted', 'rejected', 'agent_no_patch'}:
                    summary['resolved'] = None
            except Exception as exc:
                summary = {'instance_id': instance_id, 'policy': policy, 'resolved': None,
                           'status': 'infrastructure_error', 'error': str(exc),
                           'environment_sha256': manifest['environment_sha256'],
                           'external_wall_seconds': time.monotonic() - tick}
                (ROOT / f'error_{policy}_{instance_id}.txt').write_text(traceback.format_exc())
            summaries.append(summary)
            (ROOT / 'paired_runs.json').write_text(json.dumps(summaries, indent=2))
            (ROOT / 'paired_summary.json').write_text(json.dumps(summarize(summaries), indent=2))
            print('RESULT', json.dumps(summary, default=str), flush=True)
            # Preserve the server log even if a later task fails.
            if Path(server.log_path).exists():
                shutil.copyfile(server.log_path, ROOT / 'vllm_server.log')
    manifest['finished_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
finally:
    if Path(server.log_path).exists():
        shutil.copyfile(server.log_path, ROOT / 'vllm_server.log')
    (ROOT / 'run_manifest.json').write_text(json.dumps(manifest, indent=2))
    server.stop()
