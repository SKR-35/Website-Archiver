import hashlib
import sqlite3
from contextlib import closing

import pytest

from website_archiver.database import discover_url, open_database, record_link
from website_archiver.storage import relative_path, save_file


def test_metadata_and_links(tmp_path):
    db = tmp_path / "archive.db"
    with closing(open_database(db)) as conn:
        source = discover_url(conn, "https://example.com/", 0)
        target = discover_url(conn, "https://example.com/image.png", 1)
        assert discover_url(conn, "https://example.com/", 2) == source
        record_link(conn, source, target, "image")
        record_link(conn, source, target, "image")
        path = save_file(conn, tmp_path, target, b"image", "image/png")
        assert (tmp_path / path).read_bytes() == b"image"
        with pytest.raises(FileExistsError):
            save_file(conn, tmp_path, target, b"other", "image/png")
    with closing(open_database(db)) as conn:
        assert conn.execute("SELECT count(*) FROM links").fetchone() == (1,)
        assert conn.execute(
            "SELECT local_path, size_bytes, sha256 FROM files"
        ).fetchone() == (path.as_posix(), 5, hashlib.sha256(b"image").hexdigest())
        assert conn.execute(
            "SELECT status FROM urls WHERE id = ?", (target,)
        ).fetchone() == ("downloaded",)
        with pytest.raises(sqlite3.IntegrityError):
            record_link(conn, source, 999, "image")


def test_safe_distinct_paths():
    first = relative_path("https://example.com/%2e%2e%2fCON?q=1", "text/html")
    second = relative_path("https://example.com/%2e%2e%2fCON?q=2", "text/html")
    assert first != second
    assert first.parts[0] == "raw"
    assert len(first.parts) == 3
    assert first.suffix == ".html"
    with pytest.raises(ValueError):
        relative_path("file:///etc/passwd", "text/html")


def test_database_failure_removes_published_file(tmp_path):
    with closing(open_database(tmp_path / "archive.db")) as conn:
        url = "https://example.com/"
        url_id = discover_url(conn, url, 0)
        conn.execute(
            "CREATE TRIGGER reject_file BEFORE INSERT ON files "
            "BEGIN SELECT RAISE(ABORT, 'test failure'); END"
        )
        with pytest.raises(sqlite3.IntegrityError):
            save_file(conn, tmp_path, url_id, b"data", "text/html")
        assert not (tmp_path / relative_path(url, "text/html")).exists()
        assert conn.execute("SELECT status FROM urls").fetchone() == ("pending",)
