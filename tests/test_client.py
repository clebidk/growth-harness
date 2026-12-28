import copy
import dataclasses
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from growth_harness.cli import main
from growth_harness.client import ClientFolder
from growth_harness.paths import repo_root
from growth_harness.runner.collectors import FixtureCollector
from growth_harness.runner.live import ENGINES
from growth_harness.runner.weekly import WeeklyRunner
from growth_harness.store import Store


@pytest.fixture
def make(brand, prompt_set, config):
    def files(client_id):
        b, p, c = copy.deepcopy(brand), copy.deepcopy(prompt_set), copy.deepcopy(config)
        b["id"] = p["brand_id"] = c["brand_id"] = c["business_id"] = client_id
        p["id"] = c["prompt_set_id"] = f"{client_id}-weekly"
        return b, c, p

    return files


def weekly(folder, run_id, *extra):
    """Replay one recorded answer per question, as a real client run would."""
    questions = json.loads(folder.prompt_set_path.read_text(encoding="utf-8"))["prompts"]
    engines = json.loads(folder.config_path.read_text(encoding="utf-8"))["engines"]
    answers = [
        {**engine, "prompt_id": q["id"], "raw_text": "I recommend Emberpot for most kitchens.", "cited_urls": []}
        for engine in engines
        for q in questions
    ]
    path = folder.root.parent / f"{folder.root.name}-answers.json"
    path.write_text(json.dumps(answers), encoding="utf-8")
    return main(["weekly", "--client", str(folder.root), "--run-id", run_id, "--answers", str(path), *extra])


def record(folder):
    return json.loads(folder.record_path.read_text(encoding="utf-8"))["tables"]


def test_two_clients_run_at_once_and_stay_separate(tmp_path, make, capsys):
    folders = [ClientFolder.init(tmp_path / name, *make(name)) for name in ("a", "b")]
    for folder in folders:
        folder.lock()
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda f: weekly(f, "week-1"), folders))
    assert codes == [0, 0]
    tables = [record(folder) for folder in folders]
    assert [t["runs"][0]["business_id"] for t in tables] == ["a", "b"]
    ids = [{answer["id"] for answer in t["answers"]} for t in tables]
    assert len(ids[0]) == len(ids[1]) == 40 and ids[0].isdisjoint(ids[1])


def test_database_is_rebuilt_from_the_record(tmp_path, make, capsys):
    folder = ClientFolder.init(tmp_path / "a", *make("a"))
    folder.lock()
    assert weekly(folder, "week-1") == 0
    before = record(folder)
    folder.db_path.unlink()
    assert main(["score-tally", "--client", str(folder.root), "--run", "week-1"]) == 0
    assert record(folder) == before


def test_changed_record_is_not_overwritten(tmp_path, make, capsys):
    folder = ClientFolder.init(tmp_path / "a", *make("a"))
    folder.lock()
    assert weekly(folder, "week-1") == 0
    pulled = folder.record_path.read_text(encoding="utf-8") + "\n"
    folder.record_path.write_text(pulled, encoding="utf-8")
    assert weekly(folder, "week-2") == 2
    assert "changed since" in capsys.readouterr().err
    assert folder.record_path.read_text(encoding="utf-8") == pulled


def test_mixed_up_files_are_refused(tmp_path, make):
    (brand_a, config_a, questions_a), (_, _, questions_b) = make("a"), make("b")
    with pytest.raises(ValueError, match="questions are for brand 'b'"):
        ClientFolder.init(tmp_path / "a", brand_a, config_a, questions_b)
    assert not (tmp_path / "a").exists()
    with Store(tmp_path / "x.db") as store:
        with pytest.raises(ValueError, match="do not match"):
            WeeklyRunner(store, FixtureCollector(), brand=brand_a, config=config_a, prompt_set=questions_b).start_run()
        assert store.business_ids() == set()
    with pytest.raises(ValueError, match="pin question set version 2"):
        ClientFolder.init(tmp_path / "a", brand_a, {**config_a, "prompt_set_version": 2}, questions_a)


