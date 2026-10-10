import uvicorn
from nexus_ai.main import app
import multiprocessing
import threading
import sys
import os

def parent_watchdog():
    """
    Blocks reading from stdin. When the Rust parent process dies (crashes, Ctrl+C, or closes),
    the stdin pipe breaks and this read unblocks, allowing us to forcefully kill this sidecar.
    """
    try:
        sys.stdin.read()
    except Exception:
        pass
    finally:
        os._exit(0)

if __name__ == "__main__":
    multiprocessing.freeze_support()
    
    # Start the watchdog to strictly prevent ghost processes
    watchdog = threading.Thread(target=parent_watchdog, daemon=True)
    watchdog.start()
    
    uvicorn.run(app, host="127.0.0.1", port=8000)
