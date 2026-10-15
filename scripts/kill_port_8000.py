import os
import subprocess

def free_port(port=8000):
    try:
        output = subprocess.check_output(f"netstat -ano | findstr :{port}", shell=True).decode()
        pids = set()
        for line in output.strip().splitlines():
            parts = line.strip().split()
            if len(parts) >= 5 and f":{port}" in parts[1]:
                pid = parts[-1]
                if pid != "0":
                    pids.add(int(pid))
        for pid in pids:
            print(f"Terminating PID {pid} on port {port}...")
            os.system(f"taskkill /F /PID {pid}")
    except Exception as e:
        print(f"Error checking port: {e}")

if __name__ == "__main__":
    free_port(8000)
