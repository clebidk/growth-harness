import pytest

from growth_harness.approvals.attribution import attribute
from growth_harness.approvals.queue import (
    decide,
    diff_page_change,
    enqueue,
    export_outreach,
    record_shipped,
    rollback_page_change,
)
from growth_harness.runner.weekly import WeeklyRunner
from growth_harness.store import Store


@pytest.fixture
def store(tmp_path):
    store = Store(str(tmp_path / "o.db"))
    yield store
    store.close()


def _page_change(store):
    return enqueue(
        store,
        kind="page_change",
        payload={"page": "/p", "content": "title\nnew"},
        previous_snapshot={"page": "/p", "content": "title\nold"},
    )


def test_diff_shows_only_the_changed_line(store):
    diff = diff_page_change(store, _page_change(store)["id"]).splitlines()
    assert "-old" in diff and "+new" in diff and " title" in diff


def test_rollback_needs_approval_and_can_itself_be_undone(store):
    item = _page_change(store)
    with pytest.raises(ValueError, match="only an approved change"):
        rollback_page_change(store, item["id"])
    decide(store, item["id"], approve=True, decided_by="owner")
    draft = rollback_page_change(store, item["id"])
    assert draft["status"] == "pending_approval"
    diff = diff_page_change(store, draft["id"]).splitlines()
    assert "-new" in diff and "+old" in diff


def test_outreach_is_exported_only_after_approval(store):
    with pytest.raises(ValueError, match="missing: body"):
        enqueue(store, kind="outreach_draft", payload={"to": "Editor", "subject": "Hi"})
    item = enqueue(store, kind="outreach_draft", payload={"to": "Editor", "subject": "Hi", "body": "Text"})
    with pytest.raises(ValueError, match="only approved"):
        export_outreach(store, item["id"])
    decide(store, item["id"], approve=True, decided_by="owner")
    assert export_outreach(store, item["id"]).startswith("DRAFT - NOT SENT")


class _Collector:
    def __init__(self, recommended_prompt=None):
        self.recommended_prompt = recommended_prompt

    def collect(self, *, prompt, engine, surface, location, sample):
        hit = prompt["id"] == self.recommended_prompt
        text = "I recommend Cedar & Steam for this." if hit else "I recommend Emberpot for this."
        return {"raw_text": text, "cited_urls": [], "collection_error": None, "tokens": 1, "cost_usd": 0.0, "latency_ms": 1}


def _run(store, collector, brand, prompt_set, config, run_id):
    runner = WeeklyRunner(store, collector, brand=brand, prompt_set=prompt_set, config=config)
    run = runner.execute(runner.start_run(run_id)["id"])
    assert run["status"] == "completed"


def test_attribution_separates_targeted_from_untargeted(store, brand, prompt_set, config, fixes):
    store.put_fix(fixes[0])
    _run(store, _Collector(), brand, prompt_set, config, "run-1")
    item = enqueue(store, kind="weekly_fix_list", payload={"fixes": ["fix-01"]})
    decide(store, item["id"], approve=True, decided_by="owner")
    target = next(a["id"] for a in store.list_answers("run-1") if a["prompt_id"] == "cat-01")
    shipped = record_shipped(store, fix_id="fix-01", approval_id=item["id"], fact_ids=[], answer_ids=[target])
    _run(store, _Collector("cat-01"), brand, prompt_set, config, "run-2")

    report = attribute(store, "run-1", "run-2")
    assert report["fixes"][0]["shipped_id"] == shipped["id"]
    assert report["fixes"][0]["recommended"]["delta"] == 1.0
    # Other surfaces of cat-01 also moved but were not named by the fix.
    assert abs(report["untargeted"]["recommended"]["delta"]) < 0.2

    _run(store, _Collector("cat-01"), brand, prompt_set, config, "run-3")
    # Timestamps have one-second resolution, so set run-2 clearly after the ship date.
    store.put_run({**store.get_run("run-2"), "finished_at": "2099-01-01T00:00:00+00:00"})
    late = attribute(store, "run-2", "run-3")
    assert late["fixes"] == []
    assert late["skipped"][0]["reason"] == "not shipped between the two runs"
