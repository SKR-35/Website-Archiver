# Website Archiver

A generic website archiver under development. Phase 03 adds recursive same-host crawling and raw file storage.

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

## Crawl

```powershell
uv run website-archiver https://example.com/ --output archives
```

Use a fresh output directory for each run. Archives contain `archive.db` and
`raw/`. The crawler respects robots.txt, follows same-host links, and reports
final URL counts. It excludes common media/archive extensions and applies a
20 MiB response limit. External assets, CSS URL discovery, advanced filtering,
resume, live progress and offline rewriting are not implemented yet.
