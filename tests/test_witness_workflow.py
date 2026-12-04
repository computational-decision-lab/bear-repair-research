"""Compile real ADK phases and execute the installed helper across the boundary."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from adk_submission import compile_submission, ModelRegistry, validate_directory
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import PrivateAttr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from build_architecture import build
from test_primed_workflow import LocalScriptExecutor, UnusedModel


class WitnessTransportStub(BaseLlm):
    _counts: dict = PrivateAttr(default_factory=dict)

    async def generate_content_async(self, llm_request, stream=False):
        phase = 'installer' if 'Install the supplied behavioral-check helper' in str(llm_request.config.system_instruction) else 'coder'
        count = self._counts.get(phase, 0)
        self._counts[phase] = count + 1
        if not count and phase == 'installer':
            part = types.Part(function_call=types.FunctionCall(name='run_skill_script', args={
                'skill_name': 'bear-witness', 'file_path': 'scripts/install.py', 'args': []}))
        elif not count:
            part = types.Part(function_call=types.FunctionCall(name='run_command', args={'command':
                "cat > /tmp/repro.py <<'PY'\nfrom demo import value\nassert value() == 2\nPY\n"
                "python /tmp/bear_witness.py check /tmp/repro.py"}))
        else:
            part = types.Part(text='Deterministic transport fixture complete')
        yield LlmResponse(content=types.Content(role='model', parts=[part]))


class WitnessWorkflowTests(unittest.TestCase):
    policies = ('witness_current_v2', 'witness_paired_v2')
    def test_matched_prompts_permissions_and_only_checker_setting_differs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = [root/p for p in ['witness_current', 'witness_paired']]
            for policy, path in zip(self.policies, paths):
                build(policy, path, model='gemma-4-12b-it-qat-w4a16-ct')
                validate_directory(path)
            for name in ['prompts/coder.md', 'prompts/install.md', 'coder.yaml', 'installer.yaml',
                         'skills/bear-witness/SKILL.md', 'configs/sampling.yaml']:
                self.assertEqual((paths[0]/name).read_bytes(), (paths[1]/name).read_bytes())
            model = UnusedModel(model='gemma-4-12b-it-qat-w4a16-ct')
            registry = ModelRegistry(); registry.register(model.model, model)
            def run_command(command: str) -> str: return command
            def read_file(filepath: str) -> str: return filepath
            def edit_file(filepath: str, old_string: str, new_string: str) -> str: return filepath
            def get_status() -> str: return 'budget'
            def submit_patch() -> str: return 'patch'
            agent = compile_submission(paths[1], model_registry=registry,
                tool_registry={t.__name__:t for t in [run_command, read_file, edit_file, get_status, submit_patch]})
            installer, coder = agent.sub_agents
            self.assertEqual(installer.model.model, coder.model.model)
            self.assertEqual(coder.name, 'bear_witness_coder')
            self.assertNotIn('submit_patch', [getattr(t, '__name__', '') for t in installer.tools])
            self.assertIn('submit_patch', [getattr(t, '__name__', '') for t in coder.tools])

    def test_real_skill_install_then_native_command_observes_head_control(self):
        async def run():
            with tempfile.TemporaryDirectory() as temporary:
                top = Path(temporary)
                repo, state, destination = top/'repo', top/'state', top/'agent'
                repo.mkdir(); state.mkdir()
                (repo/'demo.py').write_text('def value():\n    return 1\n')
                subprocess.run(['git', 'init', '-q', str(repo)], check=True)
                subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
                subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Fixture',
                    '-c', 'user.email=fixture@localhost', 'commit', '-qm', 'fixture'], check=True)
                build(self.policies[1], destination)
                model = WitnessTransportStub(model='gemma-4-e4b-it-qat-w4a16-ct')
                registry = ModelRegistry(); registry.register(model.model, model)
                results = []
                def run_command(command: str) -> str:
                    completed = subprocess.run(['/bin/bash', '-c', command.replace('/tmp/', str(state)+'/')],
                        cwd=repo, capture_output=True, text=True, timeout=20,
                        env={**os.environ, 'TMPDIR': str(state),
                             'PATH': str(Path(sys.executable).parent)+os.pathsep+os.environ.get('PATH','')})
                    results.append(completed)
                    return json.dumps({'status':'ok','exit_code':completed.returncode,
                                       'stdout':completed.stdout,'stderr':completed.stderr})
                def read_file(filepath: str) -> str: return filepath
                def edit_file(filepath: str, old_string: str, new_string: str) -> str: return filepath
                def get_status() -> str: return 'budget'
                def submit_patch() -> str: raise AssertionError('Transport fixture must not submit')
                agent = compile_submission(destination, model_registry=registry,
                    code_executor=LocalScriptExecutor(workspace=str(repo), temporary_directory=str(state)),
                    tool_registry={t.__name__:t for t in [run_command, read_file, edit_file, get_status, submit_patch]})
                sessions = InMemorySessionService()
                session = await sessions.create_session(app_name='witness_transport', user_id='test',
                    state={'problem_description':'Deterministic transport fixture'})
                runner = Runner(agent=agent, app_name='witness_transport', session_service=sessions)
                events = [e async for e in runner.run_async(user_id='test', session_id=session.id,
                    new_message=types.Content(role='user', parts=[types.Part(text='Transport fixture')]))]
                self.assertTrue(any(e.author=='bear_witness_installer' for e in events))
                self.assertTrue(any(e.author=='bear_witness_coder' for e in events))
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0].returncode, 0, results[0].stderr)
                result = json.loads(results[0].stdout)
                self.assertTrue(result['compare_baseline'])
                self.assertEqual(result['status'], 'behavior_still_fails')
                self.assertTrue(result['baseline']['witness_assertion_failed'])
        asyncio.run(run())


class ExceptionWitnessWorkflowTests(WitnessWorkflowTests):
    policies = ('witness_current_v3', 'witness_paired_v3')


if __name__ == '__main__':
    unittest.main()
