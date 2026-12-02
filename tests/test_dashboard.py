from contextlib import closing

from rich.console import Console

from website_archiver.dashboard import Snapshot, render, snapshot
from website_archiver.database import discover_url, open_database
from website_archiver.storage import save_file


def test_empty_snapshot(tmp_path):
    with closing(open_database(tmp_path / "archive.db")) as conn:
        assert snapshot(conn) == Snapshot(0, 0, 0, 0, 0, 0, 0)


def test_snapshot_counts(tmp_path):
    with closing(open_database(tmp_path / "archive.db")) as conn:
        for name, mime in (("page", "text/html"), ("image", "image/png")):
            url_id = discover_url(conn, f"https://example.com/{name}", 0)
            save_file(conn, tmp_path, url_id, b"abc", mime, 200)
        for status in ("pending", "skipped", "failed"):
            url_id = discover_url(conn, f"https://example.com/{status}", 0)
            with conn:
                conn.execute("UPDATE urls SET status=? WHERE id=?", (status, url_id))
        assert snapshot(conn) == Snapshot(5, 1, 1, 1, 1, 1, 6)


def test_render(capsys):
    Console(width=100).print(render(Snapshot(5, 1, 1, 1, 1, 1, 6), 0))
    output = capsys.readouterr().out
    assert "Downloaded pages" in output
    assert "Pending (queued or active)" in output
