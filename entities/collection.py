from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from player.player import Player


class Collection(list):
    def __init__(self, limit=9999, *args):
        super().__init__(*args)
        self._limit = limit

    def __reduce_ex__(self, protocol):
        # Construct with the capacity before restoring list entries.
        return type(self), (self._limit, list(self)), vars(self)

    @property
    def limit(self) -> int:
        return self._limit

    def _within_limit(self) -> bool:
        # Older checkpoints restore the list before restoring its attributes.
        limit = getattr(self, "_limit", None)
        return limit is None or len(self) < limit

    def append(self, potion) -> bool:  # type: ignore[override]
        if not self._within_limit():
            return False
        super().append(potion)
        return True

    def extend(self, iterable) -> None:  # type: ignore[override]
        for item in iterable:
            if not self.append(item):
                break

    def insert(self, index: int, potion) -> None:  # type: ignore[override]
        if not self._within_limit():
            return
        super().insert(index, potion)

    def trim_to_limit(self, limit) -> None:
        if limit < 0:
            return
        self._limit = limit
        if len(self) > limit:
            del self[limit:]
