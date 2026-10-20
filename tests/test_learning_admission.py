import json
from unittest.mock import patch
import pytest
from nexus_ai.forge.trajectories import TrajectoryRecorder, TrajectoryStatus
from nexus_ai.forge.dataset import DatasetCurator, DatasetSnapshot
from nexus_ai.forge.distillation import DistillationEngine


def candidate(recorder, **updates):
    values = dict(objective='Write exact result',model_identity='nullpk-3b',
        steps=[{'action':'write','tool_name':'write_file','success':True,'output':'written'}],
        provenance='local',verification_passed=True,consent_eligible=True,
        training_approved=True,outcome_evidence='Exact artifact independently checked')
    values.update(updates)
    return recorder.record_trajectory(**values)


@pytest.mark.parametrize('update', [
    {'training_approved':False}, {'consent_eligible':False}, {'verification_passed':False},
    {'outcome_evidence':None}, {'provenance':'unknown'}, {'steps':[]},
    {'steps':[{'action':'search','success':False,'error_code':'SEARCH_BLOCKED'}]},
    {'steps':[{'action':'claim_success'}]}, {'provenance':'teacher_assisted'}])
def test_untrusted_candidates_are_excluded(tmp_path,update):
    recorder = TrajectoryRecorder(str(tmp_path/'records.db'))
    traj = candidate(recorder,**update)
    assert not DatasetCurator.training_eligible(traj)
    assert DatasetCurator(str(tmp_path/'datasets')).curate_dataset([traj]) is None


def test_local_source_and_execution_outcomes_survive_reload(tmp_path):
    recorder = TrajectoryRecorder(str(tmp_path/'records.db'))
    traj = candidate(recorder)
    loaded = recorder.get_trajectory(traj.id)
    assert loaded.provenance == 'local' and loaded.steps[0].success is True
    snapshot = DatasetCurator(str(tmp_path/'datasets')).curate_dataset([loaded])
    assert snapshot.schema_version == '3.0.0'
    assert snapshot.source_trajectory_ids == [traj.id]


def test_teacher_advice_is_recorded_separately_from_local_execution(tmp_path):
    recorder = TrajectoryRecorder(str(tmp_path/'records.db'))
    traj = candidate(recorder,provenance='teacher_assisted',teacher_consultations=[{
        'status':'ANSWERED','model':'actual-teacher','guidance':'Use the corrected path'}])
    assert traj.model_identity == 'nullpk-3b'
    assert DatasetCurator.training_eligible(traj)
    assert recorder.get_trajectory(traj.id).teacher_consultations[0]['model'] == 'actual-teacher'


def test_legacy_capture_is_diagnostic_and_cannot_append_training_file(tmp_path):
    recorder = TrajectoryRecorder(str(tmp_path/'records.db'))
    engine = DistillationEngine(str(tmp_path/'training'))
    with patch('nexus_ai.forge.trajectories.trajectory_recorder',recorder):
        traj = engine.capture_trajectory('Search', 'Previously mislabeled reason', [{'action':'search','success':True}])
    assert traj.provenance == 'unknown'
    assert not traj.verification_passed and not traj.training_approved
    assert not (tmp_path/'training/distillation_pairs.jsonl').exists()


def test_legacy_records_and_empty_explicit_source_are_not_implicitly_admitted(tmp_path):
    recorder = TrajectoryRecorder(str(tmp_path/'records.db'))
    legacy = candidate(recorder).model_dump()
    legacy.pop('training_approved')
    from nexus_ai.forge.trajectories import Trajectory
    assert not DatasetCurator.training_eligible(Trajectory.model_validate(legacy))
    curator = DatasetCurator(str(tmp_path/'datasets'))
    with patch('nexus_ai.forge.dataset.trajectory_recorder.list_trajectories') as listing:
        assert curator.curate_dataset([]) is None
    listing.assert_not_called()
    assert DatasetSnapshot(snapshot_id='old').schema_version == '2.0.0'


def test_review_is_persisted_without_duplicate_record(tmp_path):
    recorder = TrajectoryRecorder(str(tmp_path/'records.db'))
    traj = candidate(recorder,training_approved=False)
    traj.training_approved = True
    recorder.save_trajectory(traj)
    assert recorder.get_trajectory(traj.id).training_approved
    assert len(recorder.list_trajectories()) == 1
