# JCT — Joseph Cool Tool

**Semantic behavioral code retrieval for Python repositories**

JCT is a Python-oriented code-search tool that accepts natural-language descriptions of intended behavior and retrieves candidate implementations from a user-selected Python project or ZIP archive. It is designed for situations where a user understands what a piece of code should do but does not know the identifiers, vocabulary, or syntax used by the original implementation.

JCT is a research prototype. Retrieval results are candidates for inspection, not verified solutions. Similarity scores do not establish correctness or functional equivalence.

## The problem JCT addresses

A developer might search for:

> Find code that reads a text file safely and handles a missing file.

The repository's implementation might instead be named `load_document`, use a context manager, or handle `FileNotFoundError` without containing the query's exact wording. Literal search can miss such a candidate when the vocabulary differs. JCT investigates whether semantic representations can help retrieve relevant Python code in this situation.

## How JCT works

The current retrieval workflow consists of these stages:

1. **Source selection:** the user selects a Python project directory or ZIP archive.
2. **AST-aware decomposition:** Python source files are parsed and functions, asynchronous functions, and classes are extracted as code chunks.
3. **Embedding:** JCT represents extracted code and natural-language queries using the pretrained `all-MiniLM-L6-v2` sentence-embedding model.
4. **Query processing:** the search pipeline can apply typo correction, query expansion, and query reformulation.
5. **Similarity ranking:** cosine similarity is used to rank candidate chunks. The implementation also provides weighted Reciprocal Rank Fusion for combining rankings from reformulated queries.
6. **Result inspection:** JCT presents candidate source locations and code for the user to examine.

JCT also has an optional Ollama-based fallback path for language-model assistance when repository retrieval does not identify sufficiently relevant code. Generated suggestions are separate from retrieved repository code and are not automatically tested or verified.

## Requirements