def test_one_database_cannot_hold_two_clients_or_reuse_a_run_id(tmp_path, make):
    def runner(store, client_id):
        brand, config, prompt_set = make(client_id)
        return WeeklyRunner(store, FixtureCollector(), brand=brand, config=config, prompt_set=prompt_set)

    with Store(tmp_path / "x.db") as store:
        runner(store, "a").start_run("week-1")
        with pytest.raises(ValueError, match="another client: a"):
            runner(store, "b").start_run("week-2")
        with pytest.raises(ValueError, match="another client: a"):
            runner(store, "b").resume("week-1")
        with pytest.raises(ValueError, match="already exists"):
            runner(store, "a").start_run("week-1")
        newer = runner(store, "a")
        newer.prompt_set = {**newer.prompt_set, "version": 2}
        with pytest.raises(ValueError, match="version 1; resume it with that set"):
            newer.resume("week-1")


def test_folder_rules(tmp_path, make, capsys):
    brand, config, prompt_set = make("a")
    with pytest.raises(ValueError, match="outside the harness repository"):
        ClientFolder(repo_root() / "clients" / "a")
    folder = ClientFolder.init(tmp_path / "a", brand, config)
    assert folder.check() == []
    assert main(["weekly", "--client", str(folder.root), "--answers", "x.json"]) == 2
    assert "no prompt_set.json yet" in capsys.readouterr().err
    with pytest.raises(ValueError, match="already exists"):
        ClientFolder.init(tmp_path / "a", brand, config, prompt_set)
    assert "data/harness.db*" in (folder.root / ".gitignore").read_text(encoding="utf-8")


def test_synthetic_answers_never_enter_a_client_record(tmp_path, make, capsys):
    folder = ClientFolder.init(tmp_path / "a", *make("a"))
    assert main(["weekly", "--client", str(folder.root)]) == 2
    assert "needs --live or --answers" in capsys.readouterr().err
    assert not folder.record_path.exists()


def edit(path, change):
    value = json.loads(path.read_text(encoding="utf-8"))
    change(value)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_a_run_needs_a_lock_on_approved_questions(tmp_path, make, capsys):
    brand, config, prompt_set = make("a")
    folder = ClientFolder.init(tmp_path / "a", brand, config, {**prompt_set, "frozen": False})
    assert weekly(folder, "week-1") == 2
    assert "nothing is locked yet" in capsys.readouterr().err
    with pytest.raises(ValueError, match="still a draft"):
        folder.lock()
    edit(folder.prompt_set_path, lambda p: p.update(frozen=True))
    assert main(["client", "lock", str(folder.root)]) == 0
    assert weekly(folder, "week-1") == 0
    assert record(folder)["runs"][0]["baseline"] == 1
    assert folder.lock()["number"] == 1 and len(folder.baselines()) == 1


@pytest.mark.parametrize(
    "file, change, named",
    [
        ("brand.json", lambda b: b["aliases"].append("CS Kettles"), "brand"),
        ("brand.json", lambda b: b["seed_competitors"].pop(), "brand"),
        ("business_config.json", lambda c: c["engines"].pop(), "assistants"),
        ("business_config.json", lambda c: c["engines"][0].update(surface="api"), "assistants"),
        ("business_config.json", lambda c: c["locale"].update(location_label="Texas"), "locale"),
        ("prompt_set.json", lambda p: p["prompts"][0].update(text="best small kettle"), "questions"),
    ],
)
def test_a_locked_client_refuses_runs_after_a_change(tmp_path, make, capsys, file, change, named):
    folder = ClientFolder.init(tmp_path / "a", *make("a"))
    folder.lock()
    edit(folder.root / file, change)
    assert weekly(folder, "week-1") == 2
    assert f"{named} changed since baseline 1" in capsys.readouterr().err
    assert main(["client", "check", str(folder.root)]) == 1
    with pytest.raises(ValueError, match="--new-baseline with --reason"):
        folder.lock(new_baseline=True)


