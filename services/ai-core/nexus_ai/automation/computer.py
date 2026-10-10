import os
import subprocess

class ComputerControl:
    def __init__(self):
        pass

    async def execute_shell(self, command: str) -> str:
        # WARNING: Extremely dangerous without sandboxing/MCP verification
        try:
            result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=10)
            return result.stdout if result.returncode == 0 else result.stderr
        except Exception as e:
            return str(e)
            
    async def read_file(self, filepath: str) -> str:
        if not os.path.exists(filepath):
            return "File not found"
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            return str(e)
