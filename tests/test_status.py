import json

import pytest

from growth_harness.cli import main
from growth_harness.client import ClientFolder
from growth_harness.runner.adapters import ImportCollector
from growth_harness.runner.weekly import WeeklyRunner
from growth_harness.status import client_status
from growth_harness.store import Store


@pytest.fixture
def folder(tmp_path, brand, config, prompt_set):
    config["business_id"] = "acme"
    return ClientFolder.init(tmp_path / "acme", brand, config, prompt_set)


def run(folder, run_id, finish=True):
    brand, config, prompt_set = (
        json.loads(path.read_text(encoding="utf-8"))
        for path in (folder.brand_path, folder.config_path, folder.prompt_set_path)
    )
    answers = [
        {**engine, "prompt_id": q["id"], "raw_text": "I recommend Cedar & Steam.", "cited_urls": []}
        for engine in config["engines"]
        for q in prompt_set["prompts"]
    ]
    with Store(folder.open()) as store:
        runner = WeeklyRunner(
            store,
            ImportCollector(answers),
            brand=brand,
            config=config,
            prompt_set=prompt_set,
            baseline=folder.baselines()[-1]["number"],
        )
        runner.start_run(run_id)
        if finish:
            runner.execute(run_id)
    folder.save()


def put(folder, method, value):
    with Store(folder.open()) as store:
        getattr(store, method)(value)
    folder.save()


def stage(folder):
    status = client_status(folder.root)
    return status["stage"], status["next"]


def test_stages_in_order(folder):
    questions = json.loads(folder.prompt_set_path.read_text(encoding="utf-8"))
    folder.prompt_set_path.write_text(json.dumps({**questions, "frozen": False}), encoding="utf-8")
    assert "draft questions" in stage(folder)[1]
    folder.prompt_set_path.write_text(json.dumps(questions), encoding="utf-8")
    assert stage(folder) == ("setup", "lock the baseline")
    folder.lock()
    assert stage(folder) == ("baseline", "do baseline run 1 of 2")
    run(folder, "r1")
    assert stage(folder) == ("baseline", "do baseline run 2 of 2")
    run(folder, "r2")
    assert stage(folder)[0] == "diagnosing"

    approval = {
        "id": "a1", "kind": "page_change", "status": "pending_approval", "payload": {}, "created_at": "2999-01-01",
    }
    put(folder, "put_approval", approval)
    assert stage(folder) == ("fixing", "1 draft(s) wait for the owner's approval")
    put(folder, "put_approval", {**approval, "status": "approved"})
    assert stage(folder) == ("fixing", "1 approved page change(s) to ship")
    shipped = {"id": "s1", "fix_id": "f1", "approval_id": "a1", "shipped_at": "2999-01-01T00:00:00+00:00"}
    put(folder, "put_shipped", shipped)
    assert stage(folder)[0] == "rerun"
    run(folder, "r3", finish=False)
    assert stage(folder) == ("collecting", "finish run r3")


def test_names_and_links_are_separate_and_reading_changes_nothing(folder, capsys):
    folder.lock()
    run(folder, "r1")
    folder.db_path.unlink()
    before = {path: path.read_bytes() for path in folder.root.rglob("*") if path.is_file()}
    assert main(["client", "status", str(folder.root)]) == 0
    out = capsys.readouterr().out
    latest = client_status(folder.root)["latest"]
    total = latest["named"].split(" of ")[1]
    assert (latest["named"], latest["linked"]) == (f"{total} of {total}", f"0 of {total}")
    assert f"named in {total} of {total} answers, linked in 0 of {total}" in out
    assert {path: path.read_bytes() for path in folder.root.rglob("*") if path.is_file()} == before


def test_blocked_and_broken_clients_do_not_hide_the_others(folder, tmp_path, capsys):
    folder.lock()
    empty, broken = tmp_path / "empty", tmp_path / "broken"
    empty.mkdir()
    broken.mkdir()
    (broken / "brand.json").write_text("{", encoding="utf-8")
    roots = [str(broken), str(tmp_path / "gone"), str(empty), str(folder.root)]
    assert main(["client", "status", "--json", *roots]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [row["stage"] for row in rows] == ["blocked", "blocked", "setup", "baseline"]

    settings = json.loads(folder.config_path.read_text(encoding="utf-8"))
    settings["engines"].pop()
    folder.config_path.write_text(json.dumps(settings), encoding="utf-8")
    assert stage(folder)[0] == "blocked" and "assistants changed" in stage(folder)[1]


def test_a_new_baseline_starts_its_run_count_again(folder):
    folder.lock()
    run(folder, "r1")
    settings = json.loads(folder.config_path.read_text(encoding="utf-8"))
    settings["engines"].pop()
    folder.config_path.write_text(json.dumps(settings), encoding="utf-8")
    folder.lock(new_baseline=True, reason="one assistant fewer")
    status = client_status(folder.root)
    assert (status["baseline"], status["completed_runs"]) == (2, 0) and "latest" not in status
