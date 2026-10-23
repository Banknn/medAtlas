"""A small deterministic random source: the same seed gives the same numbers on every machine.

The generator promises that a fixed seed (with the same generator version and parameters) gives
byte-identical documents, so it cannot lean on Python's `random` module: the standard library only
guarantees `random()` across versions, not `choice` or `shuffle`, and it reaches floating point.
This is SplitMix64 on integers, seeded from a SHA-256 of the seed and a path of names. A stream per
document (`child`) means that adding a statement to one document does not shift the numbers of the
next one.

Pure and stateful only in the position of its one counter. It has no clock and reads nothing.
"""

import hashlib
from collections.abc import Sequence

_MASK = (1 << 64) - 1
_GAMMA = 0x9E3779B97F4A7C15


class Rng:
    def __init__(self, seed: int, *path: str) -> None:
        self._root = seed
        self._path = path
        text = "/".join([str(seed), *path])
        self._state = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")

    def child(self, *path: str) -> "Rng":
        """An independent stream, named by `path` below this one."""
        return Rng(self._root, *self._path, *path)

    def _next(self) -> int:
        self._state = (self._state + _GAMMA) & _MASK
        z = self._state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
        return z ^ (z >> 31)

    def below(self, n: int) -> int:
        """A whole number from 0 up to but not including `n`, without modulo bias."""
        if n < 1:
            raise ValueError("below() needs a positive bound")
        limit = (_MASK + 1) - ((_MASK + 1) % n)
        while True:
            draw = self._next()
            if draw < limit:
                return draw % n

    def between(self, low: int, high: int) -> int:
        """A whole number from `low` to `high`, both included."""
        if high < low:
            raise ValueError("between() needs low <= high")
        return low + self.below(high - low + 1)

    def chance(self, percent: int) -> bool:
        """True about `percent` times in a hundred (0 never, 100 always)."""
        return self.below(100) < percent

    def choice[T](self, items: Sequence[T]) -> T:
        return items[self.below(len(items))]

    def sample[T](self, items: Sequence[T], count: int) -> list[T]:
        """`count` distinct items (by position), in a random order. Fewer if there are fewer."""
        pool = list(items)
        picked: list[T] = []
        for _ in range(min(count, len(pool))):
            picked.append(pool.pop(self.below(len(pool))))
        return picked
