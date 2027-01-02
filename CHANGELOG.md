# Changelog

## 0.1.0 — Initial public release

- Original implementation (2026-10-14): deterministic random contexts,
  stable tokens, bytes and UUID helpers.
- Add local_run and an opt-out from global seeding.
- Detect overlapping legacy global contexts across threads and asyncio tasks.
- Validate seed, namespace and byte length inputs while preserving original
  token, byte and fork derivation.
- Set UUID version and variant bits by default; version=None retains the
  previous raw-byte format.
- Add cross-process and concurrency regression tests, typed metadata,
  CI and a manual PyPI Trusted Publishing workflow.
