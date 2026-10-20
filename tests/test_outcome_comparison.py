import pytest
import json
import re
import importlib
from types import SimpleNamespace
from nexus_ai.forge.outcome_suite import FILE_SUITE,paired_report,suite_hash
from nexus_ai.forge.outcome_service import evaluate_outcomes
from nexus_ai.forge.evaluation_gate import promotion_evaluation_errors


def rows():
    return [{'case_id':case['id'],'candidate_passed':True,'baseline_passed':True,
             'candidate_latency_ms':1,'baseline_latency_ms':1,'repeatability_verified':True,
             'outcome_evidence':{'candidate':{'verified':True},'baseline':{'verified':True}}}
            for case in FILE_SUITE]


def test_self_comparison_is_not_a_promotion_improvement():
    report = paired_report(rows(),'nullpk-3b','self-check',None)
    assert report.total_test_cases == 5 and report.candidate_passed == report.baseline_passed == 5
    assert report.evaluation_kind == 'task_outcomes'
    assert report.suite_sha256 == suite_hash()
    errors = promotion_evaluation_errors(report,None)
    assert any('adapter bytes' in error for error in errors)
    assert any('positive' in error for error in errors)


def test_incomplete_suite_is_rejected_and_per_case_regressions_are_retained():
    with pytest.raises(ValueError):
        paired_report(rows()[:-1],'base','candidate','a'*64)
    cases = rows()
    cases[0]['candidate_passed'] = False
    report = paired_report(cases,'base','candidate','a'*64)
    assert report.regression_detected
    assert report.candidate_passed == 4


@pytest.mark.asyncio
async def test_missing_or_non_gguf_adapter_is_rejected_before_subprocess(tmp_path):
    with pytest.raises(ValueError,match='must exist'):
        await evaluate_outcomes('candidate',adapter_path=str(tmp_path/'missing'))
    artifact = tmp_path/'adapter.gguf'
    artifact.write_bytes(b'not an adapter')
    with pytest.raises(ValueError,match='GGUF'):
        await evaluate_outcomes('candidate',adapter_path=str(artifact))


@pytest.mark.asyncio
async def test_arbitrary_base_model_is_rejected():
    with pytest.raises(ValueError,match='installed Nullpk'):
        await evaluate_outcomes('candidate',baseline_model='arbitrary-model')


@pytest.mark.asyncio
async def test_worker_uses_identical_prompts_and_zero_temperature_for_pair(tmp_path,monkeypatch):
    from nexus_ai.forge.outcome_worker import run
    from nexus_ai.providers.base import ChatResponse
    from nexus_ai.tools.registry import tool_registry
    from nexus_ai.tools.dispatcher import tool_dispatcher
    from nexus_ai.forge.skill_compiler import SkillRegistry
    from nexus_ai.forge.trajectories import trajectory_recorder
    from nexus_ai.forge.distillation import forge
    # Register undo entries before the disposable worker mutates these globals.
    for target,name in [(tool_registry,'_tools'),(tool_registry,'_handlers'),
                        (tool_dispatcher,'dispatch'),(trajectory_recorder,'record_trajectory'),(forge,'capture_trajectory')]:
        monkeypatch.setattr(target,name,getattr(target,name))
    monkeypatch.setattr(importlib.import_module('nexus_ai.forge.skill_compiler'),'skill_registry',SkillRegistry(str(tmp_path/'skills')))
    monkeypatch.chdir(tmp_path)
    base = tmp_path/'base.gguf'
    base.write_bytes(b'fixture bytes; no model is loaded')
    requests = []
    async def chat(request):
        requests.append(request)
        prompt = request.messages[0].content
        content = json.loads(re.search(r'literal text ("(?:\\.|[^"\\])*")',prompt).group(1))
        path = re.search(r'Create (\S+) containing exactly',prompt).group(1)
        return ChatResponse(model='fixture',content=json.dumps({'type':'TOOL_CALL','tool_calls':[{
            'tool_name':'write_file','arguments':{'path':path,'content':content,'overwrite':True}}]}))
    report = await run({'baseline_model':'nullpk-3b','candidate_model':'fixture',
                        'adapter_path':None,'base_artifact_path':str(base)},SimpleNamespace(id='nullpk',chat=chat))
    assert report.candidate_passed == report.baseline_passed == 5
    assert len(requests) == 20
    assert all(r.temperature == 0 and r.metadata['lora_path'] == '' for r in requests)
    for index in range(0,20,4):
        assert all(requests[index].messages == requests[index+offset].messages for offset in range(1,4))
    assert report.repeatability_verified
