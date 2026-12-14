# JCT --- Joseph Cool Tool

**Find Python code by describing what it does---not just what it is
called.**

JCT is a semantic behavioral code-search tool for Python repositories.
It accepts a natural-language description of intended behavior and
retrieves candidate implementations from a user-selected Python project
directory or ZIP archive.

JCT is designed for a common developer problem: you know what the code
should do, but you do not know the function name, identifiers,
vocabulary, or exact syntax used in the original implementation.

> **Research prototype:** JCT returns candidates for inspection.
> Similarity scores do not establish correctness, functional
> equivalence, security, or suitability.

## What JCT provides

-   **Behavior-oriented search:** describe a computation or task in
    natural language rather than relying only on exact names or text.
-   **AST-aware code extraction:** identify Python functions,
    asynchronous functions, and classes as searchable chunks.
-   **Semantic retrieval:** represent queries and code with the
    `all-MiniLM-L6-v2` sentence-embedding model and rank candidates
    using cosine similarity.
-   **Query improvement:** support typo correction, query expansion, and
    query reformulation.
-   **Combined ranking:** use weighted Reciprocal Rank Fusion to combine
    rankings from reformulated queries.
-   **Directory and ZIP indexing:** search a Python project folder or a
    ZIP archive.
-   **Two interfaces:** use the interactive terminal Command Center or
    the optional desktop Command Center.
-   **Optional local AI assistance:** use JCT's managed Ollama-based
    fallback when repository retrieval does not find sufficiently
    relevant code.

Retrieved repository code and AI-generated suggestions are different
outputs. Generated suggestions are not automatically tested, verified,
or inserted into the repository.

## The problem JCT addresses

Consider the query:

> Find code that reads a text file safely and handles a missing file.

The implementation might be named `load_document`, use a context
manager, or handle `FileNotFoundError` without containing the exact
words in the query. Literal search can miss a relevant candidate when
the query vocabulary differs from the implementation.

JCT investigates whether syntax-aware decomposition and semantic
representations can help retrieve relevant Python code despite those
vocabulary differences.

## How JCT works

The retrieval workflow has six main stages:

1.  **Source selection** --- select a Python project directory or ZIP
    archive.
2.  **AST-aware decomposition** --- parse Python files and extract
    functions, asynchronous functions, and classes as code chunks.
3.  **Embedding** --- represent extracted code and natural-language
    queries using the pretrained `all-MiniLM-L6-v2` sentence-embedding
    model.
4.  **Query processing** --- apply supported query improvements,
    including typo correction, expansion, and reformulation.
5.  **Similarity and rank fusion** --- rank candidate chunks with cosine
    similarity and combine reformulated-query rankings using weighted
    Reciprocal Rank Fusion.
6.  **Result inspection** --- inspect candidate code, names, relevance
    scores, and source locations.

If retrieval does not identify sufficiently relevant repository code,
the optional local language-model fallback can provide assistance. That
fallback is a separate path: generated suggestions must be reviewed and
tested independently.

## Screenshots

The following screenshots show the actual JCT branding and application interfaces.

### JCT Python branding

![JCT Python semantic code intelligence branding](images/jct-python-brand.png)

### Terminal Command Center

![JCT terminal Command Center dashboard](images/terminal-command-center.png)

### Natural-language search results

![JCT terminal natural-language search results](images/terminal-search-results.png)

### Desktop Command Center

![JCT desktop Command Center](images/desktop-command-center.png)

The screenshot files are stored in the repository's `images/` directory. Keep these relative paths intact when viewing the rendered document or the README on GitHub.

## Requirements

