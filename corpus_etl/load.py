"""Incremental, transactional loading of one input directory."""

import gzip
import hashlib
import sqlite3
import zlib
from collections import Counter
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from .reader import pairs, sentences

# Bump when extraction or normalization changes, even if source bytes do not.
PARSER_VERSION = 1
BATCH_TOKENS = 50_000
SUFFIXES = (".txt", ".tsv", ".txt.gz", ".tsv.gz")


@dataclass(frozen=True)
class LoadResult:
    loaded: int
    skipped: int
    removed: int


def _open(path: Path) -> BinaryIO:
    return gzip.open(path, "rb") if path.suffix.lower() == ".gz" else path.open("rb")


def _checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with _open(path) as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class Batch:
    """Flush at sentence boundaries so pairs never span two batches."""

    def __init__(self) -> None:
        self.lemmas: Counter[str] = Counter()
        self.pairs: Counter[tuple[str, str, str, str]] = Counter()
        self.size = 0

    def flush(self, db: sqlite3.Connection, source_id: int) -> None:
        db.executemany(
            """INSERT INTO lemma_counts VALUES (?, ?, ?)
               ON CONFLICT DO UPDATE SET frequency = frequency + excluded.frequency""",
            ((source_id, word, count) for word, count in self.lemmas.items()),
        )
        db.executemany(
            """INSERT INTO pair_counts VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT DO UPDATE SET frequency = frequency + excluded.frequency""",
            ((source_id, *key, count) for key, count in self.pairs.items()),
        )
        self.lemmas.clear()
        self.pairs.clear()
        self.size = 0


def _load_file(db: sqlite3.Connection, path: Path, key: str) -> bool:
    previous = db.execute(
        "SELECT sha256, parser_version FROM sources WHERE path = ?", (key,)
    ).fetchone()
    if previous and previous[1] == PARSER_VERSION and previous[0] == _checksum(path):
        return False

    db.execute("DELETE FROM sources WHERE path = ?", (key,))
    source_id = db.execute(
        "INSERT INTO sources(path, sha256, parser_version) VALUES (?, '', ?)",
        (key, PARSER_VERSION),
    ).lastrowid

    digest = hashlib.sha256()

    def lines(stream: BinaryIO) -> Iterator[str]:
        # Record the exact bytes parsed, even if a file changed after the skip check.
        for number, raw in enumerate(stream, 1):
            digest.update(raw)
            try:
                yield raw.decode("utf-8-sig" if number == 1 else "utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(f"line {number}: invalid UTF-8") from exc

    batch = Batch()
    sentence_counts: Counter[str] = Counter()
    token_counts: Counter[str] = Counter()
    with _open(path) as stream:
        for year, tokens in sentences(lines(stream)):
            sentence_counts[year] += 1
            token_counts[year] += len(tokens)
            batch.lemmas.update(tok.lemma for tok in tokens.values())
            batch.pairs.update((year, *pair) for pair in pairs(tokens))
            batch.size += len(tokens)
            if batch.size >= BATCH_TOKENS:
                batch.flush(db, source_id)
    if not token_counts:
        raise ValueError("no annotated tokens")
    batch.flush(db, source_id)
    db.executemany(
        "INSERT INTO year_counts VALUES (?, ?, ?, ?)",
        ((source_id, year, sentence_counts[year], n) for year, n in token_counts.items()),
    )
    db.execute("UPDATE sources SET sha256 = ? WHERE id = ?", (digest.hexdigest(), source_id))
    return True


def load(directory: Path, database: Path, *, prune: bool = False) -> LoadResult:
    """Sync one snapshot. Reject missing sources unless removal was requested."""
    files = {
        path.relative_to(directory).as_posix(): path
        for path in sorted(directory.rglob("*"))
        if path.is_file() and path.name.lower().endswith(SUFFIXES)
    }
    if not files:
        raise ValueError(f"{directory}: no .txt or .tsv files (optionally gzipped)")

    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript("BEGIN IMMEDIATE;\n" + schema)
        missing = {row[0] for row in db.execute("SELECT path FROM sources")} - files.keys()
        if missing and not prune:
            raise ValueError(
                f"{len(missing)} source(s) missing, including {min(missing)}. "
                "Check the input directory or use --prune to remove their counts."
            )
        db.executemany("DELETE FROM sources WHERE path = ?", ((key,) for key in missing))
        loaded = 0
        for key, path in files.items():
            try:
                loaded += _load_file(db, path, key)
            except (ValueError, OSError, EOFError, zlib.error) as exc:
                raise ValueError(f"{key}: {exc}") from exc
    return LoadResult(loaded, len(files) - loaded, len(missing))
