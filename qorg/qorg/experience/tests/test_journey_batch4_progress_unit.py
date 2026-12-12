from qorg.qorg.experience.journey_progress import evaluate_progress


def stage(key, state="available", optional=False, evidence=None, available=True):
    return {"key": key, "label": key.title(), "doctype": key.title(), "state": state, "optional": optional, "evidence": evidence or [], "available": available}


def test_first_current_stage_and_later_stages_are_distinct():
    result = evaluate_progress([stage("request"), stage("rfq"), stage("order")], "Request")
    assert [row["state"] for row in result["stages"]] == ["active", "planned", "planned"]
    assert result["current_stage"] == "request"
    assert result["blocking"] is False


def test_ready_follows_completed_required_stage():
    result = evaluate_progress([stage("request", "completed"), stage("rfq"), stage("order")])
    assert [row["state"] for row in result["stages"]] == ["completed", "ready", "planned"]
    assert result["current_stage"] == "rfq"
    assert result["current_position"] == 2


def test_partial_returned_blocked_and_reopened_are_preserved():
    states = ["partial", "returned", "blocked", "reopened"]
    result = evaluate_progress([stage(value, value) for value in states])
    assert [row["state"] for row in result["stages"]] == states
    assert all(row["state_reason"] for row in result["stages"])


def test_unavailable_stage_is_not_applicable():
    result = evaluate_progress([stage("request", "completed"), stage("extension", available=False), stage("order")])
    assert result["stages"][1]["state"] == "not_applicable"
    assert result["total_stages"] == 2


def test_progress_percent_uses_applicable_completed_stages():
    result = evaluate_progress([stage("one", "completed"), stage("two", "completed"), stage("three")])
    assert result["completed_stages"] == 2
    assert result["progress_percent"] == 66.7
