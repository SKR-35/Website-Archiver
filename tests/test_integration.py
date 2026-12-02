"""Exercise the installed CLI against a deterministic local website."""

import sqlite3
import subprocess
import sys
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from lxml import html


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.visits.append(self.path)
        pages = {
            "/robots.txt": ("text/plain", b"User-agent: *\nDisallow: /blocked\n"),
            "/": (
                "text/html",
                b'<a href="/next">next</a><a href="/next#x">duplicate</a>'
                b'<link rel="stylesheet" href="/style.css">'
                b'<a href="/movie.mp4">movie</a>',
            ),
            "/next": ("text/html", b"<p>next</p>"),
            "/style.css": ("text/css", b"x {background:url(/image.png)}"),
            "/image.png": ("image/png", b"fixture"),
        }
        if self.path not in pages:
            self.send_error(404)
            return
        mime, body = pages[self.path]
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_local_crawl_resume_and_offline(tmp_path):
    with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
        server.visits = []
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            seed = f"http://127.0.0.1:{server.server_port}/"
            command = [
                sys.executable,
                "-m",
                "website_archiver",
                seed,
                "--output",
                str(tmp_path),
                "--delay",
                "0",
                "--no-dashboard",
            ]

            def run(*args):
                result = subprocess.run(
                    [*command, *args], capture_output=True, text=True, timeout=60
                )
                assert result.returncode == 0, result.stdout + result.stderr

            run("--offline")
            root = next(tmp_path.iterdir())
            with closing(sqlite3.connect(root / "archive.db")) as conn:
                counts = dict(
                    conn.execute("SELECT status, count(*) FROM urls GROUP BY status")
                )
                assert counts == {"downloaded": 4, "skipped": 1}
                raw = conn.execute(
                    "SELECT local_path FROM files JOIN urls ON urls.id=files.url_id "
                    "WHERE url=?",
                    (seed,),
                ).fetchone()[0]
            page = root / "offline" / raw.removeprefix("raw/")
            document = html.parse(str(page))
            link = document.xpath("//a/@href")[0]
            assert (page.parent / link).is_file()
            assert server.visits.count("/next") == 1
            assert "/movie.mp4" not in server.visits
            before = list(server.visits)
            run("--resume", "--offline")
            run("--offline-only")
            assert server.visits == before
        finally:
            server.shutdown()
            thread.join(timeout=5)
