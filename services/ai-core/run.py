import uvicorn
from nexus_ai.main import app
import multiprocessing
import threading
import sys
import os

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
        os._exit(0)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    
    watchdog = threading.Thread(target=parent_watchdog, daemon=True)
    watchdog.start()
    is_dev = os.environ.get("TAURI_SIDECAR") != "true"
    if is_dev:
        uvicorn.run("nexus_ai.main:app", host="127.0.0.1", port=8000, reload=True)
    else:
        uvicorn.run(app, host="127.0.0.1", port=8000)

