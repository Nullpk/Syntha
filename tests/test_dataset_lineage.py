import hashlib
import json
from pathlib import Path
from unittest.mock import patch, AsyncMock
import pytest
from nexus_ai.forge.trajectories import TrajectoryRecorder
from nexus_ai.forge.dataset import DatasetCurator
from nexus_ai.forge.lineage import validate_snapshot
from nexus_ai.forge.training_config import TrainingConfig
from nexus_ai.forge.trainer import FineTuningTrainer


def prepared(tmp_path):
    recorder = TrajectoryRecorder(str(tmp_path/'records.db'))
    trajectory = recorder.record_trajectory(objective='Create result',model_identity='nullpk-3b',
        steps=[{'action':'write','success':True,'tool_name':'write_file','parameters':{'path':'result.txt'},'output':'Written'}],
        verification_passed=True,consent_eligible=True,training_approved=True,outcome_evidence='Exact bytes checked')
    curator = DatasetCurator(str(tmp_path/'data'))
    snapshot = curator.curate_dataset([trajectory])
    return recorder,trajectory,curator,snapshot


def test_valid_snapshot_and_unique_ids(tmp_path):
    recorder,traj,curator,snap = prepared(tmp_path)
    assert validate_snapshot(snap.snapshot_id,snap.train_path,curator.snapshots_dir,recorder) == snap.train_hash
    other = curator.curate_dataset([traj])
    assert other.snapshot_id != snap.snapshot_id


def test_modified_bytes_and_revoked_approval_are_rejected(tmp_path):
    recorder,traj,curator,snap = prepared(tmp_path)
    traj.training_approved = False
    recorder.save_trajectory(traj)
    with pytest.raises(ValueError,match='no longer approved'):
        validate_snapshot(snap.snapshot_id,snap.train_path,curator.snapshots_dir,recorder)
    traj.training_approved = True
    recorder.save_trajectory(traj)
    with open(snap.train_path,'a',encoding='utf-8') as file:
        file.write('\n')
    with pytest.raises(ValueError,match='hash changed'):
        validate_snapshot(snap.snapshot_id,snap.train_path,curator.snapshots_dir,recorder)


def test_forged_row_with_updated_manifest_hash_still_fails_source_check(tmp_path):
    recorder,traj,curator,snap = prepared(tmp_path)
    row = json.loads(Path(snap.train_path).read_text())
    row['output'] = '[]'
    content = json.dumps(row).encode()
    Path(snap.train_path).write_bytes(content)
    manifest = Path(curator.snapshots_dir)/f'{snap.snapshot_id}_manifest.json'
    data = json.loads(manifest.read_text())
    data['train_hash'] = hashlib.sha256(content).hexdigest()
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='reviewed source'):
        validate_snapshot(snap.snapshot_id,snap.train_path,curator.snapshots_dir,recorder)


def test_wrong_dataset_path_or_snapshot_id_is_rejected(tmp_path):
    recorder,traj,curator,snap = prepared(tmp_path)
    with pytest.raises(ValueError):
        validate_snapshot('../escape',snap.train_path,curator.snapshots_dir,recorder)
    with pytest.raises(ValueError,match='path does not match'):
        validate_snapshot(snap.snapshot_id,str(tmp_path/'other'),curator.snapshots_dir,recorder)


def test_source_cannot_appear_in_both_training_and_validation(tmp_path):
    recorder,traj,curator,snap = prepared(tmp_path)
    manifest = Path(curator.snapshots_dir)/f'{snap.snapshot_id}_manifest.json'
    data = json.loads(manifest.read_text())
    data.update(validation_path=snap.train_path,validation_count=1,validation_hash=snap.train_hash)
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='duplicated source'):
        validate_snapshot(snap.snapshot_id,snap.train_path,curator.snapshots_dir,recorder)


@pytest.mark.asyncio
async def test_unreviewed_submission_is_rejected_before_scheduling(tmp_path):
    # No GPU or training worker is started by this test.
    trainer = FineTuningTrainer(db_path=str(tmp_path/'jobs.db'))
    config = TrainingConfig(dataset_path=str(tmp_path/'legacy.jsonl'))
    with patch.object(trainer,'_run_job_async',new_callable=AsyncMock) as worker:
        with pytest.raises(ValueError,match='snapshot ID'):
            await trainer.submit_job(config)
    worker.assert_not_awaited()
    assert trainer.list_jobs() == []


def test_explicit_manual_data_is_hash_pinned_and_changes_are_rejected(tmp_path):
    path = tmp_path/'manual.jsonl'
    path.write_text('{"instruction":"manual","output":"example"}')
    config = TrainingConfig(dataset_path=str(path),allow_unreviewed_dataset=True)
    FineTuningTrainer.validate_dataset(config)
    assert config.dataset_sha256
    path.write_text('changed')
    with pytest.raises(ValueError,match='changed since'):
        FineTuningTrainer.validate_dataset(config)
