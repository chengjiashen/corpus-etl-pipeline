"""Generate one million synthetic tokens, load twice and validate both runs."""

import hashlib
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = """<s last_modified="{year}">
Teams\tNNS\tteam\t_\tN\t_\t1\t2\tnsubj
test\tVBP\ttest\t_\tV\t_\t2\t0\troot
new\tJJ\tnew\t_\tA\t_\t3\t4\tamod
item{id}\tNN\titem{id}\t_\tN\t_\t4\t2\tdobj
carefully\tRB\tcarefully\t_\tR\t_\t5\t2\tadvmod
</s>
"""


def generate(directory: Path) -> None:
    for part in range(4):
        with (directory / f"part-{part}.tsv").open("w", encoding="utf-8", newline="") as stream:
            for i in range(50_000):
                stream.write(TEMPLATE.format(year=2010 + part, id=i % 10_000))


def measure(source: Path, output: Path, expected: str) -> str:
    start = perf_counter()
    run = subprocess.run(
        [sys.executable, "-m", "corpus_etl", str(source), "--output", str(output)],
        cwd=ROOT, stdout=subprocess.PIPE, text=True, check=True,
    )
    elapsed = perf_counter() - start
    print(f"{elapsed:.3f}s  {run.stdout.strip()}")
    if expected not in run.stdout:
        raise RuntimeError(f"Expected {expected}")
    with closing(sqlite3.connect(output / "corpus.sqlite3")) as db:
        totals = db.execute(
            """SELECT (SELECT SUM(sentences) FROM year_counts),
                      (SELECT SUM(frequency) FROM lemma_totals),
                      SUM(frequency), COUNT(*) FROM pair_totals"""
        ).fetchone()
        if totals != (200_000, 1_000_000, 600_000, 20_001):
            raise RuntimeError(f"Unexpected totals: {totals}")
    return hashlib.sha256((output / "pairs.csv").read_bytes()).hexdigest()


def main() -> None:
    print(f"Python {sys.version.split()[0]}, SQLite {sqlite3.sqlite_version}, {sys.platform}")
    with tempfile.TemporaryDirectory() as tmp:
        source, output = Path(tmp) / "input", Path(tmp) / "output"
        source.mkdir()
        generate(source)
        first = measure(source, output, "loaded=4 skipped=0")
        second = measure(source, output, "loaded=0 skipped=4")
        if first != second:
            raise RuntimeError("The second run changed the report")
        print("Verified 20,001 distinct pairs and byte-identical CSVs.")


if __name__ == "__main__":
    main()
