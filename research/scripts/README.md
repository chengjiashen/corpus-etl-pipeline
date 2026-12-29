# Original study scripts

These files preserve the original research code. They assume local paths, external reference tables and, in several cases, a GPU-enabled spaCy environment. Start with the [portable example](../../README.md) to run the reference counting stage.

| File | Study task |
| --- | --- |
| [tagged_material_removal](tagged_material_removal) | Replace selected VESPA markup with boundary markers. |
| [txt_split.py](txt_split.py) | Split large text files at line boundaries. |
| [reference_corpora_processing.py](reference_corpora_processing.py) | Extract lemmas and dependency pairs from raw reference text using spaCy. |
| [ENCOW_processing.py](ENCOW_processing.py) | Count lemmas and pairs in annotated reference files. |
| [ENCOW_Dispersion.py](ENCOW_Dispersion.py) | Group selected pair counts by year. |
| [types,tokens,ratios.py](types,tokens,ratios.py) | Compute moving-window diversity measures. |
| [MI_comparisons.py](MI_comparisons.py) | Compare association scores across moving windows. |
| [Density.py](Density.py) | Filter combinations by frequency, association and dispersion to estimate density. |
| [Discussion.py](Discussion.py) | Explore association scores for individual combinations. |
