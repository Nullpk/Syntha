import json
import pytest
import torch
from nexus_ai.forge.training_config import TrainingConfig
from nexus_ai.forge.training_worker import RealTrainingWorker
from nexus_ai.forge.trainer import FineTuningTrainer


class Tokenizer:
    chat_template=True
    eos_token='!'
    def apply_chat_template(self,messages,tokenize=False,add_generation_prompt=False):
        return ''.join(m['role']+':'+m['content']+';' for m in messages)+('assistant:' if add_generation_prompt else '')
    def __call__(self,text,truncation=True,max_length=1024,return_tensors=None):
        tokens=list(range(len(text)))[:max_length]
        return {'input_ids':torch.tensor([tokens]) if return_tensors else tokens}


def test_prior_assistant_history_remains_in_masked_prompt():
    worker=RealTrainingWorker(TrainingConfig(dataset_path='unused'))
    messages=[{'role':'user','content':'initial'},{'role':'assistant','content':'earlier'},
              {'role':'user','content':'correction'},{'role':'assistant','content':'final'}]
    tokenizer=Tokenizer()
    result=worker._prepare_tokenized_example(tokenizer,{'messages':messages})
    prompt=tokenizer.apply_chat_template(messages[:-1],add_generation_prompt=True)
    assert (result['labels'][0,:len(prompt)] == -100).all()
    assert (result['labels'][0,len(prompt):] != -100).any()


def test_fully_truncated_answer_is_rejected_instead_of_training_on_prompt():
    worker=RealTrainingWorker(TrainingConfig(dataset_path='unused',max_seq_length=2))
    with pytest.raises(ValueError,match='fully truncated'):
        worker._prepare_tokenized_example(Tokenizer(),{'instruction':'long input','output':'answer'})


def test_manual_validation_bytes_are_pinned(tmp_path):
    train=tmp_path/'train.jsonl';validation=tmp_path/'validation.jsonl'
    train.write_text(json.dumps({'instruction':'request','output':'answer'}))
    validation.write_text(json.dumps({'instruction':'held-out','output':'answer'}))
    config=TrainingConfig(dataset_path=str(train),validation_dataset_path=str(validation),allow_unreviewed_dataset=True)
    FineTuningTrainer.validate_dataset(config)
    assert config.validation_dataset_sha256
    validation.write_text('changed')
    with pytest.raises(ValueError,match='Validation dataset changed'):
        FineTuningTrainer.validate_dataset(config)
