"""Build a separate, static browsing tree from saved responses."""

import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

import tinycss2
from lxml import etree, html

HTML_TYPES = {"text/html", "application/xhtml+xml"}
ATTRIBUTES = {"href", "src", "poster", "background"}


def css_urls(text, transform):
    """Use CSS tokens rather than regex to handle quoted and escaped URLs."""

    def replace(token, value):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        token.value = value
        token.representation = f'"{escaped}"'

    def walk(tokens):
        for token in tokens:
            if token.type == "url":
                value = transform(token.value)
                replace(token, value)
                token.representation = f"url({token.representation})"
            elif token.type == "function" and token.lower_name == "url":
                args = [t for t in token.arguments if t.type != "whitespace"]
                if len(args) == 1 and args[0].type == "string":
                    replace(args[0], transform(args[0].value))
            elif token.type == "at-rule" and token.lower_at_keyword == "import":
                args = [t for t in token.prelude if t.type != "whitespace"]
                if args and args[0].type == "string":
                    replace(args[0], transform(args[0].value))
                walk(token.prelude)
            else:
                for name in ("content", "arguments", "prelude"):
                    children = getattr(token, name, None)
                    if children is not None:
                        walk(children)

    tokens = tinycss2.parse_stylesheet(text)
    walk(tokens)
    return tinycss2.serialize(tokens)


def decode_css(body: bytes) -> str:
    tokens, _ = tinycss2.parse_stylesheet_bytes(body)
    return tinycss2.serialize(tokens)


def css_references(text):
    found = []

    def collect(value):
        found.append(value)
        return value

    css_urls(text, collect)
    return found


def build_offline(conn: sqlite3.Connection, root: Path, seed: str) -> Path:
    rows = conn.execute(
        "SELECT u.url, f.local_path, f.mime_type FROM urls u "
        "JOIN files f ON f.url_id=u.id WHERE u.status='downloaded'"
    ).fetchall()
    paths = {}
    for url, path, mime in rows:
        raw = Path(path)
        if not raw.parts or raw.parts[0] != "raw" or ".." in raw.parts:
            raise ValueError(f"Invalid raw path: {path}")
        dest = Path(*raw.parts[1:])
        suffix = ".html" if mime in HTML_TYPES else ".css" if mime == "text/css" else ""
        if suffix and dest.suffix.lower() != suffix:
            dest = dest.with_name(dest.name + suffix)
        paths[url] = dest
    redirects = dict(
        conn.execute(
            "SELECT s.url, t.url FROM links l JOIN urls s ON s.id=l.source_url_id "
            "JOIN urls t ON t.id=l.target_url_id WHERE l.link_type='redirect'"
        )
    )
    for source in redirects:
        target = source
        seen = set()
        while target in redirects and target not in seen:
            seen.add(target)
            target = redirects[target]
        if target in paths:
            paths[source] = paths[target]
    if seed not in paths:
        raise ValueError("Seed page is not available in the archive")
    output = root / "offline"
    with tempfile.TemporaryDirectory(dir=root) as temp:
        stage = Path(temp) / "offline"
        stage.mkdir()
        for url, path, mime in rows:
            source = root / path
            dest = stage / paths[url]
            dest.parent.mkdir(parents=True, exist_ok=True)

            def rewrite(value, base=url, current=dest):
                if not value or value.startswith(("#", "data:")):
                    return value
                try:
                    parts = urlsplit(urljoin(base, value))
                except ValueError:
                    return "#"
                key = urlunsplit(parts._replace(fragment=""))
                if key not in paths:
                    return "#"
                relative = os.path.relpath(stage / paths[key], current.parent)
                return quote(Path(relative).as_posix()) + (
                    "#" + parts.fragment if parts.fragment else ""
                )

            if mime in HTML_TYPES:
                document = html.document_fromstring(source.read_bytes())
                base = (
                    urljoin(url, document.xpath("//base/@href")[0])
                    if document.xpath("//base/@href")
                    else url
                )
                for node in document.xpath(
                    "//script|//base|//iframe|//object|//embed|//meta[@http-equiv]"
                ):
                    node.drop_tree()
                for node in document.iter():
                    if not isinstance(node.tag, str):
                        continue
                    for attr in list(node.attrib):
                        if attr.startswith("on") or attr in {
                            "srcset",
                            "action",
                            "formaction",
                            "ping",
                            "integrity",
                        }:
                            del node.attrib[attr]
                        elif attr in ATTRIBUTES:
                            node.set(attr, rewrite(node.get(attr), base))
                    if node.get("style"):
                        node.set(
                            "style",
                            css_urls(
                                "x{" + node.get("style") + "}",
                                lambda v, base=base: rewrite(v, base),
                            )[2:-1],
                        )
                    if node.tag == "style" and node.text:
                        node.text = css_urls(
                            node.text, lambda v, base=base: rewrite(v, base)
                        )
                head = document.find("head")
                if head is not None:
                    head.insert(0, etree.Element("meta", charset="utf-8"))
                    head.insert(
                        0,
                        etree.Element(
                            "meta",
                            **{
                                "http-equiv": "Content-Security-Policy",
                                "content": (
                                    "default-src 'none'; img-src 'self' data:; "
                                    "style-src 'self' 'unsafe-inline'; "
                                    "font-src 'self' data:; form-action 'none'; "
                                    "base-uri 'none'"
                                ),
                            },
                        ),
                    )
                dest.write_bytes(
                    html.tostring(document, encoding="utf-8", method="html")
                )
            elif mime == "text/css":
                dest.write_text(
                    css_urls(decode_css(source.read_bytes()), rewrite), encoding="utf-8"
                )
            else:
                shutil.copyfile(source, dest)
        entry = quote(paths[seed].as_posix())
        (stage / "index.html").write_text(
            '<!doctype html><meta charset="utf-8">'
            f'<a href="{entry}">Open archived site</a>',
            encoding="utf-8",
        )
        backup = Path(temp) / "previous"
        if output.exists():
            output.rename(backup)
        try:
            stage.rename(output)
        except BaseException:
            if backup.exists():
                backup.rename(output)
            raise
    return output / "index.html"
