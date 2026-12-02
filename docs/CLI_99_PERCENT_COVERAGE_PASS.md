# CLI Coverage Improvement Pass

## Summary

This pass expands regression coverage for the command-line interface and fixes a duplicated prompt read in manual query-strategy selection.

### Local verification

- Full test suite: **435 passed**.
- `src/jct/cli.py`: **100% statement coverage** (438 statements; 192 branches exercised).
- Overall project statement coverage: **94%**.
- Ollama runtime: **99% statement coverage**.
- Terminal: **93% statement coverage**.

The suite was run in an isolated Linux environment using a temporary Colorama compatibility shim because Colorama was unavailable in that environment. The shim was not added to the project. These results are not a substitute for running the suite on Windows with the project's real dependencies.

## Changes

- Added `tests/test_cli_remaining_paths.py` for query selection, source validation, JSON and non-JSON search failures, interactive navigation, command dispatch, and main-menu transitions.
- Removed a duplicated `input()` call in `_choose_search_query`, which previously consumed two user responses for one prompt and could skip the user's first choice.
- Removed a defensive manual-selection branch that was unreachable: the preceding validation guarantees that a valid alternative or the original-query option is selected before constructing `selected_queries`.

## Windows validation

Run from the extracted project directory:

```powershell
$env:UV_LINK_MODE = "copy"
uv sync --all-extras
uv run pytest
uv run pytest --cov=jct --cov-report=term-missing
```

Confirm the full suite passes and that the CLI reports 100% statement coverage on Windows. Coverage can differ slightly by Python/platform versions, so preserve the output when documenting the final artifact.
