#!/usr/bin/env python3
"""Build competition-format candidates without altering the frozen pilot agent."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from build_submission import build as build_original


def build(policy, destination, model=None):
    if destination.exists():
        raise FileExistsError('Build to a new directory to preserve experimental assets')
    if policy in {'thinking_256_matched', 'thought_history_off_matched'}:
        # New development-only contrasts. Preserve every prompt, tool, skill
        # and model byte; change exactly one sampling setting per candidate.
        build('matched_control', destination, model=model)
        path = destination / 'configs/sampling.yaml'
        text = path.read_text()
        old, new = (
            ('thinking_budget: 2048', 'thinking_budget: 256')
            if policy == 'thinking_256_matched'
            else ('include_thoughts: true', 'include_thoughts: false')
        )
        if text.count(old) != 1:
            raise ValueError('Expected exactly one frozen sampling baseline: ' + old)
        path.write_text(text.replace(old, new))
        archive = destination.with_suffix('.zip')
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
            for source in sorted(destination.rglob('*')):
                if source.is_file():
                    z.write(source, source.relative_to(destination))
        return archive
    if policy in {'budget_fixed_256', 'budget_compact_256'}:
        # Separate, registered factorial study. Prompts, permissions, model and
        # sampling stay byte-identical to the corresponding frozen workflow;
        # only the declared per-response thinking budget changes.
        parent = 'fixed' if policy == 'budget_fixed_256' else 'staged_compact'
        build(parent, destination, model=model)
        for path in destination.rglob('sampling.yaml'):
            text = path.read_text()
            if text.count('thinking_budget: 2048') != 1:
                raise ValueError('Expected the frozen 2048-token sampling baseline')
            path.write_text(text.replace('thinking_budget: 2048', 'thinking_budget: 256'))
        archive = destination.with_suffix('.zip')
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
            for path in sorted(destination.rglob('*')):
                if path.is_file():
                    z.write(path, path.relative_to(destination))
        return archive
    if policy == 'fixed':
        archive=build_original('fixed',destination)
        config=yaml.safe_load((destination/'agent.yaml').read_text().replace('!include ','INCLUDE '))
        if model is None or config['model']==model:
            return archive
        config['model']=model
        contents=yaml.safe_dump(config,sort_keys=False)
        contents=contents.replace('INCLUDE ','!include ')
        (destination/'agent.yaml').write_text(contents)
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for p in sorted(destination.rglob('*')):
                if p.is_file():
                    z.write(p,p.relative_to(destination))
        return archive
    if policy in {'matched_control', 'early_patch_matched'}:
        # Matched prompt intervention: preserve the fixed agent's tools, skill,
        # sampling and base prompt; replace only one workflow sentence.
        with tempfile.TemporaryDirectory(prefix='bear_matched_build_') as temporary:
            template=Path(temporary)/'fixed'
            build('fixed',template,model=model)
            shutil.copytree(template,destination,dirs_exist_ok=True)
        prompt_name = 'matched_control.md' if policy == 'matched_control' else 'early_patch_matched.md'
        base = (destination/'prompts/system.md').read_text()
        (destination/'prompts/system.md').write_text(base.rstrip() + '\n\n' + (ROOT/'architecture'/prompt_name).read_text())
        archive=destination.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for path in sorted(destination.rglob('*')):
                if path.is_file():
                    z.write(path,path.relative_to(destination))
        return archive
    destination.mkdir(parents=True)
    model = model or json.loads((ROOT/'configs/architecture_v1.json').read_text())['model']
    sampling = (ROOT/'submission/configs/sampling.yaml').read_text()
    (destination/'configs').mkdir()
    (destination/'configs/sampling.yaml').write_text(sampling)
    if policy in {'contract_current_control','contract_paired_control','contract_paired'}:
        # This separately registered development direction follows the old
        # cohort freeze. Existing policy branches and staged assets stay fixed.
        with tempfile.TemporaryDirectory(prefix='bear_contract_build_') as temporary:
            template=Path(temporary)/'template'
            build('witness_paired_v3',template,model=model)
            shutil.copytree(template,destination,dirs_exist_ok=True)
        (destination/'prompts/coder.md').write_text((ROOT/'architecture/contract_coder.md').read_text())
        payloads={'bear_witness.py':(ROOT/'architecture/witness_ledger_v4.py').read_text()}
        if policy=='contract_paired':
            payloads={'bear_witness.py':(ROOT/'architecture/contract_cli.py').read_text(),
                      **{name:(ROOT/'architecture'/name).read_text() for name in
                         ['witness_contract_v1.py','assertion_contract.py','witness_ledger_v4.py']}}
        setting=json.dumps({'compare_baseline':policy!='contract_current_control'})
        installer='from pathlib import Path\nimport json,tempfile\nroot=Path(tempfile.gettempdir())\n'
        for name, source in payloads.items():
            installer+='(root/'+repr(name)+').write_text('+repr(source)+')\n'
        installer+='(root/"bear_witness_settings.json").write_text('+repr(setting)+')\n'
        installer+='print(json.dumps({"installed":"/tmp/bear_witness.py","next":"Create /tmp/bear_repro.py using the real repository API; run python /tmp/bear_witness.py check /tmp/bear_repro.py"}))\n'
        (destination/'skills/bear-witness/scripts/install.py').write_text(installer)
        config=yaml.safe_load((destination/'agent.yaml').read_text())
        config['name']='bear_'+policy
        (destination/'agent.yaml').write_text(yaml.safe_dump(config,sort_keys=False))
        archive=destination.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for path in sorted(destination.rglob('*')):
                if path.is_file():
                    z.write(path,path.relative_to(destination))
        return archive
    if policy in {'witness_current','witness_paired','witness_current_v2','witness_paired_v2','witness_current_v3','witness_paired_v3'}:
        (destination/'prompts').mkdir()
        (destination/'prompts/install.md').write_text((ROOT/'architecture/witness_install.md').read_text())
        (destination/'prompts/coder.md').write_text((ROOT/'architecture/witness_coder.md').read_text())
        skill=destination/'skills/bear-witness'
        (skill/'scripts').mkdir(parents=True)
        runtime_name=('witness_ledger_v4.py' if policy.endswith('_v3') else
                      'witness_ledger_v3.py' if policy.endswith('_v2') else 'witness_ledger.py')
        runtime=(ROOT/('architecture/'+runtime_name)).read_text()
        setting=json.dumps({'compare_baseline':policy in {'witness_paired','witness_paired_v2','witness_paired_v3'}})
        installer='from pathlib import Path\nimport json, tempfile\nroot=Path(tempfile.gettempdir())\n'
        installer+='(root/"bear_witness.py").write_text('+repr(runtime)+')\n'
        installer+='(root/"bear_witness_settings.json").write_text('+repr(setting)+')\n'
        installer+='print(json.dumps({"installed":"/tmp/bear_witness.py","next":"Create /tmp/bear_repro.py using the real repository API; run python /tmp/bear_witness.py check /tmp/bear_repro.py"}))\n'
        (skill/'scripts/install.py').write_text(installer)
        (skill/'SKILL.md').write_text('---\nname: bear-witness\ndescription: Install a sandbox-only behavioral check helper with source provenance and freshness diagnostics.\n---\nRun scripts/install.py once with no arguments. The next repair phase uses the installed CLI. Mechanical checks do not establish semantic relevance or external test acceptance.\n')
        for phase in ['installer','coder']:
            config={'name':'bear_witness_'+phase,'model':model,
                    'instruction':'!include prompts/'+('install' if phase=='installer' else 'coder')+'.md',
                    'tools':[] if phase=='installer' else ['run_command','read_file','edit_file','get_status','submit_patch'],
                    'disallow_transfer_to_parent':True,'disallow_transfer_to_peers':True,
                    'generate_content_config':'!include configs/sampling.yaml'}
            if phase=='installer':
                config['skills']=['skills/bear-witness']
            contents=yaml.safe_dump(config,sort_keys=False)
            contents=contents.replace("'!include ",'!include ').replace(".md'",'.md').replace(".yaml'",'.yaml')
            (destination/(phase+'.yaml')).write_text(contents)
        config={'name':'bear_'+policy,'agent_class':'SequentialAgent',
                'sub_agents':[{'config_path':'installer.yaml'},{'config_path':'coder.yaml'}]}
        (destination/'agent.yaml').write_text(yaml.safe_dump(config,sort_keys=False))
        archive=destination.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for p in sorted(destination.rglob('*')):
                if p.is_file():
                    z.write(p,p.relative_to(destination))
        return archive
    if policy == 'primed_guarded':
        # Keep the guarded coder's prompt/runtime bytes. Only put a narrow
        # preparation phase before it, with the same shared task budget.
        with tempfile.TemporaryDirectory(prefix='bear_primed_build_') as temporary:
            guarded=Path(temporary)/'guarded'
            build('guarded',guarded,model=model)
            shutil.copytree(guarded,destination,dirs_exist_ok=True)
        coder=yaml.safe_load((destination/'agent.yaml').read_text().replace('!include ','INCLUDE '))
        coder['disallow_transfer_to_parent']=True
        coder['disallow_transfer_to_peers']=True
        contents=yaml.safe_dump(coder,sort_keys=False).replace('INCLUDE ','!include ')
        (destination/'coder.yaml').write_text(contents)
        (destination/'prompts/install.md').write_text((ROOT/'architecture/install_phase.md').read_text())
        installer={'name':'bear_installer','model':model,
                   'instruction':'!include prompts/install.md','tools':[],
                   'skills':['skills/bear-runtime'],
                   'disallow_transfer_to_parent':True,'disallow_transfer_to_peers':True,
                   'generate_content_config':'!include configs/sampling.yaml'}
        contents=yaml.safe_dump(installer,sort_keys=False)
        contents=contents.replace("'!include prompts/install.md'",'!include prompts/install.md').replace("'!include configs/sampling.yaml'",'!include configs/sampling.yaml')
        (destination/'installer.yaml').write_text(contents)
        config={'name':'bear_primed_guarded','agent_class':'SequentialAgent',
                'sub_agents':[{'config_path':'installer.yaml'},{'config_path':'coder.yaml'}]}
        (destination/'agent.yaml').write_text(yaml.safe_dump(config,sort_keys=False))
        archive=destination.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for p in sorted(destination.rglob('*')):
                if p.is_file():
                    z.write(p,p.relative_to(destination))
        return archive
    if policy in {'staged_history','staged_compact'}:
        (destination/'sub_agents').mkdir()
        for phase in ['draft','verify']:
            prompt=(ROOT/('architecture/staged_'+phase+'.md')).read_text()
            config={'name':'bear_'+phase,'model':model,
                    'instruction':'!include '+phase+'.md',
                    'tools':['run_command','read_file','edit_file','get_status'],
                    'disallow_transfer_to_parent':True,'disallow_transfer_to_peers':True,
                    'generate_content_config':'!include sampling.yaml'}
            # Includes are relative and reject traversal components.
            (destination/('sub_agents/'+phase+'.md')).write_text(prompt)
            (destination/'sub_agents/sampling.yaml').write_text(sampling)
            if phase=='verify':
                config['tools'].append('submit_patch')
                if policy=='staged_compact':
                    config['include_contents']='none'
            contents=yaml.safe_dump(config,sort_keys=False)
            contents=contents.replace("'!include ", '!include ').replace(".md'",'.md').replace(".yaml'",'.yaml')
            (destination/('sub_agents/'+phase+'.yaml')).write_text(contents)
        config={'name':'bear_'+policy,'agent_class':'SequentialAgent',
                'sub_agents':[{'config_path':'sub_agents/draft.yaml'},{'config_path':'sub_agents/verify.yaml'}]}
        (destination/'agent.yaml').write_text(yaml.safe_dump(config,sort_keys=False))
        archive=destination.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for p in sorted(destination.rglob('*')):
                if p.is_file():
                    z.write(p,p.relative_to(destination))
        return archive
    if policy in {'concise','official_prompt','command','probe','early_patch'}:
        tools=['run_command','read_file','edit_file','get_status','submit_patch']
        prompt=(ROOT/'architecture/concise.md').read_text()
        if policy in {'command','probe'}:
            tools=['run_command','get_status','submit_patch']
            prompt=(ROOT/('architecture/'+policy+'.md')).read_text()
        if policy=='official_prompt':
            tools=['run_command','read_file','edit_file','write_file','get_status','submit_patch','get_code_neighbors','search_similar_code','get_code_subgraph']
            prompt=(ROOT/'data/official/sample_submission/prompts/system.md').read_text()
        if policy=='early_patch':
            prompt=(ROOT/'architecture/early_patch.md').read_text()
        skills=[]
    else:
        tools=['get_status','submit_patch']
        prompt=(ROOT/'architecture/transaction.md').read_text()
        if policy in {'envelope','split','bootstrap','guarded'}:
            prompt=(ROOT/('architecture/'+policy+'.md')).read_text()
        if policy in {'bootstrap','guarded'}:
            tools=['run_command','get_status','submit_patch']
        if policy=='active':
            prompt += '\nThe runtime returns AST/lexical evidence, checks exact repeated operations against the source version, and retrieves follow-up evidence from failed tests. Use that evidence to reconsider the cause; tests following an edit are fresh evidence. A local verification reserve defers late searches; get_status is the authoritative budget.\n'
        skill=destination/'skills/bear-runtime'
        (skill/'scripts').mkdir(parents=True)
        (skill/'references').mkdir()
        entry='Execute scripts/runtime.py via run_skill_script. Supported operations: search, read, edit, test, review.'
        if policy=='split':
            entry='Use the operation-specific scripts/search.py, scripts/read.py, scripts/edit.py, scripts/test.py and scripts/review.py via run_skill_script. The operation is determined by the script name.'
        if policy in {'bootstrap','guarded'}:
            entry='Run scripts/install.py once without args using run_skill_script, then call the installed /tmp/bear_runtime.py CLI through native run_command.'
        (skill/'SKILL.md').write_text('---\nname: bear-runtime\ndescription: Read, search, transactionally edit, test and review implementation source inside the repair sandbox.\n---\n'+entry+' Tests and configuration are protected.\n')
        runtime=ROOT/('architecture/runtime_v3.py' if policy in {'envelope','split'} else 'architecture/runtime.py')
        if policy in {'bootstrap','guarded'}:
            runtime=(ROOT/('architecture/runtime_v5.py' if policy=='guarded' else 'architecture/runtime_v4.py')).read_text()
            installer='from pathlib import Path\nimport json, tempfile\np=Path(tempfile.gettempdir())/"bear_runtime.py"\np.write_text('+repr(runtime)+')\nprint(json.dumps({"installed":"/tmp/bear_runtime.py","next":"Use run_command to call python /tmp/bear_runtime.py --op read --path a_repository_file"}))\n'
            (skill/'scripts/install.py').write_text(installer)
        elif policy=='split':
            source=runtime.read_text()
            for op in ['search','read','edit','test','review']:
                script=source.replace("choices=['read','edit','patch','search','test','review'], required=True", "choices=['read','edit','patch','search','test','review'], default="+repr(op))
                (skill/('scripts/'+op+'.py')).write_text(script)
        else:
            shutil.copyfile(runtime,skill/'scripts/runtime.py')
        (skill/'references/settings.json').write_text(json.dumps({'active':policy=='active','budget':240}))
        skills=['skills/bear-runtime']
    (destination/'prompts').mkdir()
    (destination/'prompts/system.md').write_text(prompt)
    config={'name':'bear_'+policy,'model':model,'instruction':'!include prompts/system.md','tools':tools}
    if skills:
        config['skills']=skills
    config['generate_content_config']='!include configs/sampling.yaml'
    contents=yaml.safe_dump(config,sort_keys=False).replace("'!include prompts/system.md'",'!include prompts/system.md').replace("'!include configs/sampling.yaml'",'!include configs/sampling.yaml')
    (destination/'agent.yaml').write_text(contents)
    archive=destination.with_suffix('.zip')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(destination.rglob('*')):
            if p.is_file():
                z.write(p,p.relative_to(destination))
    return archive


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('policy',choices=['fixed','matched_control','early_patch_matched','thinking_256_matched','thought_history_off_matched','concise','transaction','active','official_prompt','envelope','split','command','probe','early_patch','bootstrap','guarded','primed_guarded','staged_history','staged_compact','witness_current','witness_paired','witness_current_v2','witness_paired_v2','witness_current_v3','witness_paired_v3','contract_current_control','contract_paired_control','contract_paired','budget_fixed_256','budget_compact_256'])
    parser.add_argument('destination',type=Path)
    parser.add_argument('--model')
    args=parser.parse_args()
    print(build(args.policy,args.destination,model=args.model))
