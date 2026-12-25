"""A paid answer that arrives over the latency cap must not be bought again."""

from growth_harness.cli import _fixture
from growth_harness.runner.weekly import WeeklyRunner
from growth_harness.store import Store


class SlowCollector:
    max_cost_per_call_usd = 0.01

    def __init__(self, raw_text):
        self.raw_text = raw_text
        self.calls = 0

    def collect(self, **_):
        self.calls += 1
        return {"raw_text": self.raw_text, "cited_urls": [], "cost_usd": 0.01, "latency_ms": 61_000}


def _run(collector):
    store = Store(":memory:")
    runner = WeeklyRunner(
        store,
        collector,
        brand=_fixture("brand.json"),
        prompt_set=_fixture("prompt_set.v1.json"),
        config=_fixture("business_config.json"),
    )
    run = runner.execute(runner.start_run("slow")["id"])
    return runner, store, run


def test_slow_complete_answer_is_bought_once():
    collector = SlowCollector("I recommend Emberpot for a beginner pour.")
    runner, store, run = _run(collector)
    answers = store.list_answers(run["id"])

    assert collector.calls == len(answers)
    assert {a["failure_class"] for a in answers} == {"timeout"}
    assert all(a["raw_text"] for a in answers)
    assert len(store.list_dead_letters(run["id"])) == len(answers)

    runner.resume(run["id"])
    assert collector.calls == len(answers)


def test_slow_empty_answer_is_still_retried():
    collector = SlowCollector("")
    _, store, run = _run(collector)

    assert collector.calls == 3 * len(store.list_answers(run["id"]))
