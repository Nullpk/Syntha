import pytest
from nexus_ai.forge.evaluator import EvaluationReport, ModelEvaluator, BehavioralEvaluationCase
from nexus_ai.forge.evaluation_gate import promotion_evaluation_errors


def outcome_report(**updates):
    values = dict(id='unit-fixture',candidate_model='candidate',baseline_model='nullpk-3b',
        total_test_cases=5,candidate_passed=5,baseline_passed=4,
        candidate_accuracy_pct=100,baseline_accuracy_pct=80,
        candidate_avg_latency_ms=1,baseline_avg_latency_ms=1,regression_detected=False,summary='Unit test fixture',
        evaluation_kind='task_outcomes',suite_sha256='a'*64,adapter_sha256='b'*64,base_artifact_sha256='d'*64,repeatability_verified=True,
        case_results=[{'case_id':str(i),'candidate_passed':True,'baseline_passed':i<4,
                       'outcome_evidence':{side:{'runs':[{'passed':passed,'runtime_status':'COMPLETED',
                           'contract':{'passed':passed}} for _ in range(2)]}
                           for side,passed in [('candidate',True),('baseline',i<4)]}} for i in range(5)])
    values.update(updates)
    return EvaluationReport(**values)


def test_complete_paired_outcome_contract_passes_gate():
    assert not promotion_evaluation_errors(outcome_report(),'b'*64)


@pytest.mark.parametrize('updates',[
    {'evaluation_kind':'behavioral_proxy'}, {'adapter_sha256':'c'*64},
    {'suite_sha256':None}, {'candidate_passed':4}, {'candidate_accuracy_pct':99},
    {'regression_detected':True}, {'total_test_cases':0}, {'case_results':[]}, {'repeatability_verified':False}])
def test_incomplete_or_inconsistent_report_is_rejected(updates):
    assert promotion_evaluation_errors(outcome_report(**updates),'b'*64)


def test_case_regression_is_rejected_even_if_summary_denies_it():
    report = outcome_report()
    report.case_results[0]['candidate_passed'] = False
    report.candidate_passed = 4
    report.candidate_accuracy_pct = 80
    assert any('regressed' in e for e in promotion_evaluation_errors(report,'b'*64))


def test_tie_and_missing_evidence_are_rejected():
    report = outcome_report(baseline_passed=5,baseline_accuracy_pct=100)
    for row in report.case_results:
        row['baseline_passed'] = True
    assert any('positive' in e for e in promotion_evaluation_errors(report,'b'*64))
    report = outcome_report()
    report.case_results[0].pop('outcome_evidence')
    assert any('evidence' in e for e in promotion_evaluation_errors(report,'b'*64))


@pytest.mark.asyncio
async def test_missing_candidate_adapter_cannot_silently_evaluate_base(tmp_path):
    with pytest.raises(ValueError,match='missing'):
        await ModelEvaluator().evaluate_models(None,None,'candidate','nullpk-3b',
                                              candidate_adapter_path=str(tmp_path))


@pytest.mark.asyncio
async def test_empty_suite_cannot_generate_a_promotion_report():
    with pytest.raises(ValueError,match='at least one'):
        await ModelEvaluator().evaluate_models(None,None,'candidate','baseline',test_cases=[])
