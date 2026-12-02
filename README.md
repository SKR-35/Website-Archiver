# Website Archiver

A generic website archiver under development. Phase 04 adds configurable download safeguards.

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
20 MiB response limit by default. External assets, CSS URL discovery,
resume, live progress and offline rewriting are not implemented yet.

## Download safeguards

```powershell
uv run website-archiver https://example.com/ --max-file-size-mb 20 --concurrency 2 --delay 1 --timeout 30 --retries 2 --max-urls 50000
```

`--max-depth` optionally limits link depth (seed depth is zero, assets count
as links). The URL budget includes skipped URLs; exceeding it produces a
nonzero exit code and an incomplete archive. Known media/archive MIME types
and oversized responses are rejected; incorrectly labeled files may evade
MIME checks. Native downloader errors may appear as failed rather than skipped.
