import unittest

from corpus_etl.reader import pairs, sentences


def row(i, lemma, pos, head, relation):
    return f"{lemma}\t_\t{lemma}\t_\t{pos}\t_\t{i}\t{head}\t{relation}"


class SentenceTests(unittest.TestCase):
    def test_reset_and_eof_without_tags_or_newline(self):
        rows = [row(1, "new", "A", 2, "amod"), row(2, "model", "N", 0, "root")]
        result = [(year, list(pairs(s))) for year, s in sentences(rows * 2)]
        self.assertEqual(result, [("unknown", [("amod", "new", "model")])] * 2)

    def test_year_boundaries_and_forward_heads(self):
        tokens = [row(1, "test", "V", 0, "root"), row(2, "model", "N", 1, "dobj")]
        lines = [
            '<doc>', '<s last_modified="2012-01-01"> ', *tokens,
            '<s last_modified="unknown">', *tokens, "</s>", "",
            "<s>", *tokens, "</s>", "</doc>",
        ]
        result = [(year, list(pairs(s))) for year, s in sentences(lines)]
        self.assertEqual([year for year, _ in result], ["2012", "unknown", "unknown"])
        for _, found in result:
            self.assertEqual(found, [("dobj", "test", "model")])

    def test_adverb_heads_are_distinct_and_nonmatching_pos_is_ignored(self):
        rows = [
            row(1, "very", "R", 2, "advmod"),
            row(2, "carefully", "R", 3, "advmod"),
            row(3, "check", "V", 0, "root"),
            row(4, "highly", "R", 5, "advmod"),
            row(5, "unusual", "A", 6, "amod"),
            row(6, "result", "N", 3, "dobj"),
            row(7, "extra", "N", 6, "amod"),
        ]
        _, words = next(sentences(rows))
        self.assertEqual(list(pairs(words)), [
            ("advmod_adv", "very", "carefully"),
            ("advmod_v", "carefully", "check"),
            ("advmod_adj", "highly", "unusual"),
            ("amod", "unusual", "result"),
            ("dobj", "check", "result"),
        ])

    def test_invalid_input_includes_line_number(self):
        first = row(1, "a", "N", 0, "root")
        second = row(2, "b", "N", 1, "other")
        cases = [
            (["bad"], "line 1: expected 9"),
            ([row("x", "a", "N", 0, "root")], "line 1: invalid token"),
            ([first, row(2, "a", "N", -1, "x")], "line 2: indices"),
            ([first, row(2, "", "N", 1, "other")], "line 2: missing lemma"),
            ([first, second, second], "line 3: duplicate token"),
            ([first, row(2, "a", "N", 2, "dobj")], "line 2: self-referencing"),
            ([first, row(2, "a", "N", 3, "dobj")], "line 2: missing head"),
        ]
        for lines, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                list(sentences(lines))