- Python 3.10 or newer
- [uv](https://docs.astral.sh/uv/) for the recommended environment and dependency workflow
- Internet access on the first model use if the embedding model is not already cached
- Ollama is optional and is only needed for the local language-model fallback functionality

## Installation

Clone the repository and install its dependencies:

```bash
git clone https://github.com/josephoforkansi/jct-semantic-code-search.git
cd jct-semantic-code-search
uv sync --all-extras
```

The first use of the embedding model may require downloading model files. Subsequent runs can use the local model cache.

## Run JCT

Launch the JCT Command Center terminal interface:

```bash
uv run jct
```

You can also start the demonstration module:

```bash
uv run python -m jct.demo
```

Follow the prompts to select a Python project directory or ZIP archive and enter a natural-language description of the behavior you want to find.

## Programmatic API

JCT also exposes a Python API:

```python
from jct.api import search_code

results = search_code(
    query="read a text file and handle a missing file",
    path="./my_python_project",
    top_k=5,
)

for result in results:
    print(result["file"], result["name"], result["score"])
```

`path` can refer to a project directory or a ZIP archive. The API also accepts options for query reformulation, query expansion, typo correction, and cache use. See the function signature in `src/jct/api.py` for the current parameters and defaults.

## Testing and coverage

Install the project and development dependencies:

```bash
uv sync --all-extras
```

Run the automated test suite:

```bash
uv run pytest
```

Run tests with line and branch coverage:

```bash
uv run pytest --cov=jct --cov-report=term-missing
```

Generate an HTML coverage report:

```bash
uv run pytest --cov=jct --cov-report=html
```

Open `htmlcov/index.html` in a browser to inspect coverage by module and line. Coverage indicates which code was executed by the tests; it does not prove that the code is correct. Review assertions, failure cases, and integration behavior as well as the percentage.

The GitHub Actions workflow runs the test suite with coverage on Python 3.10 and 3.12 and stores the test and coverage reports as workflow artifacts. When development dependencies change, run `uv lock` to refresh `uv.lock` before committing the updated project configuration and lockfile.

## Evaluation resources

The repository includes benchmark data and evaluation modules under `eval_benchmarks/` and `src/jct/`. Available evaluation scripts include:

```bash
uv run python -m jct.evaluate
uv run python -m jct.evaluate_variants
uv run python -m jct.evaluate_natural_language
```

The scripts use different query sets and evaluation procedures. Consult each script and its input data before comparing results; metrics and benchmark relevance labels are meaningful only in relation to the evaluation setup that produced them.

## Repository layout

```text
.
├── src/jct/                 # JCT implementation
│   ├── api.py               # Programmatic search interface
│   ├── cache.py             # Persistent source-index cache
│   ├── chunking.py          # Python AST-aware code decomposition
│   ├── cli.py               # Interactive command-line interface
│   ├── config.py            # Default model and retrieval settings
│   ├── demo.py              # Directory and ZIP indexing workflow
│   ├── embedding.py         # Sentence-embedding model access
│   ├── search.py            # Similarity search and rank fusion
│   ├── reformulation.py     # Query reformulation
│   ├── llm_runtime.py       # Optional Ollama runtime and fallback
│   └── evaluate*.py         # Evaluation scripts
├── tests/                   # Automated tests and shared fixtures
├── demo_codebase/           # Small example Python project
├── eval_benchmarks/         # Benchmark queries and source examples
├── docs/                    # Project documentation, reports, and demo runbook
├── .github/workflows/       # Automated test workflow
├── pyproject.toml           # Package metadata and dependencies
└── uv.lock                  # uv dependency lockfile
```

The repository also retains `jct-zip-check/` and backup files as historical development artifacts. They are not the installed package; the active implementation is under `src/jct/`.

## Current limitations

- JCT currently focuses on Python source code; it is not a multi-language code-search system.
- AST extraction focuses on functions, asynchronous functions, and classes. A retrieved chunk may depend on imports, globals, helper functions, or surrounding context that is not included in the result.
- `all-MiniLM-L6-v2` is a general-purpose sentence-embedding model, not a model fine-tuned specifically for code retrieval.
- Embedding similarity is a ranking signal, not proof of functional equivalence, correctness, security, or suitability.
- Retrieval quality depends on the contents of the selected repository, the query, the decomposition strategy, and the evaluation criteria.
- Optional Ollama-generated suggestions are not repository retrieval results and require independent review and testing.

## Research context

JCT is being developed as a senior comprehensive project investigating semantic behavioral code retrieval for Python. The project examines how syntax-aware source-code decomposition and pretrained embeddings can be combined in a lightweight repository-search workflow, and evaluates retrieval behavior against selected alternative approaches. Its contribution is the implementation and empirical investigation of this integration, not the invention of embeddings, AST analysis, cosine similarity, or semantic code search.

## Release and reproducibility

For a reproducible project snapshot, use a versioned Git tag and retain the corresponding commit. Before creating a release, follow [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md). The version in `pyproject.toml` is the package version; a Git tag identifies the exact source revision demonstrated or submitted.

## License

A license has not been included in this repository snapshot. Do not assume that the project is licensed for redistribution until a license is selected and added.

## JCT Command Center (live preview)

The interactive `uv run jct` experience includes a redesigned Rich dashboard with
semantic-search subsystem indicators, a natural-language search prompt, a feature
panel, a live system snapshot, and recent runtime activity. Select **6 — System
status (live)** to open the periodically refreshed monitor.

The monitor reads CPU and physical-memory metrics using the Python standard
library on supported Windows/Linux systems and checks JCT's private Ollama API
at `127.0.0.1:11435`. Ollama is reported as on-demand when the managed runtime is
not currently running; JCT does not start it just to draw the dashboard.

The 10-second silent cobra startup animation and its existing artwork are retained.

## JCT Desktop Command Center

JCT includes an optional graphical desktop experience that preserves the
existing terminal commands and uses the same semantic-search/indexing engine.

```powershell
uv sync --all-extras
uv run jct-desktop
```

The desktop app plays the existing silent 10-second cobra startup animation,
then opens the graphical Command Center. Select a Python project folder or ZIP
archive to index it, search using natural-language descriptions, and use the
local Ollama assistant. The original terminal interface remains available via
`uv run jct` and the `jct setup` / `jct search` commands.

See [docs/DESKTOP_COMMAND_CENTER.md](docs/DESKTOP_COMMAND_CENTER.md) for details.
