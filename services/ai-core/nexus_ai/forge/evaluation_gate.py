"""Promotion requires outcome evidence; response-text checks stay diagnostic."""
import math
import re


def promotion_evaluation_errors(report, adapter_sha256, minimum_improvement=0.0):
    errors = []
    if not report.repeatability_verified:
        errors.append('Repeated outcome runs are missing or inconsistent.')
    if report.evaluation_kind != 'task_outcomes':
        errors.append('Behavioral proxy scores are diagnostic; independently verified task outcomes are required.')
    if not report.suite_sha256 or not re.fullmatch(r'[0-9a-f]{64}', report.suite_sha256):
        errors.append('The evaluation suite fingerprint is missing.')
    if not adapter_sha256 or report.adapter_sha256 != adapter_sha256:
        errors.append('The evaluation does not match these exact adapter bytes.')
    if not report.base_artifact_sha256 or not re.fullmatch(r'[0-9a-f]{64}', report.base_artifact_sha256):
        errors.append('The evaluated base model fingerprint is missing.')
    rows = report.case_results
    if report.total_test_cases < 5 or len(rows) != report.total_test_cases:
        errors.append('At least five complete paired evaluation cases are required.')
    ids = [r.get('case_id') for r in rows]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(str(i) for i in ids)) != len(ids):
        errors.append('Evaluation case IDs are missing or duplicated.')
    if any(type(r.get('candidate_passed')) is not bool or type(r.get('baseline_passed')) is not bool for r in rows):
        errors.append('Each case must have measured boolean results for both models.')
    if any(not r.get('outcome_evidence') for r in rows):
        errors.append('Independent outcome evidence is missing from evaluation cases.')
    for row in rows:
        evidence = row.get('outcome_evidence')
        if not isinstance(evidence, dict):
            errors.append('Paired repeated outcome evidence is missing.')
            continue
        for side in ('candidate','baseline'):
            block = evidence.get(side, {})
            runs = block.get('runs', []) if isinstance(block,dict) else []
            if not isinstance(runs,list) or len(runs) != 2 or any(not isinstance(run,dict) or type(run.get('passed')) is not bool for run in runs):
                errors.append('Each model needs two measured outcome runs per case.')
                continue
            if len({run['passed'] for run in runs}) != 1:
                errors.append('Repeated case outcomes are inconsistent.')
            if all(run['passed'] for run in runs) != row.get(side+'_passed'):
                errors.append('Case results do not match repeated measurements.')
            if any(run['passed'] and (run.get('runtime_status') != 'COMPLETED' or
                    not isinstance(run.get('contract'),dict) or run['contract'].get('passed') is not True) for run in runs):
                errors.append('Passing runs lack completed execution and independent contract evidence.')
    candidate = sum(r.get('candidate_passed') is True for r in rows)
    baseline = sum(r.get('baseline_passed') is True for r in rows)
    if candidate != report.candidate_passed or baseline != report.baseline_passed:
        errors.append('Summary counts do not match case results.')
    total = report.total_test_cases
    if total:
        for passed, score in ((candidate,report.candidate_accuracy_pct),(baseline,report.baseline_accuracy_pct)):
            if not math.isfinite(score) or abs(score - round(100 * passed / total, 1)) > 0.11:
                errors.append('Summary accuracy does not match measured results.')
    if report.regression_detected or any(r.get('baseline_passed') is True and r.get('candidate_passed') is False for r in rows):
        errors.append('Performance regression detected: A previously passing case regressed.')
    improvement = report.candidate_accuracy_pct - report.baseline_accuracy_pct
    if not math.isfinite(improvement) or improvement <= 0 or improvement < minimum_improvement:
        errors.append('A positive measured improvement is required.')
    return errors
