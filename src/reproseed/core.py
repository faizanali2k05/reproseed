from __future__ import annotations

import asyncio
import hashlib
import random
import uuid
from collections.abc import Iterator, MutableSequence, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock, get_ident
from typing import TypeVar

T = TypeVar("T")


def _validate_seed(seed: int) -> None:
    if type(seed) is not int:
        raise TypeError("seed must be an integer")


def _prefix(seed: int, namespace: str) -> bytes:
    _validate_seed(seed)
    if not isinstance(namespace, str):
        raise TypeError("namespace must be a string")
    return f"{seed}:{namespace}".encode()


@dataclass(frozen=True)
class SeededRun:
    """A run-local random generator and namespace-stable fixture source."""

    seed: int
    rng: random.Random

    def __post_init__(self) -> None:
        _validate_seed(self.seed)
        if not isinstance(self.rng, random.Random):
            raise TypeError("rng must be a random.Random instance")

    def randint(self, a: int, b: int) -> int:
        return self.rng.randint(a, b)

    def uniform(self, a: float, b: float) -> float:
        return self.rng.uniform(a, b)

    def choice(self, values: Sequence[T]) -> T:
        return self.rng.choice(values)

    def shuffle(self, values: MutableSequence[T]) -> None:
        self.rng.shuffle(values)

    def token(self, namespace: str = "default") -> str:
        return stable_token(self.seed, namespace)

    def bytes(self, namespace: str = "default", length: int = 16) -> bytes:
        """Return deterministic bytes; longer requests preserve shorter prefixes."""
        if type(length) is not int:
            raise TypeError("length must be an integer")
        if length < 0:
            raise ValueError("length must be non-negative")
        prefix = _prefix(self.seed, namespace)
        output = bytearray()
        for counter in range((length + 31) // 32):
            output.extend(hashlib.sha256(prefix + b":" + str(counter).encode("ascii")).digest())
        return bytes(output[:length])

    def uuid(self, namespace: str = "default", *, version: int | None = 4) -> uuid.UUID:
        """Generate a deterministic fixture UUID, with RFC version/variant bits by default."""
        if version is not None and (type(version) is not int or version != 4):
            raise ValueError("version must be 4 or None (legacy raw bytes)")
        return uuid.UUID(bytes=self.bytes(namespace, 16), version=version)

    def fork(self, namespace: str) -> SeededRun:
        """Create an independent deterministic sub-run, unaffected by RNG draw order."""
        derived = int.from_bytes(self.bytes(namespace, 8), "big")
        return local_run(derived)


def stable_token(seed: int, namespace: str = "default") -> str:
    """Return 16 deterministic hexadecimal characters, not a secret token."""
    return hashlib.sha256(_prefix(seed, namespace)).hexdigest()[:16]


def local_run(seed: int) -> SeededRun:
    """Construct an independent generator without touching module-level random."""
    _validate_seed(seed)
    return SeededRun(seed=seed, rng=random.Random(seed))


# Ownership prevents cooperating contexts in different threads or asyncio
# tasks from overwriting one another's saved global states. Third-party code
# using random directly is not synchronized by this guard.
_guard = Lock()
_owner: tuple[int, object | None] | None = None
_depth = 0


def _caller() -> tuple[int, object | None]:
    try:
        task = asyncio.current_task()
    except RuntimeError:
        task = None
    return get_ident(), task


@contextmanager
def seeded(seed: int, *, global_random: bool = True) -> Iterator[SeededRun]:
    """Temporarily seed global random, or use an isolated run with global_random=False."""
    run = local_run(seed)
    if not isinstance(global_random, bool):
        raise TypeError("global_random must be a boolean")
    if not global_random:
        yield run
        return

    global _owner, _depth
    caller = _caller()
    with _guard:
        if _owner is not None and _owner != caller:
            raise RuntimeError("overlapping global seeded contexts; use local_run() instead")
        previous = random.getstate()
        random.seed(seed)
        _owner = caller
        _depth += 1
    try:
        yield run
    finally:
        with _guard:
            random.setstate(previous)
            _depth -= 1
            if _depth == 0:
                _owner = None
