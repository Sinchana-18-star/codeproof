"""Compare a project's sections with those of registered projects.

The project score is Jaccard similarity, J(A, B) = |A n B| / |A u B|, where A and B
are the two sets of sections. A partly edited section counts as a partial member of
the intersection, so when every match is identical this is plain Jaccard.
"""
from __future__ import annotations

import math

# Measured on 30 standard-library modules: 18 of about 815,000 unrelated function pairs
# reach 0.3, while functions in samples/modified score 0.4 to 0.8.
MODIFIED_THRESHOLD = 0.3
# CodeBERT rates nearly all code as similar: 57% of unrelated standard-library pairs
# reach 0.97. Only 5 of 41,609 reach this value, so it rarely accuses anyone wrongly,
# but it also misses true rewrites, which score 0.95 to 0.99. See the README.
AI_THRESHOLD = 0.997


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    shared = len(a & b)
    return shared / (len(a) + len(b) - shared)


def _cosine(a: list[float], b: list[float]) -> float:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / norm if norm else 0.0


def _pair(a: dict, b: dict, a_grams: set[str], b_grams: set[str]) -> tuple[float, str] | None:
    """Similarity and match kind for two sections, or None if they don't match."""
    if a.get("language", "python") != b.get("language", "python"):
        return None
    if a["exact_hash"] == b["exact_hash"]:
        return 1.0, "exact"
    if a["structural_hash"] == b["structural_hash"]:
        return 1.0, "renamed"

    score = _jaccard(a_grams, b_grams)
    if score >= MODIFIED_THRESHOLD:
        return score, "modified"

    if a.get("embedding") and b.get("embedding"):
        cosine = _cosine(a["embedding"], b["embedding"])
        if cosine >= AI_THRESHOLD:
            # Rescale so an AI match sits on the same scale as a partial match.
            return MODIFIED_THRESHOLD + (1 - MODIFIED_THRESHOLD) * (cosine - AI_THRESHOLD) / (1 - AI_THRESHOLD), "ai"
    return None


def compare_projects(submitted: list[dict], registered: list[dict]) -> dict:
    """One-to-one matches between two section lists, with the project-level scores."""
    if not submitted or not registered:
        return {"score": 0.0, "containment": 0.0, "matches": []}

    a_grams = [set(section["kgrams"]) for section in submitted]
    b_grams = [set(section["kgrams"]) for section in registered]

    candidates = []
    for i, a in enumerate(submitted):
        for j, b in enumerate(registered):
            result = _pair(a, b, a_grams[i], b_grams[j])
            if result:
                candidates.append((result[0], result[1], i, j))
    candidates.sort(key=lambda item: (-item[0], item[2], item[3]))

    used_a: set[int] = set()
    used_b: set[int] = set()
    matches = []
    for score, kind, i, j in candidates:
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        a, b = submitted[i], registered[j]
        matches.append({
            "kind": kind,
            "score": round(score, 4),
            "submitted": _location(a),
            "registered": _location(b),
        })

    shared = sum(match["score"] for match in matches)
    return {
        "score": shared / (len(submitted) + len(registered) - shared),
        # Jaccard is low when a small project is copied into a big one. This is the
        # share of the submission that matches, which still shows that case.
        "containment": shared / len(submitted),
        "matches": sorted(matches, key=lambda m: (m["submitted"]["path"], m["submitted"]["line"])),
    }


def _location(section: dict) -> dict:
    return {"path": section["path"], "name": section["name"], "line": section["start_line"]}
