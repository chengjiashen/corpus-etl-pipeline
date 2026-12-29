"""Command-line entry point for the corpus pipeline."""

import argparse
import sqlite3
from pathlib import Path

from .load import load
from .report import export


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a SQLite corpus and a pair frequency CSV.")
    parser.add_argument("input", type=Path, help="directory of nine-column annotated files")
    parser.add_argument("--output", type=Path, default=Path("build"), help="output directory")
    parser.add_argument("--prune", action="store_true", help="remove counts for missing files")
    args = parser.parse_args()
    source, output = args.input.resolve(), args.output.resolve()
    if not source.is_dir():
        parser.error(f"not an input directory: {source}")
    if output.is_relative_to(source):
        parser.error("keep the output directory outside the input directory")

    database = output / "corpus.sqlite3"
    try:
        output.mkdir(parents=True, exist_ok=True)
        result = load(source, database, prune=args.prune)
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"Load failed: {exc}\n")

    print(f"loaded={result.loaded} skipped={result.skipped} removed={result.removed}")
    try:
        print(export(database, output / "pairs.csv"))
    except (OSError, sqlite3.Error) as exc:
        parser.exit(1, f"Database committed, CSV export failed. Fix the output and rerun: {exc}\n")


if __name__ == "__main__":
    main()
