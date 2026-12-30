# Corpus ETL Pipeline

[![Pipeline tests](https://github.com/chengjiashen/phraseological-complexity-across-registers/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/chengjiashen/phraseological-complexity-across-registers/actions/workflows/tests.yml)
**Python 3.10+** · **SQLite** · [Data model](docs/data.md) · [Study guide](research/README.md) · [Benchmark](#benchmark)

Build a searchable reference corpus from dependency-annotated text. The pipeline streams files, updates only changed sources and exports phrase frequencies and association scores. A separate analysis module uses those counts to compare English writing across registers.

## Quick start

Run from the repository root with Python 3.10+ and SQLite 3.25+. The included sample uses the standard library and synthetic annotations. No downloads or GPU are needed.

```bash
python -m corpus_etl examples/encow
python examples/query.py
```

The first command loads two files into `build/corpus.sqlite3` and exports `build/pairs.csv`. The [SQL query](examples/top_pairs.sql) then ranks phrases by year, keeping ties.

| Phrase | Dependency | Occurrences | Pointwise mutual information (bits) |
| --- | --- | ---: | ---: |
| new model | amod | 3 | 2.5025 |
| test model | dobj | 2 | 2.5025 |
| carefully compare | advmod_v | 1 | 2.0875 |

These are the first three rows of the CSV, with the two lemma columns combined for display.

## How updates work

| Stage | Implementation | Behavior |
| --- | --- | --- |
| Parse | [reader.py](corpus_etl/reader.py) | Stream one sentence at a time, validate token indices and resolve dependency pairs. |
| Load | [load.py](corpus_etl/load.py) | Check file digests and parser versions. Flush batches of about 50,000 tokens using SQLite upserts. |
| Aggregate | [schema.sql](corpus_etl/schema.sql) | Track each file's contribution to lemma counts, pair counts and annual rates. |
| Export | [report.py](corpus_etl/report.py) | Join counts in SQL, calculate association scores and replace the CSV after a successful write. |

**Rerun the first command.** The log should show `loaded=0 skipped=2 removed=0`. The loader checks both files and regenerates the same CSV. When one file changes, the loader replaces just its counts. A malformed record rolls back the entire load and reports the file and line number.

<details>
<summary>Use your own data or test a changed file</summary>

Use a dedicated output directory per dataset, outside the input directory. The loader recursively reads UTF-8 `.txt`, `.tsv` and their `.gz` variants in the [nine-column format](docs/data.md). For raw prose, start with [optional spaCy annotation](research/README.md#optional-preparation-of-raw-text).

```bash
python -m corpus_etl data/input --output build/my-corpus
python examples/query.py build/my-corpus/corpus.sqlite3
```

To test an update, copy the two example files to `data/input` and run the commands above. Change the lemma `new` to `small` in column three of `b.tsv` and rerun. The frequency of *new model* drops from three to two.

A source is identified by its relative path. The loader hashes the uncompressed bytes with SHA-256. Missing files stop the load unless you pass `--prune` to remove their counts. An empty input directory is always rejected. If CSV export fails after the database commits, correct the output path or permissions and rerun.

</details>

## Score a separate document

The [analysis package](study) measures diversity, association strength and density in moving windows. Use the database from the quick start and the [nine-word target document](examples/targets/editorial.tsv).

```bash
python -m study analyze examples/targets --reference build/corpus.sqlite3 \
  --output build/study --window 5 --step 2 --years 2012 2013 \
  --min-frequency 1 --density-frequency 1 --min-pmi 2
```

The example uses three overlapping five-word windows. The pair *new model* occurs once in each window and meets the demo thresholds. See `build/study/documents.csv` for per-text measures, `summary.csv` for aggregate statistics and `scores.csv` for the evidence behind each pair.

The [original study](research/README.md) used 300-word windows with a step of 10. A [regression test](tests/test_legacy_measures.py) compares 18 measurements with the original scripts on a fixed synthetic parse.

## Benchmark

```bash
python -m unittest discover -s tests -v
python benchmarks/run.py
```

The [benchmark](benchmarks/run.py) generates **1,000,000 synthetic tokens** across four files. It verifies 200,000 sentences, 600,000 pair occurrences, 20,001 distinct pairs and byte-identical CSVs on rerun.

| Run | Files parsed | Files skipped | Elapsed time |
| --- | ---: | ---: | ---: |
| Initial load and export | 4 | 0 | 5.910 s |
| Unchanged inputs and fresh export | 0 | 4 | 0.270 s |

One [local run](https://github.com/chengjiashen/phraseological-complexity-across-registers/tree/e10c5259a7473642a017c79c1afa88aeb7bc5410) on Linux with Python 3.12.16 and SQLite 3.55.0. Times include CLI startup and CSV export, excluding input generation and validation. The synthetic data repeat one sentence pattern with 10,000 object lemmas. Real corpus throughput depends on vocabulary, compression and disk speed.
