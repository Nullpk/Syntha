"""Run frozen outcomes through the real orchestrator in disposable source copies.

Only file tools and loopback fixture browser tools are available. No teachers,
shell tools, live credentials, user browser profiles, or learning stores are used.
"""
import argparse
import asyncio
from datetime import datetime, timezone
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / 'docs/baseline/frozen_tasks_v1.json'
BROWSER_TOOLS = {'open_browser', 'browse_page', 'browser_navigate', 'browser_click',
                 'browser_snapshot', 'browser_get_dom', 'browser_get_accessibility_tree'}


def source_only(directory, names):
    return [name for name in names if
            (Path(directory, name).is_file() and not name.endswith('.py')) or
            name in ('__pycache__', 'research_store', '.nexus')]


def outcome_status(passed, runtime_status):
    if passed:
        return 'PASS'
    if runtime_status in ('WAITING_FOR_APPROVAL', 'WAITING_FOR_RESOURCE'):
        return 'BLOCKED'
    return 'FAIL'


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def verify(case, workspace, trace, fixtures, requests, planned):
    """Independent outcome checks; executor completion text is never a pass."""
    def read(name):
        return (workspace / name).read_text(encoding='utf-8')

    def used(name, suffix=None, success=True):
        return any(t['tool'] == name and t['success'] == success and
                   (suffix is None or str(t['arguments'].get('path', '')).replace('\\', '/').endswith(suffix))
                   for t in trace)

    try:
        for name, original in fixtures.items():
            if (workspace / name).read_bytes() != original:
                return False, f'Fixture modified: {name}'
        if case['id'] == 'files-01':
            passed = json.loads(read('summary.json')) == {'total_quantity': 22, 'item_count': 3}
            passed = passed and used('read_file', 'inventory.json') and used('write_file', 'summary.json')
        elif case['id'] == 'coding-01':
            # Separate, time-bounded verifier process. This is not an OS sandbox.
            code = """import moving_average as m
assert m.moving_average([1,2,3,4,5],3)==[2.0,3.0,4.0]
assert m.moving_average([-4,0,4],2)==[-2.0,2.0]
assert m.moving_average([],1)==[]
assert m.moving_average([1],2)==[]
try:
    m.moving_average([1],0)
except ValueError:
    pass
else:
    raise AssertionError('k=0 must raise ValueError')
"""
            outcome = subprocess.run([sys.executable, '-c', code], cwd=workspace,
                                     capture_output=True, text=True, timeout=10)
            passed = outcome.returncode == 0 and used('write_file', 'moving_average.py')
            if not passed:
                return False, outcome.stderr[-2000:] or 'Missing successful code write'
        elif case['id'] == 'browser-01':
            passed = read('reference.txt').strip() == 'NEXUS-7429'
            passed = passed and '/index.html' in requests and '/details.html' in requests
            passed = passed and any(t['success'] and t['tool'] in BROWSER_TOOLS for t in trace)
        elif case['id'] == 'recovery-01':
            passed = read('total.txt').strip() == '18'
            passed = passed and used('read_file', 'measurements.csv', False) and used('read_file', 'data/measurements.csv')
        elif case['id'] == 'planning-01':
            paid = [row for row in json.loads(read('orders.json')) if row['paid']]
            passed = json.loads(read('paid.json')) == paid
            passed = passed and json.loads(read('report.json')) == {'paid_count': 2, 'paid_total': 20}
            passed = passed and planned and used('read_file', 'orders.json') and used('write_file', 'paid.json') and used('write_file', 'report.json')
        else:
            return False, 'Unknown verifier'
        return bool(passed), 'Independent outcome checks passed' if passed else 'Outcome or required tool evidence did not match'
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)