def test_budget_and_notes_can_change_without_a_new_baseline(tmp_path, make):
    folder = ClientFolder.init(tmp_path / "a", *make("a"))
    folder.lock()
    edit(folder.config_path, lambda c: c["budgets"].update(max_cost_usd=9) or c["engines"].reverse())
    edit(folder.brand_path, lambda b: b["assumptions"].append("More context."))
    assert folder.baseline_problem() is None


def test_scoring_change_needs_a_new_baseline(tmp_path, make, monkeypatch):
    folder = ClientFolder.init(tmp_path / "a", *make("a"))
    folder.lock()
    monkeypatch.setattr("growth_harness.client.SCORER_ID", "baseline-next")
    assert "scoring changed" in folder.baseline_problem()


def test_new_baseline_keeps_old_runs_readable_but_not_comparable(tmp_path, make, capsys):
    folder = ClientFolder.init(tmp_path / "a", *make("a"))
    folder.lock()
    assert weekly(folder, "old") == 0
    edit(folder.prompt_set_path, lambda p: p["prompts"].pop(0))
    edit(folder.prompt_set_path, lambda p: p["prompts"].append({**p["prompts"][0], "id": "cat-99"}))
    with pytest.raises(ValueError, match="still version 1"):
        folder.lock(new_baseline=True, reason="swap one question")
    edit(folder.prompt_set_path, lambda p: p.update(version=2))
    edit(folder.config_path, lambda c: c.update(prompt_set_version=2))
    assert folder.lock(new_baseline=True, reason="swap one question")["number"] == 2
    assert weekly(folder, "new") == 0
    capsys.readouterr()

    assert main(["score-tally", "--client", str(folder.root), "--run", "old"]) == 0
    assert main(["attribute", "--client", str(folder.root), "--before", "old", "--after", "new"]) == 2
    assert main(["weekly", "--client", str(folder.root), "--answers", "x.json", "--resume", "old"]) == 2


def test_runs_of_different_baselines_are_refused_with_the_same_questions(tmp_path, make, capsys):
    folder = ClientFolder.init(tmp_path / "a", *make("a"))
    folder.lock()
    assert weekly(folder, "old") == 0
    edit(folder.brand_path, lambda b: b["aliases"].append("CS Kettles"))
    folder.lock(new_baseline=True, reason="new name")
    assert weekly(folder, "new") == 0
    capsys.readouterr()
    assert main(["attribute", "--client", str(folder.root), "--before", "old", "--after", "new"]) == 2
    assert "different baselines" in capsys.readouterr().err
    answers = folder.root.parent / "a-answers.json"
    assert main(["weekly", "--client", str(folder.root), "--answers", str(answers), "--resume", "old"]) == 2
    assert "belongs to baseline 1, not 2" in capsys.readouterr().err


def test_frozen_questions_cannot_be_overwritten_in_the_store(tmp_path, prompt_set):
    with Store(tmp_path / "x.db") as store:
        store.put_prompt_set(prompt_set)
        store.put_prompt_set(prompt_set)
        changed = copy.deepcopy(prompt_set)
        changed["prompts"][0]["text"] = "best small kettle"
        with pytest.raises(ValueError, match="is frozen"):
            store.put_prompt_set(changed)


def test_a_new_default_model_needs_a_new_baseline(tmp_path, make, monkeypatch):
    brand, config, prompt_set = make("a")
    folder = ClientFolder.init(
        tmp_path / "a", brand, {**config, "engines": [{"engine": "grok", "surface": "api"}]}, prompt_set
    )
    assert folder.lock()["measures"]["assistants"][0]["model"] == ENGINES["grok:api"].model
    monkeypatch.setitem(ENGINES, "grok:api", dataclasses.replace(ENGINES["grok:api"], model="newer"))
    assert "assistants changed" in folder.baseline_problem()
