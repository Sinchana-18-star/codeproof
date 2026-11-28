"""Measure how often unrelated code passes the partial-match threshold.

Compares every function in a set of standard-library modules with every function in the
other modules, which are unrelated code, and counts false matches at each threshold.

Run from the project root: python scripts/calibrate.py
"""
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from codeproof.analyzer import analyze_python  # noqa: E402
from codeproof.fingerprints import GUARANTEE_THRESHOLD, KGRAM_SIZE, WINDOW  # noqa: E402
from codeproof.project import analyze_project  # noqa: E402
from codeproof.similarity import MODIFIED_THRESHOLD, _jaccard  # noqa: E402

MODULES = [
    "json/decoder.py", "csv.py", "textwrap.py", "shlex.py", "calendar.py", "fractions.py",
    "heapq.py", "bisect.py", "statistics.py", "ipaddress.py", "difflib.py", "gettext.py",
    "configparser.py", "argparse.py", "smtplib.py", "ftplib.py", "tarfile.py",
    "zipfile/__init__.py", "http/client.py", "logging/__init__.py", "pathlib/__init__.py",
    "pprint.py", "random.py", "string/__init__.py", "uuid.py", "base64.py", "pickle.py",
    "copy.py", "datetime.py", "_pydecimal.py",
]
THRESHOLDS = (0.2, 0.25, 0.3, 0.4, 0.5)


def main():
    root = Path(sysconfig.get_paths()["stdlib"])
    sections = []
    for module in MODULES:
        if (root / module).exists():
            sections += analyze_python(module, (root / module).read_bytes())
    grams = [set(section["kgrams"]) for section in sections]

    pairs = 0
    passing = dict.fromkeys(THRESHOLDS, 0)
    for i in range(len(sections)):
        for j in range(i + 1, len(sections)):
            if sections[i]["path"] == sections[j]["path"]:
                continue
            pairs += 1
            small, large = sorted((len(grams[i]), len(grams[j])))
            if small < min(THRESHOLDS) * large:
                continue  # Jaccard can't reach any threshold.
            score = _jaccard(grams[i], grams[j])
            for threshold in THRESHOLDS:
                passing[threshold] += score >= threshold

    print(f"k-gram size {KGRAM_SIZE}, window {WINDOW}: shared runs of {GUARANTEE_THRESHOLD}+ tokens always detected")
    print(f"{len(sections)} functions, {pairs:,} unrelated pairs\n")
    print("Threshold  Unrelated pairs passing")
    for threshold in THRESHOLDS:
        marker = "  <- in use" if threshold == MODIFIED_THRESHOLD else ""
        print(f"  {threshold:<8} {passing[threshold]:>6} ({passing[threshold] / pairs:.4%}){marker}")

    def load(name):
        folder = ROOT / "samples" / name
        return analyze_project({p.name: p.read_bytes() for p in folder.glob("*.py")}).sections

    original, modified = load("original"), load("modified")
    scores = sorted(
        max(_jaccard(set(a["kgrams"]), set(b["kgrams"])) for b in original) for a in modified
    )
    print(f"\nPartly edited sample functions score: {', '.join(f'{s:.2f}' for s in scores)}")


if __name__ == "__main__":
    main()
