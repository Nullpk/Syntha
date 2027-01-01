import json
from nexus_ai.forge.auto_trainer import AutoLearningController, AutoTrainState
from nexus_ai.forge.trajectories import Trajectory, TrajectoryStep, TrajectoryStatus


def _make_traj(tid: str, objective: str, verified: bool = True, steps=None) -> Trajectory:
    return Trajectory(
        id=tid,
        objective=objective,
        model_identity="antigravity" if verified else "nullpk-3b",
        provenance="cloud_teacher" if verified else "local",
        status=TrajectoryStatus.VERIFIED_SUCCESS if verified else TrajectoryStatus.UNVERIFIED,
        verification_passed=verified,
        consent_eligible=verified,
        training_approved=verified,
        outcome_evidence="Verified output on disk" if verified else None,
        steps=steps or [
            TrajectoryStep(
                step_num=1,
                action="Execute verified operation",
                tool_name="write_file",
                parameters={"path": "out.txt", "content": "ok"},
                output={"created": True},
                success=verified,
            )
        ],
    )


def test_dpo_pair_extraction_pairs_success_with_similar_failure(tmp_path):
    ctrl = AutoLearningController(state_dir=str(tmp_path))
    win = _make_traj("t_win", "Create parametric cylinder STL in Blender and verify manifold", verified=True)
    lose = _make_traj("t_lose", "Create cylinder STL in Blender", verified=False)
    unrelated = _make_traj("t_other", "Search weather forecast for Tokyo", verified=False)

    pairs = ctrl.extract_dpo_pairs([win, lose, unrelated], min_similarity=0.25)
    assert len(pairs) == 1
    assert pairs[0]["chosen_trajectory_id"] == "t_win"
    assert pairs[0]["rejected_trajectory_id"] == "t_lose"
    assert pairs[0]["source"] == "cross_trajectory"


def test_dpo_pair_extraction_captures_intra_trajectory_repair(tmp_path):
    ctrl = AutoLearningController(state_dir=str(tmp_path))
    repaired = _make_traj(
        "t_rep",
        "Fix pytest failure in calculator module",
        verified=True,
        steps=[
            TrajectoryStep(step_num=1, action="Bad edit", tool_name="patch_file", parameters={"path": "calc.py"}, output={"error": "syntax"}, success=False),
            TrajectoryStep(step_num=2, action="Good edit", tool_name="patch_file", parameters={"path": "calc.py"}, output={"ok": True}, success=True),
        ],
    )
    pairs = ctrl.extract_dpo_pairs([repaired])
    assert len(pairs) == 1
    assert pairs[0]["source"] == "intra_trajectory_repair"


def test_policy_update_persists_across_reload(tmp_path):
    ctrl = AutoLearningController(state_dir=str(tmp_path))
    updated = ctrl.update_policy({"min_eligible_trajectories": 12, "cooldown_seconds": 600})
    assert updated.min_eligible_trajectories == 12
    assert updated.cooldown_seconds == 600

    reloaded = AutoLearningController(state_dir=str(tmp_path))
    assert reloaded.record.policy.min_eligible_trajectories == 12
    assert reloaded.record.policy.cooldown_seconds == 600
    assert reloaded.record.state == AutoTrainState.COLLECTING
