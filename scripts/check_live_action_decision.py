"""Request an action decision from live Nullpk without dispatching any tools."""
import asyncio
import json
from pathlib import Path
import sys
import urllib.request
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/ai-core'))
from nexus_ai.agent.executor import StepExecutor
from nexus_ai.agent.models import Task, TaskStep
from nexus_ai.agent.verifier import OutcomeVerifier
from nexus_ai.tools.registry import tool_registry
from nexus_ai.tools.schemas import ToolDefinition
from nexus_ai.providers.base import ChatResponse

async def main():
    headers = {'Origin': 'http://localhost:1420', 'Content-Type': 'application/json'}
    def api(path, data=None):
        request = urllib.request.Request('http://127.0.0.1:8000' + path,
            data=json.dumps(data).encode() if data is not None else None, headers=headers)
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.load(response)
    headers['X-Nexus-Token'] = api('/auth/session')['token']
    async def never_dispatch(*args, **kwargs):
        raise RuntimeError('Diagnostic must never execute tools')
    for definition in api('/agent/tools')['tools']:
        tool_registry.register(ToolDefinition.model_validate(definition), never_dispatch)
    class Proxy:
        async def chat(self, request):
            request.model = 'nullpk-3b'
            return ChatResponse.model_validate(await asyncio.to_thread(api, '/chat?provider_id=nullpk', request.model_dump()))
    task = Task(objective='make shoe in rhino', selected_model='nullpk-3b', skill_selection_done=True)
    step = TaskStep(task_id=task.id, sequence_num=1, name='Fulfill and inspect requested outcome',
        description='Complete the user request through the connected application and inspect the result.',
        success_criteria=task.objective)
    executor = StepExecutor(Proxy())
    observations, attempts = [], []
    for _ in range(3):
        decision = await executor._decide_next_action(step, task, observations)
        attempts.append(decision.model_dump(mode='json'))
        if decision.type.value not in ('FINAL_ANSWER', 'CONTINUE'):
            break
        checks = OutcomeVerifier().verify_step(step)
        assert checks and not all(check.passed for check in checks)
        observations.append({'type': 'verification_failure', 'error': checks[0].evidence})
    report = {'objective': task.objective, 'decision_only': True, 'tools_executed': 0,
        'completion_accepted': False, 'attempts': attempts, 'decision': decision.model_dump(mode='json')}
    (ROOT / 'docs/baseline/rhino-action-decision-2026-10-21.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    asyncio.run(main())
