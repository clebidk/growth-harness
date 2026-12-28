"""SQLite run store with JSON export and import."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from growth_harness.schema import validate_or_raise

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS brands (
  id TEXT PRIMARY KEY,
  payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prompt_sets (
  id TEXT NOT NULL,
  version INTEGER NOT NULL,
  payload TEXT NOT NULL,
  PRIMARY KEY (id, version)
);

CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  business_id TEXT NOT NULL,
  payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS answers (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  engine TEXT NOT NULL,
  surface TEXT NOT NULL,
  location TEXT NOT NULL,
  prompt_id TEXT NOT NULL,
  sample INTEGER NOT NULL,
  state TEXT NOT NULL,
  payload TEXT NOT NULL,
  UNIQUE (run_id, engine, surface, location, prompt_id, sample)
);

CREATE TABLE IF NOT EXISTS scores (
  answer_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS facts (
  id TEXT NOT NULL,
  run_id TEXT NOT NULL,
  payload TEXT NOT NULL,
  PRIMARY KEY (id, run_id)
);

CREATE TABLE IF NOT EXISTS fixes (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
  id TEXT PRIMARY KEY,
  payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shipped_log (
  id TEXT PRIMARY KEY,
  payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS traces (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dead_letters (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS business_configs (
  business_id TEXT PRIMARY KEY,
  payload TEXT NOT NULL
);
"""

