"""Same-model, same-budget architecture comparisons through the official harness."""
import asyncio
import concurrent.futures
import hashlib
import importlib.metadata
import json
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

ROOT=Path('/kaggle/working')
PROJECT=ROOT/'bear_project'
DATA=Path('/kaggle/input/competitions/gemma-4-developer-agent')
sys.path.insert(0,str(PROJECT/'scripts'))
from build_architecture import build
from sandbox_checks import configure_source_imports, environment_identity, SOURCE_IMPORT_POLICY
from preflight_submission import preflight
from pilot_results import classify

plan=json.loads((PROJECT/'configs/pilot.json').read_text())
policies=plan['policies']
model_name=plan['model']
from_frozen_zips = 'archive_sha256' in plan
model_candidates=sorted({p.parent for p in Path('/kaggle/input').rglob('config.json')
                         if p.parent.name=='2' and p.parent.parent.name==model_name})
assert len(model_candidates)==1, f'Expected one model mount for {model_name}; found {len(model_candidates)}'
model_path=model_candidates[0]
manifest={'plan':plan,'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
          'devices':[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())],
          'versions':{n:importlib.metadata.version(n) for n in ['swegemma','adk-submission','adk-eval-core','google-adk','vllm','torch']},
          'source_import_policy':SOURCE_IMPORT_POLICY,
          'source_hashes':{str(p.relative_to(PROJECT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(PROJECT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts},
          'tasks_sha256':hashlib.sha256((DATA/'tasks.jsonl').read_bytes()).hexdigest(),
          'model_config_sha256':hashlib.sha256((model_path/'config.json').read_bytes()).hexdigest(),
          'sandbox':'official_subprocess_development_backend',
          'note':'Development architecture search; all tried variants and outcomes retained. No LoRA or labels are supplied to the agent.'}
manifest['environment_sha256'],identity=environment_identity(ROOT/'runtime_compatibility.json')
manifest['runner_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
manifest['task_input_hashes']={}
for task in plan['tasks']:
    prefix=task['repo'].rsplit('/',1)[-1].lower()+'_'+task['base_commit']
    paths=[DATA/'graphs'/(prefix+'.json'),DATA/'embeddings'/(prefix+'.npz'),DATA/'snapshots'/(task['instance_id']+'.tgz')]
    records={}
    for path in paths:
        if not path.is_file():
            records[str(path.relative_to(DATA))]={'exists':False}
            continue
        h=hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b''):
                h.update(chunk)
        records[str(path.relative_to(DATA))]={'exists':True,'sha256':h.hexdigest(),'bytes':path.stat().st_size}
    manifest['task_input_hashes'][task['instance_id']]=records
(ROOT/'environment_identity.json').write_text(json.dumps(identity,indent=2))
assert len(manifest['devices'])==4 and all('L4' in name for name in manifest['devices']), 'This experiment is frozen for four L4 GPUs'
litellm.drop_params=True
limits,gen_constraints=build_submission_limits()
if from_frozen_zips:
    from stage_main_time_budget import bundle_files, evaluation

    if manifest['environment_sha256'] != plan['environment_sha256']:
        raise ValueError('Runtime environment no longer matches task qualification')
    manifest['effective_evaluation'] = {}

for policy in policies:
    directory=ROOT/'agents'/policy
    if from_frozen_zips:
        from adk_submission.discovery import discover_declared_models

        archive = (PROJECT / 'frozen_bundles' / (policy + '.zip')).read_bytes()
        if hashlib.sha256(archive).hexdigest() != plan['archive_sha256'][policy]:
            raise ValueError(f'ZIP mismatch for {policy}')
        for name, data in bundle_files(archive).items():
            path = directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        if set(discover_declared_models(directory)) != {model_name}:
            raise ValueError(f'Unexpected declared model for {policy}')
    else:
        build(policy,directory,model=model_name)
    validate_directory(directory,limits=limits)
    required={'get_status','submit_patch'}
    if policy not in {'concise','official_prompt','command','probe','early_patch','staged_history','staged_compact','budget_compact_256'}:
        required.add('run_skill_script')
    check=asyncio.run(preflight(directory,model_name,limits,gen_constraints,required_tool_names=required))
    manifest.setdefault('compilation',{})[policy]=check
    manifest.setdefault('built_agent_hashes',{})[policy]={str(p.relative_to(directory)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.rglob('*')) if p.is_file()}
    if from_frozen_zips and manifest['built_agent_hashes'][policy] != plan['expected_built_agent_hashes'][policy]:
        raise ValueError(f'Compiled agent files differ from ZIP-derived hashes for {policy}')
    if plan.get('frozen_selection'):
        assert manifest['built_agent_hashes'][policy]==plan['frozen_selection']['expected_built_agent_hashes'][policy], 'Frozen candidate assets changed'
        assert manifest['environment_sha256']==plan['frozen_selection']['environment_sha256'], 'Frozen environment changed'
    print('PREFLIGHT',policy,json.dumps(check),flush=True)
(ROOT/'run_manifest.json').write_text(json.dumps(manifest,indent=2))

# Log the schemas actually passed to the model client, not just compiler names.
# The wrapper is observational and is installed symmetrically for every policy.
import google.adk.models.lite_llm as lite_module
original_completion=lite_module.LiteLLMClient.acompletion
current_run={}
request_index=0


async def audited_completion(self,*args,**kwargs):
    global request_index
    request_index+=1
    tools=kwargs.get('tools') or []
    messages=kwargs.get('messages') or []
    historical_reasoning=[message for message in messages if isinstance(message,dict)
                          and any(message.get(key) for key in ('reasoning','reasoning_content'))]
    record={'index':request_index,**current_run,'tool_names':[t.get('function',{}).get('name') for t in tools if isinstance(t,dict)],
            'tool_schema_sha256':hashlib.sha256(json.dumps(tools,sort_keys=True,default=str).encode()).hexdigest(),
            'seed':kwargs.get('seed'),'temperature':kwargs.get('temperature'),'max_tokens':kwargs.get('max_tokens'),
            'max_completion_tokens':kwargs.get('max_completion_tokens'),
            'generation_parameters':{k:kwargs[k] for k in ['seed','temperature','top_p','top_k','max_tokens','max_completion_tokens','thinking_budget','thinking_config','reasoning_effort','extra_body'] if k in kwargs},
            'request_message_count':len(messages),
            'historical_reasoning_message_count':len(historical_reasoning),
            'started_monotonic':time.monotonic()}
    schema_directory=ROOT/'model_request_schemas'
    schema_directory.mkdir(exist_ok=True)
    schema_path=schema_directory/(record['tool_schema_sha256']+'.json')
    if not schema_path.exists():
        schema_path.write_text(json.dumps(tools,indent=2,default=str))
    try:
        result=await original_completion(self,*args,**kwargs)
        record['status']='returned'
        usage=getattr(result,'usage',None)
        if usage is not None:
            record['usage']=usage.model_dump() if hasattr(usage,'model_dump') else str(usage)
        return result
    except Exception as exc:
        record['status']='error'
        record['error_type']=type(exc).__name__
        raise
    finally:
        record['seconds']=time.monotonic()-record['started_monotonic']
        with (ROOT/'model_request_audit.jsonl').open('a') as stream:
            stream.write(json.dumps(record,default=str)+'\n')


lite_module.LiteLLMClient.acompletion=audited_completion
server_extra_args=[]
if model_name=='gemma-4-12b-it-qat-w4a16-ct':
    server_extra_args=['--hf-overrides',json.dumps({'architectures':['Gemma4ForCausalLM'],'model_type':'gemma4'})]
manifest['server_extra_args']=server_extra_args
server=VllmServer(VllmConfig(model=str(model_path),host='127.0.0.1',port=8000,
    tool_call_parser='gemma4',reasoning_parser='gemma4',max_model_len=32768,dtype='bfloat16',gpu_memory_utilization=.90,
    enable_auto_tool_choice=True,enable_lora=False,scheduler_reserve_full_isl=False,tensor_parallel_size=4,startup_timeout=1200,
    extra_args=server_extra_args))


def run_sync(function,**kwargs):
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda:asyncio.run(function(**kwargs))).result()


try:
    tick=time.monotonic()
    server.start()
    manifest['server_startup_seconds']=time.monotonic()-tick
    print('SERVER READY',manifest['server_startup_seconds'],flush=True)
    models=server.create_model_registry(aliases=[model_name],model_prefix='openai/',api_key='EMPTY')
    evaluators={}
    agent_phase_metrics={}
    for policy in policies:
        directory=ROOT/'agents'/policy
        budget = evaluation((directory / 'eval_config.yaml').read_bytes(),
                            plan['per_policy_minutes'][policy]) if from_frozen_zips else {
            'timeout_seconds': 60, 'max_tool_calls': plan['max_tool_calls'],
            'max_time_minutes': plan['per_task_seconds']/60, 'max_turns': plan.get('max_turns', 60)}
        config=EvalConfig(tasks_path=DATA/'tasks.jsonl',snapshots_dir=DATA/'snapshots',
            results_dir=ROOT/'results'/policy,submission_dir=directory,models=models,sandbox='subprocess',
            **budget,verification_timeout_seconds=300,limits=limits,generation_constraints=gen_constraints,
            adapter_manifest=discover_adapters(str(directory)),
            context_cache_config=ContextCacheConfig(min_tokens=2048,ttl_seconds=1800,cache_intervals=10),
            events_compaction_config=EventsCompactionConfig(compaction_interval=15,overlap_size=2,token_threshold=14336,event_retention_size=5),
            graph_dir=str(DATA/'graphs'),embeddings_dir=str(DATA/'embeddings'),wheels_dir=DATA/'wheels',verbose=False)
        if from_frozen_zips:
            effective = {'timeout_seconds': config.harness.command_timeout_seconds,
                         'max_tool_calls': config.budget.tool_calls,
                         'max_time_minutes': config.budget.time_minutes,
                         'max_turns': config.budget.turns}
            if effective != budget:
                raise ValueError(f'Runtime limits do not match ZIP for {policy}')
            manifest['effective_evaluation'][policy] = effective
            print('EFFECTIVE BUDGET', policy, json.dumps(effective), flush=True)
        evaluators[policy]=Evaluator(config)
        configure_source_imports(evaluators[policy].docker)
        original_agent_runner=evaluators[policy]._run_agent_sandbox
        async def observed_agent_runner(*args,_original=original_agent_runner,_policy=policy,**kwargs):
            task=kwargs.get('task') or (args[0] if args else None)
            tick=time.monotonic()
            try:
                return await _original(*args,**kwargs)
            finally:
                instance_id=getattr(task,'instance_id',current_run.get('instance_id'))
                entry={'policy':_policy,'instance_id':instance_id,
                       'seconds_including_setup_and_cleanup':time.monotonic()-tick,
                       'scope':'Agent sandbox phase only; external patch verification excluded.'}
                agent_phase_metrics[(_policy,instance_id)]=entry
                with (ROOT/'agent_phase_metrics.jsonl').open('a') as stream:
                    stream.write(json.dumps(entry)+'\n')
        evaluators[policy]._run_agent_sandbox=observed_agent_runner
    task_map={t.instance_id:t for t in load_tasks(DATA/'tasks.jsonl')}
    summaries=[]
    for index,selected in enumerate(plan['tasks']):
        scheduled_orders=plan.get('policy_order_by_task')
        if scheduled_orders is not None:
            # Confirmatory studies bind execution order to a separate frozen
            # schedule.  Missing or malformed assignments must fail before
            # model inference rather than silently falling back to rotation.
            instance_id=selected['instance_id']
            order=scheduled_orders.get(instance_id)
            assert order is not None, f'Missing frozen policy order for {instance_id}'
            assert set(order)==set(policies) and len(order)==len(policies), (
                f'Invalid frozen policy order for {instance_id}: {order}'
            )
        else:
            # Rotate order across tasks rather than always giving one policy cold KV.
            order=policies[index%len(policies):]+policies[:index%len(policies)]
        for policy in order:
            instance_id=selected['instance_id']
            current_run.clear();current_run.update(policy=policy,instance_id=instance_id)
            print('START',index+1,policy,instance_id,flush=True)
            tick=time.monotonic()
            try:
                result=run_sync(evaluators[policy].evaluate_task,task=task_map[instance_id],task_index=index+1,total_tasks=len(plan['tasks']))
                row=result.model_dump(exclude={'trace'})
                row.update(instance_id=instance_id,policy=policy,environment_sha256=manifest['environment_sha256'],external_wall_seconds=time.monotonic()-tick)
                row['agent_phase_metrics']=agent_phase_metrics.get((policy,instance_id))
                target=ROOT/'per_run'/policy/(instance_id+'.json')
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_text(json.dumps(row,indent=2,default=str))
                summary={k:row.get(k) for k in ['instance_id','policy','resolved','test_exit_code','tool_calls','total_llm_calls','duration_seconds','external_wall_seconds','error_message','environment_sha256']}
                summary.update(patch_chars=len(result.agent_patch or ''),status=classify(row),harness_resolved=result.resolved)
            except Exception as exc:
                summary={'instance_id':instance_id,'policy':policy,'resolved':None,'status':'infrastructure_error','error_type':type(exc).__name__,
                         'environment_sha256':manifest['environment_sha256'],'external_wall_seconds':time.monotonic()-tick}
                (ROOT/('error_'+policy+'_'+instance_id+'.txt')).write_text(traceback.format_exc())
            summaries.append(summary)
            (ROOT/'architecture_runs.json').write_text(json.dumps(summaries,indent=2))
            print('RESULT',json.dumps(summary,default=str),flush=True)
            if Path(server.log_path).exists():
                shutil.copyfile(server.log_path,ROOT/'vllm_server.log')
    manifest['finished_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
finally:
    if Path(server.log_path).exists():
        shutil.copyfile(server.log_path,ROOT/'vllm_server.log')
    (ROOT/'run_manifest.json').write_text(json.dumps(manifest,indent=2))
    server.stop()
