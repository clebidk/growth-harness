"""Google AI Overviews: often there is no overview, which is neither a miss nor a failed collection."""

import json

import pytest

from growth_harness.cli import main
from growth_harness.client import ClientFolder
from growth_harness.status import client_status, format_status
from growth_harness.validators.failure_classify import NOT_SHOWN

NAMED = "I recommend Cedar & Steam for most homes, because it is simple to use."
OTHER = "Most buyers compare size, power and price before they choose one to buy."


@pytest.fixture
def folder(tmp_path, brand, config, prompt_set):
    config["business_id"] = "acme"
    config["engines"] = [
        {"engine": "google", "surface": "ai_overviews"},
        {"engine": "gemini", "surface": "consumer_app"},
    ]
    made = ClientFolder.init(tmp_path / "acme", brand, config, prompt_set)
    made.lock()
    return made


def answer_file(tmp_path, config, prompt_set, google, gemini):
    """Answers by question for each assistant; None means Google showed no overview."""
    rows = [
        {
            "engine": engine, "surface": surface, "prompt_id": q["id"], "question": q["text"], "sample": 1,
            "raw_text": text(q), "cited_urls": [], "collection_error": None if text(q) else NOT_SHOWN,
            "model": "Signed out", "collected_at": "2026-01-02T03:04:05+00:00", "collected_by": "hand",
        }
        for engine, surface, text in (("google", "ai_overviews", google), ("gemini", "consumer_app", gemini))
        for q in prompt_set["prompts"]
    ]
    path = tmp_path / "answers.json"
    head = {"business_id": config["business_id"], "prompt_set_id": prompt_set["id"], "prompt_set_version": 1}
    path.write_text(json.dumps({**head, "label": "b1", "answers": rows}), encoding="utf-8")
    return path


def test_a_missing_overview_is_counted_apart(folder, tmp_path, config, prompt_set, capsys):
    discovery = [q["id"] for q in prompt_set["prompts"] if "branded" not in (q["cohort"], q["mix_bucket"])]
    shown = discovery[:2]
    path = answer_file(
        tmp_path, config, prompt_set,
        google=lambda q: NAMED if q["id"] in shown else None,
        gemini=lambda q: OTHER,
    )
    assert main(["save-answers", str(folder.root), str(path)]) == 0
    saved = folder.root / "answers" / "b1"
    assert main(["weekly", "--client", str(folder.root), "--answers", str(saved), "--run-id", "r1"]) == 0
    tables = json.loads(folder.record_path.read_text(encoding="utf-8"))["tables"]
    assert not tables["dead_letters"]
    capsys.readouterr()
    assert main(["score-tally", "--client", str(folder.root), "--run", "r1"]) == 0
    details = json.loads(capsys.readouterr().out)["details"]
    total = len(discovery)
    assert details["excluded_failures"] == 0
    assert details["overview_not_shown"] == total - 2
    assert details["mention"]["label"] == f"2 of {total + 2}"
    google = details["by_series"]["google:ai_overviews"]
    assert (google["mention"]["label"], google["shown"]["label"]) == ("2 of 2", f"2 of {total}")
    assert "shown" not in details["by_series"]["gemini:consumer_app"]

    text = format_status([client_status(folder.root)])
    assert f"google:ai_overviews: overview shown for 2 of {total} questions, named in 2 of 2 answers" in text
    assert text.index("google:ai_overviews") < text.index("gemini:consumer_app")


def test_no_overview_at_all_still_appears(folder, tmp_path, config, prompt_set):
    path = answer_file(tmp_path, config, prompt_set, google=lambda q: None, gemini=lambda q: OTHER)
    assert main(["weekly", "--client", str(folder.root), "--answers", str(path)]) == 0
    google = client_status(folder.root)["latest"]["by_assistant"][0]
    assert google["shown"].startswith("0 of ") and google["mention"] == "0 of 0"


def test_only_ai_overviews_can_be_missing(folder, tmp_path, config, prompt_set, capsys):
    path = answer_file(tmp_path, config, prompt_set, google=lambda q: NAMED, gemini=lambda q: None)
    assert main(["weekly", "--client", str(folder.root), "--answers", str(path)]) == 2
    assert "only AI Overviews" in capsys.readouterr().err


def test_worksheet_and_live_check_include_ai_overviews(folder, capsys):
    main(["live-check", str(folder.root)])
    assert json.loads(capsys.readouterr().out)["copy_by_hand"] == ["google"]
    assert main(["worksheet", str(folder.root), "--label", "w1", "--engines", "google", "gemini"]) == 0
    page = (folder.root / "data" / "worksheet-w1.html").read_text(encoding="utf-8")
    assert '"surface": "ai_overviews"' in page and NOT_SHOWN in page
