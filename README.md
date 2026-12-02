# Website Archiver

A generic website archiver under development. Supports static offline browsing.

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
20 MiB response limit by default. Referenced external images, CSS, fonts and scripts are eligible; external page traversal is excluded.

## Download safeguards

```powershell
uv run website-archiver https://example.com/ --max-file-size-mb 20 --concurrency 2 --delay 1 --timeout 30 --retries 2 --max-urls 50000
```

`--max-depth` optionally limits link depth (seed depth is zero, assets count
as links). The URL budget includes skipped URLs; exceeding it produces a
nonzero exit code and an incomplete archive. Known media/archive MIME types
and oversized responses are rejected; incorrectly labeled files may evade
MIME checks. Native downloader errors may appear as failed rather than skipped.

## Live progress

The terminal dashboard refreshes once per second and reports committed archive
counts, saved bytes, average saved-data rate and elapsed time. Pending includes
queued and active URLs. The total site size is unknown. Use `--no-dashboard`
for ordinary Scrapy INFO logs; redirected output receives a final summary only.

## Resume

Stop with Ctrl+C once and wait for shutdown. Restart with the same seed and
output directory, adding `--resume` and the original crawl limits.

```powershell
uv run website-archiver https://example.com/ --resume
```

Pending and failed URLs are retried; saved HTML and CSS are replayed locally to recover
interrupted link discovery. Missing or size-mismatched files are requeued;
unregistered raw files are moved to `recovery/` for inspection. Do not run
multiple processes against the same archive. Same-size corruption is not checked.
Previously skipped URLs are not retried automatically.

## Offline browsing

```powershell
uv run website-archiver https://example.com/ --offline
uv run website-archiver https://example.com/ --offline-only
```

Open the printed `offline/index.html` entry. Raw files remain unchanged.
The offline tree is regenerated from saved files; missing links are disabled.
Scripts and embedded frames are removed. CSS URLs and imports are discovered
and rewritten. Dynamic functionality and responsive srcset are not supported. Browse disconnected from the network; the output
is not a security sandbox. Do not regenerate during a crawl.

## Integration verification

`uv run pytest -v tests/test_integration.py` runs a local HTTP fixture and
checks crawling, filtering, deduplication, offline links and resume without
external network access. Browser rendering and Ctrl+C recovery still require
manual verification before release.
