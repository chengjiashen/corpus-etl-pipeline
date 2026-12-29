"""Run the example SQL against a completed load using only Python."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Show the most frequent pairs by year.")
    parser.add_argument("database", type=Path, nargs="?", default=Path("build/corpus.sqlite3"))
    args = parser.parse_args()
    sql = Path(__file__).with_name("top_pairs.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        cursor = db.execute(sql)
        print(*(column[0] for column in cursor.description), sep="\t")
        for row in cursor:
            print(*row, sep="\t")


if __name__ == "__main__":
    main()
