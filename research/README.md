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

## Code and data

The [study scripts](scripts/README.md) are preserved for provenance. They contain machine-specific paths and some require a GPU, spaCy and external corpora. The [reference data notes](../data/reference/encow16ax/README.md) describe the original resources.

The [portable pipeline](../README.md) implements the reference counting stage and exposes the results through SQL and CSV. Its [metric definitions](../docs/data.md) document how the relation categories differ. Reproducing the full study requires the original datasets and downstream methods.
