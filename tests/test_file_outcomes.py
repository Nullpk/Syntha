import pytest
from nexus_ai.forge.file_outcomes import protected_hashes,verify_file_outcomes


def test_exact_output_and_input_preservation_are_both_required(tmp_path):
    (tmp_path/'input.txt').write_text('original',encoding='utf-8')
    protected = protected_hashes(tmp_path,['input.txt'])
    (tmp_path/'result.txt').write_text('expected',encoding='utf-8')
    assert verify_file_outcomes(tmp_path,{'result.txt':'expected'},protected,['input.txt'])['passed']
    (tmp_path/'input.txt').write_text('changed',encoding='utf-8')
    result = verify_file_outcomes(tmp_path,{'result.txt':'expected'},protected,['input.txt'])
    assert not result['passed']
    assert any(c['kind']=='input_preserved' and not c['passed'] for c in result['checks'])


def test_missing_wrong_and_extra_files_do_not_pass(tmp_path):
    assert not verify_file_outcomes(tmp_path,{'result.txt':'expected'},{})['passed']
    (tmp_path/'result.txt').write_text('wrong')
    assert not verify_file_outcomes(tmp_path,{'result.txt':'expected'},{})['passed']
    (tmp_path/'result.txt').write_text('expected')
    (tmp_path/'extra.txt').write_text('unexpected')
    assert not verify_file_outcomes(tmp_path,{'result.txt':'expected'},{},[])['passed']


def test_paths_cannot_escape_evaluation_workspace(tmp_path):
    with pytest.raises(ValueError):
        verify_file_outcomes(tmp_path,{'../outside.txt':'expected'},{})
    assert not verify_file_outcomes(tmp_path,{}, {})['passed']
