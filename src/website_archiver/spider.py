"""Recursive, same-host crawling with persistent metadata."""

from urllib.parse import urljoin, urlsplit, urlunsplit

import scrapy
from scrapy.http import HtmlResponse

from website_archiver.database import discover_url, record_link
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
        "DOWNLOAD_DELAY": 1,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 2,
        "RETRY_TIMES": 2,
        "DOWNLOAD_TIMEOUT": 30,
        "DOWNLOAD_MAXSIZE": 20 * 1024 * 1024,
        "REDIRECT_ENABLED": False,
        "METAREFRESH_ENABLED": False,
        "COOKIES_ENABLED": False,
        "TELNETCONSOLE_ENABLED": False,
        "USER_AGENT": "WebsiteArchiver/0.1",
        "HTTPERROR_ALLOW_ALL": True,
    }

    def __init__(self, seed, conn, root, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.seed = normalize_url(seed)
        self.host = urlsplit(self.seed).netloc
        self.conn = conn
        self.root = root
        self.seen = set()

    def mark(self, url_id, status, message=None, http_status=None):
        with self.conn:
            self.conn.execute(
                "UPDATE urls SET status=?, error_message=?, http_status=?, "
                "processed_at=CURRENT_TIMESTAMP WHERE id=?",
                (status, message, http_status, url_id),
            )

    def schedule(self, url, depth, source=None, kind="navigation"):
        if not url or urlsplit(url).netloc != self.host:
            return None
        url = scrapy.Request(url).url
        url_id = discover_url(self.conn, url, depth)
        if source is not None:
            record_link(self.conn, source, url_id, kind)
        if url in self.seen:
            return None
        self.seen.add(url)
        if urlsplit(url).path.lower().endswith(EXCLUDED):
            self.mark(url_id, "skipped", "Excluded extension")
            return None
        return scrapy.Request(
            url,
            callback=self.parse,
            errback=self.failed,
            dont_filter=True,
            meta={"url_id": url_id, "archive_depth": depth},
        )

    def start_requests(self):
        request = self.schedule(self.seed, 0)
        if request is not None:
            yield request

    async def start(self):
        for request in self.start_requests():
            yield request

    def failed(self, failure):
        self.mark(failure.request.meta["url_id"], "failed", str(failure.value))

    def parse(self, response):
        url_id = response.meta["url_id"]
        depth = response.meta["archive_depth"]
        if 300 <= response.status < 400:
            location = response.headers.get("Location", b"").decode("latin-1")
            target = normalize_url(location, response.url) if location else None
            self.mark(url_id, "skipped", "Redirect", response.status)
            request = self.schedule(target, depth, url_id, "redirect")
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
        if mime.startswith(("video/", "audio/")) or mime in {
            "application/zip",
            "application/x-rar-compressed",
            "application/x-7z-compressed",
        }:
            self.mark(url_id, "skipped", "Excluded MIME type", response.status)
            return
        try:
            save_file(
                self.conn, self.root, url_id, response.body, mime, response.status
            )
        except Exception as exc:
            self.mark(url_id, "failed", str(exc), response.status)
            self.logger.exception("Storage failure")
            return
        if mime not in {"text/html", "application/xhtml+xml"}:
            return
        if not isinstance(response, HtmlResponse):
            response = HtmlResponse(
                response.url, body=response.body, headers=response.headers
            )
        base = urljoin(response.url, response.css("base::attr(href)").get() or "")
        selectors = [
            ("a::attr(href), area::attr(href)", "navigation"),
            (
                "img::attr(src), script::attr(src), "
                "link::attr(href), source::attr(src)",
                "asset",
            ),
        ]
        for selector, kind in selectors:
            for value in response.css(selector).getall():
                request = self.schedule(
                    normalize_url(value, base), depth + 1, url_id, kind
                )
                if request is not None:
                    yield request
