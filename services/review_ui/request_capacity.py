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
        self._parked = {}

    def _next(self):
        if sum(self._active.values()) >= self.size:
            return None
        # Prefer the waiting workspace with the fewest running requests.
        # min() preserves arrival order for equal counts and within a workspace.
        # A workspace can still borrow every slot when no other workspace waits.
        return min(self._waiting, key=lambda entry: self._active.get(entry[1], 0), default=None)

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
                first_attempt = True
                while True:
                    remaining = deadline - monotonic()
                    if remaining <= 0 and (not first_attempt or self.wait != 0):
                        return False
                    first_attempt = False
                    if self._next() is entry:
                        self._waiting.remove(entry)
                        self._active[owner] = self._active.get(owner, 0) + 1
                        self._condition.notify_all()
                        return True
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

    def park(self, owner):
        """Bound duplicate-operation followers independently of executing work."""
        with self._condition:
            if not self._active.get(owner, 0):
                raise ValueError('Cannot park an unowned execution slot')
            if (sum(self._parked.values()) >= self.queued
                    or self._parked.get(owner, 0) >= self.per_workspace_queued):
                return False
            self._parked[owner] = self._parked.get(owner, 0) + 1
            self.release(owner)
            return True

    def unpark(self, owner):
        with self._condition:
            count = self._parked.get(owner, 0)
            if not count:
                raise ValueError('Duplicate waiter released without ownership')
            if count == 1:
                del self._parked[owner]
            else:
                self._parked[owner] = count - 1
            self._condition.notify_all()