EXPORT_TABLES = [
    "brands",
    "prompt_sets",
    "runs",
    "answers",
    "scores",
    "facts",
    "fixes",
    "approvals",
    "shipped_log",
    "traces",
    "dead_letters",
    "business_configs",
]


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def put_brand(self, brand: dict[str, Any]) -> None:
        validate_or_raise("brand", brand)
        self._upsert("brands", "id", brand["id"], brand)

    def get_brand(self, brand_id: str) -> dict[str, Any] | None:
        return self._get_payload("brands", "id", brand_id)

    def put_prompt_set(self, prompt_set: dict[str, Any]) -> None:
        validate_or_raise("prompt_set", prompt_set)
        existing = self.get_prompt_set(prompt_set["id"], prompt_set["version"])
        if existing and existing["frozen"] and existing != prompt_set:
            raise ValueError(f"{prompt_set['id']} version {prompt_set['version']} is frozen; changes need a new version")
        self.conn.execute(
            """
            INSERT INTO prompt_sets (id, version, payload) VALUES (?, ?, ?)
            ON CONFLICT(id, version) DO UPDATE SET payload = excluded.payload
            """,
            (prompt_set["id"], prompt_set["version"], json.dumps(prompt_set)),
        )
        self.conn.commit()

    def get_prompt_set(self, prompt_set_id: str, version: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT payload FROM prompt_sets WHERE id = ? AND version = ?",
            (prompt_set_id, version),
        ).fetchone()
        return json.loads(row["payload"]) if row else None

    def put_run(self, run: dict[str, Any]) -> None:
        validate_or_raise("run", run)
        self.conn.execute(
            """
            INSERT INTO runs (id, business_id, payload) VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET business_id = excluded.business_id, payload = excluded.payload
            """,
            (run["id"], run["business_id"], json.dumps(run)),
        )
        self.conn.commit()

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        return self._get_payload("runs", "id", run_id)

    def business_ids(self) -> set[str]:
        rows = self.conn.execute(
            "SELECT business_id FROM runs UNION SELECT business_id FROM business_configs"
        ).fetchall()
        return {row["business_id"] for row in rows}

    def put_answer(self, answer: dict[str, Any]) -> dict[str, Any]:
        """Insert or update by the idempotent key. Returns the stored row."""
        validate_or_raise("answer", answer)
        existing = self.get_answer_by_key(
            answer["run_id"],
            answer["engine"],
            answer["surface"],
            answer["location"],
            answer["prompt_id"],
            answer["sample"],
        )
        if existing:
            answer = {**answer, "id": existing["id"]}
        self.conn.execute(
            """
            INSERT INTO answers (
              id, run_id, engine, surface, location, prompt_id, sample, state, payload
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id, engine, surface, location, prompt_id, sample)
            DO UPDATE SET
              state = excluded.state,
              payload = excluded.payload
            """,
            (
                answer["id"],
                answer["run_id"],
                answer["engine"],
                answer["surface"],
                answer["location"],
                answer["prompt_id"],
                answer["sample"],
                answer["state"],
                json.dumps(answer),
            ),
        )
        self.conn.commit()
        stored = self.get_answer_by_key(
            answer["run_id"],
            answer["engine"],
            answer["surface"],
            answer["location"],
            answer["prompt_id"],
            answer["sample"],
        )
        assert stored is not None
        return stored

    def get_answer(self, answer_id: str) -> dict[str, Any] | None:
        return self._get_payload("answers", "id", answer_id)

    def get_answer_by_key(
        self,
        run_id: str,
        engine: str,
        surface: str,
        location: str,
        prompt_id: str,
        sample: int,
    ) -> dict[str, Any] | None:
        row = self.conn.execute(
            """
            SELECT payload FROM answers
            WHERE run_id = ? AND engine = ? AND surface = ? AND location = ?
              AND prompt_id = ? AND sample = ?
            """,
            (run_id, engine, surface, location, prompt_id, sample),
        ).fetchone()
        return json.loads(row["payload"]) if row else None

    def list_answers(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT payload FROM answers WHERE run_id = ? ORDER BY prompt_id, engine, sample",
            (run_id,),
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def put_score(self, score: dict[str, Any]) -> None:
        validate_or_raise("score", score)
        self.conn.execute(
            """
            INSERT INTO scores (answer_id, run_id, payload) VALUES (?, ?, ?)
            ON CONFLICT(answer_id) DO UPDATE SET run_id = excluded.run_id, payload = excluded.payload
            """,
            (score["answer_id"], score["run_id"], json.dumps(score)),
        )
        self.conn.commit()

    def list_scores(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT payload FROM scores WHERE run_id = ?",
            (run_id,),
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def put_fact(self, fact: dict[str, Any]) -> None:
        validate_or_raise("fact", fact)
        self.conn.execute(
            """
            INSERT INTO facts (id, run_id, payload) VALUES (?, ?, ?)
            ON CONFLICT(id, run_id) DO UPDATE SET payload = excluded.payload
            """,
            (fact["id"], fact["run_id"], json.dumps(fact)),
        )
        self.conn.commit()

    def list_facts(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT payload FROM facts WHERE run_id = ?",
            (run_id,),
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def put_fix(self, fix: dict[str, Any]) -> None:
        validate_or_raise("fix", fix)
        self._upsert_fix(fix)

    def list_fixes(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT payload FROM fixes WHERE run_id = ?",
            (run_id,),
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def put_approval(self, approval: dict[str, Any]) -> None:
        validate_or_raise("approval", approval)
        self._upsert("approvals", "id", approval["id"], approval)

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        return self._get_payload("approvals", "id", approval_id)

    def list_approvals(self, status: str | None = None) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT payload FROM approvals ORDER BY id").fetchall()
        items = [json.loads(row["payload"]) for row in rows]
        if status:
            items = [item for item in items if item["status"] == status]
        return items

    def put_shipped(self, entry: dict[str, Any]) -> None:
        validate_or_raise("shipped_log", entry)
        self._upsert("shipped_log", "id", entry["id"], entry)

    def list_shipped(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT payload FROM shipped_log ORDER BY id").fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def put_trace(self, trace: dict[str, Any]) -> None:
        self._upsert("traces", "id", trace["id"], trace, extra_run=trace["run_id"])

    def list_traces(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT payload FROM traces WHERE run_id = ? ORDER BY id",
            (run_id,),
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def put_dead_letter(self, item: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO dead_letters (id, run_id, payload) VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET payload = excluded.payload
            """,
            (item["id"], item["run_id"], json.dumps(item)),
        )
        self.conn.commit()

    def list_dead_letters(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT payload FROM dead_letters WHERE run_id = ?",
            (run_id,),
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def put_business_config(self, config: dict[str, Any]) -> None:
        validate_or_raise("business_config", config)
        self.conn.execute(
            """
            INSERT INTO business_configs (business_id, payload) VALUES (?, ?)
            ON CONFLICT(business_id) DO UPDATE SET payload = excluded.payload
            """,
            (config["business_id"], json.dumps(config)),
        )
        self.conn.commit()

    def get_business_config(self, business_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT payload FROM business_configs WHERE business_id = ?",
            (business_id,),
        ).fetchone()
        return json.loads(row["payload"]) if row else None

    def export_json(self) -> dict[str, Any]:
        dump: dict[str, Any] = {"format": "growth-harness-store", "version": 1, "tables": {}}
        for table in EXPORT_TABLES:
            rows = self.conn.execute(f"SELECT payload FROM {table}").fetchall()
            dump["tables"][table] = [json.loads(row["payload"]) for row in rows]
        return dump

    def import_json(self, dump: dict[str, Any]) -> None:
        tables = dump.get("tables") or {}
        for brand in tables.get("brands", []):
            self.put_brand(brand)
        for prompt_set in tables.get("prompt_sets", []):
            self.put_prompt_set(prompt_set)
        for run in tables.get("runs", []):
            self.put_run(run)
        for answer in tables.get("answers", []):
            self.put_answer(answer)
        for score in tables.get("scores", []):
            self.put_score(score)
        for fact in tables.get("facts", []):
            self.put_fact(fact)
        for fix in tables.get("fixes", []):
            self.put_fix(fix)
        for approval in tables.get("approvals", []):
            self.put_approval(approval)
        for entry in tables.get("shipped_log", []):
            self.put_shipped(entry)
        for trace in tables.get("traces", []):
            self.put_trace(trace)
        for item in tables.get("dead_letters", []):
            self.put_dead_letter(item)
        for config in tables.get("business_configs", []):
            self.put_business_config(config)

    def _upsert(self, table: str, key: str, key_value: str, payload: dict[str, Any], extra_run: str | None = None) -> None:
        if extra_run is not None:
            self.conn.execute(
                f"""
                INSERT INTO {table} (id, run_id, payload) VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET payload = excluded.payload
                """,
                (key_value, extra_run, json.dumps(payload)),
            )
        else:
            self.conn.execute(
                f"""
                INSERT INTO {table} ({key}, payload) VALUES (?, ?)
                ON CONFLICT({key}) DO UPDATE SET payload = excluded.payload
                """,
                (key_value, json.dumps(payload)),
            )
        self.conn.commit()

    def _upsert_fix(self, fix: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO fixes (id, run_id, payload) VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET run_id = excluded.run_id, payload = excluded.payload
            """,
            (fix["id"], fix["run_id"], json.dumps(fix)),
        )
        self.conn.commit()

    def _get_payload(self, table: str, key: str, key_value: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            f"SELECT payload FROM {table} WHERE {key} = ?",
            (key_value,),
        ).fetchone()
        return json.loads(row["payload"]) if row else None


def count_answers(store: Store, run_id: str) -> int:
    row = store.conn.execute(
        "SELECT COUNT(*) AS n FROM answers WHERE run_id = ?",
        (run_id,),
    ).fetchone()
    return int(row["n"])
