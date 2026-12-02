# Testing and Coverage

This document describes the local verification workflow for JCT.

## Install development dependencies

```bash
uv sync --all-extras
```

The `dev` optional dependency set includes pytest and pytest-cov. The default uv development dependency group also includes the project's type-checking tools.

## Run the test suite

```bash
uv run pytest
```

## Measure line and branch coverage

```bash
uv run pytest --cov=jct --cov-report=term-missing
```

The project enables branch coverage in `pyproject.toml`. The terminal report identifies modules, statement coverage, and lines not executed by the current test suite.

## Generate an HTML report

```bash
uv run pytest --cov=jct --cov-report=html
```

Open `htmlcov/index.html` locally. The report is generated output and should not normally be committed.

## Interpret coverage responsibly

Coverage is evidence about test execution, not a correctness score. A line can execute without its behavior being adequately checked. For important behavior, tests should include:

- representative successful inputs;
- empty, malformed, and boundary inputs;
- invalid configuration and mismatched data;
- failure paths and error handling;
- assertions about returned values and observable side effects.

The tests mock the sentence-transformers model for deterministic, fast unit tests. This keeps unit tests independent of model downloads, but does not replace a separate smoke test using the real embedding model in an environment where the model can be downloaded or is already cached.

## Continuous integration

GitHub Actions runs the test suite with coverage on Python 3.10 and 3.12. Coverage and JUnit test reports are uploaded as workflow artifacts for inspection.
