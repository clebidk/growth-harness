from growth_harness.validators.evidence_check import check_evidence
from growth_harness.validators.noise_floor import compute_noise_floor
from growth_harness.validators.score_tally import tally_scores


def test_evidence_passes(fixes, facts):
    result = check_evidence(fixes, facts)
    assert result.ok, result.errors


def test_fix_without_fact_fails(facts):
    bad = [
        {
            "id": "fix-02",
            "run_id": "run-baseline-a",
            "rank": 2,
            "action": "Do a thing",
            "type": "technical",
            "fact_ids": [],
            "status": "draft",
        }
    ]
    result = check_evidence(bad, facts)
    assert not result.ok


def test_unknown_fact_fails(fixes, facts):
    bad = [dict(fixes[0], fact_ids=["fact-99"])]
    result = check_evidence(bad, facts)
    assert not result.ok
    assert any("unknown fact" in err for err in result.errors)


def _typed(fix, rank, kind, run_id="run-baseline-a"):
    return dict(fix, id=f"fix-{rank:02}-{run_id}", rank=rank, type=kind, run_id=run_id)


def test_third_party_fix_cannot_outrank_an_owned_one(fixes, facts):
    for kind in ("outreach", "community"):
        result = check_evidence([_typed(fixes[0], 1, kind), _typed(fixes[0], 2, "page_edit")], facts)
        assert not result.ok
        assert "after every owned fix" in result.errors[0]


def test_owned_first_list_passes(fixes, facts):
    ordered = [_typed(fixes[0], 1, "profile"), _typed(fixes[0], 2, "facts"), _typed(fixes[0], 3, "outreach")]
    other_run = [_typed(fixes[0], 1, "outreach", "run-2")]
    result = check_evidence(ordered + other_run, facts)
    assert result.ok, result.errors


def _answer(i, prompt_id, engine="chatgpt"):
    return {
        "id": f"a{i}",
        "run_id": "r",
        "engine": engine,
        "surface": "consumer_app",
        "location": "US",
        "prompt_id": prompt_id,
        "sample": 1,
        "state": "scored",
        "failure_class": None,
    }


def _score(i, mentioned=False, recommended=False, cited=False):
    return {
        "answer_id": f"a{i}",
        "run_id": "r",
        "mentioned": mentioned,
        "recommended": recommended,
        "cited": cited,
        "first_place": recommended,
        "vendorless": not recommended,
        "eligible_for_visibility": True,
        "scorer": "baseline-v1",
    }


def test_tally_excludes_branded_and_failures(prompt_set):
    prompts = prompt_set["prompts"]
    answers = [
        _answer(1, "cat-01"),
        _answer(2, "b-01"),
        {**_answer(3, "cat-02"), "state": "failed", "failure_class": "timeout"},
    ]
    scores = [_score(1, mentioned=True), _score(2, mentioned=True, recommended=True)]
    result = tally_scores(answers, scores, prompts)
    assert result.ok, result.errors
    assert result.details["eligible_answers"] == 1
    assert result.details["excluded_branded"] == 1
    assert result.details["excluded_failures"] == 1
    assert result.details["mention"]["label"] == "1 of 1"
    assert result.details["headline_rank_allowed"] is False


def test_headline_floor_requires_30_and_citations(prompt_set):
    prompts = [p for p in prompt_set["prompts"] if p["cohort"] != "branded"]
    answers = []
    scores = []
    for i in range(30):
        prompt_id = prompts[i % len(prompts)]["id"]
        engine = "chatgpt" if i < 15 else "perplexity"
        answers.append(_answer(i, prompt_id, engine=engine))
        scores.append(_score(i, mentioned=True, recommended=i < 10, cited=i in {0, 1, 15, 16}))
    result = tally_scores(answers, scores, prompt_set["prompts"])
    assert result.details["eligible_answers"] == 30
    assert result.details["headline_rank_allowed"] is True


def test_noise_floor_inside_and_outside():
    a = {
        "mention": {"rate": 0.10},
        "recommendation": {"rate": 0.05},
        "citation": {"rate": 0.04},
        "first_place": {"rate": 0.02},
    }
    b = {
        "mention": {"rate": 0.12},
        "recommendation": {"rate": 0.06},
        "citation": {"rate": 0.04},
        "first_place": {"rate": 0.03},
    }
    inside = {
        "mention": {"rate": 0.13},
        "recommendation": {"rate": 0.06},
        "citation": {"rate": 0.04},
        "first_place": {"rate": 0.03},
    }
    outside = {
        "mention": {"rate": 0.30},
        "recommendation": {"rate": 0.20},
        "citation": {"rate": 0.20},
        "first_place": {"rate": 0.15},
    }
    inside_result = compute_noise_floor(a, b, inside, b)
    assert inside_result.ok
    assert inside_result.details["floors"]["mention"]["noise_floor"] == 0.02
    assert inside_result.details["comparisons"]["mention"]["inside_noise_floor"] is True
    outside_result = compute_noise_floor(a, b, outside, b)
    assert outside_result.details["comparisons"]["mention"]["inside_noise_floor"] is False
    assert outside_result.details["comparisons"]["mention"]["call_movement"] is True
