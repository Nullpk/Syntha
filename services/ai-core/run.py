import sys
import os
import asyncio

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import uvicorn
from nexus_ai.main import app
import multiprocessing
import threading
import atexit
import subprocess
import time

PID_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".backend_pid"))

def cleanup_pid_file():
    try:
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)
    except Exception:
        pass

def cleanup_stale_processes(port: int = 8000):
    """Detects and terminates lingering/stale processes holding port 8000."""
    current_pid = os.getpid()
    
    # 1. Clean up PID from pidfile if dead or different
    if os.path.exists(PID_FILE):
        try:
            with open(PID_FILE, "r") as f:
                old_pid = int(f.read().strip())
            if old_pid != current_pid:
                try:
                    os.kill(old_pid, 9)
                except Exception:
                    pass
                try:
                    os.remove(PID_FILE)
                except Exception:
                    pass
        except Exception:
            pass

    # 2. Check netstat for port conflict
    try:
        out = subprocess.check_output(f"netstat -ano | findstr :{port}", shell=True).decode()
        for line in out.strip().splitlines():
            parts = line.strip().split()
            if len(parts) >= 5 and f":{port}" in parts[1]:
                pid_str = parts[-1]
                if pid_str.isdigit():
                    pid = int(pid_str)
                    if pid != 0 and pid != current_pid:
                        try:
                            # Force terminate stale process tree occupying port
                            subprocess.run(f"taskkill /F /T /PID {pid}", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        except Exception:
                            pass
        time.sleep(0.5)
    except Exception:
        pass

def parent_watchdog():
    """
    Blocks reading from stdin when run as a Tauri sidecar.
    When the parent process dies, the stdin pipe breaks and we exit.
    """
    if os.environ.get("TAURI_SIDECAR") != "true":
        return
    try:
        sys.stdin.read()
    except Exception:
        pass
    finally:
        cleanup_pid_file()
        os._exit(0)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    cleanup_stale_processes(8000)

    # Save current PID
    try:
        with open(PID_FILE, "w") as f:
            f.write(str(os.getpid()))
        atexit.register(cleanup_pid_file)
    except Exception:
        pass

    watchdog = threading.Thread(target=parent_watchdog, daemon=True)
    watchdog.start()

    is_dev = os.environ.get("TAURI_SIDECAR") != "true"
    if is_dev:
        ai_src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "nexus_ai"))
        uvicorn.run("nexus_ai.main:app", host="127.0.0.1", port=8000, reload=True, reload_dirs=[ai_src_dir], loop="none")
    else:
        uvicorn.run(app, host="127.0.0.1", port=8000, loop="none")

