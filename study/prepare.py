"""Optional raw-text steps. Only annotation needs spaCy and an installed model."""

import re
from collections.abc import Iterator
from pathlib import Path

TAGS = ("section", "quote", "mentioned")
POS = {"ADJ": "A", "ADV": "R", "VERB": "V", "NOUN": "N"}


def clean_text(text: str) -> str:
    """Keep the original VESPA boundary markers for removed material."""
    for tag in TAGS:
        text = re.sub(
            rf"<{tag}>.*?</{tag}>", f" __{tag.upper()}_GAP__ ", text, flags=re.DOTALL
        )
    return text


def split_text(path: Path, output: Path, limit: int) -> None:
    """Split raw UTF-8 by byte budget, allowing an oversized line to stand alone."""
    if limit <= 0:
        raise ValueError("the byte limit must be positive")
    chunk = bytearray()
    part = 1
    with path.open("rb") as stream:
        for line in stream:
            line.decode("utf-8")
            if chunk and len(chunk) + len(line) > limit:
                (output / f"{path.stem}_p{part:03d}.txt").write_bytes(chunk)
                part += 1
                chunk.clear()
            chunk.extend(line)
    if chunk:
        (output / f"{path.stem}_p{part:03d}.txt").write_bytes(chunk)


def load_model(name: str, gpu: bool):
    try:
        import spacy
    except ImportError as exc:
        raise ValueError("annotation needs spaCy and an installed English model") from exc
    if gpu:
        spacy.require_gpu()
    return spacy.load(name)


def annotations(doc, lowercase: bool = False) -> Iterator[str]:
    """Keep alphabetic words and map spaCy document offsets to local indices."""
    for sentence in doc.sents:
        words = [token for token in sentence if token.is_alpha]
        if not words:
            continue
        indices = {token.i: i for i, token in enumerate(words, 1)}
        yield "<s>\n"
        for token in words:
            index = indices[token.i]
            head = indices.get(token.head.i, 0)
            lemma = token.lemma_.lower() if lowercase else token.lemma_
            pos = POS.get(token.pos_, "_")
            fields = (
                token.text, token.tag_, lemma, "_", pos, "_", str(index),
                str(0 if head == index else head), token.dep_,
            )
            yield "\t".join(fields) + "\n"
        yield "</s>\n"


def prepare(args) -> None:
    files = sorted(args.input.glob("*.txt"))
    if not files:
        raise ValueError(f"{args.input}: no raw .txt files")
    if args.output.exists() and any(args.output.iterdir()):
        raise ValueError("use a new or empty output directory for text preparation")
    nlp = load_model(args.model, args.gpu) if args.command == "annotate" else None
    args.output.mkdir(parents=True, exist_ok=True)
    for path in files:
        if args.command == "split":
            split_text(path, args.output, args.kib * 1024)
        elif args.command == "clean":
            text = clean_text(path.read_text(encoding="utf-8-sig"))
            (args.output / path.name).write_text(text, encoding="utf-8")
        else:
            doc = nlp(path.read_text(encoding="utf-8-sig"))
            with (args.output / f"{path.stem}.tsv").open("w", encoding="utf-8") as out:
                out.writelines(annotations(doc, args.lowercase))
    print(f"{args.command}: {len(files)} input files")
