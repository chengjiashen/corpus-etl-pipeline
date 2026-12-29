# Corpus ETL Pipeline

Turn dependency-annotated text into a SQLite database of word and phrase frequencies. The pipeline tracks each input file, replaces outdated counts in one transaction and exports a ranked CSV with association scores.

The original research compared word combinations in different kinds of English writing. To study a phrase like **new model**, we need to know how often its words occur together, how common each word is, and how the counts vary by year. This project builds the reference tables and uses them to score new documents.

## Run the demo

From the repository root, use Python 3.10+ with SQLite 3.25+ and the two synthetic files in [examples/encow](examples/encow). The demo uses only the standard library. No GPU, language model or corpus download is required.

```bash
python -m corpus_etl examples/encow
python examples/query.py
```

The first command creates `build/corpus.sqlite3` and `build/pairs.csv`. The second runs [a SQL window query](examples/top_pairs.sql) to find the most frequent pairs in each year, including ties.

```text
loaded=2 skipped=0 removed=0
sentences=4 tokens=17 pairs=9 undated=1
```

The CSV starts with the following rows.

| Relation | First lemma | Second lemma | Frequency | PMI (bits) |
| --- | --- | --- | ---: | ---: |
| amod | new | model | 3 | 2.5025 |
| dobj | test | model | 2 | 2.5025 |
| advmod_v | carefully | compare | 1 | 2.0875 |

**Try a rerun.** Repeat the first command. Both files should be skipped and the CSV should be identical. In a copy of the input directory, change `new` to `small` in the lemma column of `b.tsv`. Rerunning against that copy with the same output directory replaces just one file's counts. The frequency of `new model` drops from three to two.

## Score a separate document

The [study package](study) measures diversity, association strength and density for three types of word combinations. Use the reference database you just built and the [annotated target text](examples/targets/editorial.tsv).

```bash
python -m study analyze examples/targets --reference build/corpus.sqlite3 --output build/study --window 5 --step 2 --years 2012 2013 --min-frequency 1 --density-frequency 1 --min-pmi 2
```

This small example uses five-word windows. The nine-word text gives three overlapping windows. In each, *new model* occurs once and passes the demo thresholds. See `build/study/documents.csv` for the per-text measures, `summary.csv` for aggregate statistics and `scores.csv` for the evidence behind each pair.

The [study guide](research/README.md) lists the original 300-word settings, optional spaCy annotation and support for existing frequency tables.

## How it works

| Stage | Implementation | Design choice |
| --- | --- | --- |
| Read | [reader.py](corpus_etl/reader.py) | Stream one sentence at a time. Resolve head indices inside that sentence, including the final sentence at end of file. |
| Load | [load.py](corpus_etl/load.py) | Accumulate counts in batches of about 50,000 tokens. Use SQLite upserts to combine batches. |
| Reconcile | [schema.sql](corpus_etl/schema.sql) | Keep counts by source. Foreign keys remove the previous contribution of a changed file before its replacement is inserted. |
| Report | [report.py](corpus_etl/report.py) | Join pair and lemma totals in SQL, calculate pointwise mutual information (PMI) and replace the CSV only after writing it successfully. |

All source updates in a run share one transaction. If a later file contains a broken row or a missing head, the load fails with its path and line number. Earlier updates in that run roll back. CSV export happens after commit and can be retried by running the same command.

## Use your own data

```bash
python -m corpus_etl data/input --output build/my-corpus
python examples/query.py build/my-corpus/corpus.sqlite3
```

Use a dedicated output directory per dataset, outside the input directory. The loader recursively reads UTF-8 `.txt`, `.tsv` and their `.gz` variants. Inputs must follow the [nine-column format](docs/data.md). Raw prose needs dependency annotation first.

- A relative path identifies a source. The SHA-256 digest of its uncompressed bytes and the parser version determine whether to reprocess it.
- A rerun still reads the inputs to verify their contents and regenerates the report. It skips parsing and database writes for unchanged sources.
- If a source disappears, the run stops. Add `--prune` to remove its contributions intentionally. An empty input directory is always rejected.

See the [data and metric definitions](docs/data.md) for the tables, annual rates, treatment of missing years and differences from the research scripts.

## Verification

```bash
python -m unittest discover -s tests -v
python benchmarks/run.py
```

The [benchmark](benchmarks/run.py) generates four temporary files with **1,000,000 synthetic tokens**. It checks 200,000 sentences, 600,000 pair occurrences, 20,001 distinct pairs and byte-identical CSVs after a rerun.

| Run | Files parsed | Files skipped | Elapsed time in one local run |
| --- | ---: | ---: | ---: |
| Initial load and export | 4 | 0 | 7.105 s |
| Unchanged inputs and fresh export | 0 | 4 | 0.374 s |

Measured for [the initial ETL implementation](https://github.com/chengjiashen/phraseological-complexity-across-registers/tree/33d2fa97fffbea028843c56ce2b1b718fe3c76b4) on Linux with Python 3.12.16 and SQLite 3.55.0. Timings include CLI startup and CSV export, excluding input generation and verification. The data reuse a fixed sentence pattern with 10,000 different object lemmas. Real corpus throughput depends on vocabulary, compression and disk speed.

## Research background

[Phraseological Complexity across Registers](research/README.md) describes the original study and links to the preserved scripts. A [regression test](tests/test_legacy_measures.py) compares 18 measurements with the original scripts using the same synthetic dependency parse.
