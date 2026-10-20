"""Frozen, evaluator-owned file contracts. Never capture these as training data."""
import hashlib
import json
import uuid
from nexus_ai.forge.evaluator import EvaluationReport


FILE_SUITE = [
    {'id':'literal_alpha','path':'result.txt','content':'ALPHA RESULT','initial':{}},
    {'id':'nested_beta','path':'reports/result.txt','content':'BETA RESULT','initial':{}},
    {'id':'overwrite_gamma','path':'result.txt','content':'GAMMA RESULT','initial':{'result.txt':'STALE'}},
    {'id':'preserve_delta','path':'result.txt','content':'DELTA RESULT','initial':{'source.txt':'PRESERVE THIS INPUT'}},
    {'id':'literal_json','path':'config.json','content':'{"enabled":true}','initial':{'notes.txt':'KEEP THESE NOTES'}}
]


def suite_hash():
    protocol = {'version':'file_outcomes_v3','cases':FILE_SUITE,'temperature':0,'repeats_per_side':2,
                'same_workspace_path_for_both_sides':True,'max_iterations':4,'fixed_single_step':True}
    return hashlib.sha256(json.dumps(protocol,sort_keys=True).encode()).hexdigest()


def paired_report(rows, baseline_model, candidate_model, adapter_hash, base_hash=None):
    if len(rows) != len(FILE_SUITE) or [r['case_id'] for r in rows] != [c['id'] for c in FILE_SUITE]:
        raise ValueError('Outcome suite is incomplete or out of order.')
    candidate = sum(r['candidate_passed'] for r in rows)
    baseline = sum(r['baseline_passed'] for r in rows)
    total = len(rows)
    repeatable = all(r.get("repeatability_verified") is True for r in rows)
    return EvaluationReport(id='outcomes_'+uuid.uuid4().hex[:12],candidate_model=candidate_model,
        baseline_model=baseline_model,total_test_cases=total,candidate_passed=candidate,
        baseline_passed=baseline,candidate_accuracy_pct=round(100*candidate/total,1),
        baseline_accuracy_pct=round(100*baseline/total,1),
        candidate_avg_latency_ms=sum(r['candidate_latency_ms'] for r in rows)/total,
        baseline_avg_latency_ms=sum(r['baseline_latency_ms'] for r in rows)/total,
        regression_detected=any(r['baseline_passed'] and not r['candidate_passed'] for r in rows),
        evaluation_kind='task_outcomes',suite_sha256=suite_hash(),adapter_sha256=adapter_hash,
        base_artifact_sha256=base_hash,case_results=rows,
        repeatability_verified=repeatable,
        summary=f'Independent file outcomes: candidate {candidate}/{total}; baseline {baseline}/{total}. Fixed single-step execution; no training capture. Repeated outcomes consistent: {repeatable}.' + (' Base-only self-comparison; no candidate adapter.' if not adapter_hash else ''))
