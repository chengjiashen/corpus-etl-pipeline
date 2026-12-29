# Data and metric definitions

## Input

The loader accepts the nine tab-separated fields used in the original ENCOW16AX processing scripts. See [a.tsv](../examples/encow/a.tsv) for complete sentences. File boundaries must coincide with sentence boundaries.

| Column (1-based) | Value | Use |
| ---: | --- | --- |
| 1 | Surface form | Retained in input only |
| 2 | Detailed part of speech | Retained in input only |
| 3 | Lemma | Counted as supplied, preserving case |
| 4 | Other annotation | Ignored |
| 5 | Simplified part of speech | A, N, R and V select the dependency patterns |
| 6 | Other annotation | Ignored |
| 7 | Token index | Positive integer, local to the sentence |
| 8 | Head index | Zero for a root, otherwise another token in the sentence |
| 9 | Dependency | Selects the grammatical relation |

A sentence can be delimited by `<s last_modified="2012-06-08">` and `</s>`, or by token indices restarting at 1 in exports without tags. The first four digits of `last_modified` supply the year. Missing or unrecognized years are stored as `unknown`. Blank lines and other standalone markup lines are ignored.

Each token row contributes to the lemma counts and the year denominator, including punctuation if supplied. Empty files, malformed rows, missing required values, negative indices, duplicate indices within a sentence, missing heads and self-referencing heads fail the load. Index 1 starts a new sentence. The parser checks local references but does not validate the full dependency tree.

## Pair rules

| Dependency | Dependent → head | Output relation | Example in output order |
| --- | --- | --- | --- |
| amod | adjective → noun | amod | new model |
| dobj | noun → verb | dobj | test model |
| advmod | adverb → verb | advmod_v | carefully test |
| advmod | adverb → adjective | advmod_adj | highly unusual |
| advmod | adverb → adverb | advmod_adv | very carefully |

The original frequency script pooled the three adverb patterns. The original annual analysis used only adverbs modifying verbs. The new schema keeps all three distinguishable. Use `relation IN ('amod', 'dobj', 'advmod_v')` for the study's three main patterns. The pipeline counts the last sentence even when no new index or closing tag follows it.

## SQLite and CSV

| Object | Grain | Contents |
| --- | --- | --- |
| `sources` | One row per relative path | Digest and parser version |
| `year_counts` | Source and year | Sentence and token counts |
| `lemma_counts` | Source and lemma | Token frequency |
| `pair_counts` | Source, year, relation and ordered lemma pair | Occurrence count |
| `lemma_totals` | Lemma | Frequency across all files |
| `pair_totals` | Relation and ordered lemma pair | Frequency across files and years |
| `yearly_rates` | Known year, relation and ordered lemma pair | Count, annual tokens and occurrences per million |

Annual rates use the combined count divided by the combined token total for that year, multiplied by one million. Only observed combinations appear. Undated rows contribute to corpus totals but are excluded from annual rates.

`pairs.csv` includes every observed relation and ordered pair. For a pair of lemmas *x*, *y* in relation *r*, the score in bits is

```text
PMI = log2(count(r, x, y) × total tokens / (count(x) × count(y)))
```

For example, the sample contains 17 tokens, three instances each of *new* and *model*, and three `amod` links between them. The resulting score is log2(3 × 17 / 9), or 2.5025 bits. Scores for rare pairs can be high. Apply a frequency cutoff before interpreting them. The original moving-window study imposed additional filters and used a separate target corpus.

## Operational limits

Run one writer per output directory and keep the input stable during a load. An existing changed file is read twice, once for comparison and again to parse and record its actual content. Python holds a sentence and a batch of counters in memory. SQLite may use temporary disk space for aggregation, sorting and the transaction journal. The demonstration uses synthetic data. Validation against the complete licensed corpus remains open.
