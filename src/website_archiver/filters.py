"""Download policy shared by header and response checks."""

EXCLUDED_MIME = {
    "application/zip",
    "application/x-zip-compressed",
    "application/x-rar-compressed",
    "application/vnd.rar",
    "application/x-7z-compressed",
    "application/gzip",
    "application/x-tar",
    "application/x-msdownload",
    "application/vnd.apple.mpegurl",
    "application/dash+xml",
}


def excluded_mime(value: bytes) -> bool:
    mime = value.decode("latin-1").split(";")[0].strip().lower()
    return mime.startswith(("video/", "audio/")) or mime in EXCLUDED_MIME


def header_rejection(headers, limit: int) -> str | None:
    if excluded_mime(headers.get(b"Content-Type", b"")):
        return "Excluded MIME type"
    try:
        length = int(headers.get(b"Content-Length", b""))
    except (ValueError, TypeError):
        return None
    if length > limit:
        return "Response exceeds size limit"
    return None
