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
    from unittest.mock import AsyncMock
    from nexus_ai.agent.router import IntelligenceRouter
    from nexus_ai.agent.pending_search import PendingSearchStore
    from nexus_ai.providers.nullpk_provider import NullpkProvider
    from nexus_ai.providers.base import ChatResponse
    provider = NullpkProvider(preferred_model='nullpk-3b')
    records = []
    for index, (message, expected) in enumerate([
        ('November 12 2026, one way', 'CONTINUE'),
        ('Cancel that flight search', 'CANCEL'),
        ('Explain how a compiler works', 'NEW')]):
        store = PendingSearchStore(Path.cwd()/'pending.db')
        session = str(index)
        store.save(session, None, [{'role':'user','content':'Find cheapest flights Lahore to Dubai'},
                                  {'role':'assistant','content':'Could you provide departure date?'}])
        # Recreate store/router to exercise loading state after a restart.
        router = IntelligenceRouter(provider,None,None,None,pending_search_store=PendingSearchStore(store.path))
        inner = AsyncMock(return_value=ChatResponse(model='diagnostic',content='Inner routing sentinel'))
        router._process_message = inner
        await router.process_message(message,session_id=session,model='nullpk-3b',mode='AGENT')
        actual = 'CANCEL' if not inner.called and store.get(session,None) is None else (
            'CONTINUE' if inner.called and inner.call_args.args[1] else 'NEW' if inner.called else 'UNRESOLVED')
        records.append({'message':message,'expected':expected,'actual':actual,'passed':actual==expected})
    report = {'model':'nullpk-3b','results':records,'passed':sum(r['passed'] for r in records),
              'total':len(records),'generated_name_reply':None,'inner_routing_stubbed':True,
              'training_capture':False}
    output.write_text(json.dumps(report,indent=2),encoding='utf-8')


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
