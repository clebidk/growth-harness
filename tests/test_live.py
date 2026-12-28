import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace as NS

import pytest

from growth_harness.cli import main
from growth_harness.client import ClientFolder
from growth_harness.paths import repo_root
from growth_harness.runner import live
from growth_harness.runner.collectors import CollectionStopped
from growth_harness.runner.worksheet import load_answers
from growth_harness.validators.failure_classify import classify_answer

LOCALE = {"country": "US", "language": "en", "city": None, "location_label": "US"}
ENV = {key: f"secret-{key}" for engine in live.ENGINES.values() for key in engine.keys}
TEXT = "Emberpot is a sound choice for most kitchens."
LINK = "https://emberpot.example/guide"
SEEN_ONLY = "https://seen-not-cited.example/"


def message(text=TEXT, urls=(LINK,)):
    notes = [{"type": "url_citation", "url": url} for url in urls]
    return {"type": "message", "content": [{"type": "output_text", "text": text, "annotations": notes}]}


# Shapes follow each service's public documentation. No real account has been called.
REPLIES = {
    "chatgpt:api": {
        "status": "completed",
        "model": "served-model",
        "output": [
            {"type": "web_search_call", "action": {"type": "search"}},
            {"type": "web_search_call", "action": {"type": "open_page"}},
            message(),
        ],
        "usage": {"input_tokens": 10_000, "output_tokens": 1_000},
    },
    "grok:api": {
        "status": "completed",
        "model": "served-model",
        "citations": [LINK, SEEN_ONLY],
        "output": [message()],
        "usage": {"input_tokens": 1, "output_tokens": 1, "cost_in_usd_ticks": 500_000_000},
    },
    "perplexity:api": {
        "status": "completed",
        "model": "served-model",
        "output": [
            {"type": "search_results", "results": [{"id": 1, "url": LINK}, {"id": 2, "url": SEEN_ONLY}]},
            message(TEXT + " [1][1]", ()),
        ],
        "usage": {"input_tokens": 1, "output_tokens": 1, "cost": {"total_cost": 0.006}},
    },
    "gemini:api": {
        "status": "completed",
        "model": "served-model",
        "steps": [
            {"type": "thought", "summary": [{"type": "text", "text": "hidden"}]},
            {"type": "google_search_call", "arguments": {"queries": ["a", "b"]}},
            {"type": "model_output", "content": message()["content"]},
        ],
        "usage": {"total_input_tokens": 1_000, "total_output_tokens": 500, "total_thought_tokens": 500},
    },
}
for _app in ("chatgpt", "gemini"):
    REPLIES[f"{_app}:consumer_app"] = [
        {
            "answer_text_markdown": TEXT + " ([Cedar & Steam][1])\n\n[1]: https://cedarandsteam.example/ \"Home\"",
            "model": "served-model",
            "country": "US",
            "citations": [{"url": LINK}, {"url": SEEN_ONLY, "cited": False}],
            "search_sources": [{"url": SEEN_ONLY}],
        }
    ]
COSTS = {
    "chatgpt:api": 0.05 + 0.03 + 0.01,
    "grok:api": 0.05,
    "perplexity:api": 0.006,
    "gemini:api": 0.0015 + 0.0075 + 0.028,
    "chatgpt:consumer_app": 0.0,
    "gemini:consumer_app": 0.0,
}


def ask(name, fetch, question="best kettle"):
    engine, surface = name.split(":")
    collector = live.build_collector([{"engine": engine, "surface": surface}], LOCALE, ENV, timeout_s=5, fetch=fetch)
    return collector.collect(
        prompt={"id": "q", "text": question}, engine=engine, surface=surface, location="US", sample=1
    )


@pytest.mark.parametrize("name", REPLIES)
def test_each_service_reply_becomes_the_same_kind_of_answer(name):
    result = ask(name, lambda *_: REPLIES[name])
    assert result["raw_text"].startswith(TEXT) and "hidden" not in result["raw_text"]
    assert "Cedar & Steam" not in result["raw_text"]  # a cited site is not a brand mention
    assert result["cited_urls"] == [LINK]
    assert result["collection_error"] is None
    assert result["model"] == "served-model"
    assert result["cost_usd"] == pytest.approx(COSTS[name])


