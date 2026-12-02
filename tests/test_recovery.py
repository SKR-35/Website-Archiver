from contextlib import closing

from website_archiver.database import discover_url, open_database
from website_archiver.recovery import recover
from website_archiver.storage import save_file


def test_recovery_preserves_completed_files(tmp_path):
    with closing(open_database(tmp_path / "archive.db")) as conn:
        first = discover_url(conn, "https://example.com/", 0)
        second = discover_url(conn, "https://example.com/a", 1)
        path = save_file(conn, tmp_path, first, b"hello", "text/html")
        with conn:
            conn.execute("UPDATE urls SET status='failed' WHERE id=?", (second,))
        orphan = tmp_path / "raw" / "orphan"
        orphan.write_bytes(b"partial")
        recover(conn, tmp_path)
        assert (tmp_path / path).read_bytes() == b"hello"
        assert not orphan.exists()
        assert len(list((tmp_path / "recovery").iterdir())) == 1
        assert dict(conn.execute("SELECT id, status FROM urls")) == {
            first: "downloaded",
            second: "pending",
        }


def test_missing_file_requeued(tmp_path):
    with closing(open_database(tmp_path / "archive.db")) as conn:
        url_id = discover_url(conn, "https://example.com/", 0)
        path = save_file(conn, tmp_path, url_id, b"hello", "text/html")
        (tmp_path / path).unlink()
        recover(conn, tmp_path)
        assert conn.execute("SELECT status FROM urls").fetchone() == ("pending",)
        assert conn.execute("SELECT count(*) FROM files").fetchone() == (0,)
