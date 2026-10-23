import pytest
from nexus_ai.forge.dataset import DatasetCurator
from nexus_ai.forge.trajectories import Trajectory, TrajectoryStep, TrajectoryStatus


def approved(objective):
    return Trajectory(objective=objective, model_identity='nullpk-3b',
        status=TrajectoryStatus.VERIFIED_SUCCESS, verification_passed=True,
        training_approved=True, consent_eligible=True, outcome_evidence='Exact artifact checked',
        steps=[TrajectoryStep(action='write', tool_name='write_file', success=True)])


def test_preview_agrees_with_snapshot_and_does_not_write(tmp_path):
    curator = DatasetCurator(str(tmp_path))
    records = [approved(f'Create file {i}') for i in range(4)]
    records += [approved('Create file 0!')]
    rejected = approved('Excluded')
    rejected.training_approved = False
    rejected.consent_eligible = False
    records.append(rejected)
    preview = curator.preview_dataset(records)
    assert preview['total_records'] == 6
    assert preview['eligible_records'] == 5
    assert preview['excluded_records'] == 1
    assert preview['duplicates_removed'] == 1
    assert len(preview['exclusion_counts']) == 2
    assert not list((tmp_path/'snapshots').iterdir())
    snapshot = curator.curate_dataset(records)
    for name in ('train_count', 'validation_count', 'test_count', 'statistical_eval_enabled'):
        assert preview[name] == getattr(snapshot, name)
    assert (snapshot.train_count, snapshot.validation_count, snapshot.test_count) == (2, 1, 1)


@pytest.mark.parametrize('ratio', [0, 1, -0.1, 1.1, float('nan')])
def test_invalid_split_cannot_create_empty_training_or_false_evaluation(tmp_path, ratio):
    curator = DatasetCurator(str(tmp_path))
    with pytest.raises(ValueError):
        curator.preview_dataset([], ratio)
    with pytest.raises(ValueError):
        curator.curate_dataset([], ratio)


def test_small_and_empty_preview_are_truthful(tmp_path):
    curator = DatasetCurator(str(tmp_path))
    assert curator.preview_dataset([])['can_curate'] is False
    preview = curator.preview_dataset([approved('one')])
    assert preview['can_curate'] is True
    assert preview['train_count'] == 1
    assert preview['statistical_eval_enabled'] is False
    assert preview['validation_count'] == preview['test_count'] == 0


def test_preview_and_curation_include_records_beyond_default_page(tmp_path, monkeypatch):
    class Recorder:
        def list_trajectories(self, status=None, limit=100):
            assert limit == -1
            return [approved(f'Example {i}') for i in range(105)]
    monkeypatch.setattr('nexus_ai.forge.dataset.trajectory_recorder', Recorder())
    curator = DatasetCurator(str(tmp_path))
    assert curator.preview_dataset()['unique_examples'] == 105
    snapshot = curator.curate_dataset()
    assert len(snapshot.source_trajectory_ids) == 105
