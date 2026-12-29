import csv
import gzip
import math
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from corpus_etl.load import LoadResult, load
from corpus_etl.report import export

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "encow"


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "input"
        shutil.copytree(EXAMPLE, self.source)
        self.a = self.source / "a.tsv"
        self.b = self.source / "b.tsv"
        self.db = self.root / "corpus.sqlite3"
        self.csv = self.root / "pairs.csv"

    def query(self, sql):
        with closing(sqlite3.connect(self.db)) as db:
            return db.execute(sql).fetchall()

    def snapshot(self):
        with closing(sqlite3.connect(self.db)) as db:
            return list(db.iterdump())

    def test_end_to_end_and_stable_rerun(self):
        command = [
            sys.executable, "-m", "corpus_etl", str(self.source), "--output", str(self.root)
        ]
        first = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertIn("loaded=2 skipped=0 removed=0", first.stdout)
        self.assertIn("sentences=4 tokens=17 pairs=9 undated=1", first.stdout)
        original = self.csv.read_bytes()
        with self.csv.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0], {
            "relation": "amod", "first_lemma": "new", "second_lemma": "model",
            "frequency": "3", "pmi_bits": f"{math.log2(3 * 17 / (3 * 3)):.4f}",
        })
        second = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertIn("loaded=0 skipped=2 removed=0", second.stdout)
        self.assertEqual(self.csv.read_bytes(), original)
        self.assertEqual(self.query("PRAGMA foreign_key_check"), [])
        self.assertEqual(self.query("PRAGMA integrity_check"), [("ok",)])

    def test_yearly_rates_pool_different_files_and_exclude_unknown(self):
        load(self.source, self.db)
        rows = self.query(
            """SELECT year, frequency, year_tokens, per_million
               FROM yearly_rates WHERE relation = 'amod' ORDER BY year"""
        )
        self.assertEqual(rows, [("2012", 2, 9, 2e6 / 9), ("2013", 1, 4, 250000.0)])
        undated = self.query("SELECT COUNT(*) FROM yearly_rates WHERE year='unknown'")
        self.assertEqual(undated, [(0,)])
        self.assertEqual(self.query("SELECT SUM(frequency) FROM lemma_totals"), [(17,)])

    def test_changed_source_replaces_only_its_counts(self):
        load(self.source, self.db)
        self.b.write_text(self.b.read_text().replace("new", "small"), encoding="utf-8")
        self.assertEqual(load(self.source, self.db), LoadResult(1, 1, 0))
        self.assertEqual(self.query(
            "SELECT first_lemma, frequency FROM pair_totals WHERE relation='amod' ORDER BY 1"
        ), [("new", 2), ("small", 1)])
        self.assertEqual(self.query("SELECT SUM(frequency) FROM pair_totals"), [(9,)])

    def test_failed_second_file_rolls_back_first_and_keeps_csv(self):
        load(self.source, self.db)
        export(self.db, self.csv)
        snapshot = self.snapshot()
        previous_csv = self.csv.read_bytes()
        self.a.write_text(self.a.read_text().replace("new", "other"), encoding="utf-8")
        self.b.write_text("<s>\nbroken row\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-m", "corpus_etl", str(self.source), "--output", str(self.root)],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("b.tsv: line 2", result.stderr)
        self.assertEqual(self.snapshot(), snapshot)
        self.assertEqual(self.csv.read_bytes(), previous_csv)

    def test_pruning_is_explicit_and_never_empties_the_dataset(self):
        load(self.source, self.db)
        self.b.unlink()
        with self.assertRaisesRegex(ValueError, "--prune"):
            load(self.source, self.db)
        self.assertEqual(self.query("SELECT COUNT(*) FROM sources"), [(2,)])
        self.assertEqual(load(self.source, self.db, prune=True), LoadResult(0, 1, 1))
        self.assertEqual(self.query("SELECT SUM(frequency) FROM lemma_totals"), [(9,)])
        self.assertEqual(self.query("SELECT SUM(frequency) FROM pair_totals"), [(5,)])
        self.a.unlink()
        with self.assertRaisesRegex(ValueError, "no .txt"):
            load(self.source, self.db, prune=True)
        self.assertEqual(self.query("SELECT COUNT(*) FROM sources"), [(1,)])

    def test_nested_gzip_same_basename_and_multiple_batches(self):
        self.b.unlink()
        for folder in ("part1", "part2"):
            sub = self.source / folder
            sub.mkdir()
            (sub / "a.txt.gz").write_bytes(gzip.compress(self.a.read_bytes() * 2))
        self.a.unlink()
        with patch("corpus_etl.load.BATCH_TOKENS", 1):
            self.assertEqual(load(self.source, self.db), LoadResult(2, 0, 0))
        self.assertEqual(self.query("SELECT SUM(frequency) FROM lemma_totals"), [(36,)])
        self.assertEqual(self.query("SELECT SUM(frequency) FROM pair_totals"), [(20,)])
        self.assertEqual(load(self.source, self.db), LoadResult(0, 2, 0))

    def test_parser_version_change_invalidates_cached_sources(self):
        load(self.source, self.db)
        with patch("corpus_etl.load.PARSER_VERSION", 2):
            self.assertEqual(load(self.source, self.db), LoadResult(2, 0, 0))
            self.assertEqual(load(self.source, self.db), LoadResult(0, 2, 0))

    def test_empty_corrupt_or_unreadable_input_cannot_replace_valid_rows(self):
        load(self.source, self.db)
        original = self.snapshot()
        for payload in (b"<s>\n</s>", b"\xff", b"one\tfield"):
            with self.subTest(payload=payload):
                self.b.write_bytes(payload)
                with self.assertRaisesRegex(ValueError, "b.tsv"):
                    load(self.source, self.db)
                self.assertEqual(self.snapshot(), original)

    def test_export_failure_leaves_previous_report_intact(self):
        load(self.source, self.db)
        self.csv.write_bytes(b"previous")
        with patch("corpus_etl.report.Path.replace", side_effect=OSError("replace failed")):
            with self.assertRaises(OSError):
                export(self.db, self.csv)
        self.assertEqual(self.csv.read_bytes(), b"previous")
        self.assertEqual(set(self.root.iterdir()), {self.source, self.db, self.csv})
