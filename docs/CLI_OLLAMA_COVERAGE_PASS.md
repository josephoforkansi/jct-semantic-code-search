# CLI and Ollama Runtime Coverage Pass

## Results

The focused coverage pass added regression tests for CLI fallback handling, source indexing with empty projects, JSON error responses, interactive application transitions, Ollama runtime installation and cleanup, HTTP/API error mapping, process termination escalation, and query-specific fallback prompt construction.

Latest isolated test run:

- 404 tests passed.
- Overall statement coverage: 92%.
- `src/jct/cli.py`: 92% statement coverage.
- `src/jct/llm_runtime.py`: 99% statement coverage.

The run used a temporary Colorama compatibility shim because Colorama was unavailable in the isolated Linux environment. The shim is not included in the project. Run the full suite on Windows with the project's real dependencies before treating these figures as the Windows verification result.

## Remaining coverage

The remaining uncovered CLI statements and branches include defensive selection states and some interactive menu transitions. The remaining Ollama runtime gap is a branch in the readiness polling loop. These are not evidence of a known functional defect; they are unexecuted paths in the current tests.

## Reproduction

```powershell
uv sync --all-extras
uv run pytest
uv run pytest --cov=jct --cov-report=term-missing
```
