"""Launch one responsive backend; reload is an explicit development option."""
import sys
import os
import asyncio
import multiprocessing
import threading
import atexit
import socket
from pathlib import Path

PID_FILE = Path(__file__).resolve().with_name('.backend_pid')


def cleanup_pid_file():
    try:
        if PID_FILE.read_text(encoding='utf-8').strip() == str(os.getpid()):
            PID_FILE.unlink()
    except (OSError, ValueError):
        pass


def ensure_port_available(port=8000):
    # Never terminate an unknown process or trust a stale PID file.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if sys.platform == 'win32':
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind(('127.0.0.1', port))
        except OSError as exc:
            raise RuntimeError(f'Nexus backend port {port} is already in use. Stop the existing backend before restarting.') from exc


def parent_watchdog():
    if os.environ.get('TAURI_SIDECAR') != 'true':
        return
    try:
        sys.stdin.read()
    except Exception:
        pass
    finally:
        cleanup_pid_file()
        os._exit(0)


def main():
    multiprocessing.freeze_support()
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    ensure_port_available()
    PID_FILE.write_text(str(os.getpid()), encoding='utf-8')
    atexit.register(cleanup_pid_file)
    if os.environ.get('TAURI_SIDECAR') == 'true':
        threading.Thread(target=parent_watchdog, daemon=True).start()
    # Import the application only inside the serving process. Importing it in a
    # reload supervisor also initializes database/native resources in that parent.
    import uvicorn
    reload_enabled = os.environ.get('NEXUS_BACKEND_RELOAD', '0') == '1' and os.environ.get('TAURI_SIDECAR') != 'true'
    options = {'reload': reload_enabled}
    if reload_enabled:
        options['reload_dirs'] = [str(Path(__file__).resolve().parent/'nexus_ai')]
    try:
        uvicorn.run('nexus_ai.main:app', host='127.0.0.1', port=8000, loop='none', **options)
    finally:
        cleanup_pid_file()


if __name__ == '__main__':
    main()
