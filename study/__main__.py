"""Run study utilities with python -m study."""

import argparse
import sqlite3
from pathlib import Path

from .prepare import prepare
from .report import analyze


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m study", description="Phraseological complexity across registers"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in (
        ("clean", "replace VESPA tagged passages with boundary markers"),
        ("split", "split raw text at line boundaries"),
        ("annotate", "convert raw text to nine-column TSV with spaCy"),
        ("analyze", "score annotated documents against a reference corpus"),
    ):
        cmd = commands.add_parser(name, help=description)
        cmd.add_argument("input", type=Path, help="directory of source files")
        cmd.add_argument("--output", type=Path, required=True, help="separate output directory")
        if name == "split":
            cmd.add_argument("--kib", type=int, default=500, help="target size in KiB")
        elif name == "annotate":
            cmd.add_argument("--model", default="en_core_web_trf")
            cmd.add_argument("--gpu", action="store_true", help="require a GPU")
            cmd.add_argument("--lowercase", action="store_true", help="lowercase lemmas")
        elif name == "analyze":
            cmd.add_argument(
                "--reference", type=Path, help="SQLite or text tables, omit for diversity alone"
            )
            cmd.add_argument(
                "--no-density", action="store_true", help="skip annual dispersion and density"
            )
            cmd.add_argument("--window", type=int, default=300)
            cmd.add_argument("--step", type=int, default=10)
            cmd.add_argument("--min-frequency", type=int, default=5, help="PMI frequency cutoff")
            cmd.add_argument("--density-frequency", type=int, default=9538)
            cmd.add_argument("--min-pmi", type=float, default=3.0)
            cmd.add_argument("--min-d", type=float, default=0.45)
            cmd.add_argument(
                "--years", type=int, nargs=2, default=(2000, 2014), metavar=("FROM", "TO")
            )
            cmd.add_argument("--year-dir", type=Path)
            cmd.add_argument("--year-sizes", type=Path)
    args = parser.parse_args()
    if not args.input.is_dir() or args.output.resolve().is_relative_to(args.input.resolve()):
        parser.error("use an existing input directory and place the output outside it")
    try:
        if args.command == "analyze":
            analyze(args)
        else:
            prepare(args)
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"{args.command} failed: {exc}\n")


if __name__ == "__main__":
    main()
