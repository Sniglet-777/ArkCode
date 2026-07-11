from __future__ import annotations

import json
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast


class JsonStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self._thread_lock = threading.RLock()

    def path_for(self, record_id: str) -> Path:
        return self.directory / f"{record_id}.json"

    def write(self, record_id: str, data: dict[str, Any]) -> None:
        path = self.path_for(record_id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)

    @contextmanager
    def locked(self) -> Iterator[None]:
        lock_path = self.directory / ".store.lock"
        with self._thread_lock, lock_path.open("a+") as handle:
            try:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            except ImportError:
                pass
            try:
                yield
            finally:
                try:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                except ImportError:
                    pass

    def read(self, record_id: str) -> dict[str, Any]:
        content = self.path_for(record_id).read_text(encoding="utf-8")
        return cast(dict[str, Any], json.loads(content))

    def list_records(self) -> list[dict[str, Any]]:
        return [
            cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))
            for path in sorted(self.directory.glob("*.json"))
        ]
