"""Create auditable document, corpus and pair-level CSV tables."""

import csv
from dataclasses import asdict, astuple, fields
from pathlib import Path
from statistics import fmean, median, pstdev, quantiles
from tempfile import TemporaryDirectory

from .metrics import RELATIONS, Pair, Score, Summary, summarize
from .reference import Criteria, from_database, from_tables
from .targets import read_words


def _headers(cls):
    return [column.name for column in fields(cls)]


def _write_summary(path: Path, summaries: list[Summary]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["relation", "measure", "documents", "mean", "median", "sd", "iqr"])
        for relation in RELATIONS:
            rows = [asdict(row) for row in summaries if row.relation == relation]
            for key in _headers(Summary)[2:]:
                values = [row[key] for row in rows if row[key] is not None]
                if not values:
                    writer.writerow([relation, key, 0, None, None, None, None])
                    continue
                iqr = 0.0
                if len(values) > 1:
                    q1, _, q3 = quantiles(values, n=4, method="inclusive")
                    iqr = q3 - q1
                writer.writerow([
                    relation, key, len(values), fmean(values), median(values), pstdev(values), iqr
                ])


def analyze(args) -> None:
    files = sorted(args.input.rglob("*.tsv"))
    if not files:
        raise ValueError(f"{args.input}: no annotated .tsv files")
    if args.window <= 0 or args.step <= 0:
        raise ValueError("window and step must be positive")
    density = args.reference is not None and not args.no_density
    if not density and (args.year_dir or args.year_sizes):
        raise ValueError("annual files require density and a text reference")
    first, last = args.years
    if not 1 <= first < last <= 9999:
        raise ValueError("expected an increasing range of two or more years")
    criteria = Criteria(
        args.min_frequency, args.density_frequency, args.min_pmi, args.min_d,
        tuple(range(first, last + 1)) if density else (),
    )
    targets = {p for path in files for p in read_words(path) if p is not None}
    if args.reference is None:
        ref = None
    elif args.reference.is_dir():
        ref = from_tables(
            args.reference, targets, criteria,
            args.year_dir or args.reference / "years",
            args.year_sizes or args.reference / "year_token_counts_total.txt",
        )
    else:
        if args.year_dir or args.year_sizes:
            raise ValueError("--year-dir and --year-sizes apply to text references only")
        ref = from_database(args.reference, targets, criteria)
    scores = {p: ref.score(p, criteria) for p in sorted(targets)} if ref else {}

    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output) as tmp:
        folder = Path(tmp)
        summaries = []
        with (folder / "documents.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["document", "words", *_headers(Summary)])
            for path in files:
                words = read_words(path)
                rows = summarize(words, scores, args.window, args.step, density=density)
                document = path.relative_to(args.input).as_posix()
                for row in rows:
                    writer.writerow([document, len(words), *astuple(row)])
                summaries.extend(rows)
        _write_summary(folder / "summary.csv", summaries)
        with (folder / "scores.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([*Pair._fields, *_headers(Score)])
            for pair, score in scores.items():
                writer.writerow([*pair, *astuple(score)])
        for table in folder.iterdir():
            table.replace(args.output / table.name)
    short = sum(row.windows == 0 for row in summaries) // len(RELATIONS)
    print(f"documents={len(files)} short_documents={short} distinct_pairs={len(targets)}")
