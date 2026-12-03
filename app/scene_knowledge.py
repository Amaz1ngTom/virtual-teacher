from __future__ import annotations

import json
import threading
from pathlib import Path


class SceneKnowledgeStore:
    """Persistent many-to-one binding from source PDFs to scene knowledge bases."""

    def __init__(self, path: Path, existing_import_ids: list[str] | None = None) -> None:
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._bindings: dict[str, list[str]] = {}
        existed = self.path.is_file()
        if existed:
            try:
                payload = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    self._bindings = {
                        str(scene_id): list(dict.fromkeys(str(item) for item in import_ids))
                        for scene_id, import_ids in payload.items()
                        if isinstance(import_ids, list)
                    }
            except (OSError, TypeError, ValueError):
                self._bindings = {}
        elif existing_import_ids:
            # One-time migration: material created before scene-aware knowledge
            # bases belonged to the original teacher application.
            self._bindings["teacher"] = list(dict.fromkeys(existing_import_ids))
            self._save()

    def _save(self) -> None:
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(self._bindings, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(self.path)

    def list(self, scene_id: str) -> list[str]:
        with self._lock:
            return list(self._bindings.get(scene_id, []))

    def scenes_for(self, import_id: str) -> list[str]:
        with self._lock:
            return [scene_id for scene_id, values in self._bindings.items() if import_id in values]

    def bind(self, scene_id: str, import_id: str) -> None:
        with self._lock:
            values = self._bindings.setdefault(scene_id, [])
            if import_id not in values:
                values.append(import_id)
                self._save()

    def unbind(self, scene_id: str, import_id: str) -> bool:
        with self._lock:
            values = self._bindings.get(scene_id, [])
            if import_id not in values:
                return False
            values.remove(import_id)
            if not values:
                self._bindings.pop(scene_id, None)
            self._save()
            return True

    def delete_scene(self, scene_id: str) -> None:
        with self._lock:
            if self._bindings.pop(scene_id, None) is not None:
                self._save()
