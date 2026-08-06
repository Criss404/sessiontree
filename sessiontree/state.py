"""Sidecar state: aliases and archive flags. Never touches harness files."""
from __future__ import annotations

import json
import os
from pathlib import Path


def data_dir() -> Path:
    override = os.environ.get("SESSIONTREE_DATA_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "sessiontree"


class State:
    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "state.json")
        self._data: dict = {"sessions": {}}
        self.load()

    def load(self) -> None:
        try:
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._data = {"sessions": {}}
        self._data.setdefault("sessions", {})

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def _entry(self, session_id: str) -> dict:
        return self._data["sessions"].setdefault(session_id, {})

    def alias(self, session_id: str) -> str | None:
        return self._data["sessions"].get(session_id, {}).get("alias")

    def set_alias(self, session_id: str, alias: str | None) -> None:
        entry = self._entry(session_id)
        if alias:
            entry["alias"] = alias
        else:
            entry.pop("alias", None)
        self.save()

    def archived(self, session_id: str) -> bool:
        return bool(self._data["sessions"].get(session_id, {}).get("archived"))

    def no_summary(self, session_id: str) -> bool:
        """Per-session summary toggle: True = this session never summarizes."""
        return bool(self._data["sessions"].get(session_id, {}).get("no_summary"))

    def set_no_summary(self, session_id: str, flag: bool) -> None:
        entry = self._entry(session_id)
        if flag:
            entry["no_summary"] = True
        else:
            entry.pop("no_summary", None)
        self.save()

    def summary(self) -> str | None:
        """Global summary toggle: "on"/"off", None = follow config."""
        return self._data.get("summary")

    def set_summary(self, mode: str) -> None:
        self._data["summary"] = mode
        self.save()

    def lineage(self, session_id: str) -> str | None:
        """Sidecar fork edge: parent session id recorded by sessiontree itself
        (for harnesses whose --fork stores no native lineage)."""
        return self._data["sessions"].get(session_id, {}).get("forked_from")

    def set_lineage(self, session_id: str, parent_id: str) -> None:
        self._entry(session_id)["forked_from"] = parent_id
        self.save()

    def toggle_archived(self, session_id: str) -> bool:
        entry = self._entry(session_id)
        entry["archived"] = not entry.get("archived", False)
        self.save()
        return entry["archived"]

    def skin(self) -> str | None:
        return self._data.get("skin")

    def set_skin(self, name: str) -> None:
        self._data["skin"] = name
        self.save()

    def lang(self) -> str | None:
        return self._data.get("lang")

    def set_lang(self, lang: str) -> None:
        self._data["lang"] = lang
        self.save()

    def effects(self) -> str | None:
        return self._data.get("effects")

    def set_effects(self, mode: str) -> None:
        self._data["effects"] = mode
        self.save()

    def art(self) -> str | None:
        return self._data.get("art")

    def set_art(self, mode: str) -> None:
        self._data["art"] = mode
        self.save()

    def palette(self) -> str | None:
        return self._data.get("palette")

    def set_palette(self, mode: str) -> None:
        self._data["palette"] = mode
        self.save()
