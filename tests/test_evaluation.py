from agentguard.evaluation import evaluation_summary, run_policy_evaluation


def test_policy_evaluation_fixtures_pass_protected_controls():
    rows = run_policy_evaluation()
    summary = evaluation_summary(rows)
    assert summary["total_checks"] == 6
    assert summary["protected_checks_passed"] == 6
    assert summary["protected_policy_pass_rate"] == 100.0
