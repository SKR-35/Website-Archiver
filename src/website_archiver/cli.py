"""Command-line entry point for the project scaffold."""

import argparse
from importlib.metadata import version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generic website archiver")
    parser.add_argument(
        "--version", action="version", version=version("website-archiver")
    )
    parser.parse_args(argv)
    parser.print_help()
    return 0
