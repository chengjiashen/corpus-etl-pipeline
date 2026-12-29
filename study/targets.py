"""Read one target document at a time, keeping each dependency at its dependent."""

from pathlib import Path

from corpus_etl.reader import pair_at, sentences

from .metrics import Pair


def read_words(path: Path) -> list[Pair | None]:
    words = []
    try:
        with path.open(encoding="utf-8-sig") as stream:
            for _, tokens in sentences(stream):
                for token in tokens.values():
                    if not token.alphabetic:
                        continue
                    if token.head and not tokens[token.head].alphabetic:
                        words.append(None)
                        continue
                    pair = pair_at(token, tokens, allow_obj=True)
                    words.append(Pair(*pair) if pair else None)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if not words:
        raise ValueError(f"{path}: no alphabetic words")
    return words
