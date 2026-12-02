# Requirements

Status: initial working baseline; proposed defaults are subject to review.

| ID | Requirement | Acceptance criterion | Phase |
|---|---|---|---|
| FR-01 | Installable Python CLI using uv | Help and version commands work; Ruff and pytest run | 01 |
| FR-02 | Store downloaded files and metadata in SQLite | URL, filename, relative path, MIME, size and hash identify each saved file | 02 |
| FR-03 | Track discovered link relationships | Query source and target URLs, including asset references | 02–03 |
| FR-04 | Generic recursive crawling from a seed URL | Discover and process eligible same-site links without duplicate URL downloads | 03 |
| FR-05 | Exclude videos, audio, archives and oversized files | Skip excluded types and enforce configurable size limit even without Content-Length | 04 |
| FR-06 | Respect crawl boundaries and server load | Respect robots.txt, bounded retries, delays and configurable crawl safeguards | 03–04 |
| FR-07 | Live CLI progress | Show downloaded pages/assets, discovered, pending, skipped, failed, bytes and elapsed time | 05 |
| FR-08 | Resume interrupted runs | Preserve pending work and completed downloads across restart | 06 |
| FR-09 | Level 2 offline browsing | Preserve raw files and rewrite available HTML/CSS resource and navigation links into a separate offline tree | 07 |

## Scope and limitations

One-shot crawl, not a scheduled service. The seed URL is supplied at runtime.
Only reachable, permitted URLs are in scope; completeness cannot be guaranteed.
Pending counts refer to discovered URLs, not the unknown total site size.
Offline browsing does not guarantee dynamic JavaScript functionality.
External page traversal is excluded; referenced external assets are eligible under the same crawl safeguards.
