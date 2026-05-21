from __future__ import annotations

from threading import Lock

from .models import CompositionProject


class InMemoryProjectStore:
    def __init__(self) -> None:
        self._items: dict[str, CompositionProject] = {}
        self._lock = Lock()

    def save(self, project: CompositionProject) -> CompositionProject:
        with self._lock:
            self._items[project.project_id] = project.model_copy(deep=True)
        return project

    def get(self, project_id: str) -> CompositionProject | None:
        with self._lock:
            item = self._items.get(project_id)
            return item.model_copy(deep=True) if item else None

