from contextlib import closing

from website_archiver.database import discover_url, open_database
from website_archiver.offline import build_offline, css_references
from website_archiver.storage import save_file


def test_css_references():
    assert css_references('@import "a.css"; x {background:url(b.png)}') == [
        "a.css",
        "b.png",
    ]


def test_offline_export(tmp_path):
    seed = "https://example.com/"
    body = b'<a href="/next">next</a><script>alert(1)</script>'
    with closing(open_database(tmp_path / "archive.db")) as conn:
        raw = save_file(conn, tmp_path, discover_url(conn, seed, 0), body, "text/html")
        save_file(
            conn,
            tmp_path,
            discover_url(conn, seed + "next", 1),
            b"<p>next</p>",
            "text/html",
        )
        entry = build_offline(conn, tmp_path, seed)
        assert entry.is_file()
        page = tmp_path / "offline" / raw.relative_to("raw")
        assert "<script" not in page.read_text(encoding="utf-8")
        assert 'href="../' in page.read_text(encoding="utf-8")
        assert (tmp_path / raw).read_bytes() == body
        assert build_offline(conn, tmp_path, seed) == entry


def test_legacy_long_filename_export(tmp_path):
    seed = "https://example.com/" + "long-title-" * 12
    with closing(open_database(tmp_path / "archive.db")) as conn:
        raw = save_file(
            conn, tmp_path, discover_url(conn, seed, 0), b"<p>ok</p>", "text/html"
        )
        legacy = raw.with_name("a" * 145 + ".html")
        (tmp_path / raw).rename(tmp_path / legacy)
        with conn:
            conn.execute(
                "UPDATE files SET local_path=?, filename=?",
                (legacy.as_posix(), legacy.name),
            )
        entry = build_offline(conn, tmp_path, seed)
        assert entry.is_file()
        assert (tmp_path / "offline" / raw.relative_to("raw")).is_file()
        assert (tmp_path / legacy).read_bytes() == b"<p>ok</p>"
