"""Look up only target vocabulary, using either SQLite or the study's text tables."""

import math
import sqlite3
from collections import Counter
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from .metrics import RELATIONS, Pair, Score, juilland_d


@dataclass(frozen=True)
class Criteria:
    min_frequency: int = 5
    density_frequency: int = 9538
    min_pmi: float = 3.0
    min_d: float = 0.45
    years: tuple[int, ...] = tuple(range(2000, 2015))

    def __post_init__(self):
        if self.min_frequency < 1 or self.density_frequency < 1:
            raise ValueError("frequency thresholds must be positive")
        if not math.isfinite(self.min_pmi) or not 0 <= self.min_d <= 1:
            raise ValueError("use a finite PMI and a dispersion threshold between 0 and 1")
        if len(self.years) == 1:
            raise ValueError("at least two years are required for dispersion")


@dataclass
class Reference:
    total: int = 0
    lemmas: Counter[str] = field(default_factory=Counter)
    pairs: Counter[tuple[str, str, str]] = field(default_factory=Counter)
    sizes: dict[int, int] = field(default_factory=dict)
    annual: Counter[tuple[int, str, str]] = field(default_factory=Counter)

    def validate(self, criteria: Criteria) -> None:
        if self.total <= 0:
            raise ValueError("reference contains no tokens")
        missing = [year for year in criteria.years if self.sizes.get(year, 0) <= 0]
        if missing:
            raise ValueError(f"missing annual token totals for {missing}, check --years")

    def score(self, pair: Pair, criteria: Criteria) -> Score:
        x, y = pair.key
        count = self.pairs[pair.group, x, y]
        pooled = sum(self.pairs[kind, x, y] for kind in RELATIONS)
        product = self.lemmas[x] * self.lemmas[y]

        def pmi(frequency):
            if frequency and product:
                return math.log2(frequency * self.total / product)
            return None

        # The study uses relation-specific PMI but pooled evidence for density.
        association = pmi(count) if count >= criteria.min_frequency else None
        pooled_pmi = pmi(pooled)
        dispersion = juilland_d([
            self.annual[year, x, y] * 1_000_000 / self.sizes[year]
            for year in criteria.years
        ])
        qualified = None if dispersion is None else (
            pooled >= criteria.density_frequency
            and pooled_pmi is not None and pooled_pmi >= criteria.min_pmi
            and dispersion >= criteria.min_d
        )
        return Score(association, qualified, count, pooled, pooled_pmi, dispersion)


def from_database(path: Path, targets: set[Pair], criteria: Criteria) -> Reference:
    """Filter the reference in SQL and never write to the source database."""
    result = Reference()
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        db.execute("CREATE TEMP TABLE wanted (x TEXT, y TEXT, PRIMARY KEY (x, y)) WITHOUT ROWID")
        db.executemany("INSERT OR IGNORE INTO wanted VALUES (?, ?)", (p.key for p in targets))
        for year, count in db.execute("SELECT year, SUM(tokens) FROM year_counts GROUP BY year"):
            result.total += count
            if year != "unknown":
                result.sizes[int(year)] = count
        result.validate(criteria)
        result.lemmas.update(dict(db.execute("""
            SELECT lemma, SUM(frequency)
            FROM lemma_counts
            WHERE lemma IN (SELECT x FROM wanted UNION SELECT y FROM wanted)
            GROUP BY lemma
        """)))
        rows = db.execute("""
            SELECT relation, first_lemma, second_lemma, year, SUM(frequency)
            FROM pair_counts JOIN wanted ON first_lemma = x AND second_lemma = y
            GROUP BY relation, first_lemma, second_lemma, year
        """)
        for kind, x, y, year, count in rows:
            group = "advmod" if kind.startswith("advmod_") else kind
            result.pairs[group, x, y] += count
            if year == "unknown" or kind not in {"amod", "advmod_v", "dobj"}:
                continue
            if int(year) in criteria.years:
                result.annual[int(year), x, y] += count
    return result


def _counts(path: Path, width: int) -> Iterator[tuple[tuple[str, ...], int]]:
    with path.open(encoding="utf-8-sig") as stream:
        for i, line in enumerate(stream, 1):
            parts = line.split()
            if not parts:
                continue
            if len(parts) != width + 1 or not parts[-1].isdecimal():
                raise ValueError(f"{path}:{i}: invalid frequency row")
            yield tuple(parts[:-1]), int(parts[-1])


def from_tables(
    directory: Path, targets: set[Pair], criteria: Criteria, yearly: Path, sizes: Path
) -> Reference:
    """Scan each frequency file once, including each annual file."""
    result = Reference()
    keys = {p.key for p in targets}
    words = {word for key in keys for word in key}
    for (lemma,), count in _counts(directory / "lemma.txt", 1):
        result.total += count
        if lemma in words:
            result.lemmas[lemma] += count
    for relation in RELATIONS:
        for key, count in _counts(directory / f"{relation}.txt", 2):
            if key in keys:
                result.pairs[(relation, *key)] += count
    if not criteria.years:
        result.validate(criteria)
        return result
    for (year,), count in _counts(sizes, 1):
        if year.isdecimal():
            result.sizes[int(year)] = count
    result.validate(criteria)
    for year in criteria.years:
        for key, count in _counts(yearly / f"{year}.txt", 2):
            if key in keys:
                result.annual[(year, *key)] += count
    return result