def test_claude_resumes_a_paused_turn_and_counts_all_of_it():
    pytest.importorskip("anthropic")
    usage = NS(
        input_tokens=5_000, output_tokens=1_000, cache_creation_input_tokens=None, cache_read_input_tokens=None,
        server_tool_use=NS(web_search_requests=1),
    )
    searched = NS(type="web_search_tool_result", content=[NS(url=SEEN_ONLY)])
    final = NS(type="text", text=TEXT, citations=[NS(url=LINK)])
    replies = [
        NS(content=[searched], usage=usage, stop_reason="pause_turn", model="served-model"),
        NS(content=[final], usage=usage, stop_reason="end_turn", model="served-model"),
    ]
    sent = []

    def create(**request):
        sent.append(list(request["messages"]))
        return replies[len(sent) - 1]

    engine = live.ENGINES["claude:api"]
    call = live.Call(engine, engine.model, "best kettle", LOCALE, ENV, 5, None)
    result = live._claude_api(call, client=NS(messages=NS(create=create)))
    assert sent[1] == [{"role": "user", "content": "best kettle"}, {"role": "assistant", "content": [searched]}]
    assert (result["raw_text"], result["cited_urls"]) == (TEXT, [LINK])
    assert result["cost_usd"] == pytest.approx(2 * (0.01 + 0.01 + 0.01))


def test_cut_off_answer_is_a_failure_but_still_paid_for():
    reply = {**REPLIES["chatgpt:api"], "status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}
    result = ask("chatgpt:api", lambda *_: reply)
    assert "max_output_tokens" in result["collection_error"]
    assert result["cost_usd"] == pytest.approx(COSTS["chatgpt:api"])


def test_slow_scrape_is_waited_for_and_a_wrong_country_is_refused(monkeypatch):
    monkeypatch.setattr(live, "POLL_S", 0)
    progress = iter(["running", "ready"])

    def fetch(url, headers, body, timeout):
        if "/progress/" in url:
            return {"status": next(progress)}
        if "/snapshot/s1" in url:
            return [{**REPLIES["gemini:consumer_app"][0], "country": "DE"}]
        assert body["input"][0]["country"] == "us"
        return {"snapshot_id": "s1"}

    assert ask("gemini:consumer_app", fetch)["collection_error"] == "asked from DE, not US"


def test_google_redirect_links_become_the_real_site():
    redirect = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc"
    assert live._google_source({"url": redirect, "title": "emberpot.example"}) == "https://emberpot.example/"
    assert live._google_source({"url": redirect, "title": "Best kettles"}) == redirect
    assert live._google_source({"url": LINK, "title": "other.example"}) == LINK


def test_problems_are_found_before_spending():
    def found(engine, surface, locale=LOCALE, env=ENV, **extra):
        return " ".join(live.problems([{"engine": engine, "surface": surface, **extra}], locale, env))

    assert found("chatgpt", "api") == ""
    assert "set OPENAI_API_KEY" in found("chatgpt", "api", env={})
    assert "worksheet" in found("claude", "consumer_app")
    assert "no live collector" in found("copilot", "api")
    assert "no price known" in found("chatgpt", "api", model="mystery")
    assert "not from Denver" in found("gemini", "consumer_app", {**LOCALE, "city": "Denver"})


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(int(self.path[1:]))
            self.send_header("Location", "/200")
            self.end_headers()
            self.wfile.write(json.dumps({"error": f"bad {self.headers['Authorization']}"}).encode())

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}"
    http.shutdown()
    http.server_close()


@pytest.mark.parametrize(
    "status, error", [(401, CollectionStopped), (404, CollectionStopped), (500, live.ProviderError), (302, live.ProviderError)]
)
def test_http_errors_never_leak_the_key_or_follow_redirects(server, monkeypatch, status, error):
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    with pytest.raises(error) as caught:
        live.fetch_json(f"{server}/{status}", {"Authorization": "Bearer topsecret"}, {}, 5)
    assert f"HTTP {status}" in str(caught.value) and "topsecret" not in str(caught.value)


