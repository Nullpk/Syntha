"""Caller-owned file expectations, captured before planning or tool execution."""
from pathlib import Path
from typing import Dict, List
from pydantic import BaseModel, ConfigDict, Field
from nexus_ai.forge.file_outcomes import _path, protected_hashes, verify_file_outcomes


class FileOutcomeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_outputs: Dict[str, str] = Field(min_length=1, max_length=32)
    protected_inputs: List[str] = Field(default_factory=list, max_length=64)
    reject_extra_files: bool = True


class FileOutcomeContract(BaseModel):
    workspace_root: str
    expected_outputs: Dict[str, str]
    protected_input_hashes: Dict[str, str]
    initial_files: List[str]
    reject_extra_files: bool


def prepare_file_contract(workspace, request):
    request = FileOutcomeRequest.model_validate(request)
    if not workspace or not Path(workspace).is_dir():
        raise ValueError('A file outcome contract requires an existing workspace directory.')
    root = Path(workspace).resolve()
    outputs = {}
    for relative, contents in request.expected_outputs.items():
        path = _path(root, relative)
        if Path(relative).is_absolute():
            raise ValueError('Contract paths must be relative to the workspace.')
        normalized = path.relative_to(root).as_posix()
        if normalized.casefold() in {name.casefold() for name in outputs}:
            raise ValueError('Contract output paths must be unique.')
        outputs[normalized] = contents
    if sum(len(value.encode('utf-8')) for value in outputs.values()) > 131072:
        raise ValueError('Expected output contents exceed the contract size limit.')
    inputs = []
    for relative in request.protected_inputs:
        path = _path(root, relative)
        if Path(relative).is_absolute():
            raise ValueError('Contract paths must be relative to the workspace.')
        normalized = path.relative_to(root).as_posix()
        if normalized.casefold() in {name.casefold() for name in outputs}:
            raise ValueError('An output cannot also be a protected input.')
        inputs.append(normalized)
    initial = sorted(p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file())
    return FileOutcomeContract(workspace_root=str(root), expected_outputs=outputs,
        protected_input_hashes=protected_hashes(root, inputs), initial_files=initial,
        reject_extra_files=request.reject_extra_files)


def check_file_contract(contract, workspace):
    try:
        if not workspace or Path(workspace).resolve() != Path(contract.workspace_root):
            raise ValueError('The task workspace changed after the contract was captured.')
        return verify_file_outcomes(workspace, contract.expected_outputs,
            contract.protected_input_hashes, contract.initial_files if contract.reject_extra_files else None)
    except (OSError, ValueError) as exc:
        return {'passed': False, 'checks': [], 'error': str(exc)}
