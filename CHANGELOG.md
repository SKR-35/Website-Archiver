# Changelog

## 0.1.0 — Unreleased

- Add project scaffold, initial requirements and technical decisions.
- Add CLI help/version entry point and initial CLI tests.
- Add SQLite URL, file and link metadata and raw response storage.
- Remove target-specific reference from requirements.
- Add recursive same-host crawling, raw response storage and URL relationships.
- Add crawl CLI and final status counts with preliminary download safeguards.
- Add configurable download safeguards, early MIME rejection and URL/depth budgets.

- Add live terminal progress and optional plain logging mode.

### Phase 06

- Add explicit resume, pending/failed URL recovery and saved HTML replay.
- Quarantine unregistered files and requeue missing or size-mismatched files.

### Phase 07

- Add CSS resource discovery and separate static offline export.
- Add offline generation and regeneration CLI options.

### Phase 08

- Replay saved CSS during resume and share byte-aware CSS decoding.
- Add a local HTTP integration test for crawling, resume and offline export.

## Pilot fixes

- Shorten new storage and offline paths, including exports of legacy archives.
- Allow referenced external assets while excluding external page traversal.
