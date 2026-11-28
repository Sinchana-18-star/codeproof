"""Module 6's evaluation: compare the original sample with each kind of change.

Run from the project root: python scripts/evaluate.py [--ai]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from codeproof import ai  # noqa: E402
from codeproof.project import analyze_project  # noqa: E402
from codeproof.similarity import _cosine, compare_projects  # noqa: E402


def load(name):
    folder = ROOT / "samples" / name
    files = {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*.py")}
    return analyze_project(files).sections


def main():
    use_ai = "--ai" in sys.argv
    samples = {name: load(name) for name in ("original", "renamed", "modified", "unrelated")}
    if use_ai and not all(ai.add_embeddings(sections) for sections in samples.values()):
        sys.exit("The AI model isn't available. Install requirements-ai.txt first.")

    print(f"{'Compared with original':<24}{'Jaccard':>9}{'Contained':>11}  Match types")
    for name, sections in samples.items():
        result = compare_projects(sections, samples["original"])
        kinds = sorted({match["kind"] for match in result["matches"]}) or ["none"]
        print(f"{name:<24}{result['score']:>9.0%}{result['containment']:>11.0%}  {', '.join(kinds)}")

    if use_ai:
        print("\nCosine similarity to the original (use this to set AI_THRESHOLD):")
        for name in ("renamed", "modified", "unrelated"):
            best = [
                max(_cosine(a["embedding"], b["embedding"]) for b in samples["original"])
                for a in samples[name]
            ]
            print(f"  {name:<12} best match per function: min {min(best):.3f}, max {max(best):.3f}")


if __name__ == "__main__":
    main()
