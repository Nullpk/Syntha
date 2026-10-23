from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from nexus_ai.tools.registry import ToolRegistry
from nexus_ai.agent.models import Task, TaskStep
from nexus_ai.agent.executor import StepExecutor
from nexus_ai.agent.router import IntelligenceRouter, RoutingContext, UserIntent
from nexus_ai.providers.base import ChatResponse


def manager(servers=('rhino',)):
    schema = {'type':'object','properties':{'code':{'type':'string'},'options':{
        'type':'object','properties':{'preview':{'type':'boolean'}},'required':['preview']}},'required':['code']}
    return SimpleNamespace(get_all_tools=lambda: [
        {'name':'execute_script','description':'Execute code in the connected CAD document',
         'inputSchema':schema,'_server_id':server} for server in servers], execute_tool=AsyncMock(return_value={'ok':True}))


def test_discovery_alone_cannot_prove_requested_work_completed():
    from nexus_ai.agent.verifier import OutcomeVerifier, VerificationStatus
    report = OutcomeVerifier().verify_trajectory_steps([
        {'tool':'discover_tools','success':True,'output':{'tools':[{'name':'a-tool'}]}}])
    assert report['verified'] is False
    assert report['status'] == VerificationStatus.INCONCLUSIVE


@pytest.mark.asyncio
async def test_mcp_schema_identity_and_refresh():
    registry = ToolRegistry()
    connection = manager(('rhino','another-cad'))
    registry.sync_mcp_tools(connection)
    tools = [t for t in registry.list_tools() if t.name in registry._mcp_tool_names]
    assert len(tools) == 2 and tools[0].name != tools[1].name
    discovered = await registry.discover_tools({'names':[tools[0].name]})
    schema = discovered['tools'][0]['function']['parameters']['properties']['arguments']
    assert schema['required'] == ['code']
    assert schema['properties']['options']['required'] == ['preview']
    assert tools[0].permission_tier == 'SENSITIVE'
    await registry.get_handler(tools[0].name)({'arguments':{'code':'inspect only'}})
    connection.execute_tool.assert_awaited_once_with('rhino','execute_script',{'code':'inspect only'})
    registry.sync_mcp_tools(SimpleNamespace(get_all_tools=lambda: []))
    assert registry.get_tool(tools[0].name) is None
    with pytest.raises(ValueError, match='unavailable'):
        await registry.discover_tools({'names':[tools[0].name]})


@pytest.mark.asyncio
async def test_executor_sees_connected_catalog_and_loaded_schema(monkeypatch):
    registry = ToolRegistry()
    registry.sync_mcp_tools(manager())
    name = next(iter(registry._mcp_tool_names))
    assert name not in [tool.name for tool in registry.list_tools()[:15]]
    monkeypatch.setattr('nexus_ai.agent.executor.tool_registry', registry)
    provider = AsyncMock()
    provider.chat.return_value = ChatResponse(model='nullpk-3b',content='{"type":"FINAL_ANSWER"}')
    task = Task(objective='Create an artifact in the connected CAD application', skill_selection_done=True,
                discovered_tool_names=[name])
    step = TaskStep(task_id=task.id,sequence_num=1,name='Inspect CAD document',description='Inspect')
    await StepExecutor(provider)._decide_next_action(step,task,[])
    prompt = provider.chat.call_args.args[0].messages[0].content
    assert name in prompt and 'discover_tools' in prompt
    assert '"required": ["code"]' in prompt


@pytest.mark.asyncio
async def test_action_subtype_cannot_downgrade_to_tutorial():
    provider = AsyncMock()
    provider.chat.side_effect = [ChatResponse(model='nullpk-3b',content='{"intent":"ACTION","requested_result":"Create a CAD artifact"}'),
                                 ChatResponse(model='nullpk-3b',content='{"intent":"CHAT"}')]
    router = IntelligenceRouter(provider,None,None,None)
    result = await router.infer_intent(RoutingContext(provider), 'Create a model in my CAD app')
    assert result == UserIntent.MULTI_STEP_TASK


@pytest.mark.asyncio
async def test_discovery_loads_schema_but_does_not_bypass_mcp_approval(tmp_path, monkeypatch):
    from nexus_ai.agent.runtime import AgentRuntime
    from nexus_ai.agent.checkpoints import CheckpointManager
    from nexus_ai.agent.models import TaskStatus
    from nexus_ai.tools.dispatcher import ToolDispatcher
    from test_execution_recovery import Script, call
    registry = ToolRegistry()
    connection = manager()
    registry.sync_mcp_tools(connection)
    name = next(iter(registry._mcp_tool_names))
    monkeypatch.setattr('nexus_ai.agent.executor.tool_registry', registry)
    monkeypatch.setattr('nexus_ai.agent.executor.tool_dispatcher', ToolDispatcher(registry))
    provider = Script([call('discover_tools', {'names':[name]}),
                       call(name, {'arguments':{'code':'inspect document'}})])
    runtime = AgentRuntime(provider, CheckpointManager(str(tmp_path/'tasks.db')))
    task = await runtime.create_task('Inspect the connected CAD document',str(tmp_path))
    task.skill_selection_done = True
    task.steps = [TaskStep(task_id=task.id,sequence_num=1,name='Inspect CAD',description='Inspect')]
    task.status = TaskStatus.READY
    runtime.checkpoints.save_task(task)
    result = await runtime.run_task(task.id)
    assert result.status == TaskStatus.WAITING_FOR_APPROVAL
    assert name in result.discovered_tool_names
    assert '"required": ["code"]' in provider.requests[1].messages[0].content
    connection.execute_tool.assert_not_awaited()
