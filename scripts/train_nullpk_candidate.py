"""Run actual gradient optimization on the explicitly authored protocol dataset."""
import os
os.environ['USE_TF'] = '0'
os.environ['USE_FLAX'] = '0'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'
os.environ['HF_HUB_OFFLINE'] = '1'
import asyncio
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT/'services/ai-core'
sys.path.insert(0,str(CORE))


async def main(args):
    from nexus_ai.forge.training_config import TrainingConfig
    from nexus_ai.forge.trainer import finetuning_trainer
    base = json.loads((CORE/'logs/nullpk-training-base.json').read_text(encoding='utf-8'))
    dataset = CORE/'training_data/nullpk_protocol_v2'
    manifest = json.loads((dataset/'manifest.json').read_text(encoding='utf-8'))
    for split in ('train','validation','test'):
        if hashlib.sha256((dataset/f'{split}.jsonl').read_bytes()).hexdigest() != manifest['splits'][split]['sha256']:
            raise ValueError('Authored dataset changed after audit.')
    report_path=args.output.resolve()
    if report_path.exists():
        raise ValueError('A report already exists; preserve prior training evidence.')
    deployment=CORE/'active_deployment.json'
    deployment_before=deployment.read_bytes() if deployment.exists() else None
    config=TrainingConfig(base_model=base['local_path'],base_revision=base['revision'],
        dataset_path=str(dataset/'train.jsonl'),validation_dataset_path=str(dataset/'validation.jsonl'),
        allow_unreviewed_dataset=True,lora_r=8,lora_alpha=16,target_modules=['q_proj','v_proj'],
        learning_rate=1e-4,num_epochs=2,max_seq_length=512,warmup_steps=2,
        gradient_accumulation_steps=4,quantization_4bit=True,
        output_dir=str(CORE/'adapters/nullpk_protocol_v1'))
    job=await finetuning_trainer.submit_job(config)
    print('Training job '+job.id,flush=True)
    last=None
    while job.id in finetuning_trainer._active_tasks:
        await asyncio.sleep(2)
        current=finetuning_trainer.get_job(job.id)
        state=(current.status.value,current.current_step)
        if state != last:
            print(json.dumps({'status':current.status.value,'step':current.current_step,
                'total_steps':current.total_steps,'optimizer_steps':current.optimizer_steps,
                'loss':current.train_loss,'eval_loss':current.eval_loss,'vram_gb':current.vram_allocated_gb}),flush=True)
            last=state
    finished=finetuning_trainer.get_job(job.id)
    report={'job':finished.model_dump(mode='json'),'base_checkpoint':base,'dataset':manifest,
            'active_deployment_changed':False,'training_data_kind':'authored_synthetic_protocol',
            'weights_updated':False}
    report['active_deployment_changed']=(deployment.read_bytes() if deployment.exists() else None) != deployment_before
    from importlib.metadata import version
    report['library_versions']={name:version(name) for name in
        ('torch','transformers','peft','accelerate','bitsandbytes','safetensors')}
    if finished.status.value == 'COMPLETED' and finished.adapter_path:
        from safetensors.torch import load_file
        weights=load_file(str(Path(finished.adapter_path)/'adapter_model.safetensors'))
        nonzero_b=sum(bool(tensor.count_nonzero().item()) for name,tensor in weights.items() if '.lora_B.' in name)
        report['nonzero_lora_B_tensors']=nonzero_b
        report['weights_updated']=finished.optimizer_steps > 0 and nonzero_b > 0 and finished.artifact_metadata.get('trainable_weights_changed') is True
        report['adapter_sha256']=hashlib.sha256((Path(finished.adapter_path)/'adapter_model.safetensors').read_bytes()).hexdigest()
    report_path.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'status':finished.status.value,'weights_updated':report['weights_updated'],
        'adapter_path':finished.adapter_path,'error':finished.error}),flush=True)
    if not report['weights_updated']:
        raise RuntimeError('Candidate training did not produce updated adapter weights.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'docs/baseline/nullpk-weight-training-2026-10-21.json')
    asyncio.run(main(parser.parse_args()))
