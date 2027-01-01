from nexus_ai.forge.self_play import (
    audit_python_ast,
    execute_verified_python,
    validate_doc_url,
)


def test_validate_doc_url_allowlist_and_ssrf_block():
    ok, _ = validate_doc_url("https://docs.python.org/3/library/json.html")
    assert ok is True

    ok_http, _ = validate_doc_url("http://docs.python.org/3/")
    assert ok_http is False

    ok_ssrf, _ = validate_doc_url("https://169.254.169.254/latest/meta-data/")
    assert ok_ssrf is False

    ok_unknown, _ = validate_doc_url("https://evil.example.com/payload")
    assert ok_unknown is False


def test_audit_python_ast_blocks_dangerous_code():
    ok_safe, _ = audit_python_ast("def add(a, b):\n    return a + b\nassert add(2, 3) == 5")
    assert ok_safe is True

    ok_sub, reason = audit_python_ast("import subprocess\nsubprocess.run(['dir'])")
    assert ok_sub is False
    assert "subprocess" in reason

    ok_eval, reason2 = audit_python_ast("eval('1+1')")
    assert ok_eval is False
    assert "eval" in reason2


def test_execute_verified_python_grades_pass_and_fail_objectively():
    passed, ev = execute_verified_python(
        "def fib(n):\n    a, b = 0, 1\n    out = []\n    for _ in range(n):\n        out.append(a)\n        a, b = b, a + b\n    return out",
        "assert fib(5) == [0, 1, 1, 2, 3]\nassert fib(0) == []",
    )
    assert passed is True
    assert "exit 0" in ev

    failed, err = execute_verified_python(
        "def fib(n):\n    return [0] * n",
        "assert fib(5) == [0, 1, 1, 2, 3]",
    )
    assert failed is False
    assert "AssertionError" in err
