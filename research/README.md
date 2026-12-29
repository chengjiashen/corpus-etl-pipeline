# Phraseological Complexity across Registers

This study investigates how expert writers and learners of English as a foreign language use word combinations in argumentative and scientific writing.

## Research questions

1. How well do the selected measures capture phraseological patterns across registers?
2. How do expert writers differ between argumentative and scientific writing?
3. To what extent do learners adjust their phraseology to register?
4. How does this sensitivity vary across proficiency levels?

## Measures

The analysis examines adjective–noun combinations, adverbs modifying verbs and verb–object combinations. It measures diversity through types, tokens and type–token ratios, sophistication through pointwise mutual information, and density through counts and proportions of qualifying combinations.

To reduce the influence of text length, several measures use 300-word windows advanced by 10 words. Window values are averaged within each text. ENCOW16AX supplies the principal reference frequencies and dispersion data.

## Run the analysis

Run commands from the repository root with Python 3.10 or later. Each target file is one document. The analysis reads UTF-8 `.tsv` files recursively in the [nine-column format](../docs/data.md). Only alphabetic surface forms occupy window positions. A pair belongs to the window containing its dependent token, even if its head lies outside that window.

For a small working example with synthetic data, see the [end-to-end demo](../README.md#score-a-separate-document). The commands below assume your own local data.

| Available input | Command |
| --- | --- |
| Annotated texts only | `python -m study analyze data/targets --output build/diversity` |
| Texts and a frequency folder, without annual files | `python -m study analyze data/targets --reference data/reference/encow16ax --no-density --output build/pmi` |
| Texts and a complete SQLite reference | `python -m study analyze data/targets --reference build/corpus.sqlite3 --output build/analysis` |
| Texts and complete text tables | `python -m study analyze data/targets --reference data/reference/encow16ax --output build/analysis` |

### Original settings

| Option | Default | Meaning |
| --- | ---: | --- |
| `--window` | 300 | Alphabetic words per complete window |
| `--step` | 10 | Number of words to advance |
| `--min-frequency` | 5 | Minimum relation-specific reference count for PMI |
| `--density-frequency` | 9538 | Minimum pooled reference count for density |
| `--min-pmi` | 3 | Minimum pooled PMI in bits for density |
| `--min-d` | 0.45 | Minimum Juilland's D for density |
| `--years` | 2000 2014 | First and last calendar years, inclusive |

The frequency threshold of 9,538 belongs to the original study. Reconsider it for a reference corpus of a different size. Run `python -m study analyze --help` to see all options.

### Reading the results

- **documents.csv** contains one row per document and relation. It reports mean type and token counts, type–token ratio (TTR), PMI, qualifying occurrences and density ratio. A word with no matching dependency still occupies one window position.
- **summary.csv** reports document counts, mean, median, population standard deviation and interquartile range. Documents receive equal weight. Missing values are excluded separately for each measure.
- **scores.csv** records reference frequencies, PMI and dispersion for distinct target combinations. It contains only a header in diversity-only mode. The `qualified` flag describes pooled evidence. The relation rules below determine whether a given occurrence enters density.

A window without a matching structure contributes zero to type and token counts and the density ratio. It has no TTR. A window with no eligible PMI values is excluded from that mean. Texts shorter than one window retain a row with zero windows and blank measures. This makes missing evidence explicit where the old scripts could divide by zero or substitute a density of zero.

Diversity includes adverbs modifying adjectives, verbs and other adverbs, pooled by the ordered lemmas. Window PMI and density use adverbs modifying verbs only. Density accepts both `obj` and `dobj` in target annotations. Other measures use `dobj`. The [regression test](../tests/test_legacy_measures.py) checks these measures against the original calculations on nine overlapping windows of a fixed synthetic text.

The PMI analysis uses frequencies for the matching relation. Density combines counts for the same ordered lemmas across the three relation tables. Each annual rate is the observed count per million tokens, including zero when the pair is absent that year. A missing annual denominator stops the calculation. Juilland's D is one minus the population standard deviation divided by the mean and by the square root of the number of years minus one. All-zero rates give zero dispersion.

### Reuse existing reference files

The [reference notes](../data/reference/encow16ax/README.md) describe the original data. Use the folder containing the following whitespace-delimited UTF-8 tables as `--reference`.

| Path | Fields |
| --- | --- |
| `lemma.txt` | lemma, frequency |
| `amod.txt`, `advmod.txt`, `dobj.txt` | first lemma, second lemma, frequency |
| `year_token_counts_total.txt` | year, token count |
| `years/2000.txt` through `years/2014.txt` | first lemma, second lemma, pooled annual count |

Set `--year-dir` and `--year-sizes` to use different locations. The loader scans each reference table once and retains counts for target vocabulary. A SQLite reference uses a temporary table of requested combinations and opens the database read-only. Keep target files stable during analysis because the first pass collects the vocabulary and the second scores documents.

## Optional preparation of raw text

The following utilities process the top-level `.txt` files in a folder. Give each step a new or empty output directory.

```bash
python -m study clean data/raw --output build/clean
python -m study annotate build/clean --output build/targets --model en_core_web_trf
python -m study analyze build/targets --output build/diversity
```

Cleaning is optional. It replaces `section`, `quote` and `mentioned` elements with the original VESPA boundary markers. Only annotation needs spaCy and an installed English pipeline. To install the optional dependencies and original model, run `python -m pip install ".[nlp]"` and `python -m spacy download en_core_web_trf`. CPU execution is the default. Use `--gpu` to require a configured GPU or `--model` to select an installed model. Different models can produce different parses.

Annotation emits alphabetic tokens, renumbers sentence heads and preserves lemma case unless `--lowercase` is set. For raw reference material, feed the annotated files into `python -m corpus_etl`. Those files have no year metadata, so use `--no-density` unless you have dated input.

For large **raw reference** files, `python -m study split data/raw-reference --output build/parts --kib 500` splits on line boundaries. A long line stays intact. Avoid splitting target documents or annotated TSVs because this would change the analysis unit or interrupt a sentence.

## Where the original scripts went

The [original files at c5cf8d0](https://github.com/chengjiashen/phraseological-complexity-across-registers/tree/c5cf8d05968348bdbe77ec4578658fe45df1c207/scripts) remain available for reproducing the historical workflow. The table maps all nine scripts to their current implementations.

| Original | Current implementation |
| --- | --- |
| `tagged_material_removal`, `txt_split.py` | [Text preparation](../study/prepare.py) |
| `reference_corpora_processing.py` | [Annotation](../study/prepare.py) and [reference loading](../corpus_etl/load.py) |
| `ENCOW_processing.py`, `ENCOW_Dispersion.py` | [Dependency extraction](../corpus_etl/reader.py) and [SQL aggregation](../corpus_etl/schema.sql) |
| `types,tokens,ratios.py`, `MI_comparisons.py`, `Density.py` | [Window measures](../study/metrics.py) and [reference scores](../study/reference.py) |
| `Discussion.py` | [Distinct pair report](../study/report.py) |

The automated checks use synthetic documents and controlled annotations. Full reproduction requires the original datasets, model and preprocessing decisions.
