# JCT Desktop Command Center

JCT now includes an optional native desktop shell built with PySide6. The
existing `jct` terminal CLI and its `setup` / `search` commands remain intact.

## Launch

```powershell
uv sync --all-extras
uv run jct-desktop
```

The desktop app reuses the existing 10-second cobra startup frames, then opens
the graphical Command Center. Choose a Python project folder or ZIP archive,
wait for indexing to finish, and search using natural-language descriptions.
The AI Assistant calls JCT's managed local Ollama fallback.

## Notes

- CPU and memory readings come from `psutil` and are refreshed periodically.
- Ollama status checks JCT's private endpoint at `127.0.0.1:11435`.
- Semantic search, indexing, and AI fallback execute in background workers so
the interface remains responsive.
- The terminal entry point is unchanged: `uv run jct`, `uv run jct setup`,
  and `uv run jct search` continue to work.