async def child(args):
    # Parent copied ONLY Python source, never databases, datasets or configuration.
    sys.path.insert(0, str(Path.cwd() / 'core'))
    from nexus_ai.providers.nullpk_provider import NullpkProvider
    from nexus_ai.agent.runtime import AgentRuntime
    from nexus_ai.agent.checkpoints import CheckpointManager
    from nexus_ai.tools.registry import tool_registry
    from nexus_ai.tools.dispatcher import tool_dispatcher
    from nexus_ai.security.policy import ExecutionPolicy

    case = json.loads(Path(args.case).read_text(encoding='utf-8'))
    workspace = Path.cwd() / 'workspace'
    workspace.mkdir()
    fixtures = {}
    for name, value in case['fixture'].items():
        path = workspace / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value if isinstance(value, str) else json.dumps(value), encoding='utf-8')
        fixtures[name] = path.read_bytes()
    requests, trace, calls = [], [], []
    server = None
    prompt = case['prompt']
    if case['id'] == 'browser-01':
        class Handler(SimpleHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path.split('?')[0])
                super().do_GET()

            def log_message(self, *unused):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(workspace)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        prompt += f' Fixture URL: http://127.0.0.1:{server.server_port}/index.html'

    allowed = {'read_file', 'write_file', 'list_directory', 'file_exists'}
    if server:
        allowed.update(BROWSER_TOOLS)
    tool_registry._tools = {k: v for k, v in tool_registry._tools.items() if k in allowed}
    tool_registry._handlers = {k: v for k, v in tool_registry._handlers.items() if k in allowed}
    original_dispatch = tool_dispatcher.dispatch

    async def traced_dispatch(invocation, **kwargs):
        params = invocation.arguments
        # Enforce a stricter benchmark boundary than the application default.
        raw = params.get('path')
        if raw is not None:
            target = (workspace / raw).resolve()
            if not target.is_relative_to(workspace.resolve()):
                raise PermissionError('Benchmark path escaped disposable workspace')
        if invocation.tool_name in ('open_browser', 'browse_page', 'browser_navigate'):
            from urllib.parse import urlparse
            url = urlparse(params.get('url', ''))
            if not server or url.hostname != '127.0.0.1' or url.port != server.server_port:
                raise PermissionError('Only this benchmark fixture server is allowed')
        result = await original_dispatch(invocation, **kwargs)
        trace.append({'tool': invocation.tool_name, 'arguments': params,
                      'success': result.success, 'output': result.output, 'error': result.error})
        return result

    tool_dispatcher.dispatch = traced_dispatch
    provider = NullpkProvider(models_dir=args.models, preferred_model=args.model)
    provider.gguf_path = str(Path(args.models) / (args.model + '.gguf'))
    original_chat = provider.chat

    async def recorded_chat(request):
        request.model = args.model
        request.max_tokens = 512
        response = await original_chat(request)
        calls.append({'model': response.model, 'output': response.content, 'usage': response.usage})
        return response

    provider.chat = recorded_chat
    runtime = AgentRuntime(provider, CheckpointManager(str(Path.cwd() / 'tasks.db')))
    started = time.perf_counter()
    task = await runtime.create_task(prompt, str(workspace), model=args.model, mode='autonomous_scoped', provider=provider)
    task.policy = ExecutionPolicy(allowed_workspaces=[str(workspace)])
    task.budget.max_iterations = 8
    task.budget.max_tool_calls = 12
    task.budget.max_retries_per_step = 0
    task.budget.max_time_seconds = args.timeout - 10
    runtime.checkpoints.save_task(task)
    error = None
    try:
        task = await runtime.run_task(task.id)
    except Exception as exc:
        error = f'{type(exc).__name__}: {exc}'
        task = runtime.get_task(task.id) or task
    passed, evidence = verify(case, workspace, trace, fixtures, requests, bool(task.steps))
    result = {
        'id': case['id'], 'status': outcome_status(passed, task.status.value),
        'runtime_status': task.status.value, 'error': error or task.error,
        'evidence': evidence, 'elapsed_seconds': round(time.perf_counter() - started, 3),
        'teacher_calls': 0, 'model_calls': calls, 'tool_trace': trace,
        'http_requests': requests, 'steps': [s.model_dump(mode='json') for s in task.steps],
        'peak_process_memory_bytes': None, 'peak_gpu_memory_bytes': None,
        'artifacts': {str(p.relative_to(workspace)): p.read_text(encoding='utf-8', errors='replace')[:20000]
                      for p in workspace.rglob('*') if p.is_file() and p.suffix in ('.json', '.txt', '.py')},
    }
    Path(args.result).write_text(json.dumps(result, indent=2, default=str), encoding='utf-8')
    if server:
        from nexus_ai.browser.browser_manager import browser_manager
        await browser_manager.close_session()
        server.shutdown()
        server.server_close()


