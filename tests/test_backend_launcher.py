import importlib.util
import socket
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest


@pytest.fixture
def launcher(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('nexus_backend_launcher', Path(__file__).parents[1]/'services/ai-core/run.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, 'PID_FILE', tmp_path/'backend.pid')
    monkeypatch.delenv('TAURI_SIDECAR', raising=False)
    monkeypatch.delenv('NEXUS_BACKEND_RELOAD', raising=False)
    return module


def test_port_conflict_refuses_without_terminating_owner(launcher):
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        with pytest.raises(RuntimeError, match='already in use'):
            launcher.ensure_port_available(listener.getsockname()[1])
        assert listener.fileno() >= 0


def test_cleanup_preserves_another_process_pid(launcher):
    launcher.PID_FILE.write_text('another-process')
    launcher.cleanup_pid_file()
    assert launcher.PID_FILE.read_text() == 'another-process'
    launcher.PID_FILE.write_text(str(launcher.os.getpid()))
    launcher.cleanup_pid_file()
    assert not launcher.PID_FILE.exists()


@pytest.mark.parametrize('reload_setting, sidecar, expected', [(None,False,False),('1',False,True),('1',True,False)])
def test_single_process_default_and_explicit_reload(launcher, monkeypatch, reload_setting, sidecar, expected):
    if reload_setting:
        monkeypatch.setenv('NEXUS_BACKEND_RELOAD', reload_setting)
    if sidecar:
        monkeypatch.setenv('TAURI_SIDECAR','true')
    monkeypatch.setattr(launcher, 'ensure_port_available', lambda: None)
    monkeypatch.setattr(launcher.threading, 'Thread', lambda **kwargs: SimpleNamespace(start=lambda: None))
    calls = []
    def serve(app, **options):
        assert launcher.PID_FILE.read_text() == str(launcher.os.getpid())
        calls.append((app, options))
    monkeypatch.setitem(sys.modules, 'uvicorn', SimpleNamespace(run=serve))
    launcher.main()
    assert calls[0][0] == 'nexus_ai.main:app'
    assert calls[0][1]['reload'] is expected
    assert calls[0][1]['loop'] == 'none'
    assert not launcher.PID_FILE.exists()
