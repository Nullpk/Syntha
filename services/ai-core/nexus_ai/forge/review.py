import time
from nexus_ai.forge.trajectories import TrajectoryStatus
from nexus_ai.forge.dataset import DatasetCurator
from nexus_ai.security.audit import audit_logger


def review_trajectory(traj, status, training_approved=False, consent_eligible=False, outcome_evidence=None):
    if status not in ('VERIFIED_SUCCESS', 'UNVERIFIED', 'REJECTED'):
        raise ValueError('Choose verified success, unverified, or rejected.')
    reviewed = traj.model_copy(deep=True)
    evidence = (outcome_evidence or '').strip()
    if status == 'VERIFIED_SUCCESS' and not evidence:
        raise ValueError('Describe the observed outcome evidence before verifying this run.')
    reviewed.status = TrajectoryStatus(status)
    reviewed.verification_passed = status == 'VERIFIED_SUCCESS'
    reviewed.training_approved = training_approved and reviewed.verification_passed
    reviewed.consent_eligible = consent_eligible
    reviewed.outcome_evidence = audit_logger.redact(evidence) if evidence else None
    reviewed.reviewed_at = time.time()
    if training_approved:
        reasons = DatasetCurator.exclusion_reasons(reviewed)
        if reasons:
            raise ValueError('Cannot approve for training: ' + ' '.join(reasons))
    return reviewed