@pytest.fixture
def folder(tmp_path, brand, prompt_set, config, monkeypatch):
    config = {
        **config,
        "engines": [{"engine": "chatgpt", "surface": "consumer_app"}, {"engine": "grok", "surface": "api"}],
        "locale": LOCALE,
        "budgets": {"max_tokens": 1_000_000, "max_cost_usd": 5.0, "max_latency_ms_per_answer": 60_000},
    }
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    client = ClientFolder.init(tmp_path / "client", brand, config, prompt_set)
    client.lock()
    return client


def test_live_run_from_the_command_line(folder, prompt_set, monkeypatch, capsys):
    calls = []

    def post(url, *_):
        calls.append(url)
        if len(calls) == 3:
            raise CollectionStopped("HTTP 402: no balance")
        return REPLIES["grok:api" if "grok" in url else "chatgpt:consumer_app"]

    monkeypatch.setattr(live, "fetch_json", post)
    run = ["weekly", "--client", str(folder.root), "--live"]
    assert main([*run, "--run-id", "r1"]) == 2
    assert main([*run, "--run-id", "r1", "--max-cost-usd", "6"]) == 2
    assert main(["live-check", str(folder.root)]) == 0
    assert calls == []

    # The balance runs out: the run pauses, and the unanswered question is not marked as failed.
    capsys.readouterr()
    assert main([*run, "--run-id", "r1", "--max-cost-usd", "4"]) == 1
    paused = json.loads(capsys.readouterr().out)
    assert (paused["run"]["status"], paused["run"]["notes"]) == ("paused", "HTTP 402: no balance")
    assert paused["dead_letters"] == []

    assert main([*run, "--resume", "r1", "--max-cost-usd", "4"]) == 0
    tables = json.loads(folder.record_path.read_text(encoding="utf-8"))["tables"]
    count = 2 * len(prompt_set["prompts"])
    assert len(tables["answers"]) == count and len(calls) == count + 1
    assert {answer["state"] for answer in tables["answers"]} == {"scored"}
    assert {answer["model"] for answer in tables["answers"]} == {"served-model"}
    assert tables["runs"][0]["engines"][1]["model"] == "grok-4.7"
    assert tables["business_configs"][0]["budgets"]["max_cost_usd"] == 5.0
    assert "secret-" not in json.dumps(tables)

    capsys.readouterr()
    main(["score-tally", "--client", str(folder.root), "--run", "r1"])
    details = json.loads(capsys.readouterr().out)["details"]
    assert set(details["by_series"]) == {"chatgpt:consumer_app", "grok:api"}
    assert not details["headline_rank_allowed"]
    assert any("mix surfaces" in blocker for blocker in details["headline_blockers"])


