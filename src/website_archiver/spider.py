"""Recursive, same-host crawling with persistent metadata."""

from urllib.parse import urljoin, urlsplit, urlunsplit

import scrapy
from scrapy import signals
from scrapy.exceptions import StopDownload
from scrapy.http import HtmlResponse

from website_archiver.database import discover_url, record_link
from website_archiver.filters import excluded_mime, header_rejection
from website_archiver.offline import css_references, decode_css
from website_archiver.storage import save_file

EXCLUDED = (
    ".mp4",
    ".webm",
    ".avi",
    ".mkv",
    ".mov",
    ".mp3",
    ".wav",
    ".zip",
    ".rar",
    ".7z",
    ".exe",
    ".gz",
    ".tar",
    ".ogg",
    ".m4a",
    ".flac",
    ".m3u8",
    ".mpd",
    ".ts",
    ".msi",
)


def normalize_url(value, base=""):
    try:
        parts = urlsplit(urljoin(base, value))
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
        ):
            return None
        port = parts.port
        host = parts.hostname.encode("idna").decode("ascii").lower()
        if ":" in host:
            host = f"[{host}]"
        if port is not None and (parts.scheme, port) not in {
            ("http", 80),
            ("https", 443),
        }:
            host += f":{port}"
        return urlunsplit((parts.scheme, host, parts.path or "/", parts.query, ""))
    except (ValueError, UnicodeError):
        return None


