"""Read-only readiness inventory; never imports the app or reads credentials."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import subprocess
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / 'services' / 'ai-core'


def command(args):
    try:
        result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=30)
        return {'exit_code': result.returncode, 'output': result.stdout.strip(), 'error': result.stderr.strip()}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {'exit_code': None, 'error': str(exc)}


def collect():
    packages = {}
    for name in ('torch', 'transformers', 'peft', 'accelerate', 'bitsandbytes', 'llama-cpp-python', 'fastapi', 'pytest'):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    manifest = CORE / 'active_deployment.json'
    deployment = json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else None
    models = []
    for path in sorted((CORE / 'models').glob('*.gguf')):
        models.append({'file': path.name, 'bytes': path.stat().st_size})
    suite = ROOT / 'docs' / 'baseline' / 'frozen_tasks_v1.json'
    return {
        'schema_version': 1,
        'captured_at_utc': datetime.now(timezone.utc).isoformat(),
        'python': {'executable': sys.executable, 'version': platform.python_version()},
        'platform': platform.platform(),
        'packages': packages,
        'git_head': command(['git', 'rev-parse', 'HEAD']),
        'git_status': command(['git', 'status', '--short']),
        'models': models,
        'saved_deployment': deployment,
        'deployment_note': 'Saved manifest only; not proof of runtime activation.',
        'nvidia': command(['nvidia-smi', '--query-gpu=name,memory.total,memory.free,driver_version', '--format=csv,noheader,nounits']),
        'benchmark_sha256': hashlib.sha256(suite.read_bytes()).hexdigest() if suite.exists() else None,
        'capability_scores': None,
        'scores_note': 'Unmeasured until actual task execution and independent outcome verification.',
        'teacher_note': 'Credential stores are deliberately not read. Teacher availability must be verified separately.',
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a fresh path to preserve baseline history.')
    report = collect()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'Baseline inventory saved: {args.output}')
