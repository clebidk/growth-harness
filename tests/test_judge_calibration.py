import json
from types import SimpleNamespace

import pytest

from growth_harness.evals.calibration import calibrate
from growth_harness.scoring.baseline import score_answer
from growth_harness.scoring.claude_client import ClaudeJudgeClient, JudgeBudgetExceeded, JudgeError
from growth_harness.scoring.llm_judge import LLMJudgeScorer

REPLY = json.dumps({"mentioned": True, "recommended": False, "cited": False})


class FakeSDK:
    def __init__(self, stop_reason="end_turn", text=REPLY):
        self.requests = []
        self.stop_reason, self.text = stop_reason, text
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request):
        self.requests.append(request)
        return SimpleNamespace(
            model=request["model"],
            stop_reason=self.stop_reason,
            content=[SimpleNamespace(type="text", text=self.text)],
            usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
        )


def _answer(text="Cedar & Steam exists."):
    return {"id": "a1", "run_id": "r1", "raw_text": text, "cited_urls": [], "collection_error": None}


def test_judge_makes_no_call_without_a_budget():
    sdk = FakeSDK()
    with pytest.raises(JudgeBudgetExceeded):
        ClaudeJudgeClient(sdk=sdk).complete("hi")
    assert sdk.requests == []


def test_judge_tracks_cost_and_stops_at_cap(brand, monkeypatch):
    monkeypatch.delenv("GROWTH_HARNESS_JUDGE_MODEL", raising=False)
    sdk = FakeSDK()
    client = ClaudeJudgeClient(max_cost_usd=0.2, sdk=sdk)
    score = LLMJudgeScorer(client).score_answer(_answer(), brand)
    assert score["mentioned"] is True
    assert client.spent_usd == pytest.approx(0.006)
    assert "cedarandsteam.example" in sdk.requests[0]["messages"][0]["content"]
    client.spent_usd = 0.1
    with pytest.raises(JudgeBudgetExceeded):
        client.complete("hi")


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_judge_rejects_unfinished_reply(stop_reason):
    client = ClaudeJudgeClient(max_cost_usd=1, sdk=FakeSDK(stop_reason=stop_reason))
    with pytest.raises(JudgeError, match=stop_reason):
        client.complete("hi")


def test_judge_model_comes_from_env(monkeypatch):
    monkeypatch.setenv("GROWTH_HARNESS_JUDGE_MODEL", "claude-haiku-5-5")
    sdk = FakeSDK()
    ClaudeJudgeClient(max_cost_usd=1, sdk=sdk).complete("hi")
    assert sdk.requests[0]["model"] == "claude-haiku-5-5"


@pytest.mark.parametrize("bad", [{"first_place": "yes"}, {"competitors_recommended": [1]}, {"position": "1"}])
def test_judge_output_is_checked_against_the_full_schema(brand, bad):
    text = json.dumps({"mentioned": True, "recommended": False, "cited": False, **bad})
    client = ClaudeJudgeClient(max_cost_usd=1, sdk=FakeSDK(text=text))
    with pytest.raises(ValueError, match="failed schema"):
        LLMJudgeScorer(client).score_answer(_answer(), brand)


def test_calibration_lists_each_disagreement(brand, prompt_set):
    def always_mentioned(answer, brand, prompt):
        return {**score_answer(answer, brand, prompt), "mentioned": True}

    report = calibrate(always_mentioned, brand, prompt_set)
    mentioned = report["dimensions"]["mentioned"]
    assert mentioned["false_positives"] > 0 and mentioned["false_negatives"] == 0
    listed = [row for row in report["disagreements"] if "mentioned" in row["wrong"]]
    assert len(listed) == mentioned["false_positives"]


def test_calibration_keeps_results_when_one_call_fails(brand, prompt_set):
    def flaky(answer, brand, prompt):
        if answer["id"] == "c-negated":
            raise JudgeError("judge stopped with refusal")
        return score_answer(answer, brand, prompt)

    report = calibrate(flaky, brand, prompt_set)
    assert [row["id"] for row in report["errors"]] == ["c-negated"]
    assert report["n"] == 21
