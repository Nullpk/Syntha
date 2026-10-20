import pytest
from nexus_ai.forge.trajectories import Trajectory, TrajectoryStep
from nexus_ai.forge.review import review_trajectory
from nexus_ai.forge.dataset import DatasetCurator


def run(**updates):
    values = dict(objective='Write exact file',model_identity='nullpk-3b',provenance='local',
                  steps=[TrajectoryStep(action='write',tool_name='write_file',success=True)])
    values.update(updates)
    return Trajectory(**values)


def test_outcome_review_is_separate_from_training_approval():
    original = run()
    reviewed = review_trajectory(original,'VERIFIED_SUCCESS',outcome_evidence='Read the file and compared exact bytes')
    assert reviewed.verification_passed and reviewed.reviewed_at
    assert not DatasetCurator.training_eligible(reviewed)
    assert not original.verification_passed


def test_explicit_approval_with_evidence_and_consent_is_eligible():
    reviewed = review_trajectory(run(),'VERIFIED_SUCCESS',True,True,'Exact bytes match expected output')
    assert DatasetCurator.training_eligible(reviewed)


@pytest.mark.parametrize('updates,consent,evidence', [
    ({},False,'Compared artifact'), ({},True,''),
    ({'provenance':'unknown'},True,'Compared artifact'),
    ({'steps':[TrajectoryStep(action='search',success=False)]},True,'Compared artifact'),
    ({'steps':[TrajectoryStep(action='claim success')]},True,'Compared artifact')])
def test_ineligible_approval_is_rejected_without_mutating_record(updates,consent,evidence):
    original = run(**updates)
    with pytest.raises(ValueError):
        review_trajectory(original,'VERIFIED_SUCCESS',True,consent,evidence)
    assert not original.training_approved


def test_rejection_revokes_previous_approval():
    approved = review_trajectory(run(),'VERIFIED_SUCCESS',True,True,'Compared artifact')
    rejected = review_trajectory(approved,'REJECTED')
    assert not rejected.training_approved and not rejected.verification_passed
    assert not DatasetCurator.training_eligible(rejected)


def test_invalid_status_and_blank_evidence_are_rejected():
    with pytest.raises(ValueError):
        review_trajectory(run(),'not-a-status')
    with pytest.raises(ValueError):
        review_trajectory(run(),'VERIFIED_SUCCESS',outcome_evidence='   ')
