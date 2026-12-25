from growth_harness.approvals.queue import decide, enqueue, record_shipped, rollback_page_change
from growth_harness.observability.trace import audit_trail
from growth_harness.runner.collectors import FixtureCollector
from growth_harness.runner.weekly import WeeklyRunner
from growth_harness.store import Store, count_answers


def test_answer_idempotent_key(tmp_path):
    store = Store(tmp_path / "run.db")
    answer = {
        "id": "ans-1",
        "run_id": "run-1",
        "engine": "chatgpt",
        "surface": "consumer_app",
        "location": "US",
        "prompt_id": "cat-01",
        "sample": 1,
        "state": "pending",
        "raw_text": None,
        "cited_urls": [],
        "retry_count": 0,
    }
    store.put_answer(answer)
    store.put_answer({**answer, "id": "ans-2", "state": "collected", "raw_text": "hello there."})
    assert count_answers(store, "run-1") == 1
    stored = store.get_answer_by_key("run-1", "chatgpt", "consumer_app", "US", "cat-01", 1)
    assert stored["id"] == "ans-1"
    assert stored["state"] == "collected"
    store.close()


def test_export_import_roundtrip(tmp_path, brand, prompt_set):
    store = Store(tmp_path / "a.db")
    store.put_brand(brand)
    store.put_prompt_set(prompt_set)
    dump = store.export_json()
    other = Store(tmp_path / "b.db")
    other.import_json(dump)
    assert other.get_brand("cedar-and-steam")["name"] == "Cedar & Steam"
    store.close()
    other.close()


def test_weekly_runner_completes_and_resumes(tmp_path, brand, prompt_set, config):
    store = Store(tmp_path / "week.db")
    collector = FixtureCollector()
    runner = WeeklyRunner(store, collector, brand=brand, prompt_set=prompt_set, config=config)
    run = runner.start_run("run-week-1")
    # Simulate a crash after pending rows exist.
    first = store.list_answers(run["id"])[0]
    first["state"] = "pending"
    store.put_answer(first)
    finished = runner.resume(run["id"])
    assert finished["status"] == "completed"
    answers = store.list_answers(run["id"])
    assert len(answers) == 20 * 2
    assert all(answer["state"] in {"scored", "failed"} for answer in answers)
    store.close()


def test_single_answer_rerun_does_not_duplicate(tmp_path, brand, prompt_set, config):
    store = Store(tmp_path / "rerun.db")
    runner = WeeklyRunner(store, FixtureCollector(), brand=brand, prompt_set=prompt_set, config=config)
    run = runner.start_run("run-week-2")
    runner.execute(run["id"])
    before = count_answers(store, run["id"])
    runner.rerun_answer(
        run["id"],
        engine="chatgpt",
        surface="consumer_app",
        location="US",
        prompt_id="cat-01",
        sample=1,
    )
    assert count_answers(store, run["id"]) == before
    store.close()


def test_persistent_failure_goes_to_dead_letter(tmp_path, brand, prompt_set, config):
    store = Store(tmp_path / "dead.db")
    collector = FixtureCollector(fail_keys={"cat-01"})
    runner = WeeklyRunner(store, collector, brand=brand, prompt_set=prompt_set, config=config)
    run = runner.start_run("run-week-3")
    runner.execute(run["id"])
    dead = store.list_dead_letters(run["id"])
    assert dead
    failed = [a for a in store.list_answers(run["id"]) if a["prompt_id"] == "cat-01"]
    assert all(a["state"] == "failed" for a in failed)
    scores = store.list_scores(run["id"])
    failed_ids = {a["id"] for a in failed}
    assert failed_ids.isdisjoint({s["answer_id"] for s in scores})
    store.close()


def test_approval_queue_never_publishes(tmp_path):
    store = Store(tmp_path / "appr.db")
    item = enqueue(
        store,
        kind="page_change",
        payload={"page": "/guides/small-kitchen", "after": "new copy", "publish": False},
        previous_snapshot={"page": "/guides/small-kitchen", "content": "old copy"},
        business_id="cedar-and-steam",
    )
    assert item["status"] == "pending_approval"
    approved = decide(store, item["id"], approve=True, decided_by="owner")
    assert approved["status"] == "approved"
    draft = rollback_page_change(store, item["id"])
    assert draft["payload"]["publish"] is False
    store.close()


def test_shipped_log_requires_approval(tmp_path, facts, fixes):
    store = Store(tmp_path / "ship.db")
    store.put_fact(facts[0])
    store.put_fix(fixes[0])
    item = enqueue(
        store,
        kind="weekly_fix_list",
        payload={"fixes": ["fix-01"]},
        run_id="run-baseline-a",
    )
    try:
        record_shipped(
            store,
            fix_id="fix-01",
            approval_id=item["id"],
            fact_ids=["fact-01"],
            answer_ids=["ans-001"],
        )
        raised = False
    except ValueError:
        raised = True
    assert raised
    decide(store, item["id"], approve=True, decided_by="owner")
    entry = record_shipped(
        store,
        fix_id="fix-01",
        approval_id=item["id"],
        fact_ids=["fact-01", "fact-02"],
        answer_ids=["ans-001"],
    )
    assert entry["fix_id"] == "fix-01"
    trail = audit_trail(store, "run-baseline-a")
    assert trail[0]["fact_ids"] == ["fact-01", "fact-02"]
    store.close()


def test_execute_does_not_reload_every_answer_per_answer(tmp_path, brand, prompt_set, config):
    store = Store(tmp_path / "scale.db")
    runner = WeeklyRunner(store, FixtureCollector(), brand=brand, prompt_set=prompt_set, config=config)
    run = runner.start_run("run-scale")
    loads = []
    original = store.list_answers
    store.list_answers = lambda run_id: loads.append(run_id) or original(run_id)
    finished = runner.execute(run["id"])
    assert len(loads) <= 2
    assert finished["checkpoint"]["completed"] == 20 * 2
    store.close()
