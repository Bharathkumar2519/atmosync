from collections import OrderedDict
from typing import Iterable


class Deduplicator:
    """Bounded in-memory set of processed event_ids.
    IDs are recorded ONLY after a successful write, so failed batches can be retried.
    Restarts lose this memory; dbt dedupes on event_id again in Stage 4."""

    def __init__(self, capacity: int = 200_000) -> None:
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self._capacity = capacity
        self._seen: OrderedDict[str, None] = OrderedDict()

    def contains(self, event_id: str) -> bool:
        return event_id in self._seen

    def add_many(self, ids: Iterable[str]) -> None:
        for i in ids:
            self._seen[i] = None
            self._seen.move_to_end(i)
        while len(self._seen) > self._capacity:
            self._seen.popitem(last=False)

    def __len__(self) -> int:
        return len(self._seen)