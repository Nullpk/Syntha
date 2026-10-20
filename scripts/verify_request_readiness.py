"""Measure real Nullpk 3B routing on varied conversation/action requests."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from run_outcome_baseline import ROOT, sha256, source_only


async def verify(output):
    sys.path.insert(0, str(Path.cwd() / 'core'))
    from nexus_ai.agent.router import IntelligenceRouter, RoutingContext, UserIntent
    from nexus_ai.providers.nullpk_provider import NullpkProvider
    from nexus_ai.agent.runtime import agent_runtime

    provider = NullpkProvider(preferred_model='nullpk-3b')
    model_decisions = []
    original_chat = provider.chat
    async def traced_chat(request):
        response = await original_chat(request)
        model_decisions.append({'message':request.messages[-1].content,'response':response.content})
        return response
    provider.chat = traced_chat
    router = IntelligenceRouter(provider, None, None, None)
    context = RoutingContext(provider, mode='AGENT')
    cases = [
        ('find me cheapest filight', 'CLARIFY'),
        ('Search the web for Python documentation', 'ACTION'),
    ]
    results = []
    for message, expected in cases:
        intent = await router.infer_intent(context, message, 'nullpk-3b')
        actual = intent.value if intent in (UserIntent.CHAT, UserIntent.CLARIFY) else 'ACTION'
        results.append({'message': message, 'expected': expected, 'intent': intent.value, 'question': getattr(context, 'clarification_question', None) if intent == UserIntent.CLARIFY else None, 'passed': actual == expected})

    continuation_history = [
        {'role':'user','content':'Find cheapest flights'},
        {'role':'assistant','content':'Could you provide departure city, destination city, departure date?'},
        {'role':'user','content':'Lahore to Dubai'},
        {'role':'assistant','content':'Could you provide departure date?'}]
    followup_context = RoutingContext(provider, mode='AGENT')
    followup = await router.infer_intent(followup_context, 'November 12 2026, one way', 'nullpk-3b', continuation_history)
    query = getattr(followup_context, 'search_query', '')
    results.append({'message':'multi-turn route + date', 'expected':'ACTION with preserved facts',
                    'intent':followup.value, 'query':query,
                    'passed':followup == UserIntent.DIRECT_ACTION and all(v in query for v in ('Lahore','Dubai','November 12 2026'))})

    async def forbidden_action(*args, **kwargs):
        raise AssertionError('A conversational smoke test attempted task execution')
    agent_runtime.execute_continuous_task = forbidden_action
    reply = None
    routing_error = None
    try:
        reply = await router.process_message('whats your name', mode='AGENT', model='nullpk-3b')
    except AssertionError as exc:
        routing_error = str(exc)
    report = {'model': 'nullpk-3b', 'model_sha256': sha256(Path(provider.models_dir) / 'nullpk-3b.gguf'),
              'harness_sha256': sha256(Path(__file__)), 'context_tokens': 2048,
              'model_decisions': model_decisions, 'results': results, 'passed': sum(r['passed'] for r in results), 'total': len(results),
              'generated_name_reply': {'content': reply.content, 'model': reply.model, 'task_id': reply.task_id,
                                       'tools_used': reply.tools_used} if reply else None,
              'routing_error': routing_error,
              'name_reply_is_conversational': bool(reply and reply.task_id is None and not reply.tools_used and 'nullpk' in reply.content.lower())}
    output.write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--child', action='store_true')
    args = parser.parse_args()
    if args.child:
        asyncio.run(verify(args.output))
    else:
        output = args.output.resolve()
        if output.exists():
            raise SystemExit('Choose a fresh output path')
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='nexus_semantic_') as temp:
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
                raise SystemExit('Semantic routing verification timed out')
            if process.returncode:
                print(stderr.decode('utf-8', errors='replace')[-4000:])
                raise SystemExit(process.returncode)
            report = json.loads(output.read_text(encoding='utf-8'))
            print(json.dumps({'passed': report['passed'], 'total': report['total'],
                              'name_reply': report['generated_name_reply'],
                              'failures': [r for r in report['results'] if not r['passed']]}, indent=2))
