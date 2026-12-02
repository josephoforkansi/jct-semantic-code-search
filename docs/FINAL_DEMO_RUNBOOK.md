# JCT Final Project Demonstration Runbook

**Target duration: five minutes maximum.** Rehearse with a stopwatch and use the exact tagged commit intended for the presentation.

## Demonstration narrative

The preliminary demonstration established that JCT could perform an end-to-end semantic search. The final demonstration should show how the artifact has matured: its workflow is explainable, its important behavior is covered by automated tests, coverage gaps can be inspected, and the project can be installed and reproduced from its documented setup.

## Before presenting

1. Use a clean, known-good checkout of the release commit.
2. Run `uv sync --all-extras` and confirm that the environment is ready.
3. Run one real-model query before the presentation so model download and initial load do not consume demonstration time.
4. Keep a small, known-good Python project available, such as `demo_codebase/`.
5. Run the tests and save the output from the same commit that will be demonstrated.
6. Keep the HTML coverage report available at `htmlcov/index.html` if you want to inspect module-level coverage.
7. Prepare terminal screenshots or a short recording as a fallback in case of a live environment problem.

## Five-minute sequence

| Time | Demonstration | What to say or show |
|---|---|---|
| 0:00–0:35 | Problem and evolution | The preliminary version demonstrated feasibility. The final version emphasizes verification, testability, documentation, and reproducibility. |
| 0:35–1:35 | End-to-end workflow | Start JCT, select a project or ZIP archive, enter a behavioral query, and inspect returned source locations and code. |
| 1:35–2:20 | Source-code explanation | Explain `chunking.py` (AST extraction) and how `embedding.py` supplies vector representations used by `search.py`. |
| 2:20–3:35 | Automated tests and coverage | Run pytest and show the coverage report. Explain one meaningful test and one uncovered area. |
| 3:35–4:25 | Documentation and reproducibility | Show installation commands, README instructions, CI workflow, and the exact version/tag. |
| 4:25–5:00 | Limitations and conclusion | Explain Python-only scope, context limitations, embedding-model limitations, and that similarity is not correctness. |

## Commands to prepare

Start the interactive CLI:

```bash
uv run jct
```

Run the test suite:

```bash
uv run pytest
```

Run tests with coverage:

```bash
uv run pytest --cov=jct --cov-report=term-missing
```

Generate an HTML coverage report:

```bash
uv run pytest --cov=jct --cov-report=html
```

Inspect the exact version and commit:

```bash
git describe --tags --always
git status --short
```

## Source-code segment to explain

Use the retrieval path as the code explanation:

1. `src/jct/chunking.py`: `extract_chunks_from_source` parses Python source with `ast.parse` and extracts functions, asynchronous functions, and classes as searchable chunks.
2. `src/jct/embedding.py`: `embed_texts` obtains vector representations from the configured Sentence Transformers model.
3. `src/jct/search.py`: `search` compares query and chunk vectors using cosine similarity and ranks candidate chunks. Optional query processing can modify the query before embedding.

Keep the explanation focused on how these components connect to the research problem: a user describes intended behavior, and JCT retrieves candidate implementations even when the wording differs from source identifiers.

## How to explain coverage accurately

Coverage reports which statements and branches were executed by the test suite. It does not prove that a program is correct. Pair the percentage with examples of meaningful assertions, boundary cases, failure handling, and the specific behavior each test protects. Be prepared to identify important modules with lower coverage and explain the next tests you would add.

The current unit tests mock the Sentence Transformers model for deterministic execution. If possible, separately demonstrate a real-model smoke test; do not describe the mocked unit-test run as proof that the external model downloads or loads correctly.

## Limitations to state clearly

- JCT currently targets Python source code.
- AST chunks can omit imports, globals, helper functions, or other context needed to understand a retrieved implementation.
- The pretrained general-purpose embedding model is not fine-tuned specifically for code retrieval.
- Similarity scores rank candidates; they do not prove correctness, security, or functional equivalence.
- Retrieval is limited to the code available in the selected repository or ZIP archive.
- Optional Ollama output is generated assistance, not code retrieved from the selected repository, and requires independent inspection and testing.

## Recovery plan

If the live search fails, do not improvise claims about successful output. Explain the issue briefly, show the prepared output from the same tagged version, and continue with the source-code explanation and test evidence. If the model has not loaded, use the prepared results rather than waiting for a large first-time model download.
