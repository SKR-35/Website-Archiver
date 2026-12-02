"""Recover interrupted archives without overwriting original files."""

import hashlib


def recover(conn, root):
    """Requeue missing files and quarantine unregistered raw files."""
    registered = set()
    for url_id, path, size in conn.execute(
        "SELECT url_id, local_path, size_bytes FROM files"
    ).fetchall():
        file = root / path
        if not file.resolve().is_relative_to(root.resolve()):
            raise ValueError("Unsafe archive path")
        if file.is_file() and file.stat().st_size == size:
            registered.add(file.resolve())
        else:
            with conn:
                conn.execute("DELETE FROM files WHERE url_id=?", (url_id,))
                conn.execute("UPDATE urls SET status='pending' WHERE id=?", (url_id,))
    for file in (root / "raw").rglob("*"):
        if file.is_file() and file.resolve() not in registered:
            quarantine = root / "recovery"
            quarantine.mkdir(exist_ok=True)
            digest = hashlib.sha256(str(file.relative_to(root)).encode()).hexdigest()
            destination = quarantine / digest
            index = 0
            while destination.exists():
                index += 1
                destination = quarantine / f"{digest}-{index}"
            file.rename(destination)
    with conn:
        conn.execute("UPDATE urls SET status='pending' WHERE status='failed'")
