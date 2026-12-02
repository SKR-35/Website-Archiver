from contextlib import closing

from scrapy.http import HtmlResponse

from website_archiver.database import open_database
from website_archiver.spider import ArchiveSpider, normalize_url


def test_normalization():
    assert normalize_url("HTTPS://Example.com:443/a#x") == "https://example.com/a"
    assert normalize_url("../b?q=1", "https://example.com/a/c") == (
        "https://example.com/b?q=1"
    )
    assert normalize_url("mailto:a@example.com") is None
    assert normalize_url("https://user@example.com") is None


def test_discovery_and_storage(tmp_path):
    with closing(open_database(tmp_path / "archive.db")) as conn:
        spider = ArchiveSpider("https://example.com/", conn, tmp_path)
        seed = next(spider.start_requests())
        response = HtmlResponse(
            seed.url,
            request=seed,
            headers={"Content-Type": "text/html"},
            body=b'<a href="/next">next</a><a href="/next#x">duplicate</a>'
            b'<img src="/image.png"><a href="/movie.mp4">video</a>'
            b'<a href="https://other.example/">external</a>',
        )
        requests = list(spider.parse(response))
        assert {r.url for r in requests} == {
            "https://example.com/next",
            "https://example.com/image.png",
        }
        counts = dict(conn.execute("SELECT status, count(*) FROM urls GROUP BY status"))
        assert counts == {
            "downloaded": 1,
            "pending": 2,
            "skipped": 1,
        }
        assert conn.execute("SELECT count(*) FROM links").fetchone()[0] == 3
        path = conn.execute("SELECT local_path FROM files").fetchone()[0]
        assert (tmp_path / path).read_bytes() == response.body


def test_redirect_stays_in_scope(tmp_path):
    with closing(open_database(tmp_path / "archive.db")) as conn:
        spider = ArchiveSpider("https://example.com/", conn, tmp_path)
        seed = next(spider.start_requests())
        response = HtmlResponse(
            seed.url,
            request=seed,
            status=302,
            headers={"Location": "https://other.example/"},
        )
        assert list(spider.parse(response)) == []
        assert conn.execute("SELECT count(*) FROM urls").fetchone()[0] == 1


def test_url_budget(tmp_path):
    with closing(open_database(tmp_path / "archive.db")) as conn:
        spider = ArchiveSpider("https://example.com/", conn, tmp_path, max_urls=1)
        next(spider.start_requests())
        assert spider.schedule("https://example.com/next", 1) is None
        assert spider.limit_reached
        assert conn.execute("SELECT count(*) FROM urls").fetchone()[0] == 1


def test_depth_budget(tmp_path):
    with closing(open_database(tmp_path / "archive.db")) as conn:
        spider = ArchiveSpider("https://example.com/", conn, tmp_path, max_depth=0)
        next(spider.start_requests())
        assert spider.schedule("https://example.com/next", 1) is None
        count = conn.execute(
            "SELECT count(*) FROM urls WHERE status='skipped'"
        ).fetchone()[0]
        assert count == 1


def test_resume_replays_saved_html(tmp_path):
    from website_archiver.storage import save_file

    with closing(open_database(tmp_path / "archive.db")) as conn:
        spider = ArchiveSpider("https://example.com/", conn, tmp_path)
        seed = next(spider.start_requests())
        save_file(
            conn,
            tmp_path,
            seed.meta["url_id"],
            b'<a href="/next">next</a>',
            "text/html",
        )
        resumed = ArchiveSpider("https://example.com/", conn, tmp_path, resume=True)
        assert [r.url for r in resumed.start_requests()] == ["https://example.com/next"]


def test_resume_replays_saved_css(tmp_path):
    from website_archiver.storage import save_file

    with closing(open_database(tmp_path / "archive.db")) as conn:
        seed = "https://example.com/style.css"
        spider = ArchiveSpider(seed, conn, tmp_path)
        request = next(spider.start_requests())
        save_file(
            conn,
            tmp_path,
            request.meta["url_id"],
            b"x {background:url(image.png)}",
            "text/css",
        )
        resumed = ArchiveSpider(seed, conn, tmp_path, resume=True)
        assert [r.url for r in resumed.start_requests()] == [
            "https://example.com/image.png"
        ]


def test_external_assets_not_external_pages(tmp_path):
    with closing(open_database(tmp_path / "archive.db")) as conn:
        spider = ArchiveSpider("https://example.com/", conn, tmp_path)
        seed = next(spider.start_requests())
        response = HtmlResponse(
            seed.url,
            request=seed,
            headers={"Content-Type": "text/html"},
            body=b'<img src="https://cdn.example/image.png">'
            b'<a href="https://cdn.example/page">external</a>',
        )
        requests = list(spider.parse(response))
        assert [r.url for r in requests] == ["https://cdn.example/image.png"]
        asset = requests[0]
        wrong = HtmlResponse(
            asset.url,
            request=asset,
            headers={"Content-Type": "text/html"},
            body=b'<a href="https://cdn.example/another">external</a>',
        )
        assert list(spider.parse(wrong)) == []
        assert conn.execute(
            "SELECT status FROM urls WHERE url=?", (asset.url,)
        ).fetchone() == ("skipped",)
