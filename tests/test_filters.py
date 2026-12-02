import pytest

from website_archiver.filters import excluded_mime, header_rejection


@pytest.mark.parametrize("mime", [b"Video/MP4", b"audio/mpeg", b"application/zip"])
def test_excluded_mime(mime):
    assert excluded_mime(mime)


def test_header_limit():
    assert header_rejection({b"Content-Length": b"101"}, 100)
    assert header_rejection({b"Content-Length": b"100"}, 100) is None
    assert header_rejection({}, 100) is None
    assert header_rejection({b"Content-Length": b"invalid"}, 100) is None
    assert header_rejection({b"Content-Type": b"video/mp4"}, 100)
