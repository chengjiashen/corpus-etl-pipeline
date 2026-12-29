import csv
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from corpus_etl.load import load
from study.metrics import Pair, Score, juilland_d, summarize
from study.prepare import annotations, clean_text, load_model, split_text
from study.reference import Criteria, Reference
from study.targets import read_words

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ROOT / "examples" / "targets"
AMOD = Pair("amod", "new", "model")


class MetricTests(unittest.TestCase):
    def test_dispersion_uses_population_sd_and_zero_years(self):
        self.assertIsNone(juilland_d([5]))
        self.assertEqual(juilland_d([0, 0]), 0.0)
        self.assertEqual(juilland_d([1, 0]), 0.0)
        self.assertEqual(juilland_d([2, 2]), 1.0)
        self.assertAlmostEqual(juilland_d([2 / 9, 1 / 4]), 16 / 17)
        self.assertAlmostEqual(juilland_d([1, 2, 3]), 0.7113248654051871)

    def test_moving_window_means_and_missing_values(self):
        other = Pair("amod", "old", "model")
        values = [AMOD, AMOD, other, None, None, None]
        stats = summarize(values, {AMOD: Score(4, True), other: Score(1)}, 2, 2)[0]
        self.assertEqual(stats.windows, 3)
        self.assertAlmostEqual(stats.mean_types, 2 / 3)
        self.assertEqual(stats.mean_tokens, 1.0)
        self.assertEqual(stats.mean_ttr, 0.75)
        self.assertEqual(stats.mean_pmi, 2.5)
        self.assertAlmostEqual(stats.mean_qualified, 2 / 3)
        self.assertAlmostEqual(stats.density_ratio, 1 / 3)

    def test_adverb_scopes_and_obj_alias_are_preserved(self):
        words = [
            Pair("advmod_v", "really", "like"),
            Pair("advmod_adj", "really", "nice"),
            Pair("advmod_adv", "very", "quickly"),
            Pair("obj", "read", "book"),
        ]
        scores = {p: Score(i, True) for i, p in enumerate(words, 1)}
        _, adverb, obj = summarize(words, scores, window=4)
        self.assertEqual(adverb.mean_types, 3)
        self.assertEqual(adverb.mean_pmi, 1)
        self.assertEqual(adverb.mean_qualified, 1)
        self.assertEqual(obj.mean_tokens, 0)
        self.assertIsNone(obj.mean_pmi)
        self.assertEqual(obj.density_ratio, 1)

    def test_default_window_step_short_text_and_empty_structure(self):
        short = summarize([None] * 299, {})[0]
        self.assertEqual(short.windows, 0)
        self.assertIsNone(short.density_ratio)
        self.assertEqual(summarize([None] * 300, {})[0].windows, 1)
        empty = summarize([None] * 310, {})[0]
        self.assertEqual(empty.windows, 2)
        self.assertIsNone(empty.mean_ttr)
        self.assertIsNone(empty.mean_pmi)
        self.assertEqual(empty.density_ratio, 0.0)
        with self.assertRaises(ValueError):
            summarize([], {}, step=0)

    def test_density_pools_relations_but_pmi_does_not(self):
        ref = Reference(total=1000, sizes={2012: 100, 2013: 200})
        ref.lemmas.update({"new": 20, "model": 25})
        ref.pairs.update({("amod", "new", "model"): 4, ("dobj", "new", "model"): 1})
        ref.annual.update({(2012, "new", "model"): 1, (2013, "new", "model"): 2})
        cutoffs = Criteria(5, 5, math.log2(10), 1.0, (2012, 2013))
        score = ref.score(AMOD, cutoffs)
        self.assertTrue(score.qualified)
        self.assertIsNone(score.pmi)
        self.assertEqual(score.pooled_frequency, 5)
        self.assertEqual(score.dispersion, 1.0)
        self.assertFalse(ref.score(Pair("amod", "unseen", "item"), cutoffs).qualified)


class StudyPipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "corpus.sqlite3"
        load(ROOT / "examples" / "encow", self.db)

    def run_analysis(self, reference, output, *extra):
        return subprocess.run([
            sys.executable, "-m", "study", "analyze", str(TARGETS),
            "--reference", str(reference), "--output", str(output),
            "--window", "5", "--step", "2", "--years", "2012", "2013",
            "--min-frequency", "1", "--density-frequency", "1", "--min-pmi", "2",
            *extra,
        ], cwd=ROOT, text=True, capture_output=True)

    def test_same_results_for_legacy_tables_and_sqlite(self):
        folder = self.root / "tables"
        (folder / "years").mkdir(parents=True)
        tables = {
            "lemma": "team 2\ntest 2\nnew 3\nmodel 3\ncarefully 2\ncompare 2\nresearcher 2\nresult 1\n",
            "amod": "new model 3\n",
            "dobj": "test model 2\ncompare model 1\ncompare result 1\n",
            "advmod": "carefully test 1\ncarefully compare 1\n",
            "year_token_counts_total": "2012 9\n2013 4\nunknown 4\n",
            "years/2012": "new model\t2\ntest model\t2\ncarefully test\t1\n",
            "years/2013": "new model\t1\ncompare model\t1\n",
        }
        for name, content in tables.items():
            (folder / f"{name}.txt").write_text(content, encoding="utf-8")
        outputs = self.root / "database", self.root / "flat_files"
        for ref, out in zip([self.db, folder], outputs):
            result = self.run_analysis(ref, out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("documents=1 short_documents=0 distinct_pairs=4", result.stdout)
        for report in ("documents.csv", "scores.csv", "summary.csv"):
            self.assertEqual((outputs[0] / report).read_bytes(), (outputs[1] / report).read_bytes())
        with (outputs[0] / "documents.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["words"], "9")
        self.assertEqual(rows[0]["windows"], "3")
        self.assertAlmostEqual(float(rows[0]["mean_pmi"]), math.log2(17 / 3))
        self.assertEqual(float(rows[0]["density_ratio"]), 1.0)
        self.assertEqual(float(rows[2]["density_ratio"]), 0.0)

    def test_analysis_without_annual_data_or_reference_keeps_unavailable_measures_blank(self):
        for mode, extra in [
            ("diversity", []),
            ("pmi", ["--reference", str(self.db), "--no-density", "--min-frequency", "1"]),
        ]:
            out = self.root / mode
            subprocess.run([
                sys.executable, "-m", "study", "analyze", str(TARGETS),
                "--output", str(out), "--window", "5", "--step", "2", *extra,
            ], cwd=ROOT, capture_output=True, check=True)
            with (out / "documents.csv").open(newline="", encoding="utf-8") as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row["mean_ttr"], "1.0")
            self.assertEqual(bool(row["mean_pmi"]), mode == "pmi")
            self.assertEqual(row["density_ratio"], "")

    def test_missing_year_or_bad_window_preserves_prior_results(self):
        out = self.root / "out"
        self.assertEqual(self.run_analysis(self.db, out).returncode, 0)
        original = (out / "documents.csv").read_bytes()
        for flags, message in [
            (["--years", "2011", "2013"], "missing annual token totals"),
            (["--window", "0"], "window and step"),
        ]:
            result = self.run_analysis(self.db, out, *flags)
            self.assertEqual(result.returncode, 1)
            self.assertIn(message, result.stderr)
            self.assertEqual((out / "documents.csv").read_bytes(), original)

    def test_target_excludes_punctuation_but_keeps_word_positions(self):
        words = read_words(TARGETS / "editorial.tsv")
        self.assertEqual(len(words), 9)
        self.assertEqual(words[0:4], [None, Pair("advmod_v", "carefully", "test"), None, AMOD])
        self.assertEqual(words[-1], Pair("dobj", "compare", "model"))

    def test_optional_annotation_reindexes_heads_and_keeps_roots(self):
        def word(i, lemma, pos, dep):
            return SimpleNamespace(
                i=i, text=lemma, lemma_=lemma, pos_=pos, dep_=dep, is_alpha=lemma.isalpha(),
                tag_=pos,
            )
        verb = word(6, "Test", "VERB", "ROOT")
        punct = word(7, ",", "PUNCT", "punct")
        obj = word(8, "model", "NOUN", "dobj")
        verb.head = obj.head = punct.head = verb
        doc = SimpleNamespace(sents=[[verb, punct, obj]])
        target = self.root / "target.tsv"
        target.write_text("".join(annotations(doc, lowercase=True)), encoding="utf-8")
        self.assertEqual(read_words(target), [None, Pair("dobj", "test", "model")])

    def test_model_loading_does_not_require_gpu_by_default(self):
        spacy = Mock()
        with patch.dict(sys.modules, {"spacy": spacy}):
            load_model("model", False)
            spacy.require_gpu.assert_not_called()
            load_model("model", True)
            spacy.require_gpu.assert_called_once_with()

    def test_preprocessing_handles_multiline_tags_and_oversized_lines(self):
        cleaned = clean_text("before<quote>two\nlines</quote>after")
        self.assertEqual(cleaned, "before __QUOTE_GAP__ after")
        path = self.root / "sample.txt"
        path.write_bytes("é\nsecond\n".encode())
        split_text(path, self.root, 3)
        pieces = sorted(self.root.glob("sample_p*.txt"))
        self.assertEqual(len(pieces), 2)
        self.assertEqual(b"".join(p.read_bytes() for p in pieces), path.read_bytes())
