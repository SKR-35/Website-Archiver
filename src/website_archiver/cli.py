"""Command-line entry point."""

import argparse
import hashlib
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generic website archiver")
    parser.add_argument(
        "--version", action="version", version=version("website-archiver")
    )
    parser.add_argument("url", nargs="?")
    parser.add_argument("--output", type=Path, default=Path("archives"))
    args = parser.parse_args(argv)
    if not args.url:
        parser.print_help()
        return 0

    from scrapy.crawler import CrawlerProcess

    from website_archiver.database import open_database
    from website_archiver.spider import ArchiveSpider, normalize_url

    seed = normalize_url(args.url)
    if seed is None:
        parser.error("Expected an absolute HTTP(S) URL without credentials")
    host = urlsplit(seed).hostname.replace(":", "_")
    digest = hashlib.sha256(seed.encode()).hexdigest()[:12]
    root = args.output / f"{host}_{digest}"
    try:
        root.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error(f"Archive already exists: {root}; resume is not implemented yet")
    with closing(open_database(root / "archive.db")) as conn:
        process = CrawlerProcess({"LOG_LEVEL": "INFO"})
        crawler = process.create_crawler(ArchiveSpider)
        process.crawl(crawler, seed=seed, conn=conn, root=root)
        process.start()
        counts = dict(conn.execute("SELECT status, count(*) FROM urls GROUP BY status"))
        print(f"Archive: {root}")
        print(f"URL counts: {counts}")
        return int(
            bool(
                counts.get("failed")
                or counts.get("pending")
                or not counts.get("downloaded")
                or crawler.stats.get_value("finish_reason") != "finished"
            )
        )
