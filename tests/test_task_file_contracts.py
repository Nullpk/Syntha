import pytest
from nexus_ai.agent.file_contracts import prepare_file_contract, check_file_contract
from nexus_ai.agent.checkpoints import CheckpointManager
from nexus_ai.agent.runtime import AgentRuntime
from nexus_ai.agent.models import TaskStep, TaskStatus
from test_execution_recovery import Script, call


@pytest.mark.asyncio
async def test_continuous_entry_point_forwards_contract(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    runtime = AgentRuntime(Script([]), CheckpointManager(str(tmp_path/'tasks.db')))
    create = AsyncMock(return_value=SimpleNamespace(id='test-task'))
    monkeypatch.setattr(runtime, 'create_task', create)
    monkeypatch.setattr(runtime, 'run_task', AsyncMock(return_value='result'))
    contract = {'expected_outputs': {'result.txt': 'literal'}}
    result = await runtime.execute_continuous_task('Write result', str(tmp_path), file_outcome_contract=contract)
    assert result == 'result'
    assert create.call_args.args[-1] == contract


def test_preexecution_hashes_and_extra_files(tmp_path):
    (tmp_path/'input.txt').write_text('original')
    contract = prepare_file_contract(tmp_path, {
        'expected_outputs': {'result.txt': 'expected'}, 'protected_inputs': ['input.txt']})
    (tmp_path/'result.txt').write_text('expected')
    assert check_file_contract(contract, tmp_path)['passed']
    (tmp_path/'extra.txt').write_text('extra')
    assert not check_file_contract(contract, tmp_path)['passed']
    (tmp_path/'extra.txt').unlink()
    (tmp_path/'input.txt').write_text('changed')
    assert not check_file_contract(contract, tmp_path)['passed']
    assert not check_file_contract(contract, tmp_path/'other')['passed']


@pytest.mark.parametrize('contract_request', [
    {'expected_outputs': {'../escape.txt': 'x'}},
    {'expected_outputs': {'result.txt': 'x'}, 'protected_inputs': ['result.txt']},
    {'expected_outputs': {'result.txt': 'x' * 131073}},
    {'expected_outputs': {'result.txt': 'x'}, 'protected_inputs': ['missing.txt']},
    {'expected_outputs': {}},
])
def test_invalid_contract_rejected_before_task_creation(tmp_path, contract_request):
    with pytest.raises((ValueError, OSError)):
        prepare_file_contract(tmp_path, contract_request)


@pytest.mark.asyncio
@pytest.mark.parametrize('content, expected_status', [('expected', TaskStatus.COMPLETED), ('wrong', TaskStatus.FAILED)])
async def test_contract_controls_completion_and_capture(tmp_path, monkeypatch, content, expected_status):
    from nexus_ai.forge.trajectories import trajectory_recorder
    from nexus_ai.forge.distillation import forge
    captures = []
    monkeypatch.setattr(trajectory_recorder, 'record_trajectory', lambda **kwargs: captures.append(kwargs))
    monkeypatch.setattr(forge, 'capture_trajectory', lambda *a, **kw: None)
    workspace = tmp_path/'workspace'
    workspace.mkdir()
    provider = Script([call('write_file', {'path': 'result.txt', 'content': content}), {'type':'FINAL_ANSWER'}])
    runtime = AgentRuntime(provider, CheckpointManager(str(tmp_path/'tasks.db')))
    task = await runtime.create_task('Create the requested result', str(workspace), mode='AUTONOMOUS',
        file_outcome_contract={'expected_outputs': {'result.txt':'expected'}})
    task.steps = [TaskStep(task_id=task.id, sequence_num=0, name='Write result', description='Write result.txt')]
    task.status = TaskStatus.READY
    runtime.checkpoints.save_task(task)
    # A checkpoint roundtrip preserves the caller's expectations.
    assert runtime.checkpoints.get_task(task.id).file_outcome_contract.expected_outputs == {'result.txt':'expected'}
    result = await runtime.run_task(task.id)
    assert result.status == expected_status
    assert result.file_outcome_result['passed'] == (content == 'expected')
    if content == 'expected':
        assert len(captures) == 1
        assert 'caller_file_contract' in captures[0]['outcome_evidence']
        assert captures[0]['training_approved'] is False
        assert captures[0]['consent_eligible'] is False
    else:
        assert not captures
