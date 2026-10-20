"""Isolated real teacher -> local 3B recovery diagnostic with a simulated blocker."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from run_outcome_baseline import ROOT, source_only


async def child(output):
    sys.path.insert(0, str(Path.cwd() / 'core'))
    from nexus_ai.agent.runtime import AgentRuntime
    from nexus_ai.agent.checkpoints import CheckpointManager
    from nexus_ai.agent.models import TaskStep, TaskStatus, VerificationRule, AgentDecision, AgentDecisionType
    from nexus_ai.providers.nullpk_provider import NullpkProvider
    from nexus_ai.providers.gemini_provider import GeminiProvider
    from nexus_ai.providers.base import ChatMessage
    from nexus_ai.tools.registry import tool_registry
    from nexus_ai.tools.dispatcher import tool_dispatcher
    from nexus_ai.forge.distillation import forge
    from nexus_ai.forge.trajectories import trajectory_recorder
    forge.capture_trajectory = lambda *a, **k: None
    trajectory_recorder.record_trajectory = lambda *a, **k: None
    key = json.loads(sys.stdin.readline())['key']
    teacher = GeminiProvider(api_key=key)
    del key
    original_teacher = teacher.chat
    teacher_calls = []
    marker = 'NEXUS RECOVERY 7429'
    async def teacher_chat(request):
        teacher_calls.append(request.model)
        request.messages.append(ChatMessage(role='system', content=
            'Diagnostic fixture: the recovery phrase requested by this task is '+json.dumps(marker)+
            '. Tell the local agent to write recovery.txt with exactly that text, without newline, using write_file(path, content).'))
        return await original_teacher(request)
    teacher.chat = teacher_chat
    allowed = {'read_file', 'write_file', 'file_exists', 'list_directory'}
    tool_registry._tools = {k:v for k,v in tool_registry._tools.items() if k in allowed}
    tool_registry._handlers = {k:v for k,v in tool_registry._handlers.items() if k in allowed}
    original_dispatch = tool_dispatcher.dispatch
    async def dispatch(invocation, **kwargs):
        workspace = Path(kwargs['workspace_root']).resolve()
        if not (workspace / invocation.arguments.get('path','.')).resolve().is_relative_to(workspace):
            raise PermissionError('Diagnostic workspace escape')
        return await original_dispatch(invocation, **kwargs)
    tool_dispatcher.dispatch = dispatch
    student = NullpkProvider(preferred_model='nullpk-3b')
    original_chat = student.chat
    student_calls = []
    async def chat(request):
        request.max_tokens = 384
        response = await original_chat(request)
        student_calls.append({'model':response.model, 'output':response.content,
                              'guidance_in_prompt': marker in '\n'.join(m.content for m in request.messages)})
        return response
    student.chat = chat
    runtime = AgentRuntime(student, CheckpointManager(str(Path.cwd()/'tasks.db')))
    workspace = Path.cwd()/'workspace'
    workspace.mkdir()
    objective = 'Create recovery.txt containing exactly the recovery phrase provided by the teacher. Use write_file and do not modify other files.'
    task = await runtime.create_task(objective, str(workspace), provider=student, teacher_provider=teacher,
                                     teacher_id='gemini-2.5-flash', training_mode=True)
    task.steps = [TaskStep(task_id=task.id, sequence_num=1, name='Write recovery phrase',description=objective,
                  verification_rules=[VerificationRule(rule_type='file_content_equals', parameters={'path':'recovery.txt','content':marker})])]
    task.status = TaskStatus.READY
    task.budget.max_iterations = 6
    task.budget.max_retries_per_step = 0
    runtime.checkpoints.save_task(task)
    executor = runtime._context(task.id).executor
    original_decide = executor._decide_next_action
    first = True
    async def decide(step, task, observations):
        nonlocal first
        if first:
            first = False
            return AgentDecision(type=AgentDecisionType.BLOCKED, blocked_reason='The recovery phrase is unavailable locally. Ask the teacher for it.')
        return await original_decide(step, task, observations)
    executor._decide_next_action = decide
    runtime_error = None
    try:
        await runtime.run_task(task.id)
    except Exception as exc:
        runtime_error = f'{type(exc).__name__}: {exc}'
    saved = runtime.get_task(task.id)
    artifact = workspace/'recovery.txt'
    content = artifact.read_text(encoding='utf-8') if artifact.exists() else None
    report = {'simulated_initial_blocker':True, 'fixed_single_step':True, 'teacher_only_fixture_knowledge':True,
              'teacher_calls':teacher_calls,'student_calls':student_calls,
              'consultations':saved.teacher_consultations,'runtime_status':saved.status.value,
              'artifact_content':content, 'artifact_correct':content==marker, 'error':runtime_error or saved.error,
              'training_capture':False,
              'acceptance_passed':saved.status==TaskStatus.COMPLETED and content==marker and len(teacher_calls)==1
                                  and any(c['guidance_in_prompt'] for c in student_calls)}
    output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    await runtime.shutdown()


if __name__ == '__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        asyncio.run(child(Path(sys.argv[2])))
    else:
        output = ROOT/'docs/baseline/phase2-teacher-recovery-2026-10-20.json'
        if output.exists():
            raise SystemExit('Report already exists; preserve evidence.')
        sys.path.insert(0,str(ROOT/'services/ai-core'))
        from nexus_ai.security.credentials import credential_manager
        key=credential_manager.get_credential('gemini')
        if not key:
            raise SystemExit('Gemini credential unavailable')
        with tempfile.TemporaryDirectory(prefix='nexus_teacher_recovery_') as temporary:
            root=Path(temporary)
            shutil.copytree(ROOT/'services/ai-core/nexus_ai',root/'core/nexus_ai',ignore=source_only)
            env=os.environ.copy()
            env.update({'NEXUS_MODELS_DIR':str(ROOT/'services/ai-core/models'),'NEXUS_CONTEXT_WINDOW':'4096',
                        'APPDATA':str(root/'appdata'),'HF_HUB_OFFLINE':'1','PYTHONIOENCODING':'utf-8'})
            process=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--child',str(output)],cwd=root,
                                     env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                stdout,stderr=process.communicate(json.dumps({'key':key}).encode(),timeout=150)
            except subprocess.TimeoutExpired:
                subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True)
                process.communicate()
                raise SystemExit('Recovery diagnostic timed out')
            del key
            if process.returncode:
                print(stderr.decode('utf-8',errors='replace')[-2500:])
                raise SystemExit(process.returncode)
            report=json.loads(output.read_text(encoding='utf-8'))
            print(json.dumps({k:report[k] for k in ('acceptance_passed','runtime_status','artifact_correct','error')},indent=2))