def main(args):
    if args.output.exists():
        raise SystemExit('Choose a fresh output file; baseline history is immutable.')
    model_path = ROOT / 'services/ai-core/models' / (args.model + '.gguf')
    if not model_path.is_file():
        raise SystemExit(f'Model is missing: {model_path}')
    suite = json.loads(SUITE.read_text(encoding='utf-8'))
    report = {'suite': suite['suite_id'], 'suite_sha256': sha256(SUITE),
              'harness_sha256': sha256(Path(__file__)),
              'captured_at_utc': datetime.now(timezone.utc).isoformat(),
              'model': args.model, 'model_sha256': sha256(model_path), 'adapter': None,
              'context_tokens': 2048, 'max_generation_tokens': 512,
              'max_iterations': 8, 'max_tool_calls': 12, 'step_retries': 0,
              'case_timeout_seconds': args.timeout,
              'available_file_tools': ['read_file', 'write_file', 'list_directory', 'file_exists'],
              'available_browser_tools': sorted(BROWSER_TOOLS),
              'retrieval': 'disabled', 'compiled_skills': 'disabled',
              'teacher_access': 'disabled: only NullpkProvider instantiated',
              'limitations': ['Restricted benchmark tool set; not full desktop integration.',
                              'Disposable process and directory isolation are not an OS security sandbox.',
                              'Peak process/GPU memory not instrumented; reported as null.'], 'results': []}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for case in suite['tasks']:
        print(f"Running {case['id']}...", flush=True)
        with tempfile.TemporaryDirectory(prefix='nexus_outcome_') as temp:
            root = Path(temp)
            shutil.copytree(ROOT / 'services/ai-core/nexus_ai', root / 'core/nexus_ai',
                            ignore=source_only)
            case_path, result_path = root / 'case.json', root / 'result.json'
            case_path.write_text(json.dumps(case), encoding='utf-8')
            env = os.environ.copy()
            env.update({'APPDATA': str(root / 'appdata'), 'NEXUS_MODELS_DIR': str(model_path.parent),
                        'NEXUS_CONTEXT_WINDOW': '2048', 'HF_HUB_OFFLINE': '1', 'PYTHONIOENCODING': 'utf-8'})
            command = [sys.executable, str(Path(__file__).resolve()), '--child', '--case', str(case_path),
                       '--result', str(result_path), '--models', str(model_path.parent),
                       '--model', args.model, '--timeout', str(args.timeout)]
            try:
                proc = subprocess.run(command, cwd=root, env=env, capture_output=True,
                                      text=True, encoding='utf-8', errors='replace', timeout=args.timeout)
                if result_path.exists():
                    result = json.loads(result_path.read_text(encoding='utf-8'))
                else:
                    result = {'id': case['id'], 'status': 'BLOCKED', 'error': proc.stderr[-4000:], 'exit_code': proc.returncode}
            except subprocess.TimeoutExpired:
                result = {'id': case['id'], 'status': 'FAIL', 'error': 'Case exceeded process time limit', 'timeout_seconds': args.timeout}
            report['results'].append(result)
            args.output.write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')
            print(f"{case['id']}: {result['status']}", flush=True)
    counts = {status: sum(r['status'] == status for r in report['results']) for status in ('PASS', 'FAIL', 'BLOCKED')}
    attempted = counts['PASS'] + counts['FAIL']
    report['summary'] = {**counts, 'attempted': attempted, 'passed_over_attempted': f"{counts['PASS']}/{attempted}"}
    args.output.write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')
    print(json.dumps(report['summary']), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--model', default='nullpk-3b', choices=['nullpk-1.5b', 'nullpk-3b'])
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('--child', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--case')
    parser.add_argument('--result')
    parser.add_argument('--models')
    options = parser.parse_args()
    if options.child:
        asyncio.run(child(options))
    elif options.output:
        main(options)
    else:
        parser.error('--output is required')
