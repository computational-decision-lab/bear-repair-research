"""Check phase permissions and preserve the guarded coder's source assets."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from adk_submission import compile_submission, ModelRegistry, validate_directory
from google.adk.code_executors.base_code_executor import BaseCodeExecutor
from google.adk.code_executors.code_execution_utils import CodeExecutionResult
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import PrivateAttr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_architecture import build


class UnusedModel(BaseLlm):
    async def generate_content_async(self, llm_request, stream=False):
        raise AssertionError('Compilation must not call a model')
        yield


class LocalScriptExecutor(BaseCodeExecutor):
    """Test-only execution; this is not the competition sandbox adapter."""
    workspace: str
    temporary_directory: str

    def execute_code(self, invocation_context, code_execution_input):
        completed = subprocess.run([sys.executable, '-c', code_execution_input.code],
            cwd=self.workspace, capture_output=True, text=True, timeout=20,
            env={**os.environ, 'PWD': self.workspace, 'BEAR_WORKSPACE': self.workspace,
                 'TMPDIR': self.temporary_directory})
        return CodeExecutionResult(stdout=completed.stdout, stderr=completed.stderr)


class InstallTransportStub(BaseLlm):
    _counts: dict = PrivateAttr(default_factory=dict)

    async def generate_content_async(self, llm_request, stream=False):
        phase = 'installer' if 'preparation phase' in str(llm_request.config.system_instruction) else 'coder'
        count = self._counts.get(phase, 0)
        self._counts[phase] = count + 1
        if count == 0 and phase == 'installer':
            part = types.Part(function_call=types.FunctionCall(name='run_skill_script', args={
                'skill_name': 'bear-runtime', 'file_path': 'scripts/install.py', 'args': []}))
        elif count == 0:
            part = types.Part(function_call=types.FunctionCall(name='run_command', args={
                'command': 'python /tmp/bear_runtime.py --op read --path demo_impl.py'}))
        else:
            part = types.Part(text='Deterministic transport step complete')
        yield LlmResponse(content=types.Content(role='model', parts=[part]))


class PrimedWorkflowTests(unittest.TestCase):
    def test_real_skill_materialization_installs_for_next_phase_native_command(self):
        async def run():
            with tempfile.TemporaryDirectory() as td:
                top = Path(td)
                root, state, agent_path = top/'repo', top/'state', top/'agent'
                root.mkdir(); state.mkdir()
                (root/'demo_impl.py').write_text('def answer():\n    return 7\n')
                subprocess.run(['git', 'init', '-q', str(root)], check=True)
                build('primed_guarded', agent_path)
                model = InstallTransportStub(model='gemma-4-e4b-it-qat-w4a16-ct')
                registry = ModelRegistry(); registry.register(model.model, model)
                command_results = []
                def run_command(command: str) -> str:
                    translated = command.replace('/tmp/', str(state)+'/')
                    completed = subprocess.run(['/bin/bash', '-c', translated], cwd=root,
                        capture_output=True, text=True, timeout=20,
                        env={**os.environ, 'BEAR_WORKSPACE': str(root), 'TMPDIR': str(state),
                             'PATH': str(Path(sys.executable).parent)+os.pathsep+os.environ.get('PATH', '')})
                    command_results.append(completed)
                    return json.dumps({'status': 'ok', 'exit_code': completed.returncode,
                                       'stdout': completed.stdout, 'stderr': completed.stderr})
                def get_status() -> str:
                    return 'transport test'
                def submit_patch() -> str:
                    raise AssertionError('Transport fixture must not submit a repair')
                executor = LocalScriptExecutor(workspace=str(root), temporary_directory=str(state))
                agent = compile_submission(agent_path, model_registry=registry, code_executor=executor,
                    tool_registry={t.__name__: t for t in [run_command, get_status, submit_patch]})
                sessions = InMemorySessionService()
                session = await sessions.create_session(app_name='install_transport', user_id='test')
                runner = Runner(agent=agent, app_name='install_transport', session_service=sessions)
                events = [e async for e in runner.run_async(user_id='test', session_id=session.id,
                    new_message=types.Content(role='user', parts=[types.Part(text='Deterministic transport fixture')]))]
                self.assertTrue(any(e.author == 'bear_installer' for e in events))
                self.assertTrue(any(e.author == 'bear_guarded' for e in events))
                self.assertTrue((state/'bear_runtime.py').is_file())
                self.assertEqual((state/'bear_runtime.py').read_bytes(),
                                 (Path(__file__).resolve().parents[1]/'architecture/runtime_v5.py').read_bytes())
                self.assertEqual(len(command_results), 1)
                result = command_results[0]
                self.assertEqual(result.returncode, 0, result.stderr)
                actual = json.loads(result.stdout)
                self.assertEqual(actual['execution']['operation'], 'read')
                self.assertEqual(actual['status'], 'ok')
                self.assertIn('answer', result.stdout)
        asyncio.run(run())

    def test_preparation_phase_has_only_skill_tools_and_coder_assets_are_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            guarded, primed = Path(td)/'guarded', Path(td)/'primed'
            build('guarded', guarded)
            build('primed_guarded', primed)
            for relative in ['prompts/system.md', 'skills/bear-runtime/scripts/install.py',
                             'skills/bear-runtime/SKILL.md', 'configs/sampling.yaml']:
                self.assertEqual((guarded/relative).read_bytes(), (primed/relative).read_bytes())
            validate_directory(primed)
            model = UnusedModel(model='gemma-4-e4b-it-qat-w4a16-ct')
            registry = ModelRegistry()
            registry.register(model.model, model)
            def run_command(command: str) -> str:
                return command
            def get_status() -> str:
                return 'budget'
            def submit_patch() -> str:
                return 'patch'
            agent = compile_submission(primed, tool_registry={t.__name__: t for t in [run_command, get_status, submit_patch]}, model_registry=registry)
            installer, coder = agent.sub_agents
            self.assertEqual(installer.name, 'bear_installer')
            self.assertEqual(coder.name, 'bear_guarded')
            self.assertEqual(installer.model.model, coder.model.model)
            self.assertTrue(installer.disallow_transfer_to_parent)
            self.assertTrue(coder.disallow_transfer_to_peers)
            installer_native = [getattr(t, 'name', getattr(t, '__name__', '')) for t in installer.tools]
            coder_native = [getattr(t, 'name', getattr(t, '__name__', '')) for t in coder.tools]
            self.assertNotIn('submit_patch', installer_native)
            self.assertNotIn('run_command', installer_native)
            self.assertIn('submit_patch', coder_native)
            async def skill_names():
                names = []
                for toolset in installer.tools:
                    if hasattr(toolset, 'get_tools'):
                        names.extend(t.name for t in await toolset.get_tools())
                return names
            self.assertIn('run_skill_script', asyncio.run(skill_names()))


if __name__ == '__main__':
    unittest.main()
