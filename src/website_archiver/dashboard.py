"""Live progress derived from committed archive metadata."""

from dataclasses import dataclass
from time import monotonic

from rich.console import Console
from rich.live import Live
from rich.table import Table


@dataclass(frozen=True)
class Snapshot:
    discovered: int
    pending: int
    skipped: int
    failed: int
    pages: int
    assets: int
    size_bytes: int


def snapshot(conn):
    counts = dict(conn.execute("SELECT status, count(*) FROM urls GROUP BY status"))
    pages, assets, size = conn.execute(
        """SELECT coalesce(sum(mime_type IN ('text/html', 'application/xhtml+xml')), 0),
        coalesce(sum(mime_type NOT IN ('text/html', 'application/xhtml+xml')), 0),
        coalesce(sum(size_bytes), 0) FROM files"""
    ).fetchone()
    return Snapshot(
        sum(counts.values()),
        counts.get("pending", 0),
        counts.get("skipped", 0),
        counts.get("failed", 0),
        pages,
        assets,
        size,
    )


def render(data, elapsed):
    table = Table(title="Website Archiver")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    for label, value in (
        ("Discovered URLs", f"{data.discovered:,}"),
        ("Pending (queued or active)", f"{data.pending:,}"),
        ("Downloaded pages", f"{data.pages:,}"),
        ("Downloaded assets", f"{data.assets:,}"),
        ("Skipped", f"{data.skipped:,}"),
        ("Failed", f"{data.failed:,}"),
        ("Saved data", f"{data.size_bytes / 1024**2:.2f} MiB"),
        (
            "Average saved data rate",
            f"{data.size_bytes / 1024 / max(elapsed, 0.001):.1f} KiB/s",
        ),
        ("Elapsed", f"{elapsed:.1f} s"),
    ):
        table.add_row(label, value)
    return table


def run_with_dashboard(process, conn, console=None):
    """Refresh on the reactor thread; SQLite connections are thread-affine."""
    from twisted.internet import reactor
    from twisted.internet.task import LoopingCall

    console = console if console is not None else Console()
    started = monotonic()
    if not console.is_terminal:
        process.start()
        console.print(render(snapshot(conn), monotonic() - started))
        return
    with Live(console=console, auto_refresh=False) as live:

        def refresh():
            live.update(render(snapshot(conn), monotonic() - started), refresh=True)

        loop = LoopingCall(refresh)
        reactor.callWhenRunning(lambda: loop.start(1.0, now=True))
        try:
            process.start()
        finally:
            if loop.running:
                loop.stop()
            refresh()
