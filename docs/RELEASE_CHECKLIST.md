# JCT Release Readiness Checklist

Use this checklist before tagging a demonstration or submission version.

## Source and version

- [ ] Confirm the intended source branch and working-tree changes.
- [ ] Review the final diff; remove temporary files, local logs, caches, and generated reports that do not belong in the release.
- [ ] Confirm the package version in `pyproject.toml`.
- [ ] Create a Git tag that points to the exact commit being demonstrated.

## Installation and reproducibility

- [ ] Verify installation in a clean environment using `uv sync --all-extras`.
- [ ] Confirm the lockfile is current and `uv sync --locked --all-extras` succeeds.
- [ ] Confirm the CLI starts using `uv run jct`.
- [ ] Confirm the embedding model can load in the demonstration environment.
- [ ] If demonstrating Ollama fallback, verify its optional runtime and model setup separately.

## Functional demonstration

- [ ] Index a representative Python project directory.
- [ ] Index a representative ZIP archive if ZIP support is part of the demonstration.
- [ ] Run a realistic natural-language query.
- [ ] Inspect the returned file, symbol, code, and score.
- [ ] Demonstrate an empty or unsuccessful search without presenting it as a successful retrieval.
- [ ] Explain that similarity scores do not prove correctness or functional equivalence.

## Verification

- [ ] Run `uv run pytest`.
- [ ] Run `uv run pytest --cov=jct --cov-report=term-missing`.
- [ ] Review uncovered lines in critical modules and assess whether important behavior is tested.
- [ ] Review GitHub Actions results for the tagged commit.
- [ ] If possible, perform a real-model smoke test in addition to mocked unit tests.

## Documentation

- [ ] Confirm README installation and run commands work.
- [ ] Confirm testing and coverage instructions work.
- [ ] Confirm limitations and optional Ollama behavior are accurately described.
- [ ] Confirm the demonstrated version and tag are identified in presentation materials.

## Presentation fallback

- [ ] Keep a known-good demo project available locally.
- [ ] Pre-run the embedding model so model download does not consume demonstration time.
- [ ] Keep a short terminal recording or screenshots available as a fallback.
- [ ] Keep test and coverage output from the exact tagged commit available.
