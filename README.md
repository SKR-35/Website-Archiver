# Website Archiver

A generic website archiver under development. Phase 02 adds SQLite metadata and raw file storage APIs to the
CLI scaffold. No crawling is implemented yet.

## Setup (PowerShell)

```powershell
uv sync
uv run website-archiver --help
uv run website-archiver --version
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Commit the generated `uv.lock` to preserve dependency resolution.
See REQUIREMENTS.md and DECISIONS.md for the planned scope.
