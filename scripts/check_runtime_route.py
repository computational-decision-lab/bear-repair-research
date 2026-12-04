#!/usr/bin/env python3
"""Exercise the real installed ADK Skill wrapper with a synthetic repository.

No model or benchmark task is used; this verifies transport and file preservation.
"""
import asyncio
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from build_architecture import build
from google.adk.skills import load_skill_from_dir
from google.adk.tools.skill_toolset import _SkillScriptCodeExecutor


async def main(output=None):
    with tempfile.TemporaryDirectory() as temp:
        outer=Path(temp)
        root=outer/'repo';root.mkdir()
        subprocess.run(['git','init','-q',str(root)],check=True)
        (root/'code.py').write_text('def answer():\n    return 1\n')
        subprocess.run(['git','add','.'],cwd=root,check=True)
        subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','baseline'],cwd=root,check=True)
        (outer/'state').mkdir()
        class Executor:
            def execute_code(self,invocation_context,code_input):
                env={**os.environ,'PWD':str(root),'TMPDIR':str(outer/'state')}
                result=subprocess.run([sys.executable,'-c',code_input.code],cwd=root,env=env,capture_output=True,text=True,timeout=30)
                return SimpleNamespace(stdout=result.stdout,stderr=result.stderr)
        directory=outer/'agent'
        build('active',directory)
        skill=load_skill_from_dir(directory/'skills/bear-runtime')
        executor=_SkillScriptCodeExecutor(Executor(),30)
        async def invoke(arguments):
            envelope=await executor.execute_script_async(None,skill,'scripts/runtime.py',arguments)
            if not envelope.get('stdout'):
                raise ValueError('ADK returned no runtime output: '+str(envelope))
            return json.loads(envelope['stdout'])
        observed=[]
        result=await invoke({'op':'read','path':'code.py'})
        assert result['status']=='ok' and result['execution']['operation']=='read'
        original=(root/'code.py').read_bytes()
        result=await invoke({'op':'edit','path':'code.py','start':'1','end':'2','content':'    return 2\n'})
        assert result['status']=='error' and (root/'code.py').read_bytes()==original
        observed.append('syntax rejection preserves source through real ADK materialization')
        result=await invoke({'op':'edit','path':'code.py','old':'return 1','new':'return 42'})
        assert result['changed']
        observed.append('dictionary arguments and exact edit reach workspace')
        result=await invoke({'op':'test','code':'from code import answer\nassert answer() == 42'})
        assert result['exit_code']==0, result
        result=await invoke({'op':'review'})
        assert result['test_is_current'] and result['nonempty_patch']
        observed.append('test and review share source-version state across calls')
        result=await invoke({'op':'edit','path':'code.py','start':'2','end':'2','content':'    return 43\n'})
        assert result['changed']
        result=await invoke({'op':'review'})
        assert not result['test_is_current']
        observed.append('subsequent edits invalidate earlier passing tests')
        report={'passed':len(observed),'checks':observed,'benchmark_model_calls':0}
        if output:
            output.parent.mkdir(parents=True,exist_ok=True)
            output.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    asyncio.run(main(args.output))