class ArchiveSpider(scrapy.Spider):
    name = "archive"
    custom_settings = {
        "ROBOTSTXT_OBEY": True,
        "REDIRECT_ENABLED": False,
        "METAREFRESH_ENABLED": False,
        "COOKIES_ENABLED": False,
        "TELNETCONSOLE_ENABLED": False,
        "USER_AGENT": "WebsiteArchiver/0.1",
        "HTTPERROR_ALLOW_ALL": True,
    }

    def __init__(
        self,
        seed,
        conn,
        root,
        *args,
        resume=False,
        max_urls=50_000,
        max_depth=None,
        max_bytes=20 * 1024 * 1024,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.seed = normalize_url(seed)
        self.host = urlsplit(self.seed).netloc
        self.conn = conn
        self.root = root
        self.seen = set()
        self.resume = resume
        self.known = {row[0] for row in conn.execute("SELECT url FROM urls")}
        self.max_urls = max_urls
        self.max_depth = max_depth
        self.max_bytes = max_bytes
        self.limit_reached = False

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        spider = super().from_crawler(crawler, *args, **kwargs)
        crawler.signals.connect(
            spider.headers_received, signal=signals.headers_received
        )
        crawler.signals.connect(spider.bytes_received, signal=signals.bytes_received)
        return spider

    def headers_received(self, headers, body_length, request, spider):
        if "url_id" not in request.meta:
            return
        request.meta["archive_bytes"] = 0
        reason = header_rejection(headers, self.max_bytes)
        if reason:
            request.meta["archive_skip"] = reason
            raise StopDownload(fail=True)

    def bytes_received(self, data, request, spider):
        if "url_id" not in request.meta:
            return
        request.meta["archive_bytes"] = request.meta.get("archive_bytes", 0) + len(data)
        if request.meta["archive_bytes"] > self.max_bytes:
            request.meta["archive_skip"] = "Response exceeds size limit"
            raise StopDownload(fail=True)

    def mark(self, url_id, status, message=None, http_status=None):
        with self.conn:
            self.conn.execute(
                "UPDATE urls SET status=?, error_message=?, http_status=?, "
                "processed_at=CURRENT_TIMESTAMP WHERE id=?",
                (status, message, http_status, url_id),
            )

    def schedule(self, url, depth, source=None, kind="navigation"):
        if not url or (urlsplit(url).netloc != self.host and kind != "asset"):
            return None
        url = scrapy.Request(url).url
        if url not in self.known and len(self.known) >= self.max_urls:
            self.limit_reached = True
            return None
        url_id = discover_url(self.conn, url, depth)
        self.known.add(url)
        if source is not None:
            record_link(self.conn, source, url_id, kind)
        if url in self.seen:
            return None
        self.seen.add(url)
        status = self.conn.execute(
            "SELECT status FROM urls WHERE id=?", (url_id,)
        ).fetchone()[0]
        if status != "pending":
            return None
        if self.max_depth is not None and depth > self.max_depth:
            self.mark(url_id, "skipped", "Depth limit")
            return None
        if urlsplit(url).path.lower().endswith(EXCLUDED):
            self.mark(url_id, "skipped", "Excluded extension")
            return None
        return scrapy.Request(
            url,
            callback=self.parse,
            errback=self.failed,
            dont_filter=True,
            meta={
                "url_id": url_id,
                "archive_depth": depth,
                "archive_asset": kind == "asset",
                "download_maxsize": self.max_bytes,
            },
        )

    def start_requests(self):
        if self.resume:
            rows = self.conn.execute(
                "SELECT url, depth FROM urls WHERE status='pending' ORDER BY id"
            ).fetchall()
            for url, depth in rows:
                kind = "asset" if urlsplit(url).netloc != self.host else "navigation"
                request = self.schedule(url, depth, kind=kind)
                if request is not None:
                    yield request
            # Replay saved HTML and CSS after interrupted link discovery.
            rows = self.conn.execute(
                "SELECT u.id, u.url, u.depth, f.local_path, f.mime_type FROM urls u "
                "JOIN files f ON f.url_id=u.id WHERE f.mime_type IN "
                "('text/html', 'application/xhtml+xml', 'text/css')"
            ).fetchall()
            for url_id, url, depth, path, mime in rows:
                body = (self.root / path).read_bytes()
                if mime == "text/css":
                    yield from self.discover_css(decode_css(body), url, url_id, depth)
                else:
                    response = HtmlResponse(url, body=body)
                    yield from self.discover_links(response, url_id, depth)
        request = self.schedule(self.seed, 0)
        if request is not None:
            yield request

    async def start(self):
        for request in self.start_requests():
            yield request

    def failed(self, failure):
        meta = failure.request.meta
        reason = meta.get("archive_skip")
        self.mark(
            meta["url_id"],
            "skipped" if reason else "failed",
            reason or str(failure.value),
        )

    def parse(self, response):
        url_id = response.meta["url_id"]
        depth = response.meta["archive_depth"]
        if 300 <= response.status < 400:
            location = response.headers.get("Location", b"").decode("latin-1")
            target = normalize_url(location, response.url) if location else None
            external_asset = response.meta.get("archive_asset", False)
            request = self.schedule(
                target, depth, url_id, "asset" if external_asset else "redirect"
            )
            if external_asset and target:
                row = self.conn.execute(
                    "SELECT id FROM urls WHERE url=?", (scrapy.Request(target).url,)
                ).fetchone()
                if row is not None:
                    record_link(self.conn, url_id, row[0], "redirect")
            self.mark(url_id, "skipped", "Redirect", response.status)
            if request is not None:
                yield request
            return
        if not 200 <= response.status < 300:
            self.mark(url_id, "failed", "HTTP error", response.status)
            return
        mime = (
            response.headers.get("Content-Type", b"application/octet-stream")
            .decode("latin-1")
            .split(";")[0]
            .strip()
            .lower()
        )
        if urlsplit(response.url).netloc != self.host and not (
            mime.startswith(("image/", "font/"))
            or mime
            in {
                "text/css",
                "application/javascript",
                "text/javascript",
                "application/font-woff",
                "application/vnd.ms-fontobject",
                "application/x-font-ttf",
                "application/x-font-opentype",
            }
        ):
            self.mark(url_id, "skipped", "External non-asset MIME", response.status)
            return
        if excluded_mime(mime.encode("latin-1")):
            self.mark(url_id, "skipped", "Excluded MIME type", response.status)
            return
        if len(response.body) > self.max_bytes:
            self.mark(url_id, "skipped", "Response exceeds size limit", response.status)
            return
        try:
            save_file(
                self.conn, self.root, url_id, response.body, mime, response.status
            )
        except Exception as exc:
            self.mark(url_id, "failed", str(exc), response.status)
            self.logger.exception("Storage failure")
            return
        if mime == "text/css":
            yield from self.discover_css(
                decode_css(response.body), response.url, url_id, depth
            )
        if mime not in {"text/html", "application/xhtml+xml"}:
            return
        yield from self.discover_links(response, url_id, depth)

    def discover_links(self, response, url_id, depth):
        if not isinstance(response, HtmlResponse):
            response = HtmlResponse(
                response.url, body=response.body, headers=response.headers
            )
        base = urljoin(response.url, response.css("base::attr(href)").get() or "")
        for text in response.css("style::text").getall():
            yield from self.discover_css(text, base, url_id, depth)
        for text in response.css("[style]::attr(style)").getall():
            yield from self.discover_css("x{" + text + "}", base, url_id, depth)
        selectors = [
            ("a::attr(href), area::attr(href)", "navigation"),
            (
                "img::attr(src), script::attr(src), "
                'link[rel="stylesheet"]::attr(href), link[rel="icon"]::attr(href), '
                "source::attr(src)",
                "asset",
            ),
        ]
        for selector, kind in reversed(selectors):
            for value in response.css(selector).getall():
                request = self.schedule(
                    normalize_url(value, base), depth + 1, url_id, kind
                )
                if request is not None:
                    yield request

    def discover_css(self, text, base, url_id, depth):
        for value in css_references(text):
            request = self.schedule(
                normalize_url(value, base), depth + 1, url_id, "asset"
            )
            if request is not None:
                yield request
