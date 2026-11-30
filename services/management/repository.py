"""Minimal storage boundary; implementations must provide serializable transactions.

A transaction loads/saves the complete state, committing atomically on normal exit.
Persistent implementations must enforce this across processes, not just threads.
"""
from contextlib import contextmanager
from copy import deepcopy
from threading import RLock
import re
from typing import ContextManager, Protocol


class Repository(Protocol):
    def transaction(self) -> ContextManager[dict]:
        """Yield isolated state; commit all writes or roll them all back."""
        ...


class MemoryRepository:
    """Ephemeral test double, explicitly not a production persistence backend."""
    def __init__(self, *, workspace='', states=None, lock=None):
        self._workspace = workspace
        self._states = {} if states is None else states
        self._lock = RLock() if lock is None else lock

    def for_workspace(self, workspace):
        if not re.fullmatch(r'[0-9a-f]{64}', workspace):
            raise ValueError('Invalid workspace scope')
        return MemoryRepository(workspace=workspace, states=self._states, lock=self._lock)

    @contextmanager
    def transaction(self):
        with self._lock:
            working = deepcopy(self._states.get(self._workspace, {'projects': {}, 'proposals': {}}))
            yield working
            if working['projects'] or self._workspace in self._states:
                self._states[self._workspace] = deepcopy(working)
