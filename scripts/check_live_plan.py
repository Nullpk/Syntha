"""Read-only planning diagnostic against the running Nexus model; executes no tools."""
import asyncio
import argparse
import json
from pathlib import Path
import sys
import urllib.request
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/ai-core'))
from nexus_ai.agent.planner import TaskPlanner
from nexus_ai.providers.base import ChatResponse

async def main(args):
    headers = {'Origin': 'http://localhost:1420', 'Content-Type': 'application/json'}
    def api(path, data=None):
        request = urllib.request.Request('http://127.0.0.1:8000' + path,
            data=json.dumps(data).encode() if data is not None else None, headers=headers)
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.load(response)
    headers['X-Nexus-Token'] = api('/auth/session')['token']
    tools = api('/agent/tools')
    if isinstance(tools, dict):
        tools = tools.get('tools', [])
    catalog = '\n'.join(t['name'] + ': ' + t.get('description', '')[:140] for t in tools)
    class Proxy:
        async def chat(self, request):
            request.model = 'nullpk-3b'
            return ChatResponse.model_validate(await asyncio.to_thread(api, '/chat?provider_id=nullpk', request.model_dump()))
    plan = await TaskPlanner(Proxy()).create_plan(args.objective, catalog)
    report = {'objective': args.objective, 'model': 'nullpk-3b', 'planning_only': True, 'plan': plan}
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('objective')
    parser.add_argument('--output', type=Path, required=True)
    asyncio.run(main(parser.parse_args()))
