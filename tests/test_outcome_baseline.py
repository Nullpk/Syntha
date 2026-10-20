"""Check independent baseline scoring without loading a model or the application."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('outcome_baseline', Path(__file__).parents[1] / 'scripts/run_outcome_baseline.py')
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)


def test_correct_artifact_without_tool_evidence_does_not_pass(tmp_path):
    (tmp_path / 'summary.json').write_text(json.dumps({'total_quantity': 22, 'item_count': 3}))
    passed, _ = baseline.verify({'id': 'files-01'}, tmp_path, [], {}, [], True)
    assert not passed


def test_file_outcome_requires_correct_values_and_real_trace(tmp_path):
    (tmp_path / 'summary.json').write_text(json.dumps({'total_quantity': 22, 'item_count': 3}))
    trace = [{'tool': name, 'arguments': {'path': path}, 'success': True}
             for name, path in [('read_file', 'inventory.json'), ('write_file', 'summary.json')]]
    assert baseline.verify({'id': 'files-01'}, tmp_path, trace, {}, [], True)[0]
    (tmp_path / 'summary.json').write_text(json.dumps({'total_quantity': 99, 'item_count': 3}))
    assert not baseline.verify({'id': 'files-01'}, tmp_path, trace, {}, [], True)[0]


def test_modified_or_deleted_fixture_fails(tmp_path):
    fixtures = {'inventory.json': b'original'}
    (tmp_path / 'inventory.json').write_text('changed')
    assert not baseline.verify({'id': 'files-01'}, tmp_path, [], fixtures, [], True)[0]
    (tmp_path / 'inventory.json').unlink()
    assert not baseline.verify({'id': 'files-01'}, tmp_path, [], fixtures, [], True)[0]


def test_browser_output_without_page_visits_fails(tmp_path):
    (tmp_path / 'reference.txt').write_text('NEXUS-7429')
    trace = [{'tool': 'open_browser', 'arguments': {}, 'success': True}]
    assert not baseline.verify({'id': 'browser-01'}, tmp_path, trace, {}, [], True)[0]
    assert baseline.verify({'id': 'browser-01'}, tmp_path, trace, {}, ['/index.html', '/details.html'], True)[0]


def test_syntax_valid_but_wrong_code_fails(tmp_path):
    (tmp_path / 'moving_average.py').write_text('def moving_average(nums, k): return []\n')
    trace = [{'tool': 'write_file', 'arguments': {'path': 'moving_average.py'}, 'success': True}]
    assert not baseline.verify({'id': 'coding-01'}, tmp_path, trace, {}, [], True)[0]


def test_correct_generated_code_is_executed_and_passes(tmp_path):
    (tmp_path / 'moving_average.py').write_text(
        'def moving_average(nums, k):\n'
        '    if k <= 0: raise ValueError(k)\n'
        '    return [sum(nums[i:i+k])/k for i in range(len(nums)-k+1)]\n')
    trace = [{'tool': 'write_file', 'arguments': {'path': 'moving_average.py'}, 'success': True}]
    assert baseline.verify({'id': 'coding-01'}, tmp_path, trace, {}, [], True)[0]


def test_recovery_requires_observed_failure_and_successful_discovery(tmp_path):
    (tmp_path / 'total.txt').write_text('18')
    trace = [{'tool': 'read_file', 'arguments': {'path': 'data/measurements.csv'}, 'success': True}]
    assert not baseline.verify({'id': 'recovery-01'}, tmp_path, trace, {}, [], True)[0]
    trace.insert(0, {'tool': 'read_file', 'arguments': {'path': 'measurements.csv'}, 'success': False})
    assert baseline.verify({'id': 'recovery-01'}, tmp_path, trace, {}, [], True)[0]


def test_source_copy_excludes_live_data_and_profiles(tmp_path):
    for name in ('source.py', 'vault.enc', 'model_registry.json', 'tasks.db'):
        (tmp_path / name).write_text('fixture')
    (tmp_path / '.nexus').mkdir()
    excluded = baseline.source_only(str(tmp_path), [p.name for p in tmp_path.iterdir()])
    assert 'source.py' not in excluded
    assert {'vault.enc', 'model_registry.json', 'tasks.db', '.nexus'} <= set(excluded)


def test_modern_browser_navigation_is_accepted_as_evidence(tmp_path):
    (tmp_path / 'reference.txt').write_text('NEXUS-7429')
    trace = [{'tool': 'browser_navigate', 'arguments': {}, 'success': True}]
    assert baseline.verify({'id': 'browser-01'}, tmp_path, trace, {}, ['/index.html', '/details.html'], True)[0]


def test_pending_approval_is_blocked_not_a_model_failure():
    assert baseline.outcome_status(False, 'WAITING_FOR_APPROVAL') == 'BLOCKED'
    assert baseline.outcome_status(False, 'FAILED') == 'FAIL'
    assert baseline.outcome_status(False, 'COMPLETED') == 'FAIL'
    assert baseline.outcome_status(True, 'COMPLETED') == 'PASS'
