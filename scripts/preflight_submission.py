"""Compile real ADK agents and serialize tool declarations without inference."""
import asyncio
from pathlib import Path


async def preflight(directory, model_name, limits, generation_constraints, required_tool_names=None):
    from adk_submission import compile_submission, ModelRegistry
    from google.adk.models.lite_llm import LiteLlm
    from google.adk.skills import load_skill_from_dir
    from google.adk.tools.function_tool import FunctionTool
    from swegemma.context import SwegemmaContext
    from swegemma.sandbox import SubprocessManager, AdkSandboxCodeExecutor

    for manifest in sorted((directory / 'skills').glob('*/SKILL.md')):
        load_skill_from_dir(manifest.parent)
    models = ModelRegistry()
    models.register(model_name, LiteLlm(model='openai/' + model_name,
                                      api_base='http://127.0.0.1:1/v1', api_key='EMPTY'))
    manager = SubprocessManager()
    sandbox_id = manager.start()
    try:
        context = SwegemmaContext(docker_manager=manager, container_id=sandbox_id,
                                 problem_statement='Compilation preflight only',
                                 max_time_minutes=1, max_tool_calls=1)
        executor = AdkSandboxCodeExecutor(sandbox=context.sandbox, timeout_seconds=10)
        agent = compile_submission(directory, tool_registry=context.create_tools(),
                                   model_registry=models, code_executor=executor,
                                   limits=limits, generation_constraints=generation_constraints)
        declarations={}
        def walk(current):
            yield current
            for child in getattr(current,'sub_agents',[]):
                yield from walk(child)
        for current in walk(agent):
            names=[]
            for item in getattr(current,'tools',[]):
                tools = await item.get_tools(readonly_context=None) if hasattr(item, 'get_tools') else [item]
                for tool in tools:
                    if callable(tool) and not hasattr(tool, '_get_declaration'):
                        tool = FunctionTool(tool)
                    declaration = tool._get_declaration()
                    if declaration is not None:
                        declaration.model_dump_json(exclude_none=True)
                        names.append(declaration.name)
            if len(names)!=len(set(names)):
                raise ValueError('Duplicate tool names in a compiled agent')
            if names:
                declarations[current.name]=sorted(names)
        names=sorted({name for values in declarations.values() for name in values})
        required = {'run_skill_script', 'submit_patch', 'get_status'} if required_tool_names is None else set(required_tool_names)
        if not required <= set(names):
            raise ValueError('Required compiled tool declarations are missing')
        result={'compiled': True, 'tool_names': names, 'model_calls': 0}
        if len(declarations)>1:
            result['agent_tool_names']=declarations
        return result
    finally:
        manager.stop(sandbox_id)
