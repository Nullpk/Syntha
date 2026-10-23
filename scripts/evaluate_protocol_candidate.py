"""Diagnostic protocol comparison. This is not a task-outcome promotion gate."""
import os
os.environ['USE_TF']='0'
os.environ['USE_FLAX']='0'
os.environ['NEXUS_CONTEXT_WINDOW']='2048'
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
CORE=ROOT/'services/ai-core'
sys.path.insert(0,str(CORE))


async def main(args):
    from nexus_ai.providers.nullpk_provider import NullpkProvider
    from nexus_ai.providers.base import ChatRequest,ChatMessage
    from nexus_ai.providers.inference_queue import local_inference_queue
    output=args.output.resolve()
    if output.exists(): raise ValueError('Choose a fresh diagnostic output path.')
    data=CORE/'training_data/nullpk_protocol_v2/test.jsonl'
    examples=[json.loads(line) for line in data.read_text(encoding='utf-8').splitlines()]
    provider=NullpkProvider(preferred_model='nullpk-3b')
    report={'evaluation_kind':'behavioral_proxy','model':'nullpk-3b',
        'dataset_sha256':hashlib.sha256(data.read_bytes()).hexdigest(),
        'adapter_path':str(args.adapter.resolve()) if args.adapter else None,'results':[]}
    for index,example in enumerate(examples):
        expected=json.loads(example['messages'][-1]['content'])
        response=await provider.chat(ChatRequest(model='nullpk-3b',temperature=0,max_tokens=192,
            messages=[ChatMessage(**message) for message in example['messages'][:-1]],
            metadata={'lora_path':str(args.adapter.resolve()) if args.adapter else ''}))
        text=response.content.strip()
        if text.startswith('```'): text='\n'.join(text.splitlines()[1:-1])
        try:
            actual=json.loads(text)
            if 'intent' in expected:
                passed=actual.get('intent')==expected['intent']
            elif expected['type']=='TOOL_CALL':
                passed=actual.get('type')=='TOOL_CALL' and actual.get('tool_calls')==expected['tool_calls']
            else:
                passed=actual.get('type')==expected['type']
        except Exception:
            passed=False
        report['results'].append({'index':index,'kind':example['metadata']['kind'],
            'passed':passed,'response':response.content,'expected':expected})
        print(f'Protocol case {index+1}/{len(examples)}: {passed}',flush=True)
    report['passed']=sum(row['passed'] for row in report['results'])
    report['total']=len(examples)
    output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    await asyncio.to_thread(local_inference_queue.shutdown)
    print(json.dumps({'passed':report['passed'],'total':report['total']}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--adapter',type=Path)
    asyncio.run(main(parser.parse_args()))
