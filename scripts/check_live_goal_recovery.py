"""Inject a file-result fault, then ask live Nullpk to recover in an isolated workspace.
No training examples are recorded; only file tools are exposed to the diagnostic agent.
"""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import urllib.request
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'services/ai-core'))
from nexus_ai.agent.runtime import AgentRuntime
from nexus_ai.agent.checkpoints import CheckpointManager
from nexus_ai.agent.models import TaskStep, TaskStatus
from nexus_ai.providers.base import LLMProvider, ChatResponse
from nexus_ai.tools.registry import tool_registry
from nexus_ai.forge.trajectories import trajectory_recorder

async def main():
    headers={'Origin':'http://localhost:1420','Content-Type':'application/json'}
    def api(path,data=None):
        req=urllib.request.Request('http://127.0.0.1:8000'+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
        with urllib.request.urlopen(req,timeout=180) as response:return json.load(response)
    headers['X-Nexus-Token']=api('/auth/session')['token']
    class FaultThenNative(LLMProvider):
        id='diagnostic'; name='Injected fault followed by live Nullpk'
        def __init__(self): self.calls=0;self.native_calls=0
        def supports_tools(self):return True
        async def list_models(self):return []
        async def stream_chat(self,request):yield (await self.chat(request)).content
        async def chat(self,request):
            self.calls+=1
            if self.calls<=2:
                value=({'type':'TOOL_CALL','tool_calls':[{'tool_name':'write_file','arguments':{'path':'result.txt','content':'wrong'}}]}
                    if self.calls==1 else {'type':'FINAL_ANSWER','proposed_result':'Injected premature completion'})
                return ChatResponse(model='injected_fault',content=json.dumps(value))
            self.native_calls+=1
            print('Native recovery call '+str(self.native_calls),flush=True)
            request.model='nullpk-3b'
            return ChatResponse.model_validate(await asyncio.to_thread(api,'/chat?provider_id=nullpk',request.model_dump()))
    for tool in list(tool_registry.list_tools()):
        if tool.name not in ('read_file','write_file','list_directory','file_exists','discover_tools'):
            tool_registry.unregister(tool.name)
    trajectory_recorder.record_trajectory=lambda *args,**kwargs: None
    provider=FaultThenNative()
    with tempfile.TemporaryDirectory(prefix='nexus-recovery-check-') as temporary:
        base=Path(temporary);workspace=base/'workspace';workspace.mkdir()
        runtime=AgentRuntime(provider,CheckpointManager(str(base/'tasks.db')))
        task=await runtime.create_task('Write result.txt containing exactly RECOVERED',str(workspace),model='nullpk-3b',
            file_outcome_contract={'expected_outputs':{'result.txt':'RECOVERED'}})
        task.skill_selection_done=True
        task.budget.max_iterations=12;task.budget.max_goal_recoveries=1
        task.steps=[TaskStep(task_id=task.id,sequence_num=1,name='Write output',description='Write requested output',
            verification_rules=[{'rule_type':'file_exists','parameters':{'path':'result.txt'}}])]
        task.status=TaskStatus.READY
        runtime.checkpoints.save_task(task)
        result=await runtime.run_task(task.id)
        report={'injected_initial_fault':True,'training_recorded':False,'model':'nullpk-3b',
            'native_calls':provider.native_calls,'status':result.status.value,'error':result.error,
            'recovery_count':result.recovery_count,'file_outcome':result.file_outcome_result,
            'actual_content':(workspace/'result.txt').read_text() if (workspace/'result.txt').exists() else None,
            'recovery_history':result.recovery_history, 'steps':[s.model_dump(mode='json') for s in result.steps]}
        (ROOT/'docs/baseline/live-goal-recovery-2026-10-21.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps({k:v for k,v in report.items() if k not in ('recovery_history','steps')},indent=2))

if __name__=='__main__':asyncio.run(main())
