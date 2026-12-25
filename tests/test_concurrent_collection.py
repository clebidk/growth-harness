import threading
import time

from growth_harness.runner.collectors import FixtureCollector
from growth_harness.runner.weekly import WeeklyRunner
from growth_harness.store import Store


class Tracking(FixtureCollector):
    """Fixture answers, slow enough to overlap. Records calls and peak parallelism."""

    def __init__(self, raise_on=()):
        super().__init__()
        self.lock = threading.Lock()
        self.count = self.active = self.peak = 0
        self.raise_on = set(raise_on)

    def collect(self, **kwargs):
        with self.lock:
            self.count += 1
            number = self.count
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            time.sleep(0.01)
            if number in self.raise_on:
                raise ConnectionError("dropped")
            return super().collect(**kwargs)
        finally:
            with self.lock:
                self.active -= 1


def _run(path, collector, brand, prompt_set, config, **kwargs):
    store = Store(path)
    runner = WeeklyRunner(store, collector, brand=brand, prompt_set=prompt_set, config=config, **kwargs)
    runner.start_run("run-c")
    return store, runner, runner.execute("run-c")


def _outcome(store, run):
    answers = [(a["engine"], a["prompt_id"], a["state"], a["raw_text"]) for a in store.list_answers("run-c")]
    cost = sum(t["cost_usd"] for t in store.list_traces("run-c"))
    return run["status"], run["checkpoint"]["completed"], answers, round(cost, 6)


def test_concurrent_collection_matches_serial(tmp_path, brand, prompt_set, config):
    serial_store, _, serial = _run(tmp_path / "s.db", Tracking(), brand, prompt_set, config)
    collector = Tracking()
    store, _, run = _run(tmp_path / "c.db", collector, brand, prompt_set, config, concurrency=8)
    assert 1 < collector.peak <= 8
    assert collector.count == 40
    assert all(state == "scored" for _, _, state, _ in _outcome(serial_store, serial)[2])
    assert _outcome(store, run) == _outcome(serial_store, serial)


def test_concurrent_collection_never_spends_past_the_budget(tmp_path, brand, prompt_set, config):
    config["budgets"]["max_cost_usd"] = 0.021  # room for 10 reservations of 0.002
    collector = Tracking()
    store, _, run = _run(tmp_path / "b.db", collector, brand, prompt_set, config, concurrency=8)
    assert run["status"] == "paused"
    assert sum(t["cost_usd"] for t in store.list_traces("run-c")) <= 0.021
    # Every paid call is stored, so resume never buys it twice.
    saved = [a for a in store.list_answers("run-c") if a["state"] != "pending"]
    assert len(saved) == collector.count


def test_concurrent_collection_retries_dropped_connections(tmp_path, brand, prompt_set, config):
    collector = Tracking(raise_on={3, 11})
    store, _, run = _run(tmp_path / "d.db", collector, brand, prompt_set, config, concurrency=8)
    assert run["status"] == "completed"
    assert collector.count == 42
    assert all(a["state"] == "scored" for a in store.list_answers("run-c"))


def test_concurrent_collection_dead_letters_once(tmp_path, brand, prompt_set, config):
    config["max_retries"] = 0
    collector = Tracking(raise_on=set(range(33, 41)))
    store, _, run = _run(tmp_path / "x.db", collector, brand, prompt_set, config, concurrency=8)
    assert collector.count == 40
    assert run["checkpoint"]["completed"] == 40
    assert store.conn.execute("SELECT COUNT(*) FROM dead_letters").fetchone()[0] == 8
