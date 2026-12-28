"""One folder per client: its own brand, questions, settings and database.

The folder is meant to be the root of a private repository. `data/store.json` is the
committed record; `data/harness.db` is a local working copy rebuilt from it.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from growth_harness.paths import repo_root
from growth_harness.runner.live import with_models
from growth_harness.schema import load_json, validate_instance
from growth_harness.scoring.baseline import SCORER_ID
from growth_harness.store import Store
from growth_harness.validators.prompt_lint import lint_prompt_set

GITIGNORE = "data/harness.db*\ndata/*.tmp*\ndata/.store.sha256\n.env\n"


def identity_errors(
    brand: dict[str, Any], config: dict[str, Any], prompt_set: dict[str, Any] | None = None
) -> list[str]:
    """Reasons these files cannot belong to the same client."""
    errors = []
    if config["brand_id"] != brand["id"]:
        errors.append(f"settings are for brand {config['brand_id']!r}, not {brand['id']!r}")
    if prompt_set is None:
        return errors
    if prompt_set["brand_id"] != brand["id"]:
        errors.append(f"questions are for brand {prompt_set['brand_id']!r}, not {brand['id']!r}")
    if prompt_set["id"] != config["prompt_set_id"]:
        errors.append(f"settings expect question set {config['prompt_set_id']!r}, not {prompt_set['id']!r}")
    pinned = config.get("prompt_set_version")
    if pinned is not None and prompt_set["version"] != pinned:
        errors.append(f"settings pin question set version {pinned}, not {prompt_set['version']}")
    return errors


class ClientFolder:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        if self.root.is_relative_to(repo_root()):
            raise ValueError("client folders must live outside the harness repository, which is public")
        self.brand_path = self.root / "brand.json"
        self.config_path = self.root / "business_config.json"
        self.prompt_set_path = self.root / "prompt_set.json"
        self.baselines_path = self.root / "baselines.json"
        self.db_path = self.root / "data" / "harness.db"
        self.record_path = self.root / "data" / "store.json"
        self._marker = self.root / "data" / ".store.sha256"

    @classmethod
    def init(
        cls, root: str | Path, brand: dict[str, Any], config: dict[str, Any], prompt_set: dict[str, Any] | None = None
    ) -> "ClientFolder":
        client = cls(root)
        for path in (client.brand_path, client.config_path, client.prompt_set_path, client.record_path, client.db_path):
            if path.exists():
                raise ValueError(f"{path} already exists; refusing to overwrite a client folder")
        errors = _file_errors(brand, config, prompt_set)
        if errors:
            raise ValueError("; ".join(errors))
        client.db_path.parent.mkdir(parents=True, exist_ok=True)
        _write_json(client.brand_path, brand)
        _write_json(client.config_path, config)
        if prompt_set is not None:
            _write_json(client.prompt_set_path, prompt_set)
        ignore = client.root / ".gitignore"
        existing = ignore.read_text(encoding="utf-8") if ignore.exists() else ""
        if GITIGNORE not in existing:
            separator = "\n" if existing and not existing.endswith("\n") else ""
            ignore.write_text(existing + separator + GITIGNORE, encoding="utf-8")
        return client

    def check(self) -> list[str]:
        """Problems that stop this folder being used. Questions may be missing during setup."""
        missing = [path.name for path in (self.brand_path, self.config_path) if not path.exists()]
        if missing:
            return [f"missing {name}" for name in missing]
        prompt_set = load_json(self.prompt_set_path) if self.prompt_set_path.exists() else None
        return _file_errors(load_json(self.brand_path), load_json(self.config_path), prompt_set)

    def baselines(self) -> list[dict[str, Any]]:
        """Every baseline this client has locked, oldest first. The last one is current."""
        return load_json(self.baselines_path) if self.baselines_path.exists() else []

    def lock(self, new_baseline: bool = False, reason: str | None = None) -> dict[str, Any]:
        """Lock what a run measures. A changed client needs `new_baseline` and a reason."""
        errors = self.check()
        if not errors and not self.prompt_set_path.exists():
            errors = ["no prompt_set.json yet"]
        if errors:
            raise ValueError("; ".join(errors))
        brand, prompt_set = load_json(self.brand_path), load_json(self.prompt_set_path)
        if not prompt_set["frozen"]:
            raise ValueError("the questions are still a draft; set frozen to true once the owner approves them")
        lint = lint_prompt_set(prompt_set, brand)
        if not lint.ok:
            raise ValueError("prompt-lint failed: " + "; ".join(lint.errors))
        history = self.baselines()
        measured = self._measured()
        if history:
            changed = _changes(history[-1]["measures"], measured)
            if not changed:
                return history[-1]
            if not (new_baseline and reason):
                raise ValueError(
                    f"{', '.join(changed)} changed since baseline {history[-1]['number']}; "
                    "undo the change, or pass --new-baseline with --reason"
                )
            questions = measured["questions"]
            for old in (entry["measures"]["questions"] for entry in history):
                same_version = (old["id"], old["version"]) == (questions["id"], questions["version"])
                if same_version and old["sha256"] != questions["sha256"]:
                    raise ValueError(f"the questions changed but are still version {questions['version']}; raise it")
        entry = {
            "number": len(history) + 1,
            "locked_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "reason": reason or "first baseline",
            "measures": measured,
        }
        _write_json(self.baselines_path, [*history, entry])
        return entry

    def baseline_problem(self) -> str | None:
        """Why a run cannot count toward the current baseline, or None."""
        history = self.baselines()
        if not history:
            return "nothing is locked yet; run `client lock` first"
        changed = _changes(history[-1]["measures"], self._measured())
        if changed:
            return f"{', '.join(changed)} changed since baseline {history[-1]['number']} was locked"
        return None

    def _measured(self) -> dict[str, Any]:
        """Everything that decides whether two runs are comparable."""
        brand, config = load_json(self.brand_path), load_json(self.config_path)
        prompt_set = load_json(self.prompt_set_path)
        return {
            "questions": {
                "id": prompt_set["id"],
                "version": prompt_set["version"],
                "sha256": _sha256({key: prompt_set[key] for key in ("locale", "prompts")}),
            },
            "scoring": SCORER_ID,
            "brand": {
                key: brand.get(key) or []
                for key in ("name", "aliases", "domains", "confused_with", "seed_competitors")
            }
            # Only when set, so clients locked before this option existed need no new lock.
            | ({"name_is_common_phrase": True} if brand.get("name_is_common_phrase") else {}),
            "assistants": sorted(with_models(config["engines"]), key=lambda engine: json.dumps(engine, sort_keys=True)),
            "locale": config["locale"],
        }

    def open(self) -> Path:
        """Check the folder and return its database path, rebuilding it from the record if needed."""
        errors = self.check()
        if errors:
            raise ValueError(f"{self.root}: " + "; ".join(errors))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if self.record_path.exists():
            if not self.db_path.exists():
                self._rebuild()
            elif not self._marker.exists() or self._marker.read_text(encoding="utf-8") != self._digest():
                raise ValueError(
                    f"{self.record_path} changed since {self.db_path} was saved (for example by a git pull). "
                    "Move the database aside to rebuild it from the record; anything only in the database is not carried over."
                )
        business_id = load_json(self.config_path)["business_id"]
        with Store(self.db_path) as store:
            others = store.business_ids() - {business_id}
        if others:
            raise ValueError(f"{self.db_path} holds data for another client: {', '.join(sorted(others))}")
        return self.db_path

    def save(self) -> None:
        """Write the database to the committed record."""
        with Store(self.db_path) as store:
            _write_json(self.record_path, store.export_json())
        self._marker.write_text(self._digest(), encoding="utf-8")

    def _rebuild(self) -> None:
        temporary = self.db_path.with_name(f"harness.db.tmp{os.getpid()}")
        temporary.unlink(missing_ok=True)
        with Store(temporary) as store:
            store.import_json(load_json(self.record_path))
        os.replace(temporary, self.db_path)
        self._marker.write_text(self._digest(), encoding="utf-8")

    def _digest(self) -> str:
        return hashlib.sha256(self.record_path.read_bytes()).hexdigest()


def _file_errors(brand: dict[str, Any], config: dict[str, Any], prompt_set: dict[str, Any] | None) -> list[str]:
    errors = [f"brand: {msg}" for msg in validate_instance("brand", brand)]
    errors += [f"settings: {msg}" for msg in validate_instance("business_config", config)]
    if prompt_set is not None:
        errors += [f"questions: {msg}" for msg in validate_instance("prompt_set", prompt_set)]
    return errors or identity_errors(brand, config, prompt_set)


def _changes(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    return [name for name in new if old.get(name) != new[name]]


def _sha256(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()


def _write_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f"{path.name}.tmp{os.getpid()}")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)
