"""File-task outcomes supplied by an evaluator, independent of agent plans."""
import hashlib
from pathlib import Path


def _path(workspace, relative):
    root = Path(workspace).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError('Outcome paths must stay inside the evaluation workspace.')
    return path


def protected_hashes(workspace, paths):
    return {relative:hashlib.sha256(_path(workspace,relative).read_bytes()).hexdigest() for relative in paths}


def verify_file_outcomes(workspace, expected_outputs, protected_inputs, initial_files=None):
    checks = []
    for relative, expected in expected_outputs.items():
        path = _path(workspace,relative)
        actual = path.read_bytes() if path.is_file() else None
        expected_bytes = expected.encode('utf-8') if isinstance(expected,str) else expected
        checks.append({'kind':'exact_output','path':relative,'passed':actual == expected_bytes,
                       'actual_sha256':hashlib.sha256(actual).hexdigest() if actual is not None else None,
                       'expected_sha256':hashlib.sha256(expected_bytes).hexdigest()})
    for relative, expected_hash in protected_inputs.items():
        path = _path(workspace,relative)
        actual_hash = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        checks.append({'kind':'input_preserved','path':relative,'passed':actual_hash == expected_hash,
                       'actual_sha256':actual_hash,'expected_sha256':expected_hash})
    if initial_files is not None:
        actual_files = {p.relative_to(Path(workspace)).as_posix() for p in Path(workspace).rglob('*') if p.is_file()}
        allowed = set(initial_files) | set(expected_outputs)
        checks.append({'kind':'no_unexpected_files','passed':not (actual_files - allowed),
                       'unexpected_files':sorted(actual_files - allowed)})
    return {'passed':bool(expected_outputs) and all(check['passed'] for check in checks),'checks':checks}
