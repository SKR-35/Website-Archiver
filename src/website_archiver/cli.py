"""Command-line entry point."""

import argparse
import hashlib
import math
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit


def nonnegative(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("Expected a nonnegative integer")
    return number


def positive(value: str) -> int:
    number = nonnegative(value)
    if number == 0:
        raise argparse.ArgumentTypeError("Expected a positive integer")
    return number


def delay_seconds(value: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("Expected a finite nonnegative delay")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generic website archiver")
    parser.add_argument(
        "--version", action="version", version=version("website-archiver")
    )
    parser.add_argument("url", nargs="?")
    parser.add_argument("--output", type=Path, default=Path("archives"))
    parser.add_argument("--max-file-size-mb", type=positive, default=20)
    parser.add_argument("--concurrency", type=positive, default=2)
    parser.add_argument("--delay", type=delay_seconds, default=1.0)
    parser.add_argument("--timeout", type=positive, default=30)
    parser.add_argument("--retries", type=nonnegative, default=2)
    parser.add_argument("--max-urls", type=positive, default=50_000)
    parser.add_argument("--max-depth", type=nonnegative)
    parser.add_argument("--no-dashboard", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--offline-only", action="store_true")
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
    if args.offline_only:
        from website_archiver.offline import build_offline

        if not (root / "archive.db").is_file():
            parser.error(f"Archive not found: {root}")
        with closing(open_database(root / "archive.db")) as conn:
            print(f"Offline entry: {build_offline(conn, root, seed)}")
        return 0
    if args.resume:
        if not (root / "archive.db").is_file():
            parser.error(f"Archive not found: {root}")
    else:
        try:
            root.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            parser.error(f"Archive already exists: {root}; use --resume")
    with closing(open_database(root / "archive.db")) as conn:
        if args.resume:
            from website_archiver.recovery import recover

            recover(conn, root)
        max_bytes = args.max_file_size_mb * 1024 * 1024
        process = CrawlerProcess(
            {
                "LOG_LEVEL": "INFO" if args.no_dashboard else "WARNING",
                "DOWNLOAD_DELAY": args.delay,
                "CONCURRENT_REQUESTS": args.concurrency,
                "CONCURRENT_REQUESTS_PER_DOMAIN": args.concurrency,
                "DOWNLOAD_TIMEOUT": args.timeout,
                "RETRY_TIMES": args.retries,
                "DOWNLOAD_MAXSIZE": max_bytes,
            }
        )
        crawler = process.create_crawler(ArchiveSpider)
        process.crawl(
            crawler,
            seed=seed,
            conn=conn,
            root=root,
            max_urls=args.max_urls,
            max_depth=args.max_depth,
            max_bytes=max_bytes,
            resume=args.resume,
        )
        if args.no_dashboard:
            process.start()
        else:
            from website_archiver.dashboard import run_with_dashboard

            run_with_dashboard(process, conn)
        if args.offline:
            from website_archiver.offline import build_offline

            print(f"Offline entry: {build_offline(conn, root, seed)}")
        counts = dict(conn.execute("SELECT status, count(*) FROM urls GROUP BY status"))
        print(f"Archive: {root}")
        print(f"URL counts: {counts}")
        if crawler.spider.limit_reached:
            print("URL limit reached; archive may be incomplete.")
        return int(
            bool(
                crawler.spider.limit_reached
                or counts.get("failed")
                or counts.get("pending")
                or not counts.get("downloaded")
                or crawler.stats.get_value("finish_reason") != "finished"
            )
        )
