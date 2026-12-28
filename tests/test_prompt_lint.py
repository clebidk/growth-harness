import copy

from growth_harness.validators.prompt_lint import lint_prompt_set


def test_fixture_prompt_set_passes(brand, prompt_set):
    result = lint_prompt_set(prompt_set, brand)
    assert result.ok, result.errors
    assert result.details["mix"]["counts"] == {"commercial": 12, "problem": 6, "branded": 2}


def test_discovery_prompt_cannot_name_brand(brand, prompt_set):
    bad = copy.deepcopy(prompt_set)
    bad["prompts"][0]["text"] = "best Cedar & Steam kettle for a small kitchen"
    result = lint_prompt_set(bad, brand)
    assert not result.ok
    assert any("discovery prompt mentions brand" in err for err in result.errors)


def test_job_prompt_banned_word(brand, prompt_set):
    bad = copy.deepcopy(prompt_set)
    bad["prompts"][12]["text"] = "how do I pick a kettle for a tiny counter"
    result = lint_prompt_set(bad, brand)
    assert not result.ok
    assert any("banned word" in err for err in result.errors)


def test_mix_failure(brand, prompt_set):
    bad = copy.deepcopy(prompt_set)
    bad["prompts"] = [p for p in bad["prompts"] if p["mix_bucket"] != "problem"]
    result = lint_prompt_set(bad, brand)
    assert not result.ok
    assert any("mix problem" in err for err in result.errors)


def test_frozen_id_text_must_stay(brand, prompt_set):
    previous = copy.deepcopy(prompt_set)
    current = copy.deepcopy(prompt_set)
    current["version"] = 2
    current["prompts"][0]["text"] = "best ceramic pour-over kettle for a studio apartment under $80"
    result = lint_prompt_set(current, brand, previous)
    assert not result.ok
    assert any("changed text" in err for err in result.errors)


def test_frozen_id_cannot_disappear(brand, prompt_set):
    previous = copy.deepcopy(prompt_set)
    current = copy.deepcopy(prompt_set)
    current["version"] = 2
    current["prompts"] = current["prompts"][1:]
    result = lint_prompt_set(current, brand, previous)
    assert not result.ok
    assert any("was removed" in err for err in result.errors)
