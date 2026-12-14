# JCT Live Command Center Preview

This preview upgrades the interactive terminal dashboard while preserving the
existing Python semantic-search, indexing, and managed Ollama workflows.

## Dashboard

- Three subsystem indicators for search, embeddings, and Ollama.
- Natural-language search prompt treatment.
- Main-menu, feature, live-system, and activity panels.
- Project, index, and search-mode footer.

## Live monitor

Choose `6` from the interactive main menu to open the live system monitor. It
refreshes once per second while open. CPU and memory values are measured from
Windows system APIs or Linux `/proc` data using only the Python standard library.
The monitor checks the JCT-managed Ollama endpoint at `127.0.0.1:11435`; it does
not launch the runtime just to display a status indicator.

## Preserved behavior

- Existing 10-second silent cobra launch animation and bundled animation asset.
- Existing `jct setup` and `jct search` commands.
- Existing semantic retrieval and Ollama fallback code paths.

## Verification

The terminal test module passes in the build environment. Python compilation
passes. The complete test suite could not be run in this environment because
`colorama` is not installed and package-index access was unavailable. Run the
full suite on Windows with `uv run pytest` after `uv sync --all-extras`.
