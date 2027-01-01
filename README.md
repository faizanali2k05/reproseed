# ReproSeed

Deterministic fixture IDs, independent random streams, and opt-in global
random contexts for Python tests, synthetic datasets and local experiments.

Python 3.11+ · MIT · No runtime dependencies.

## Install

```bash
python -m pip install reproseed
```

## Quick start — isolated by default

```python
from reproseed import local_run

run = local_run(2026)
print(run.randint(1, 10))
print(run.token("user-fixture"))
print(run.uuid("order-fixture"))
print(run.bytes("payload", length=32).hex())
```

Unlike the module-level random generator, `local_run()` does not modify
global state. Use independent forks for workers, test cases and datasets:

```python
worker_a = run.fork("worker-a")
worker_b = run.fork("worker-b")
assert worker_a.token("record") == run.fork("worker-a").token("record")
```

Each fork derives an independent seed from the original seed and namespace.
Drawing values from the parent RNG does not change its derived identifiers.
A fixed seed and namespace always produce the same token, byte prefix, and
fixture UUID. Use distinct namespaces where distinct IDs are needed.

## Legacy global random contexts

```python
import random
from reproseed import seeded

with seeded(7) as run:
    assert random.random() == random.Random(7).random()
    assert run.rng.random() == random.Random(7).random()
```

This compatibility context saves and restores the Python module-level
generator, including on exceptions and within properly nested contexts.
Use `seeded(7, global_random=False)` to get context-manager syntax without
touching global state.

Overlapping global contexts from different threads or asyncio tasks raise
`RuntimeError` rather than silently restoring the wrong state. The guard
does not stop unrelated code from calling or reseeding module-level random.
Do not hold a global context across concurrent work; use separate local runs.

## API

| API | Description |
| --- | --- |
| `local_run(seed)` | Create an independent, seeded random generator. |
| `seeded(seed, global_random=True)` | Legacy global context; optional isolated mode. |
| `run.rng` | Standard Python Random instance. |
| `randint / uniform / choice / shuffle` | Stateful random helpers. |
| `token(namespace)` | Stable 16-character hexadecimal fixture ID. |
| `bytes(namespace, length=16)` | Deterministic byte stream, prefix-stable by length. |
| `uuid(namespace, version=4)` | Deterministic fixture UUID with version and variant bits. |
| `fork(namespace)` | Independent deterministic sub-run. |
| `stable_token(seed, namespace)` | Stateless token derivation. |

Seeds must be integers (not booleans); namespaces must be strings; byte
lengths must be non-negative integers. Existing token, byte and fork
derivation is preserved. UUIDs now default to valid version-4 variant bits,
so previously generated raw UUIDs may change. Pass `version=None` to recover
the original raw-byte UUID exactly.

## Reproducibility and safety boundaries

- Fixture identifiers use SHA-256 and are independent of Python hash
  randomization; the byte derivation is not a cryptographic PRNG.
- Stateful random helpers rely on Python's Random algorithms and draw
  order. Pin Python versions for rigorous experiments; do not share a
  mutable generator between concurrently executing workers.
- IDs are deterministic, not globally unique or unpredictable. Never use
  them for authentication, passwords, session tokens, cryptographic keys
  or production identity generation.
- This package does not seed NumPy, PyTorch, GPU operations or other
  libraries, fake time, change OS entropy, or guarantee deterministic
  execution of an entire application. Configure those systems separately.

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
ruff check src tests
ruff format --check src tests
mypy src
```

See [CHANGELOG.md](CHANGELOG.md) and [Issues](https://github.com/faizanali2k05/reproseed/issues).
