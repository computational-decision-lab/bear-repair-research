"""Actual ADK phase transitions with a deterministic stub, not repair efficacy."""
import asyncio
from pathlib import Path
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_architecture import build

REQUESTS=[]


class PhaseStub(BaseLlm):
    _counts: dict = PrivateAttr(default_factory=dict)

    async def generate_content_async(self, llm_request, stream=False):
        instruction=str(llm_request.config.system_instruction)
        phase='verify' if 'final verification and recovery phase' in instruction else 'draft'
        REQUESTS.append((phase,instruction,str(llm_request.contents)))
        count=self._counts.get(phase,0)
        self._counts[phase]=count+1
        if count==0:
            part=types.Part(function_call=types.FunctionCall(name='get_status',args={}))
        elif phase=='verify' and count==1:
            part=types.Part(function_call=types.FunctionCall(name='submit_patch',args={}))
        else:
            part=types.Part(text='DRAFT_UNVERIFIED_HANDOFF' if phase=='draft' else 'Submitted synthetic check')
        yield LlmResponse(content=types.Content(role='model',parts=[part]))


class StagedWorkflowTests(unittest.TestCase):
    def test_verifier_runs_after_draft_final_and_receives_original_issue(self):
        async def run():
            REQUESTS.clear()
            with tempfile.TemporaryDirectory() as td:
                directory=Path(td)/'agent'
                build('staged_compact',directory)
                validate_directory(directory)
                model=PhaseStub(model='gemma-4-e4b-it-qat-w4a16-ct')
                registry=ModelRegistry()
                registry.register(model.model,model)
                actions=[]
                def get_status() -> str:
                    actions.append('status')
                    return '200 seconds remain'
                def submit_patch() -> str:
                    actions.append('submit')
                    return 'synthetic patch captured'
                def run_command(command: str) -> str:
                    return command
                def read_file(filepath: str) -> str:
                    return filepath
                def edit_file(filepath: str, old_string: str, new_string: str) -> str:
                    return 'synthetic edit'
                tools={t.__name__:t for t in [get_status,submit_patch,run_command,read_file,edit_file]}
                agent=compile_submission(directory,tool_registry=tools,model_registry=registry)
                self.assertNotIn('submit_patch',[getattr(t,'name',getattr(t,'__name__','')) for t in agent.sub_agents[0].tools])
                sessions=InMemorySessionService()
                session=await sessions.create_session(app_name='phase_check',user_id='test',state={'problem_description':'ORIGINAL_ISSUE_CONTRACT'})
                runner=Runner(agent=agent,app_name='phase_check',session_service=sessions)
                events=[event async for event in runner.run_async(user_id='test',session_id=session.id,new_message=types.Content(role='user',parts=[types.Part(text='ORIGINAL_ISSUE_CONTRACT')]))]
                self.assertEqual(actions,['status','status','submit'])
                self.assertTrue(any(e.author=='bear_draft' and e.is_final_response() for e in events))
                verify=[r for r in REQUESTS if r[0]=='verify']
                self.assertTrue(verify)
                self.assertIn('ORIGINAL_ISSUE_CONTRACT',verify[0][1])
                # ADK include_contents=none still forwards the last agent's
                # handoff. It removes tool history, not all prior conclusions.
                self.assertIn('DRAFT_UNVERIFIED_HANDOFF',verify[0][2])
                self.assertNotIn('200 seconds remain',verify[0][2])
        asyncio.run(run())


if __name__=='__main__':
    unittest.main()
