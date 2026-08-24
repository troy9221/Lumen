"""JSON key-value database, Hikka-compatible (mod -> key -> value)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

JSONValue = Any


class Database(dict):
    def __init__(self, path: Path):
        super().__init__()
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.reload()

    def reload(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self.clear()
                self.update(data)
        except Exception:
            logger.exception("Failed to read database %s", self.path)

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(self, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        tmp.replace(self.path)

    def get(self, owner: str, key: str, default: JSONValue = None) -> JSONValue:  # type: ignore[override]
        return super().get(owner, {}).get(key, default)

    def set(self, owner: str, key: str, value: JSONValue) -> bool:
        bucket = dict(super().get(owner, {}) or {})
        bucket[key] = value
        super().__setitem__(owner, bucket)
        self.save()
        return True

    def pointer(self, owner: str, key: str, default=None, item_type=None):
        if self.get(owner, key, None) is None and default is not None:
            self.set(owner, key, default)
        return self.get(owner, key, default)
