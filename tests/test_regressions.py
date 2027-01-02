import asyncio
import hashlib
import json
import os
import random
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from reproseed import local_run, seeded, stable_token


def test_local_run_never_changes_global_state():
    state = random.getstate()
    run = local_run(42)
    assert run.rng.random() == random.Random(42).random()
    with seeded(7, global_random=False) as isolated:
        assert isolated.rng.random() == random.Random(7).random()
    assert random.getstate() == state


def test_nested_legacy_restore_and_exception():
    previous = random.getstate()
    with seeded(12):
        assert random.random() == random.Random(12).random()
        outer = random.getstate()
        with pytest.raises(RuntimeError, match="boom"), seeded(99):
            raise RuntimeError("boom")
        assert random.getstate() == outer
    assert random.getstate() == previous


def test_thread_overlap_rejected_but_local_run_allowed():
    def worker():
        with pytest.raises(RuntimeError, match="overlapping"), seeded(2):
            pytest.fail("unexpected global mutation")
        return local_run(2).token()

    previous = random.getstate()
    with seeded(1):
        state = random.getstate()
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(worker).result(timeout=5) == stable_token(2)
        assert random.getstate() == state
    assert random.getstate() == previous


def test_async_task_overlap_is_rejected():
    async def check():
        async def worker():
            with pytest.raises(RuntimeError, match="overlapping"), seeded(9):
                pytest.fail("unexpected global mutation")
            with seeded(9, global_random=False) as independent:
                assert independent.token() == stable_token(9)

        with seeded(7):
            state = random.getstate()
            await asyncio.create_task(worker())
            assert random.getstate() == state

    previous = random.getstate()
    asyncio.run(check())
    assert random.getstate() == previous


def test_independent_forks_and_order():
    run = local_run(-5)
    first = run.fork("worker")
    run.rng.random()
    second = run.fork("worker")
    assert first.seed == second.seed
    assert first.rng.random() == second.rng.random()
    assert run.fork("different").seed != first.seed
    first.rng.random()
    assert first.rng.getstate() != second.rng.getstate()


def test_stable_tokens_and_bytes_match_original_algorithm():
    seed, namespace = -42, "fixture:é"
    run = local_run(seed)
    expected = hashlib.sha256(f"{seed}:{namespace}".encode()).hexdigest()[:16]
    assert run.token(namespace) == expected
    expected_bytes = b"".join(
        hashlib.sha256(f"{seed}:{namespace}:{i}".encode()).digest() for i in range(3)
    )
    assert run.bytes(namespace, 65) == expected_bytes[:65]
    assert run.bytes(namespace, 17) == expected_bytes[:17]
    assert run.bytes(namespace, 0) == b""
    assert run.fork(namespace).seed == int.from_bytes(expected_bytes[:8], "big")


def test_uuid_version_and_legacy_bytes():
    run = local_run(7)
    value = run.uuid("order")
    assert value.version == 4
    assert value.variant == uuid.RFC_4122
    assert value == local_run(7).uuid("order")
    assert run.uuid("order", version=None).bytes == run.bytes("order", 16)


@pytest.mark.parametrize("version", [1, 5, True, 4.0])
def test_invalid_uuid_version(version):
    with pytest.raises(ValueError):
        local_run(1).uuid(version=version)


@pytest.mark.parametrize("seed", [True, "1", 1.0, None, b"1"])
def test_invalid_seed(seed):
    with pytest.raises(TypeError):
        local_run(seed)
    with pytest.raises(TypeError):
        stable_token(seed)
    with pytest.raises(TypeError), seeded(seed):
        pytest.fail("invalid seed accepted")


@pytest.mark.parametrize("namespace", [1, b"x", None])
def test_invalid_namespace(namespace):
    run = local_run(1)
    for method in (run.token, run.bytes, run.uuid, run.fork):
        with pytest.raises(TypeError):
            method(namespace)


@pytest.mark.parametrize("length", [True, 1.5, "3", None])
def test_invalid_byte_lengths(length):
    with pytest.raises(TypeError):
        local_run(1).bytes(length=length)


def test_invalid_mode_does_not_modify_state():
    state = random.getstate()
    with pytest.raises(TypeError), seeded(1, global_random=1):
        pytest.fail("invalid mode accepted")
    assert random.getstate() == state


def test_rng_helpers_reproducible_and_namespace_outputs_independent():
    first, second = local_run(5), local_run(5)
    a, b = list(range(20)), list(range(20))
    first.shuffle(a)
    second.shuffle(b)
    assert a == b
    assert first.uniform(-1, 1) == second.uniform(-1, 1)
    assert first.choice(a) == second.choice(b)
    assert first.randint(0, 99) == second.randint(0, 99)
    first.rng.random()
    assert first.token("x") == second.token("x")


def test_stable_outputs_across_processes():
    code = (
        "import json; from reproseed import local_run; r=local_run(5); "
        "print(json.dumps([r.token('x'), r.bytes('x', 64).hex(), str(r.uuid('x')), "
        "r.fork('x').seed]))"
    )
    outputs = []
    for seed in ("1", "987"):
        result = subprocess.check_output(
            [sys.executable, "-c", code], env={**os.environ, "PYTHONHASHSEED": seed}, text=True
        )
        outputs.append(json.loads(result))
    assert outputs[0] == outputs[1]
