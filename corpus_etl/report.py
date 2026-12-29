"""Export a reproducible snapshot without keeping the vocabulary in Python."""

import csv
import math
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

PAIR_QUERY = """
WITH lemmas AS (SELECT * FROM lemma_totals)
SELECT p.relation, p.first_lemma, p.second_lemma, p.frequency,
       a.frequency, b.frequency
FROM pair_totals AS p
JOIN lemmas AS a ON a.lemma = p.first_lemma
JOIN lemmas AS b ON b.lemma = p.second_lemma
ORDER BY p.frequency DESC, p.relation, p.first_lemma, p.second_lemma
"""


def export(database: Path, target: Path) -> str:
    """Write all pairs, including rare ones. A failed export preserves the old CSV."""
    temp = NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=target.parent, delete=False
    )
    try:
        with temp, closing(sqlite3.connect(database)) as db:
            db.execute("BEGIN")
            sentences, tokens, undated = db.execute(
                """SELECT SUM(sentences), SUM(tokens),
                          SUM(CASE WHEN year = 'unknown' THEN sentences ELSE 0 END)
                   FROM year_counts"""
            ).fetchone()
            writer = csv.writer(temp, lineterminator="\n")
            writer.writerow(("relation", "first_lemma", "second_lemma", "frequency", "pmi_bits"))
            occurrences = 0
            for relation, first, second, n, left, right in db.execute(PAIR_QUERY):
                pmi = math.log2(n * tokens / (left * right))
                writer.writerow((relation, first, second, n, f"{pmi:.4f}"))
                occurrences += n
        Path(temp.name).replace(target)
    finally:
        Path(temp.name).unlink(missing_ok=True)
    return f"sentences={sentences} tokens={tokens} pairs={occurrences} undated={undated}"
