![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Scrapy](https://img.shields.io/badge/Crawler-Scrapy-60A839)
![Database](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)
[![CI](https://github.com/SKR-35/Website-Archiver/actions/workflows/ci.yml/badge.svg)](https://github.com/SKR-35/Website-Archiver/actions/workflows/ci.yml)

# Website Archiver

A general-purpose, resumable website crawler and local archiving tool. Discover reachable web pages and their referenced assets, preserve downloaded response bodies on disk, and index URLs, file metadata and link relationships in SQLite. An optional offline build rewrites HTML and CSS references for static browsing without a network connection.

Designed for authorized archival, research and reproducible local content analysis. No hosted database, browser automation or site-specific configuration is required.

## Table of contents

- [Features](#features)
- [Architecture](#architecture)
- [Getting started](#getting-started)
- [Collection commands](#collection-commands)
- [Crawl scope and safeguards](#crawl-scope-and-safeguards)
- [Live progress](#live-progress)
- [Resume and recovery](#resume-and-recovery)
- [Offline browsing](#offline-browsing)
- [Database model](#database-model)
- [SQL analytics examples](#sql-analytics-examples)
- [HTML inspection](#html-inspection)
- [Logging and error handling](#logging-and-error-handling)
- [Testing and development](#testing-and-development)
- [Privacy and security](#privacy-and-security)
- [Known limitations](#known-limitations)
- [License](#license)

## Features

| Capability | Description |
| --- | --- |
| Recursive crawling | Discover eligible links from an HTTP(S) seed URL |
| URL deduplication | Preserve query strings, remove fragments and avoid repeated successful downloads on resume |
| External assets | Retrieve referenced images, stylesheets, fonts and scripts from external hosts without crawling their pages |
| Download safeguards | Respect robots.txt, configurable delays, concurrency, retries, depth and size limits |
| Local persistence | SQLite metadata and original response bodies with SHA-256 content hashes |
| Link graph | Record source and target URL relationships |
| Live progress | Rich terminal dashboard with committed counts and saved bytes |
| Recovery | Resume pending and failed work, recover missing files and replay saved HTML/CSS |
| Offline browsing | Generate a separate static HTML/CSS tree without modifying raw files |
| Content analysis | Query metadata using SQL and parse archived HTML with standard Python tools |

## Architecture

```mermaid
flowchart TD
    A[Seed URL and CLI options] --> B[Scrapy crawler]
    B --> C[Scope and download safeguards]
    C --> D[HTTP responses]
    D --> E[HTML and CSS discovery]
    E --> B
    D --> F[File storage]
    F --> G[Raw files]
    F --> H[(SQLite)]
    E --> H
    H --> I[Rich dashboard]
    H --> J[Recovery]
    G --> J
    J --> B
    G --> K[Offline builder]
    H --> K
    K --> L[Offline HTML and assets]
    H --> M[SQL analysis]
    G --> N[Content analysis]
```

The crawler, filtering, storage, metadata, recovery and offline transformation are separated. SQLite provides persistent URL state; Scrapy handles HTTP scheduling. The offline builder uses saved files rather than downloading them again.

### Repository layout

```text
.
├── src/website_archiver/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py          # CLI and crawl orchestration
│   ├── spider.py       # URL discovery and response handling
│   ├── filters.py      # File and response filtering
│   ├── database.py     # SQLite schema and link metadata
│   ├── storage.py      # Raw files and content hashes
│   ├── dashboard.py    # Live progress
│   ├── recovery.py     # Resume and reconciliation
│   └── offline.py      # HTML/CSS transformation
├── tests/
├── archives/           # Generated local archives
├── pyproject.toml
├── uv.lock
├── REQUIREMENTS.md
├── DECISIONS.md
├── CHANGELOG.md
└── LICENSE
```

## Getting started

### Requirements

- Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).
- Internet access for crawling and sufficient local disk space.
- Permission to collect and retain the target content.

Runtime dependencies: Scrapy, Rich, lxml and tinycss2. SQLite is provided by Python. Development dependencies: pytest and Ruff. Windows PowerShell is used in the examples; other platforms have not been comprehensively verified.

### Installation

Clone or download the repository and run from its root:

```powershell
uv sync
uv run website-archiver --help
uv run website-archiver --version
```

Keep `uv.lock` under version control for reproducible dependency resolution.

## Collection commands

All URLs below are illustrative. Replace the seed with an authorized target.

### First crawl

```powershell
uv run website-archiver https://example.com/ --output archives/pilot --max-urls 100 --offline
```

Start with a small URL budget to inspect scope, server behavior and disk usage. A fresh crawl refuses to overwrite an existing archive with the same seed and output root.

### CLI reference

| Argument | Default | Meaning |
| --- | --- | --- |
| `url` | — | Absolute HTTP(S) seed URL |
| `--output` | `archives` | Parent directory for generated archives |
| `--max-file-size-mb` | `20` | Response size limit in MiB |
| `--concurrency` | `2` | Global and per-domain request concurrency |
| `--delay` | `1.0` | Configured request delay in seconds |
| `--timeout` | `30` | Download timeout in seconds |
| `--retries` | `2` | Retry limit for eligible failures |
| `--max-urls` | `50000` | Maximum discovered URL budget |
| `--max-depth` | Unset | Optional maximum depth; seed is depth zero |
| `--resume` | Off | Continue an existing archive |
| `--offline` | Off | Build offline output after crawling |
| `--offline-only` | Off | Rebuild offline output without crawling |
| `--no-dashboard` | Off | Use ordinary Scrapy logs |
| `--help`, `--version` | — | Show usage or installed version |

## Crawl scope and safeguards

Navigation follows eligible same-host links. Referenced external assets are eligible, but external HTML traversal is excluded. HTML and CSS references are discovered without executing JavaScript. Asset discovery receives priority over navigation within the available URL budget.

Common video, audio and archive formats are excluded using URL extensions and response MIME types. Content-Length and received-byte checks enforce download limits, including responses without a declared size. Incorrect server metadata can defeat type classification. Native downloader errors may be recorded as failures rather than skips.

The crawler respects robots.txt. Use conservative delays and concurrency, and stop if the server signals overload or rate limiting. The URL budget includes assets and skipped URLs; reaching it does not establish that the site has been fully archived. Depth limits also apply to asset links.

## Live progress

The dashboard refreshes approximately once per second using committed SQLite metadata.

| Metric | Interpretation |
| --- | --- |
| Discovered URLs | Registered URLs across all statuses |
| Pending | Queued or active URLs not yet finalized |
| Downloaded pages | Saved HTML/XHTML responses |
| Downloaded assets | Other saved responses |
| Skipped / Failed | Excluded or unsuccessful URLs |
| Saved data | Total registered file bytes |
| Average saved data rate | Saved bytes divided by elapsed session time |
| Elapsed | Current run duration |

The total number of reachable URLs is unknown before discovery. Pending zero means the known queue is exhausted, not that every page on the website has been collected. On resume the current rate calculation includes previously saved bytes and may overstate session throughput. Redirected output receives a final summary rather than a live display.

## Resume and recovery

Press Ctrl+C once and wait for shutdown. Continue with the same seed and output root, preserving the original settings unless deliberately changing the crawl budget:

```powershell
uv run website-archiver https://example.com/ --output archives/pilot --resume --max-urls 500 --offline
```

```mermaid
flowchart LR
    A[Existing archive] --> B[Reconcile files and metadata]
    B --> C[Replay saved HTML and CSS]
    C --> D[Schedule pending and failed URLs]
    D --> E[Continue crawl]
```

Completed files are retained. Missing or size-mismatched files are requeued; unregistered raw files are moved to `recovery/` for inspection. Saved HTML and CSS are parsed again to recover interrupted discovery. Failed URLs may be retried on later runs; skipped URLs are not automatically retried. Same-size corruption is not checked during recovery. Do not run concurrent processes against the same archive.

## Offline browsing

```powershell
uv run website-archiver https://example.com/ --output archives/pilot --offline-only
```

Open the printed `offline/index.html` entry and follow its link to the archived seed page. The offline builder rewrites available navigation, image and stylesheet references to local paths, including CSS URLs and imports. Unavailable references are disabled; scripts and embedded frames are removed. Raw files remain unchanged.

### Archive layout

```text
archives/pilot/
└── example.com_<seed-hash>/
    ├── archive.db
    ├── raw/            # Original saved response bodies
    ├── offline/        # Optional rewritten tree
    │   └── index.html  # Entry point
    └── recovery/       # Created when needed
```

The directory suffix identifies the normalized seed URL. New raw filenames use URL hashes and suitable extensions to reduce collisions and Windows path-length issues. Older archives may contain longer names. The database retains the original URL and relative local path. Offline generation uses additional disk space and should not run concurrently with crawling. Browse disconnected from the network; transformed HTML is not a security sandbox.

## Database model

Database: `archive.db` within each archive directory.

| Table | Grain / primary key | Purpose |
| --- | --- | --- |
| `urls` | `id` | Unique URL, depth, status, timestamps and error information |
| `files` | `url_id` | One saved file per URL, filename, relative path, MIME, size and SHA-256 |
| `links` | `source_url_id`, `target_url_id`, `link_type` | Observed directed link relationships |

```mermaid
erDiagram
    urls ||--o| files : stores
    urls ||--o{ links : source
    urls ||--o{ links : target
```

### URL state

| Status | Meaning |
| --- | --- |
| `pending` | Registered but not finalized |
| `downloaded` | File saved and metadata committed |
| `skipped` | Excluded by crawl policy or filters |
| `failed` | Request or processing failure |

Foreign keys are enabled on application connections. URL uniqueness and the composite link key prevent duplicate records. File paths are relative to the archive root; move the entire archive together. Content hashes describe saved bytes, while filename hashes identify URLs. Identical content at distinct URLs is not necessarily stored only once.

## SQL analytics examples

Open `archive.db` in a SQLite client. These queries are read-only.

### Crawl health

```sql
SELECT status, COUNT(*) AS urls
FROM urls
GROUP BY status;
```

### Image inventory and filename search

```sql
SELECT u.url, f.filename, f.local_path, f.mime_type, f.size_bytes
FROM files AS f
JOIN urls AS u ON u.id = f.url_id
WHERE f.mime_type LIKE 'image/%'
  AND u.url LIKE '%portrait%'
ORDER BY f.size_bytes DESC;
```

Remove the URL filter to list all saved images. Search the original URL rather than relying on hashed filenames.

### Pages referencing saved images

```sql
SELECT DISTINCT p.url AS page_url, i.url AS image_url, f.local_path
FROM links AS l
JOIN urls AS p ON p.id = l.source_url_id
JOIN urls AS i ON i.id = l.target_url_id
JOIN files AS f ON f.url_id = i.id
WHERE f.mime_type LIKE 'image/%';
```

This describes recorded direct references, which may originate in CSS as well as HTML. It does not reconstruct all browser-rendered relationships.

### Storage by MIME type

```sql
SELECT mime_type, COUNT(*) AS files,
       ROUND(SUM(size_bytes) / 1048576.0, 2) AS mib
FROM files
GROUP BY mime_type
ORDER BY mib DESC;
```

### Failed requests

```sql
SELECT url, http_status, error_message
FROM urls
WHERE status = 'failed'
ORDER BY processed_at DESC;
```

## HTML inspection

Raw HTML can be analyzed independently of the crawler. The following illustrative Python script searches image attributes for a keyword and prints the originating page and resolved image URL. It uses existing dependencies; it is not a built-in CLI search command.

```python
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urljoin

from lxml import etree, html

root = Path("archives/pilot/example.com_<seed-hash>")  # Replace with actual path
keyword = "portrait"
with closing(sqlite3.connect(root / "archive.db")) as conn:
    rows = conn.execute("""
        SELECT u.url, f.local_path
        FROM files f JOIN urls u ON u.id = f.url_id
        WHERE f.mime_type IN ('text/html', 'application/xhtml+xml')
    """)
    for page_url, path in rows:
        try:
            doc = html.document_fromstring((root / path).read_bytes())
        except (OSError, ValueError, etree.ParserError):
            continue
        bases = doc.xpath("//base/@href")
        base = urljoin(page_url, bases[0]) if bases else page_url
        for img in doc.xpath("//img"):
            src = img.get("src", "")
            alt = img.get("alt", "")
            if keyword.casefold() in f"{src} {alt}".casefold():
                print(page_url, urljoin(base, src), alt, sep=" | ")
```

Save as a local script and execute with `uv run python <script-name>.py`. Replace the archive path first. The example searches attributes, not visual image content; lazy-loaded images and responsive sources may require additional selectors. Browser developer tools also allow manual inspection of the offline DOM.

## Logging and error handling

Use `--no-dashboard` to see ordinary Scrapy INFO logs. The final summary reports URL counts and archive location. The crawl command returns a nonzero exit code for failed or pending URLs, an exhausted URL budget, no successful downloads or a non-finished crawl. A partial archive can still contain useful files. Offline-only generation is separate from crawl completeness.

| Symptom | Action |
| --- | --- |
| Robots.txt denial | Respect the exclusion; do not bypass it |
| HTTP 404 | Resource unavailable; inspect the recorded URL |
| HTTP 429 | Stop and respect server rate limits |
| Existing archive | Use `--resume` or choose a fresh output root |
| URL limit reached | Review scope and increase the budget only if appropriate |
| Missing offline images | Check file metadata, external asset availability and unsupported source attributes |
| Windows path error | Use a shorter output root; very deep paths may still exceed platform limits |
| MemoryUsage warning on Windows | Scrapy's optional memory extension is unavailable without a supported backend; this warning alone does not mean crawling failed |

## Testing and development

```powershell
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pytest -v
uv run pytest -v tests/test_integration.py
```

Tests cover CLI behavior, SQLite and storage, filtering, URL discovery, dashboard counts, recovery and offline transformation. Integration tests use a local HTTP fixture rather than depending on a public website. Manual browser and interruption tests complement automated coverage. Architectural decisions are recorded in `DECISIONS.md`; requirements are tracked in `REQUIREMENTS.md`.

Keep generated archives, databases, logs and delivery ZIPs out of version control. Add regression tests for changes in crawl semantics or storage behavior.

## Privacy and security

- Archive only content you are authorized to collect and retain. Respect site terms, robots.txt, copyright and applicable privacy law.
- Treat archived HTML, CSS and assets as untrusted. Do not execute downloaded scripts or open arbitrary executable files.
- Local archives are not encrypted by the application. Protect them with appropriate filesystem permissions and retention practices.
- Review URLs, query strings, metadata and archives before sharing; they may contain sensitive information.
- Do not use the tool as a substitute for a security sandbox or an access-control mechanism.

## Known limitations

- Only discovered, permitted and successfully retrieved resources can be archived; this is not a guaranteed complete website backup.
- JavaScript rendering, authenticated workflows and dynamic offline functionality are not supported.
- Responsive `srcset` and some lazy-loading patterns are not supported.
- The offline tree may differ visually from the original site and requires additional disk space.
- Resume checks file presence and size, not full hash integrity; abrupt power-loss durability is not comprehensively verified.
- Simultaneous writers to one archive are unsupported. Storage publication uses filesystem hard links, requiring a compatible filesystem.
- Long output roots can still cause platform path errors.
- Dashboard rendering on some Windows terminals may leave repeated frames; resume throughput currently includes previous saved bytes.
- Metadata queries and HTML parsing are available through SQLite and Python; full-text indexing, image similarity search and a dedicated search UI are not implemented.

## License

Distributed under the [Apache License 2.0](LICENSE). The license covers this project's code; it does not grant rights to third-party websites, trademarks or archived content.
