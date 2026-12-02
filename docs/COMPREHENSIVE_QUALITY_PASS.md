# JCT Comprehensive Quality Pass

## Scope

This pass expands regression coverage around the existing JCT implementation. It adds tests for interactive query selection, CLI entry-point dispatch, source setup and indexing, terminal rendering, cache validation, evaluation helpers, dataset generation, and Ollama runtime safety/lifecycle behavior.

No retrieval algorithm or production application behavior was intentionally changed in this pass. The work is focused on making existing behavior observable and regression-tested before considering larger implementation changes.

## Local verification

The development environment used for this pass did not have network access to install the project's declared `colorama` dependency. The full test suite was therefore executed with a temporary, minimal Colorama import shim outside the repository. The shim is not included in the project package and does not replace the real dependency in normal use.

Results in that isolated environment:

- 235 tests passed.
- 83% total statement/branch coverage as reported by pytest-cov.
- Selected modules reached 100% (`api.py`, `embedding.py`, and `__init__.py`).
- `evaluate.py`: 98%; `demo.py`: 88%; `llm_runtime.py`: 83%; `evaluate_variants.py`: 85%; `cli.py`: 78%; `terminal.py`: 74%.

These results are not a substitute for running the suite on Windows with the actual dependencies installed. Ollama download, model installation, and generation against a real Llama model also require a separate integration check on a machine with network access and sufficient resources.

## Windows verification

From the extracted repository root:

```powershell
$env:UV_LINK_MODE = "copy"
uv sync --all-extras
uv run pytest
uv run pytest --cov=jct --cov-report=term-missing
uv run pytest --cov=jct --cov-report=html
```

Open the HTML report with:

```powershell
Start-Process .\htmlcov\index.html
```

## Remaining coverage priorities

The largest remaining gaps are in the interactive CLI's end-to-end menu paths, terminal clipboard/interactive prompt paths, and portions of the Ollama installation/download and generation request handling. Some evaluation scripts also have command-line wrapper code that is less central to the normal user workflow. These areas should be addressed with deterministic mocks first, followed by real Windows/Ollama integration checks where practical.

## Interpretation

Coverage measures which statements and branches were exercised; it does not prove correctness. A high-coverage test suite must still use meaningful assertions, include failure cases, and validate actual user workflows. Do not treat the percentage alone as a release-readiness guarantee.

## Follow-up coverage pass (December 2026)

The follow-up pass adds regression coverage for Python chunk extraction, async
functions and classes, malformed Python and unreadable files, JSON stdout's
UTF-8 byte-writing path, default configuration constants, and cache invalidation
and corruption cases.

The expanded suite contains 250 tests. In the isolated Linux environment, 250
passed and measured coverage was 84% overall. The Colorama dependency was not
available in that environment, so the test run used a temporary import shim
outside the repository; the shim is not included in the distribution. The
user's Windows environment should rerun the suite with the real installed
Colorama package before this package is treated as validated.

Coverage highlights from that run: API 100%, chunking 100%, configuration
100%, JSON output 100%, evaluation 98%, search 95%, CLI 78%, terminal 74%, and
Ollama runtime 83%. Coverage is branch-aware. Remaining gaps are concentrated
in interactive CLI branches, terminal presentation paths, runtime installation
and process lifecycle paths, and cache I/O failure handling.

## 90% statement-coverage milestone (December 2, 2026)

A further deterministic test pass added regression coverage for source selection
aliases and validation, interactive application help/settings/navigation,
interactive search cancellation and exception recovery, similarity-threshold
validation and reruns, fallback opt-in, terminal clipboard prompt interruptions,
result score formatting, and terminal menu/banner rendering.

Latest isolated Linux verification:

- 389 tests passed.
- 1,471 of 1,622 statements executed: **90.7% statement coverage**.
- The branch-aware pytest-cov report displayed 90% overall coverage.
- Terminal module: 93%; CLI module: 89%; API, chunking, configuration,
  embedding, JSON output, and package initialization: 100% statement coverage.
- Cache: 87%; demo: 88%; evaluation: 98%; natural-language evaluation: 86%;
  evaluation variants: 85%; Ollama runtime: 83%; reformulation: 87%; search: 95%.

As above, this Linux run used the temporary Colorama import shim located outside
the repository because the environment could not install Colorama. The shim is
not included in this ZIP. Windows validation with the real dependency remains
required. Statement coverage and branch-aware coverage are distinct metrics;
this milestone's 90.7% figure is calculated from executed statements only.
