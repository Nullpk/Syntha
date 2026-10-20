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
    from nexus_ai.agent.models import Task
    from nexus_ai.forge.skill_compiler import SkillRegistry, CompiledSkill
    from nexus_ai.forge.skill_selection import select_workflow
    from nexus_ai.providers.nullpk_provider import NullpkProvider
    provider = NullpkProvider(preferred_model='nullpk-3b')
    registry = SkillRegistry(str(Path.cwd()/'skills'))
    for identity,name,description,tool in [
        ('read_recipe','Read file contents','Read and inspect the contents of a specified file.','read_file'),
        ('list_recipe','List directory entries','List filenames inside a requested directory.','list_directory')]:
        registry.save_skill(CompiledSkill(id=identity,name=name,description=description,
            required_tools=[tool],execution_steps=[{'action':'inspect','tool':tool,'template_parameters':{'path':'{{path}}'}}]))
    results = []
    for objective,expected in [('Read input.txt and show its contents.','read_recipe'),
                                ('List filenames inside the workspace directory.','list_recipe'),
                                ('Create a Python function that adds two numbers.',None)]:
        task = Task(objective=objective)
        chosen = await select_workflow(provider,task,registry)
        actual = chosen.id if chosen else None
        results.append({'objective':objective,'expected':expected,'selected':actual,
                        'reason':task.skill_selection_reason,'passed':actual==expected})
    report = {'model':'nullpk-3b','results':results,'passed':sum(r['passed'] for r in results),
              'total':len(results),'generated_name_reply':None,'tools_executed':False,'training_capture':False}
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
