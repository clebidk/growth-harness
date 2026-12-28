"""One folder per client: its own brand, questions, settings and database.

The folder is meant to be the root of a private repository. `data/store.json` is the
committed record; `data/harness.db` is a local working copy rebuilt from it.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from growth_harness.paths import repo_root
from growth_harness.schema import load_json, validate_instance
from growth_harness.store import Store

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


def _write_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f"{path.name}.tmp{os.getpid()}")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)
