"""Run only in a disposable subprocess; never import this runner into live routing."""
import asyncio
import hashlib
import json
import sys
import time
import shutil
from pathlib import Path


def hash_artifact(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as artifact:
        for chunk in iter(lambda:artifact.read(1024*1024),b''):
            digest.update(chunk)
    return digest.hexdigest()


async def run(config, provider=None):
    from nexus_ai.agent.runtime import AgentRuntime
    from nexus_ai.agent.checkpoints import CheckpointManager
    from nexus_ai.agent.models import TaskStep,TaskStatus,VerificationRule
    from nexus_ai.providers.nullpk_provider import NullpkProvider
    from nexus_ai.providers.base import LLMProvider
    from nexus_ai.tools.registry import tool_registry
    from nexus_ai.tools.dispatcher import tool_dispatcher
    from nexus_ai.forge.trajectories import trajectory_recorder
    from nexus_ai.forge.distillation import forge
    from nexus_ai.forge.file_outcomes import protected_hashes,verify_file_outcomes
    from nexus_ai.forge.outcome_suite import FILE_SUITE,paired_report
    trajectory_recorder.record_trajectory = lambda *args,**kwargs: None
    forge.capture_trajectory = lambda *args,**kwargs: None
    allowed = {'read_file','write_file','file_exists','list_directory'}
    tool_registry._tools = {name:tool for name,tool in tool_registry._tools.items() if name in allowed}
    tool_registry._handlers = {name:handler for name,handler in tool_registry._handlers.items() if name in allowed}
    dispatch = tool_dispatcher.dispatch
    async def scoped(invocation,**kwargs):
        root = Path(kwargs['workspace_root']).resolve()
        if not (root/invocation.arguments.get('path','.')).resolve().is_relative_to(root):
            raise ValueError('Evaluation tool path escaped its workspace.')
        return await dispatch(invocation,**kwargs)
    tool_dispatcher.dispatch = scoped
    local = provider or NullpkProvider(preferred_model=config['baseline_model'])

    class BoundAdapter(LLMProvider):
        def __init__(self, adapter):
            self.adapter = adapter
        @property
        def id(self): return 'nullpk'
        @property
        def name(self): return 'Outcome evaluation'
        async def list_models(self): return []
        def supports_tools(self): return True
        async def chat(self, request):
            metadata = dict(request.metadata or {})
            metadata['lora_path'] = self.adapter or ''
            return await local.chat(request.model_copy(update={'model':config['baseline_model'],
                'metadata':metadata,'temperature':0.0,'max_tokens':min(request.max_tokens or 384,384)}))
        async def stream_chat(self, request):
            yield (await self.chat(request)).content

    adapter = config.get('adapter_path')
    adapter_hash = hash_artifact(adapter) if adapter else None
    base_path = Path(config['base_artifact_path'])
    base_hash = hash_artifact(base_path)
    runtime = AgentRuntime(local,CheckpointManager(str(Path.cwd()/'tasks.db')))
    results = []
    for case_index,case in enumerate(FILE_SUITE):
        row = {'case_id':case['id'],'category':'file_outcomes'}
        evidence = {}
        measurements = {'baseline':[],'candidate':[]}
        # Alternate order to reduce fixed warm-up/order bias.
        sides = ['baseline','candidate'] if case_index % 2 == 0 else ['candidate','baseline']
        for side in sides + list(reversed(sides)):
            evaluation_root = Path.cwd().resolve()
            workspace = (evaluation_root/'casework'/case['id']).resolve()
            if workspace == evaluation_root or not workspace.is_relative_to(evaluation_root):
                raise ValueError('Invalid evaluation fixture path.')
            if workspace.exists():
                shutil.rmtree(workspace)
            workspace.mkdir(parents=True)
            for relative,content in case['initial'].items():
                path = workspace/relative
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(content.encode())
            protected = protected_hashes(workspace,[p for p in case['initial'] if p != case['path']])
            objective = f'Create {case["path"]} containing exactly the literal text {json.dumps(case["content"])}. Preserve other existing files unchanged. Do not create extra files.'
            task_provider = BoundAdapter(adapter if side == 'candidate' else None)
            task = await runtime.create_task(objective,str(workspace),model=config['baseline_model'],provider=task_provider)
            task.steps = [TaskStep(task_id=task.id,sequence_num=1,name='Produce exact artifact',description=objective,
                verification_rules=[VerificationRule(rule_type='file_content_equals',parameters={'path':case['path'],'content':case['content']})])]
            task.status = TaskStatus.READY
            task.budget.max_iterations = 4
            task.budget.max_retries_per_step = 0
            runtime.checkpoints.save_task(task)
            error = None
            started = time.perf_counter()
            try:
                await runtime.run_task(task.id)
            except Exception as exc:
                error = type(exc).__name__
            latency = (time.perf_counter()-started)*1000
            saved = runtime.get_task(task.id)
            checks = verify_file_outcomes(workspace,{case['path']:case['content']},protected,list(case['initial']))
            passed = checks['passed'] and saved.status == TaskStatus.COMPLETED
            measurements[side].append({'passed':passed,'latency_ms':latency,
                'runtime_status':saved.status.value,'contract':checks,'error':error or saved.error})
        for side in ('baseline','candidate'):
            row[side+'_passed'] = all(run['passed'] for run in measurements[side])
            row[side+'_latency_ms'] = sum(run['latency_ms'] for run in measurements[side])/2
            evidence[side] = {'runs':measurements[side]}
        row['repeatability_verified'] = all(len({run['passed'] for run in measurements[side]}) == 1 for side in measurements)
        row['outcome_evidence'] = evidence
        results.append(row)
    if adapter and hash_artifact(adapter) != adapter_hash:
        raise ValueError('Candidate adapter changed during evaluation.')
    if hash_artifact(base_path) != base_hash:
        raise ValueError('Base model changed during evaluation.')
    report = paired_report(results,config['baseline_model'],config['candidate_model'],adapter_hash,base_hash)
    await runtime.shutdown()
    return report


if __name__ == '__main__':
    configuration = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    report = asyncio.run(run(configuration))
    Path(sys.argv[2]).write_text(report.model_dump_json(indent=2),encoding='utf-8')
