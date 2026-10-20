import asyncio
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from nexus_ai.forge.evaluator import EvaluationReport

_evaluation_slot = asyncio.Semaphore(1)


async def evaluate_outcomes(candidate_model, baseline_model='nullpk-3b', adapter_path=None, timeout=300):
    if baseline_model not in ('nullpk-3b','nullpk-1.5b'):
        raise ValueError('Choose an installed Nullpk base model for outcome evaluation.')
    adapter = None
    if adapter_path:
        adapter = Path(adapter_path).resolve()
        if adapter.is_dir():
            adapter = adapter/'adapter.gguf'
        if not adapter.is_file():
            raise ValueError('Candidate adapter.gguf must exist before outcome evaluation.')
        with adapter.open('rb') as file:
            if file.read(4) != b'GGUF':
                raise ValueError('Candidate adapter must be a GGUF artifact.')
    core = Path(__file__).resolve().parents[2]
    models = Path(os.environ.get('NEXUS_MODELS_DIR',str(core/'models'))).resolve()
    base_artifact = models/(baseline_model+'.gguf')
    if not base_artifact.is_file():
        raise ValueError('The selected Nullpk base model is not installed.')
    async with _evaluation_slot:
        with tempfile.TemporaryDirectory(prefix='nexus_outcomes_') as temporary:
            root = Path(temporary)
            def ignore(directory,names):
                return [n for n in names if n == '__pycache__' or
                        (Path(directory,n).is_file() and not n.endswith('.py'))]
            await asyncio.to_thread(shutil.copytree,core/'nexus_ai',root/'nexus_ai',ignore=ignore)
            configuration = {'candidate_model':candidate_model,'baseline_model':baseline_model,
                             'adapter_path':str(adapter) if adapter else None,'base_artifact_path':str(base_artifact)}
            (root/'config.json').write_text(json.dumps(configuration),encoding='utf-8')
            env = os.environ.copy()
            for key in ('OPENAI_API_KEY','ANTHROPIC_API_KEY','GEMINI_API_KEY','ARTBLOOM_API_KEY','BRAVE_SEARCH_API_KEY'):
                env.pop(key,None)
            env.update(PYTHONPATH=str(root),APPDATA=str(root/'appdata'),HF_HUB_OFFLINE='1',PYTHONIOENCODING='utf-8',
                NEXUS_MODELS_DIR=str(models),NEXUS_CONTEXT_WINDOW='4096')
            process = await asyncio.create_subprocess_exec(sys.executable,'-m','nexus_ai.forge.outcome_worker',
                str(root/'config.json'),str(root/'report.json'),cwd=root,env=env,
                stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
            try:
                await asyncio.wait_for(process.wait(),timeout)
            except (asyncio.TimeoutError,asyncio.CancelledError):
                process.kill()
                await process.wait()
                raise
            if process.returncode or not (root/'report.json').exists():
                raise ValueError('Isolated outcome evaluation failed; no promotion report was produced.')
            report = EvaluationReport.model_validate_json((root/'report.json').read_text(encoding='utf-8'))
            reports = core/'evaluation_reports'
            reports.mkdir(exist_ok=True)
            (reports/(report.id+'.json')).write_text(report.model_dump_json(indent=2),encoding='utf-8')
            return report
