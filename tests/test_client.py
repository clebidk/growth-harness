import copy
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from growth_harness.cli import main
from growth_harness.client import ClientFolder
from growth_harness.paths import repo_root
from growth_harness.runner.collectors import FixtureCollector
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


def weekly(folder, run_id):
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
    return main(["weekly", "--client", str(folder.root), "--run-id", run_id, "--answers", str(path)])


def record(folder):
    return json.loads(folder.record_path.read_text(encoding="utf-8"))["tables"]


def test_two_clients_run_at_once_and_stay_separate(tmp_path, make, capsys):
    folders = [ClientFolder.init(tmp_path / name, *make(name)) for name in ("a", "b")]
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda f: weekly(f, "week-1"), folders))
    assert codes == [0, 0]
    tables = [record(folder) for folder in folders]
    assert [t["runs"][0]["business_id"] for t in tables] == ["a", "b"]
    ids = [{answer["id"] for answer in t["answers"]} for t in tables]
    assert len(ids[0]) == len(ids[1]) == 40 and ids[0].isdisjoint(ids[1])


def test_database_is_rebuilt_from_the_record(tmp_path, make, capsys):
    folder = ClientFolder.init(tmp_path / "a", *make("a"))
    assert weekly(folder, "week-1") == 0
    before = record(folder)
    folder.db_path.unlink()
    assert main(["score-tally", "--client", str(folder.root), "--run", "week-1"]) == 0
    assert record(folder) == before


def test_changed_record_is_not_overwritten(tmp_path, make, capsys):
    folder = ClientFolder.init(tmp_path / "a", *make("a"))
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
