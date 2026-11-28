"""Fingerprints shared by every language.

Each section gets three, from strictest to loosest:

* ``exact_hash``: same code, ignoring formatting and comments.
* ``structural_hash``: same structure, ignoring identifier names and literal values.
  Catches renamed copies.
* ``kgrams``: winnowed hashes of overlapping token runs (Schleimer, Wilkerson and Aiken,
  "Winnowing: Local Algorithms for Document Fingerprinting", SIGMOD 2003, the algorithm
  behind MOSS). Catches copies that were partly edited.
"""
from __future__ import annotations

import hashlib

KGRAM_SIZE = 10
WINDOW = 4
# Winnowing guarantees that any shared run of at least this many tokens is detected.
GUARANTEE_THRESHOLD = WINDOW + KGRAM_SIZE - 1
# Tiny functions (getters, one-line wrappers) look alike in unrelated projects, so
# they would only produce false matches.
MIN_TOKENS = 30


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _kgram_hashes(tokens: list[str]) -> list[int]:
    # Identifiers are numbered by first appearance, so one line added at the top of a
    # function would renumber everything after it. Runs must not depend on the numbers.
    plain = ["ID" if token.startswith("ID") else token for token in tokens]
    size = min(KGRAM_SIZE, len(plain))
    return [
        int.from_bytes(
            hashlib.blake2b(" ".join(plain[i : i + size]).encode(), digest_size=8).digest(), "big"
        )
        for i in range(len(plain) - size + 1)
    ]


def winnow(tokens: list[str]) -> list[str]:
    """Keeps the smallest hash in every window of WINDOW consecutive k-gram hashes.

    On ties the rightmost is kept, as in the paper, so runs of equal hashes don't
    inflate the selection.
    """
    hashes = _kgram_hashes(tokens)
    if len(hashes) <= WINDOW:
        return [f"{min(hashes):016x}"] if hashes else []
    selected = set()
    for start in range(len(hashes) - WINDOW + 1):
        window = hashes[start : start + WINDOW]
        smallest = min(window)
        selected.add(start + WINDOW - 1 - window[::-1].index(smallest))
    return sorted({f"{hashes[position]:016x}" for position in selected})


def make_section(
    *, path: str, name: str, language: str, tokens: list[str], exact_text: str,
    source: str, start_line: int, end_line: int,
) -> dict | None:
    if len(tokens) < MIN_TOKENS:
        return None
    return {
        "path": path,
        "name": name,
        "language": language,
        "start_line": start_line,
        "end_line": end_line,
        "exact_hash": sha256(exact_text),
        "structural_hash": sha256(" ".join(tokens)),
        "token_count": len(tokens),
        "kgrams": winnow(tokens),
        "source": source,
    }
