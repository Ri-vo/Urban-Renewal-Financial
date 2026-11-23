"""Minimal storage boundary; implementations must provide serializable transactions.

A transaction loads/saves the complete state, committing atomically on normal exit.
Persistent implementations must enforce this across processes, not just threads.
"""
from contextlib import contextmanager
from copy import deepcopy
from threading import RLock
from typing import ContextManager, Protocol


class Repository(Protocol):
    def transaction(self) -> ContextManager[dict]:
        """Yield isolated state; commit all writes or roll them all back."""
        ...


class MemoryRepository:
    """Ephemeral test double, explicitly not a production persistence backend."""
    def __init__(self):
        self._state = {'projects': {}, 'proposals': {}}
        self._lock = RLock()

    @contextmanager
    def transaction(self):
        with self._lock:
            working = deepcopy(self._state)
            yield working
            self._state = deepcopy(working)