-   Python 3.10 or newer
-   [`uv`](https://docs.astral.sh/uv/) for the recommended environment
    and dependency workflow
-   Internet access on first use if the embedding model is not already
    cached
-   Optional local language-model fallback: JCT manages its Ollama-based
    runtime and uses a private local API at `127.0.0.1:11435`

The core repository-search workflow does not require the optional
language-model fallback. The first embedding-model use may download
model files if they are not already cached.

## Installation

Clone the repository and install the project with its declared
dependencies and extras:

``` bash
git clone https://github.com/josephoforkansi/jct-semantic-code-search.git
cd jct-semantic-code-search
uv sync --all-extras
```

## Getting started: terminal

Start the interactive JCT Command Center:

``` bash
uv run jct
```

You can also launch the demonstration workflow:

``` bash
uv run python -m jct.demo
```

Follow the prompts to select a Python project directory or ZIP archive,
then describe the behavior you want to find.

The terminal interface includes a Rich dashboard with search subsystem
indicators, a natural-language search prompt, a feature panel, a system
snapshot, and recent runtime activity. Choose **6 --- System status
(live)** to view the periodically refreshed system monitor.

The monitor uses `psutil` to report CPU and physical-memory utilization
on supported Windows and Linux systems. It also checks JCT's private
local Ollama API at `127.0.0.1:11435`. When the managed runtime is not
running, Ollama is reported as on-demand; JCT does not start it merely
to display the dashboard.

The existing silent 10-second cobra startup animation and artwork are
retained.

## Desktop Command Center

JCT also provides an optional graphical desktop interface built with
PySide6. It uses the same semantic-search and indexing engine as the
terminal interface.

Start the desktop application:

``` powershell
uv sync --all-extras
uv run jct-desktop
```

The desktop application plays the existing silent 10-second cobra
startup animation and then opens the graphical Command Center. Select a
Python project folder or ZIP archive, index it, and search using
natural-language descriptions. The local Ollama assistant is available
for the optional fallback workflow.

The terminal interface remains available through `uv run jct` and the
`jct setup` / `jct search` commands.

See [`docs/DESKTOP_COMMAND_CENTER.md`](docs/DESKTOP_COMMAND_CENTER.md)
for desktop-specific details.

## Programmatic API

JCT exposes a Python search API:

``` python
from jct.api import search_code

results = search_code(
    query="read a text file and handle a missing file",
    path="./my_python_project",
    top_k=5,
)

for result in results:
    print(result["file"], result["name"], result["score"])
```

The `path` argument can refer to a project directory or a ZIP archive.
The API also supports options for query reformulation, query expansion,
typo correction, and cache use. For the current parameter names and
defaults, consult [`src/jct/api.py`](src/jct/api.py).

## Testing and coverage

Install the project and development dependencies:

``` bash
uv sync --all-extras
```

Run the automated test suite:

``` bash
uv run pytest
```

Run tests with line and branch coverage:

``` bash
uv run pytest --cov=jct --cov-branch --cov-report=term-missing
```

Generate an HTML coverage report:

``` bash
uv run pytest --cov=jct --cov-branch --cov-report=html
```

Open `htmlcov/index.html` in a browser to inspect coverage by module and
line.

Coverage describes which code was executed by the tests; it does not
prove that the code is correct. Review assertions, failure cases, and
integration behavior alongside coverage percentages.

The GitHub Actions workflow runs the test suite with coverage on Python
3.10 and 3.12 and stores test and coverage reports as workflow
artifacts. When development dependencies change, refresh `uv.lock` with:

``` bash
uv lock
```

Commit the updated project configuration and lockfile together.

## Evaluation resources

The repository includes benchmark data and evaluation modules under
`eval_benchmarks/` and `src/jct/`. Available evaluation commands
include:

``` bash
uv run python -m jct.evaluate
uv run python -m jct.evaluate_variants
uv run python -m jct.evaluate_natural_language
```

These scripts use different query sets and evaluation procedures. Read
each script and its input data before comparing results. Metrics and
relevance labels are meaningful only in relation to the benchmark setup
that produced them; results from different setups should not be treated
as directly comparable without checking their methodology.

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
├── docs/                    # Documentation, reports, and demo runbook
├── images/                  # README screenshots and project images
│   ├── jct-python-brand.png
│   ├── terminal-command-center.png
│   ├── terminal-search-results.png
│   └── desktop-command-center.png
├── .github/workflows/       # Automated test workflow
├── pyproject.toml           # Package metadata and dependencies
└── uv.lock                  # uv dependency lockfile
```

The repository also retains `jct-zip-check/` and backup files as
historical development artifacts. They are not the installed package;
the active implementation is under `src/jct/`.

## Current limitations

-   **Python focus:** JCT currently searches Python source code; it is
    not a multi-language code-search system.
-   **Chunk context:** AST extraction focuses on functions, asynchronous
    functions, and classes. A retrieved chunk may rely on imports,
    globals, helper functions, or surrounding context that is not
    included in the result.
-   **Embedding model:** `all-MiniLM-L6-v2` is a general-purpose
    sentence-embedding model, not a model fine-tuned specifically for
    code retrieval.
-   **Similarity is not verification:** an embedding score is a ranking
    signal, not proof of functional equivalence, correctness, security,
    or suitability.
-   **Corpus and query dependence:** retrieval quality depends on the
    selected repository, query wording, decomposition strategy, and
    evaluation criteria.
-   **Generated output needs review:** optional Ollama-generated
    suggestions are not repository retrieval results and require
    independent review and testing.

## Research context

JCT is a senior comprehensive project investigating semantic behavioral
code retrieval for Python. It examines how syntax-aware source-code
decomposition and pretrained embeddings can be combined in a lightweight
repository-search workflow, and evaluates retrieval behavior against
selected alternative approaches.

The project's contribution is the implementation and empirical
investigation of this integration---not the invention of embeddings, AST
analysis, cosine similarity, or semantic code search.

## Release and reproducibility

For a reproducible project snapshot, use a versioned Git tag and retain
the corresponding commit. Before creating a release, follow the
[`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md).

The version in `pyproject.toml` identifies the package version. A Git
tag identifies the exact source revision demonstrated or submitted. Keep
the source revision, dependency lockfile, evaluation inputs, and
reported results together when documenting an experiment.

## License

A license has not been included yet in this repository snapshot.
