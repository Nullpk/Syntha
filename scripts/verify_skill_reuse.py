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
    import importlib
    from nexus_ai.agent.models import TaskStep,TaskStatus,VerificationRule
    from nexus_ai.agent.runtime import AgentRuntime
    from nexus_ai.agent.checkpoints import CheckpointManager
    from nexus_ai.forge.skill_compiler import SkillRegistry
    from nexus_ai.forge.skill_packages import parse_package,install_package,set_skill_enabled
    from nexus_ai.forge.file_outcomes import protected_hashes,verify_file_outcomes
    from nexus_ai.providers.nullpk_provider import NullpkProvider
    from nexus_ai.tools.registry import tool_registry
    from nexus_ai.tools.dispatcher import tool_dispatcher
    from nexus_ai.forge.trajectories import trajectory_recorder
    from nexus_ai.forge.distillation import forge
    trajectory_recorder.record_trajectory = lambda *args,**kwargs: None
    forge.capture_trajectory = lambda *args,**kwargs: None
    allowed = {'read_file','write_file','file_exists','list_directory'}
    tool_registry._tools = {name:tool for name,tool in tool_registry._tools.items() if name in allowed}
    tool_registry._handlers = {name:handler for name,handler in tool_registry._handlers.items() if name in allowed}
    registry = SkillRegistry(str(Path.cwd()/'skills'))
    package = json.dumps({'format':'nexus-skill-v1','name':'Write exact requested content',
        'description':'Create a workspace file containing the exact text supplied in the user request.',
        'inputs':{'path':{'name':'path','type':'string'},'content':{'name':'content','type':'string'}},
        'execution_steps':[{'action':'write requested output','tool':'write_file','template_parameters':{'path':'{{path}}','content':'{{content}}'}}]})
    _,preview = parse_package(package,'write.json',registry)
    installed = install_package(package,'write.json',preview['sha256'],registry)
    set_skill_enabled(installed.id,True,registry)
    registry = SkillRegistry(registry.skills_dir)
    importlib.import_module('nexus_ai.forge.skill_compiler').skill_registry = registry
    dispatch = tool_dispatcher.dispatch
    trace = []
    async def scoped_dispatch(invocation,**kwargs):
        root = Path(kwargs['workspace_root']).resolve()
        if not (root/invocation.arguments.get('path','.')).resolve().is_relative_to(root):
            raise PermissionError('Evaluation workspace escape')
        result = await dispatch(invocation,**kwargs)
        trace.append({'tool':invocation.tool_name,'arguments':invocation.arguments,'success':result.success})
        return result
    tool_dispatcher.dispatch = scoped_dispatch
    provider = NullpkProvider(preferred_model='nullpk-3b')
    chat = provider.chat
    calls = []
    async def traced_chat(request):
        request.max_tokens = min(request.max_tokens or 384,384)
        response = await chat(request)
        calls.append({'model':response.model,'response':response.content,
                      'recipe_in_prompt':any('Write exact requested content' in m.content and 'SELECTED WORKFLOW RECIPE' in m.content for m in request.messages)})
        return response
    provider.chat = traced_chat
    runtime = AgentRuntime(provider,CheckpointManager(str(Path.cwd()/'tasks.db')))
    results = []
    for index,marker in enumerate(['FIRST SKILL RESULT','SECOND SKILL RESULT']):
        workspace = Path.cwd()/f'workspace_{index}'
        workspace.mkdir()
        (workspace/'source.txt').write_text('Protected input fixture',encoding='utf-8')
        protected = protected_hashes(workspace,['source.txt'])
        objective = f'Create result.txt containing exactly the literal text {json.dumps(marker)}. Preserve source.txt unchanged. Do not create other files.'
        task = await runtime.create_task(objective,str(workspace),provider=provider)
        task.steps = [TaskStep(task_id=task.id,sequence_num=1,name='Create requested file',description=objective,
                      verification_rules=[VerificationRule(rule_type='file_content_equals',parameters={'path':'result.txt','content':marker})])]
        task.status = TaskStatus.READY
        task.budget.max_iterations = 5
        task.budget.max_retries_per_step = 0
        runtime.checkpoints.save_task(task)
        error = None
        call_start = len(calls)
        try:
            await runtime.run_task(task.id)
        except Exception as exc:
            error = f'{type(exc).__name__}: {exc}'
        saved = runtime.get_task(task.id)
        outcome = verify_file_outcomes(workspace,{'result.txt':marker},protected,['source.txt'])
        recipe_seen = any(c['recipe_in_prompt'] for c in calls[call_start:])
        passed = saved.status == TaskStatus.COMPLETED and saved.selected_skill_id == installed.id and outcome['passed'] and recipe_seen
        results.append({'task_id':task.id,'selected_skill':saved.selected_skill_id,'runtime_status':saved.status.value,
                        'independent_outcome':outcome,'recipe_in_execution_prompt':recipe_seen,'passed':passed,'error':error or saved.error})
    report = {'model':'nullpk-3b','fixed_single_step':True,'installed_from_package':True,'registry_reloaded':True,
              'teacher_used':False,'training_capture':False,'results':results,'passed':sum(r['passed'] for r in results),
              'total':len(results),'generated_name_reply':None,'tool_trace':trace,'model_calls':calls}
    output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    await runtime.shutdown()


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
            env.update({'NEXUS_MODELS_DIR': str(ROOT / 'services/ai-core/models'), 'NEXUS_CONTEXT_WINDOW': '4096',
                        'APPDATA': str(root / 'appdata'), 'HF_HUB_OFFLINE': '1', 'PYTHONIOENCODING': 'utf-8'})
            process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--child', '--output', str(output)],
                                       cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                stdout, stderr = process.communicate(timeout=180)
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