def test_live_run_stops_at_the_spending_limit(folder, monkeypatch, capsys):
    monkeypatch.setattr(
        live, "fetch_json", lambda url, *_: REPLIES["grok:api" if "grok" in url else "chatgpt:consumer_app"]
    )
    assert main(["weekly", "--client", str(folder.root), "--live", "--run-id", "r1", "--max-cost-usd", "0.4"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert "cost budget exhausted" in report["run"]["notes"]
    assert 0 < sum(trace["cost_usd"] for trace in report["traces"]) <= 0.4


def test_check_warns_when_the_limits_are_too_low_to_finish(folder, capsys):
    config = json.loads(folder.config_path.read_text(encoding="utf-8"))
    config["budgets"].update(max_tokens=1_000, max_cost_usd=0.5)
    folder.config_path.write_text(json.dumps(config), encoding="utf-8")
    assert main(["live-check", str(folder.root)]) == 1
    problems = " ".join(json.loads(capsys.readouterr().out)["problems"])
    assert "max_tokens 1000" in problems and "max_cost_usd 0.5" in problems


def test_free_run_combines_the_scraper_with_a_filled_sheet(folder, prompt_set, monkeypatch, capsys):
    config = json.loads(folder.config_path.read_text(encoding="utf-8"))
    config["engines"][1]["surface"] = "consumer_app"
    folder.config_path.write_text(json.dumps(config), encoding="utf-8")
    folder.lock(new_baseline=True, reason="other assistants")
    monkeypatch.setattr(live, "fetch_json", lambda *_: REPLIES["chatgpt:consumer_app"])
    answers = [
        {
            "engine": "grok", "surface": "consumer_app", "prompt_id": q["id"], "question": q["text"],
            "raw_text": TEXT + " ([Cedar & Steam](https://cedarandsteam.example/a))", "cited_urls": [LINK],
            "model": "Free, signed out", "collected_at": "2026-01-02T03:04:05+00:00", "collected_by": "hand",
        }
        for q in prompt_set["prompts"]
    ]
    answers[0] = {**answers[0], "raw_text": None, "cited_urls": [], "collection_error": "refused to answer"}
    sheet = folder.root / "answers.json"
    head = {"business_id": config["business_id"], "prompt_set_id": prompt_set["id"], "prompt_set_version": 1}
    run = ["weekly", "--client", str(folder.root), "--live", "--max-cost-usd", "0", "--answers", str(sheet)]

    for content, message in (
        ({**head, "answers": answers[1:]}, "1 answers are missing"),
        ({**head, "business_id": "other", "answers": answers}, "business_id is 'other'"),
        ({**head, "answers": [{**answers[1], "question": "old words"}]}, "question changed"),
    ):
        sheet.write_text(json.dumps(content), encoding="utf-8")
        assert main(run) == 2
        assert message in capsys.readouterr().err

    sheet.write_text(json.dumps({**head, "answers": answers}), encoding="utf-8")
    assert main([*run, "--run-id", "r1"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert sum(trace["cost_usd"] for trace in report["traces"]) == 0
    assert len(report["dead_letters"]) == 1
    tables = json.loads(folder.record_path.read_text(encoding="utf-8"))["tables"]
    grok = [a for a in tables["answers"] if a["engine"] == "grok" and a["state"] == "scored"]
    assert {a["model"] for a in grok} == {"Free, signed out"}
    assert {a["collected_at"] for a in grok} == {"2026-01-02T03:04:05+00:00"}
    scores = {s["answer_id"]: s for s in tables["scores"]}
    assert all(scores[a["id"]]["cited"] and not scores[a["id"]]["mentioned"] for a in grok)


def test_a_filled_sheet_becomes_md_files_that_score_the_same(folder, prompt_set, tmp_path, capsys):
    config = json.loads(folder.config_path.read_text(encoding="utf-8"))
    for engine in config["engines"]:
        engine["surface"] = "consumer_app"
    folder.config_path.write_text(json.dumps(config), encoding="utf-8")
    folder.lock(new_baseline=True, reason="other assistants")
    tricky = '---\nfront: "matter"\n---\n\n' + TEXT + "\n\n## Sources\n- none, café"
    answers = [
        {
            "engine": engine["engine"], "surface": "consumer_app", "prompt_id": q["id"], "question": q["text"],
            "raw_text": tricky, "cited_urls": [LINK], "model": 'Free, "signed out"',
            "collected_at": "2026-01-02T03:04:05+00:00", "collected_by": "hand",
        }
        for engine in config["engines"] for q in prompt_set["prompts"]
    ]
    answers[0] = {**answers[0], "raw_text": None, "cited_urls": [], "collection_error": "refused to answer"}
    head = {"business_id": config["business_id"], "prompt_set_id": prompt_set["id"], "prompt_set_version": 1}
    sheet = tmp_path / "answers.json"
    save = ["save-answers", str(folder.root), str(sheet)]

    sheet.write_text(json.dumps({**head, "label": "../up", "answers": answers}), encoding="utf-8")
    assert main(save) == 2
    stranger = {**answers[1], "engine": "../../x"}
    sheet.write_text(json.dumps({**head, "label": "b1", "answers": [stranger]}), encoding="utf-8")
    assert main(save) == 2

    sheet.write_text(json.dumps({**head, "label": "b1", "answers": answers}), encoding="utf-8")
    capsys.readouterr()
    assert main(save) == 0
    report = json.loads(capsys.readouterr().out)
    assert (report["saved"], report["missing"]) == (len(answers), [])
    out = folder.root / "answers" / "b1"
    assert load_answers(out, config, prompt_set)[1]["raw_text"] == tricky
    assert main(save) == 0  # saving the same answers again is harmless

    for source, run in ((sheet, "from-json"), (out, "from-md")):
        assert main(["weekly", "--client", str(folder.root), "--answers", str(source), "--run-id", run]) == 0
    tables = json.loads(folder.record_path.read_text(encoding="utf-8"))["tables"]
    kept = ("engine", "prompt_id", "raw_text", "cited_urls", "model", "collected_at", "state")
    rows = {
        run: sorted(repr([a[k] for k in kept]) for a in tables["answers"] if a["run_id"] == run)
        for run in ("from-json", "from-md")
    }
    assert rows["from-json"] == rows["from-md"] and len(rows["from-md"]) == len(answers)

    page = next(out.rglob(f"{answers[1]['prompt_id']}.md"))
    good = page.read_text(encoding="utf-8")
    for bad, message in (
        (good.replace("engine: ", "motor: ", 1), "unknown header line"),
        (good.replace('surface: "consumer_app"', "surface: consumer_app"), "must be a JSON value"),
        (good.split("\n---\n")[0] + "\n---\n", "either an answer or a collection_error"),
        (good.replace(answers[1]["question"], "old words", 1), "question changed"),
    ):
        page.write_text(bad, encoding="utf-8")
        assert main(["weekly", "--client", str(folder.root), "--answers", str(out)]) == 2
        assert message in capsys.readouterr().err
    assert main(save) == 2  # never replaces a file someone changed
    assert "nothing written" in capsys.readouterr().err


def test_a_zero_budget_never_makes_a_paid_call(folder, monkeypatch, capsys):
    paid = []

    def fetch(url, *_):
        if "brightdata" not in url:
            paid.append(url)
        return REPLIES["chatgpt:consumer_app"]

    monkeypatch.setattr(live, "fetch_json", fetch)
    assert main(["weekly", "--client", str(folder.root), "--live", "--max-cost-usd", "0"]) == 1
    assert paid == []


def test_worksheet_holds_the_questions_safely(folder, prompt_set, capsys):
    prompt_set["prompts"][0]["text"] = "best </script><b>kettle"
    folder.prompt_set_path.write_text(json.dumps(prompt_set), encoding="utf-8")
    make = ["worksheet", str(folder.root), "--label", "w1"]
    assert main(make) == 2  # nothing here needs copying by hand
    assert main([*make, "--engines", "grok"]) == 2  # collected through its API in these settings
    assert main([*make, "--engines", "chatgpt", "--out", str(repo_root() / "sheet.html")]) == 2
    assert main([*make, "--engines", "chatgpt"]) == 0
    page = (folder.root / "data" / "worksheet-w1.html").read_text(encoding="utf-8")
    assert "best \\u003c/script>" in page and "__DATA__" not in page


def test_trial_question_reports_every_assistant_and_saves_nothing(folder, monkeypatch, capsys):
    def post(url, *_):
        if "grok" in url:
            raise CollectionStopped("HTTP 401: bad key")
        return REPLIES["chatgpt:consumer_app"]

    monkeypatch.setattr(live, "fetch_json", post)
    assert main(["live-check", str(folder.root), "--ask", "best kettle"]) == 1
    first, second = json.loads(capsys.readouterr().out)["results"]
    assert first["raw_text"] == TEXT and "bad key" in second["collection_error"]
    assert not folder.record_path.exists()


def test_long_answer_about_a_timeout_is_not_a_failed_collection():
    page = "Something went wrong. The request timed out."
    assert classify_answer(page)["failure_class"] == "timeout"
    answer = "The kettle has a 60-minute timeout for safety. " + "It heats evenly and is easy to clean. " * 12
    assert not classify_answer(answer)["is_failure"]
