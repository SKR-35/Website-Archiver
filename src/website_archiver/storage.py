"""Store original response bytes under deterministic, portable paths."""

import hashlib
import os
import sqlite3
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


def relative_path(url: str, mime_type: str) -> Path:
    """Use a URL digest to avoid collisions and unsafe URL-derived directories."""
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Expected an absolute HTTP(S) URL")
    suffix = Path(parsed.path).suffix.lower()
    if (
        not suffix
        or len(suffix) > 10
        or not suffix[1:].isascii()
        or not suffix[1:].isalnum()
    ):
        suffix = ""
    mime = mime_type.split(";", 1)[0].strip().lower()
    extensions = {
        "text/html": ".html",
        "application/xhtml+xml": ".html",
        "text/css": ".css",
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/svg+xml": ".svg",
        "image/gif": ".gif",
        "application/javascript": ".js",
        "text/javascript": ".js",
        "font/woff2": ".woff2",
        "font/woff": ".woff",
    }
    suffix = extensions.get(mime, suffix or ".bin")
    digest = hashlib.sha256(url.encode()).hexdigest()
    return Path("raw", digest[:2], f"{digest}{suffix}")


def save_file(
    conn: sqlite3.Connection,
    root: Path,
    url_id: int,
    body: bytes,
    mime_type: str,
    http_status: int = 200,
) -> Path:
    """Save a new file and register metadata; never overwrite a saved download."""
    row = conn.execute("SELECT url FROM urls WHERE id = ?", (url_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown URL ID")
    if conn.execute("SELECT 1 FROM files WHERE url_id = ?", (url_id,)).fetchone():
        raise FileExistsError("URL already has a saved file")
    relative = relative_path(row[0], mime_type)
    destination = root / relative
    if not destination.resolve().is_relative_to(root.resolve()):
        raise ValueError("Archive path escapes root")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    published = False
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as f:
            temporary = Path(f.name)
            f.write(body)
        # Exclusive publication protects existing files from accidental overwrite.
        os.link(temporary, destination)
        published = True
        with conn:
            conn.execute(
                """INSERT INTO files
                (url_id, filename, local_path, mime_type, size_bytes, sha256)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    url_id,
                    destination.name,
                    relative.as_posix(),
                    mime_type,
                    len(body),
                    hashlib.sha256(body).hexdigest(),
                ),
            )
            conn.execute(
                """UPDATE urls SET status = 'downloaded', http_status = ?,
                processed_at = CURRENT_TIMESTAMP, error_message = NULL WHERE id = ?""",
                (http_status, url_id),
            )
    except BaseException:
        if published:
            destination.unlink()
        raise
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return relative
