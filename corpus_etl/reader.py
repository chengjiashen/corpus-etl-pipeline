"""Read the nine-column ENCOW layout used in the original study."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

YEAR = re.compile(r"""\blast_modified\s*=\s*["'](\d{4})""")
START = re.compile(r"<s(?:\s|>)")
UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Token:
    lemma: str
    pos: str
    head: int
    relation: str
    line: int
    alphabetic: bool = True


Sentence = dict[int, Token]
Pair = tuple[str, str, str]  # relation, first lemma, second lemma


def _validate(tokens: Sentence) -> None:
    for index, token in tokens.items():
        if token.head and token.head not in tokens:
            raise ValueError(f"line {token.line}: missing head {token.head}")
        if token.head == index:
            raise ValueError(f"line {token.line}: self-referencing token {index}")


def sentences(lines: Iterable[str]) -> Iterator[tuple[str, Sentence]]:
    """Accept sentence tags or a restart at index 1 in stripped exports."""
    year = UNKNOWN
    tokens: Sentence = {}
    for number, raw in enumerate(lines, 1):
        line = raw.rstrip("\r\n")
        if not line.strip():
            continue
        if "\t" not in line and line.lstrip().startswith("<") and line.rstrip().endswith(">"):
            tag = line.strip()
            if START.match(tag) or tag == "</s>":
                if tokens:
                    _validate(tokens)
                    yield year, tokens
                    tokens = {}
                match = YEAR.search(tag)
                year = match[1] if match else UNKNOWN
            continue

        fields = line.split("\t")
        if len(fields) != 9:
            raise ValueError(f"line {number}: expected 9 tab-separated fields, got {len(fields)}")
        try:
            index, head = int(fields[6]), int(fields[7])
        except ValueError as exc:
            raise ValueError(f"line {number}: invalid token or head index") from exc
        if index < 1 or head < 0:
            raise ValueError(f"line {number}: indices must be positive, except root head 0")
        if index == 1 and tokens:
            _validate(tokens)
            yield year, tokens
            tokens = {}
        if index in tokens:
            raise ValueError(f"line {number}: duplicate token index {index}")

        lemma, pos, relation = fields[2].strip(), fields[4].strip(), fields[8].strip()
        if not lemma or not pos or not relation:
            raise ValueError(f"line {number}: missing lemma, POS or dependency")
        tokens[index] = Token(lemma, pos, head, relation, number, fields[0].isalpha())

    if tokens:  # The last sentence may have no closing tag or trailing newline.
        _validate(tokens)
        yield year, tokens


ADVERB_HEADS = {"V": "advmod_v", "A": "advmod_adj", "R": "advmod_adv"}


def pair_at(token: Token, tokens: Sentence, *, allow_obj: bool = False) -> Pair | None:
    """Resolve the dependency at a single position without shifting word offsets."""
    if token.head == 0:
        return None
    head = tokens[token.head]
    if token.relation == "amod" and token.pos == "A" and head.pos == "N":
        return "amod", token.lemma, head.lemma
    if token.relation == "dobj" or (allow_obj and token.relation == "obj"):
        if token.pos == "N" and head.pos == "V":
            return token.relation, head.lemma, token.lemma
    if token.relation == "advmod" and token.pos == "R" and head.pos in ADVERB_HEADS:
        return ADVERB_HEADS[head.pos], token.lemma, head.lemma
    return None


def pairs(tokens: Sentence) -> Iterator[Pair]:
    """Order objects after verbs, and modifiers before their heads."""
    for token in tokens.values():
        pair = pair_at(token, tokens)
        if pair:
            yield pair
