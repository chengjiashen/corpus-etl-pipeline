"""Study measures. Each position represents one alphabetic token in a text."""

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean
from typing import NamedTuple

RELATIONS = ("amod", "advmod", "dobj")


class Pair(NamedTuple):
    kind: str
    first: str
    second: str

    @property
    def group(self) -> str:
        if self.kind.startswith("advmod_"):
            return "advmod"
        return "dobj" if self.kind == "obj" else self.kind

    @property
    def key(self) -> tuple[str, str]:
        return self.first, self.second


@dataclass(frozen=True)
class Score:
    pmi: float | None = None
    qualified: bool | None = False
    frequency: int = 0
    pooled_frequency: int = 0
    pooled_pmi: float | None = None
    dispersion: float | None = None


@dataclass(frozen=True)
class Summary:
    relation: str
    windows: int
    mean_types: float | None
    mean_tokens: float | None
    mean_ttr: float | None
    mean_pmi: float | None
    mean_qualified: float | None
    density_ratio: float | None


def juilland_d(values: Sequence[float]) -> float | None:
    """Juilland's D on annual rates, including zero years."""
    if len(values) < 2:
        return None
    mean = fmean(values)
    if mean == 0:
        return 0.0
    variance = fmean((value - mean) ** 2 for value in values)
    return 1 - math.sqrt(variance / (len(values) - 1)) / mean


def _mean(values: list[float]) -> float | None:
    return fmean(values) if values else None


def summarize(
    words: Sequence[Pair | None],
    scores: Mapping[Pair, Score],
    window: int = 300,
    step: int = 10,
    *,
    density: bool = True,
) -> list[Summary]:
    """Average within windows first, then weight each eligible window equally."""
    if window < 1 or step < 1:
        raise ValueError("window and step must be positive")
    starts = range(0, len(words) - window + 1, step)
    results = []
    unscored = Score()
    for relation in RELATIONS:
        types, tokens, ratios, associations, qualified, densities = [], [], [], [], [], []
        for start in starts:
            occurrences = Counter(
                p for p in words[start:start + window] if p and p.group == relation
            )
            # Diversity pools all adverb heads. Only density accepts the obj alias.
            diversity = Counter()
            pmi_sum = 0.0
            scored_count = denominator = numerator = 0
            for pair, count in occurrences.items():
                if pair.kind != "obj":
                    diversity[pair.key] += count
                if pair.kind in {"advmod_adj", "advmod_adv"}:
                    continue
                score = scores.get(pair, unscored)
                if pair.kind != "obj" and score.pmi is not None:
                    pmi_sum += score.pmi * count
                    scored_count += count
                denominator += count
                if score.qualified:
                    numerator += count
            types.append(len(diversity))
            tokens.append(diversity.total())
            if tokens[-1]:
                ratios.append(types[-1] / tokens[-1])
            if scored_count:
                associations.append(pmi_sum / scored_count)
            if density:
                qualified.append(numerator)
                densities.append(numerator / denominator if denominator else 0.0)
        results.append(Summary(
            relation, len(starts), _mean(types), _mean(tokens), _mean(ratios),
            _mean(associations), _mean(qualified), _mean(densities),
        ))
    return results
