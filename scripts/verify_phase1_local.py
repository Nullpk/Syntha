"""Two real 3B agents, separate workspaces, one shared native inference queue."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from run_outcome_baseline import ROOT, sha256, source_only


async def child(output):
    sys.path.insert(0, str(Path.cwd() / 'core'))
    from nexus_ai.agent.runtime import AgentRuntime
    from nexus_ai.agent.checkpoints import CheckpointManager
    from nexus_ai.agent.models import TaskStep, TaskStatus, VerificationRule
    from nexus_ai.providers.nullpk_provider import NullpkProvider
    from nexus_ai.tools.registry import tool_registry
    from nexus_ai.tools.dispatcher import tool_dispatcher

    allowed = {'read_file', 'write_file', 'file_exists', 'list_directory'}
    tool_registry._tools = {k: v for k, v in tool_registry._tools.items() if k in allowed}
    tool_registry._handlers = {k: v for k, v in tool_registry._handlers.items() if k in allowed}
    original_dispatch = tool_dispatcher.dispatch

    async def scoped_dispatch(invocation, **kwargs):
        workspace = Path(kwargs['workspace_root']).resolve()
        raw = invocation.arguments.get('path', '.')
        if not (workspace / raw).resolve().is_relative_to(workspace):
            raise PermissionError('Smoke test tool escaped its assigned workspace')
        return await original_dispatch(invocation, **kwargs)
    tool_dispatcher.dispatch = scoped_dispatch

    provider = NullpkProvider(preferred_model='nullpk-3b')
    original_chat = provider.chat
    model_calls = []

    async def chat(request):
        request.max_tokens = 384
        started = time.perf_counter()
        response = await original_chat(request)
        model_calls.append({'model': response.model, 'started': started,
                            'finished': time.perf_counter(), 'output': response.content})
        return response
    provider.chat = chat
    runtime = AgentRuntime(provider, CheckpointManager(str(Path.cwd() / 'tasks.db')))
    tasks = []
    for marker in ('ALPHA', 'BETA'):
        workspace = Path.cwd() / marker.lower()
        workspace.mkdir()
        objective = f'Create result.txt containing exactly the literal text {json.dumps(marker)}. Use write_file, then return FINAL_ANSWER. Do not modify other files.'
        task = await runtime.create_task(objective, str(workspace), model='nullpk-3b', provider=provider)
        # Fixed single step isolates concurrent execution from planner quality.
        task.steps = [TaskStep(task_id=task.id, sequence_num=1, name='Write result', description=objective,
                              verification_rules=[VerificationRule(rule_type='file_content_equals', parameters={'path': 'result.txt', 'content': marker})])]
        task.status = TaskStatus.READY
        task.budget.max_iterations = 6
        task.budget.max_retries_per_step = 0
        runtime.checkpoints.save_task(task)
        tasks.append((marker, task))
    jobs = [runtime.start_task(task.id) for marker, task in tasks]
    simultaneous_jobs = len(runtime._running_tasks)
    results = await asyncio.gather(*jobs, return_exceptions=True)
    records = []
    for (marker, initial), result in zip(tasks, results):
        saved = runtime.get_task(initial.id)
        path = Path(initial.workspace_root) / 'result.txt'
        content = path.read_text(encoding='utf-8') if path.exists() else None
        records.append({'marker': marker, 'task_id': initial.id, 'runtime_status': saved.status.value,
                        'artifact_content': content, 'artifact_correct': content == marker,
                        'error': str(result) if isinstance(result, Exception) else saved.error})
    report = {'model': 'nullpk-3b', 'model_sha256': sha256(Path(provider.models_dir) / 'nullpk-3b.gguf'),
              'simultaneously_tracked_jobs': simultaneous_jobs,
              'fixed_single_step': True, 'context_tokens': 2048, 'max_output_tokens': 384,
              'results': records, 'model_calls': model_calls,
              'acceptance_passed': all(r['artifact_correct'] and r['runtime_status'] == 'COMPLETED' for r in records)}
    output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    await runtime.shutdown()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--child', action='store_true')
    args = parser.parse_args()
    if args.child:
        asyncio.run(child(args.output))
    else:
        output = args.output.resolve()
        if output.exists():
            raise SystemExit('Choose a fresh output file')
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='nexus_phase1_') as temp:
            root = Path(temp)
            shutil.copytree(ROOT / 'services/ai-core/nexus_ai', root / 'core/nexus_ai', ignore=source_only)
            env = os.environ.copy()
            env.update({'NEXUS_MODELS_DIR': str(ROOT / 'services/ai-core/models'), 'NEXUS_CONTEXT_WINDOW': '2048',
                        'APPDATA': str(root / 'appdata'), 'HF_HUB_OFFLINE': '1', 'PYTHONIOENCODING': 'utf-8'})
            process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--child', '--output', str(output)],
                                       cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                stdout, stderr = process.communicate(timeout=120)
            except subprocess.TimeoutExpired:
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
                process.communicate()
                raise SystemExit('Concurrent local verification timed out')
            if process.returncode:
                print(stderr.decode('utf-8', errors='replace')[-4000:])
                raise SystemExit(process.returncode)
            report = json.loads(output.read_text(encoding='utf-8'))
            print(json.dumps({'acceptance_passed': report['acceptance_passed'], 'results': report['results']}, indent=2))
