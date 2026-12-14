# JCT Borderless Command Center Preview

This preview updates the Rich terminal dashboard to use an open, icon-led layout instead of nested bordered panels. It retains the existing cobra startup animation asset and startup playback routine.

## Visual updates

- Borderless brand and subsystem header
- Open semantic-search workspace with Unicode feature glyphs
- Three-column workspace overview for projects, intelligence, and AI/monitoring
- Compact recent-activity and live-system summaries
- CPU and memory usage bars based on the existing real system metric readers
- Existing keyboard-driven CLI workflows remain in place

## Validation

- `python -m compileall -q src/jct` — passed
- `python -m pytest -q tests/test_terminal.py` — 21 passed
- Full-suite collection in the build environment was blocked because `colorama` is not installed in that environment. Run `uv sync --all-extras` and `uv run pytest` on Windows to validate the full package.
