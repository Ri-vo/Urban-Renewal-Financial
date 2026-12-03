"""Bounded admission for authenticated Alpha requests; no payload/session cache."""
from threading import Condition
from time import monotonic


class RequestCapacity:
    def __init__(self, size=8, *, wait=0.5, queued=16, per_workspace_queued=8):
        self.size, self.wait = size, wait
        self.queued, self.per_workspace_queued = queued, per_workspace_queued
        self._condition = Condition()
        self._active = {}
        self._waiting = []

    def _next(self):
        if sum(self._active.values()) >= self.size:
            return None
        # A workspace may borrow the entire capacity when alone. When another
        # workspace waits, leave the next available slots to that workspace.
        for entry in self._waiting:
            _, owner = entry
            competing = any(other != owner for _, other in self._waiting)
            if not competing or self._active.get(owner, 0) < max(1, self.size - 2):
                return entry
        return None

    def acquire(self, owner):
        deadline = monotonic() + self.wait
        entry = (object(), owner)
        with self._condition:
            if (len(self._waiting) >= self.queued
                    or sum(other == owner for _, other in self._waiting) >= self.per_workspace_queued):
                return False
            self._waiting.append(entry)
            self._condition.notify_all()
            try:
                while True:
                    if self._next() is entry:
                        self._waiting.remove(entry)
                        self._active[owner] = self._active.get(owner, 0) + 1
                        self._condition.notify_all()
                        return True
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        return False
                    self._condition.wait(remaining)
            finally:
                if entry in self._waiting:
                    self._waiting.remove(entry)
                self._condition.notify_all()

    def release(self, owner):
        with self._condition:
            count = self._active.get(owner, 0)
            if count == 0:
                raise ValueError('Request capacity released without ownership')
            if count == 1:
                del self._active[owner]
            else:
                self._active[owner] = count - 1
            self._condition.notify_all()
