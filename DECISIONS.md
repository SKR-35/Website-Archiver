# Technical decisions

## D-001 — Python tooling

Use Python 3.12 as the development baseline, uv for environment and lockfile
management, Ruff for linting/formatting and pytest for behavior tests.
Use a src layout and Hatchling packaging for an installable CLI.
The upper dependency bounds avoid unreviewed major upgrades; uv.lock will pin
actual resolved versions on the user's machine.

## D-002 — Crawler and persistence

Use Scrapy rather than implementing HTTP scheduling and retry logic from scratch.
Use SQLite and filesystem storage rather than a separate database service.
Use argparse and Rich for CLI and progress display. Implementation is deferred.

## D-003 — Offline archive

Preserve original downloads and generate a separate offline tree. This enables
rebuilding without downloading again, at the cost of additional disk space.
Target level 2 navigation and static assets, not full dynamic application behavior.

## D-004 — Proposed crawl defaults

20 MB configurable file limit, conservative request pacing, same-site navigation,
robots.txt compliance and excluded media/archive types. Exact scope normalization,
CDN handling and crawl safeguards will be finalized in their implementation phases.

## D-005 — Archive storage paths

Use a SHA-256 URL digest and sanitized basename under raw/ to avoid URL path
collisions, traversal and Windows reserved filenames. SQLite stores relative
POSIX-style paths. URL normalization belongs to the crawler phase.
Publish files exclusively using a same-directory temporary file and hard link
(requires filesystem hard-link support, such as NTFS). Use one archive writer.
Database failures remove newly published files; crash reconciliation is deferred
until the recovery phase because filesystem and SQLite commits are not atomic.

## D-006 — Core crawl scope

Restrict requests to the seed's normalized host and port, including redirects.
Preserve query strings and remove fragments. Track scheduled URLs in memory and
SQLite; resume is deferred. External links and CDN assets are not registered yet.
Use a seed-derived archive directory and reject existing directories to protect
previous downloads. Enable robots.txt, request pacing and bounded retries.
Apply preliminary extension/MIME exclusions and a 20 MiB Scrapy download cap;
header-based early MIME rejection and configurable safeguards remain Phase 04 work.

## D-007 — Download safeguards

Expose request pacing, concurrency, retries, timeout, response size, URL budget
and optional depth via CLI. Default URL budget is 50,000 unique in-scope URLs,
including skipped URLs; reaching it rejects further discoveries and returns a
nonzero exit code. Depth includes asset links. Preserve query strings.
Reject known excluded MIME types and oversized declared lengths using Scrapy
HTTP download signals, count incoming bytes, and retain Scrapy's native size
limit and a final decoded-body check. Native downloader failures may be recorded
as failed rather than skipped. MIME checks depend on server metadata; no content
sniffing or external CDN traversal is implemented.

## D-008 — Live progress

Read committed SQLite metadata once per second on the Scrapy reactor thread.
Use Rich manual refresh to avoid cross-thread SQLite access. Pending includes
active requests; saved bytes exclude failed transfers and protocol overhead.
Avoid a misleading total-site progress percentage. Keep a plain logging mode
and avoid live rendering when output is redirected. Aggregate queries scan
metadata, which may add overhead for very large archives.

## D-009 — SQLite-backed resume

Reuse URL status as the durable queue rather than introducing a second queue.
Replay saved HTML to cover interruption between saving and link discovery.
Quarantine unregistered files instead of deleting them. Resume retries failed
URLs but preserves skipped statuses. Concurrent writers are unsupported.

## D-010 — Static offline export

Use lxml and tinycss2 for HTML and CSS parsing rather than regular expressions.
Keep raw bytes unchanged and generate a separate offline tree. Disable missing
links and active HTML scripts; offline output is not a security sandbox.
External CDN assets and responsive srcset are not supported in this baseline.

## D-011 — Integration verification

Use a loopback HTTP fixture and subprocess CLI to exercise the real downloader
without relying on external websites. Replay saved CSS as well as HTML on
resume because publication can precede resource discovery. CSS decoding uses
TinyCSS2's byte parser in both paths. Full browser and interruption checks
remain manual release gates.

## D-012 — Archive paths and external assets

Use digest-only filenames with MIME-aware extensions for new downloads and offline exports.
Existing raw paths remain unchanged. Allow referenced external assets, not external page
navigation; reject external responses outside supported asset MIME types. Prioritize asset 
discovery before navigation within each page.
