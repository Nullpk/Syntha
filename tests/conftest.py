import os
import sys

# Ensure nexus_ai is importable across all test modules
ai_core_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services", "ai-core"))
if ai_core_dir not in sys.path:
    sys.path.insert(0, ai_core_dir)
