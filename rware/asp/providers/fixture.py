from __future__ import annotations

from .base import validate_snapshot


class FixtureProvider:
    """Deterministic provider for core tests; performs no operating-system IO."""

    def __init__(self, descriptor, volume, entries, evidences, operation):
        self.descriptor = descriptor
        self._snapshot = validate_snapshot(
            descriptor, volume, tuple(entries), tuple(evidences), operation
        )

    def scan(self):
        return self._snapshot
