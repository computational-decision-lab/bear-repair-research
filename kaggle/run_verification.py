"""Qualify the frozen pilot's external tests with an empty agent patch on CPU."""
import asyncio
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys
import time
import shlex

from adk_submission import ModelRegistry
from swegemma.config import EvalConfig
from swegemma.evaluate import Evaluator
from swegemma.models import load_tasks
from adk_eval_core.tracing import SessionTrace

ROOT = Path('/kaggle/working')
PROJECT = ROOT / 'bear_project'
DATA = Path('/kaggle/input/competitions/gemma-4-developer-agent')
sys.path.insert(0, str(PROJECT / 'scripts'))
from pilot_results import classify
from sandbox_checks import configure_source_imports, environment_identity, SOURCE_IMPORT_POLICY

pilot = json.loads((PROJECT / 'configs/pilot.json').read_text())
manifest = {'purpose': 'Empty-patch test qualification; no inference or repair policy',
            'python': sys.version, 'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'versions': {name: importlib.metadata.version(name) for name in ['swegemma','adk-submission','torch']},
            'pilot_config_sha256': hashlib.sha256((PROJECT / 'configs/pilot.json').read_bytes()).hexdigest(),
            'sandbox': 'official_subprocess_development_backend'}
manifest['source_import_policy'] = SOURCE_IMPORT_POLICY
manifest['environment_sha256'], identity = environment_identity(ROOT / 'runtime_compatibility.json')
(ROOT / 'environment_identity.json').write_text(json.dumps(identity, indent=2))
(ROOT / 'verification_manifest.json').write_text(json.dumps(manifest, indent=2))
# Exercise the API dependency combination before spending another GPU session.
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
(ROOT / 'verification_manifest.json').write_text(json.dumps(manifest, indent=2))
config = EvalConfig(tasks_path=DATA / 'tasks.jsonl', snapshots_dir=DATA / 'snapshots',
                    results_dir=ROOT / 'no_patch_traces', submission_dir=PROJECT / 'unused_agent',
                    models=ModelRegistry(), sandbox='subprocess', skip_agent_patch=True,
                    wheels_dir=DATA / 'wheels', timeout_seconds=60, verification_timeout_seconds=300)
evaluator = Evaluator(config)
configure_source_imports(evaluator.docker)
tasks = {task.instance_id: task for task in load_tasks(DATA / 'tasks.jsonl')}
original_exec = evaluator.docker.exec
probes = []
current_task = None
current_control = 'empty'
probed_sandboxes = set()


def probed_exec(sandbox_id, command, **kwargs):
    if '--junitxml=' in command and sandbox_id not in probed_sandboxes:
        probed_sandboxes.add(sandbox_id)
        module = current_task.repo.rsplit('/', 1)[-1].lower()
        code = "import importlib,json,sys; m=importlib.import_module(" + repr(module) + "); print(json.dumps({'module':m.__name__,'file':m.__file__,'sys_path':sys.path}))"
        observed = original_exec(sandbox_id, 'python3 -c ' + shlex.quote(code), timeout=30)
        workspace = evaluator.docker.sandboxes[sandbox_id]['workspace']
        record = {'instance_id': current_task.instance_id, 'workspace': str(workspace),
                  'control': current_control,
                  'probe_exit_code': observed.exit_code, 'stdout': observed.stdout, 'stderr': observed.stderr}
        if observed.exit_code == 0:
            imported = json.loads(observed.stdout.strip())
            record['imported_module_file'] = imported['file']
            record['import_is_from_workspace'] = Path(imported['file']).resolve().is_relative_to(workspace.resolve())
        probes.append(record)
        (ROOT / 'no_patch_import_probes.json').write_text(json.dumps(probes, indent=2))
        print('IMPORT PROBE', json.dumps(record), flush=True)
    return original_exec(sandbox_id, command, **kwargs)


evaluator.docker.exec = probed_exec


async def reference_patch_runner(task, *args, **kwargs):
    # Evaluation-only positive control. No model is called or given this patch.
    assert task.patch, 'The public reference control requires a nonempty patch'
    return task.patch, None, SessionTrace()


evaluator._run_agent_sandbox = reference_patch_runner


async def main():
    global current_task, current_control
    rows = []
    reference_rows = []
    for i, selected in enumerate(pilot['tasks']):
        task = tasks[selected['instance_id']]
        current_task = task
        current_control = 'empty'
        config.skip_agent_patch = True
        print('EMPTY PATCH CHECK', task.instance_id, flush=True)
        result = await evaluator.evaluate_task(task, task_index=i+1, total_tasks=len(pilot['tasks']))
        row = result.model_dump(exclude={'trace'})
        assert not result.agent_patch
        path = ROOT / 'no_patch_results' / f'{task.instance_id}.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(row, indent=2, default=str))
        status = classify(row)
        summary = {'instance_id': task.instance_id, 'resolved': result.resolved,
                   'test_exit_code': result.test_exit_code, 'status': status,
                   'error_message': row.get('error_message'), 'duration_seconds': row.get('duration_seconds')}
        rows.append(summary)
        (ROOT / 'no_patch_checks.json').write_text(json.dumps(rows, indent=2))
        print('EMPTY PATCH RESULT', json.dumps(summary), flush=True)
        current_control = 'reference'
        config.skip_agent_patch = False
        print('REFERENCE PATCH CHECK', task.instance_id, flush=True)
        reference = await evaluator.evaluate_task(task, task_index=i+1, total_tasks=len(pilot['tasks']))
        row = reference.model_dump(exclude={'trace'})
        path = ROOT / 'reference_patch_results' / f'{task.instance_id}.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(row, indent=2, default=str))
        summary = {'instance_id': task.instance_id, 'resolved': reference.resolved,
                   'test_exit_code': reference.test_exit_code, 'status': classify(row)}
        reference_rows.append(summary)
        (ROOT / 'reference_patch_checks.json').write_text(json.dumps(reference_rows, indent=2))
        print('REFERENCE PATCH RESULT', json.dumps(summary), flush=True)


asyncio.run(main())
