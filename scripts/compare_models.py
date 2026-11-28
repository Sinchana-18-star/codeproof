"""Compare embedding models on detecting rewritten code.

For each model and pooling method, the threshold is set from negatives alone, so that 0.1%
of unrelated pairs pass it. Recall is then how many true rewrites clear that threshold. The
best setup is picked on half of the rewrites and reported on the other half.

Run from the project root: python scripts/compare_models.py [model ...]
Naming models runs only those and keeps earlier results for the rest.
"""
import json
import os
import random
import sys
import sysconfig
from pathlib import Path

import torch
from transformers import AutoModel, AutoTokenizer

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark_data import LOOKALIKES, REWRITES  # noqa: E402
from codeproof.analyzer import analyze_python  # noqa: E402

MODELS = [
    "microsoft/codebert-base",
    "microsoft/graphcodebert-base",
    "microsoft/unixcoder-base",
    "Lazyhope/unixcoder-clone-detection",
    "flax-sentence-embeddings/st-codesearch-distilroberta-base",
    "Shuu12121/CodeSearch-ModernBERT-Crow-Plus",
]
STDLIB_MODULES = [
    "csv.py", "textwrap.py", "shlex.py", "calendar.py", "fractions.py", "heapq.py",
    "statistics.py", "ipaddress.py", "difflib.py", "gettext.py", "configparser.py",
    "smtplib.py", "ftplib.py", "pprint.py", "random.py", "uuid.py", "base64.py", "copy.py",
]
TARGET_FALSE_MATCH_RATE = 0.001
BATCH_SIZE = 16
OUTPUT = ROOT / "instance" / "model_comparison.json"


def stdlib_functions(limit=200):
    root = sysconfig.get_paths()["stdlib"]
    functions = []
    for module in STDLIB_MODULES:
        data = Path(root, module).read_bytes()
        functions += [
            (module, section["source"]) for section in analyze_python(module, data)
            if 40 <= section["token_count"] <= 400
        ]
    random.Random(1).shuffle(functions)
    return functions[:limit]


def embed(tokenizer, model, sources, pooling):
    vectors = []
    for start in range(0, len(sources), BATCH_SIZE):
        batch = tokenizer(
            sources[start : start + BATCH_SIZE], padding=True, truncation=True,
            max_length=512, return_tensors="pt",
        )
        with torch.no_grad():
            hidden = model(**batch).last_hidden_state
        if pooling == "cls":
            pooled = hidden[:, 0]
        else:
            mask = batch["attention_mask"].unsqueeze(-1)
            pooled = (hidden * mask).sum(1) / mask.sum(1)
        vectors.append(torch.nn.functional.normalize(pooled, dim=1))
    return torch.cat(vectors)


def auc(positives, negatives):
    wins = (positives.unsqueeze(1) > negatives.unsqueeze(0)).float().mean()
    ties = (positives.unsqueeze(1) == negatives.unsqueeze(0)).float().mean()
    return (wins + ties / 2).item()


def evaluate(left, right, hard_left, hard_right, stdlib, stdlib_paths):
    count = len(REWRITES)
    positive = (left * right).sum(1)

    # Wrong pairs from the same set: the same size and style as the true pairs.
    crossed = left @ right.T
    wrong_pairs = crossed[~torch.eye(count, dtype=torch.bool)]

    similarity = stdlib @ stdlib.T
    wanted = [
        similarity[i, j].item()
        for i in range(len(stdlib_paths)) for j in range(i + 1, len(stdlib_paths))
        if stdlib_paths[i] != stdlib_paths[j]
    ]
    unrelated = torch.tensor(wanted, dtype=wrong_pairs.dtype)

    negatives = torch.cat([wrong_pairs, unrelated])
    threshold = torch.quantile(negatives.double(), 1 - TARGET_FALSE_MATCH_RATE).item()
    lookalike = (hard_left * hard_right).sum(1)

    dev = list(range(0, count, 2))
    test = list(range(1, count, 2))
    return {
        "threshold": round(threshold, 4),
        "auc_wrong_pairs": round(auc(positive, wrong_pairs), 4),
        "recall_dev": round((positive[dev] >= threshold).float().mean().item(), 3),
        "recall_test": round((positive[test] >= threshold).float().mean().item(), 3),
        "lookalikes_flagged": int((lookalike >= threshold).sum()),
        "rewrite_min": round(positive.min().item(), 3),
        "rewrite_median": round(positive.median().item(), 3),
        "wrong_pair_median": round(wrong_pairs.median().item(), 3),
        "wrong_pair_max": round(wrong_pairs.max().item(), 3),
    }


def main():
    torch.set_num_threads(max(1, (os.cpu_count() or 2) - 1))
    stdlib_items = stdlib_functions()
    stdlib_paths = [path for path, _ in stdlib_items]
    stdlib_sources = [source for _, source in stdlib_items]
    print(f"{len(REWRITES)} rewrites, {len(LOOKALIKES)} lookalikes, {len(stdlib_items)} stdlib functions", flush=True)

    names = sys.argv[1:] or MODELS
    results = json.loads(OUTPUT.read_text(encoding="utf-8")) if sys.argv[1:] and OUTPUT.exists() else {}
    for name in names:
        results = {key: value for key, value in results.items() if not key.startswith(name)}
        try:
            # Models that would need to run code from their repository are refused.
            tokenizer = AutoTokenizer.from_pretrained(name, trust_remote_code=False)
            model = AutoModel.from_pretrained(name, trust_remote_code=False)
            model.eval()
            for pooling in ("mean", "cls"):
                results[f"{name} [{pooling}]"] = evaluate(
                    embed(tokenizer, model, [a for a, _ in REWRITES], pooling),
                    embed(tokenizer, model, [b for _, b in REWRITES], pooling),
                    embed(tokenizer, model, [a for a, _ in LOOKALIKES], pooling),
                    embed(tokenizer, model, [b for _, b in LOOKALIKES], pooling),
                    embed(tokenizer, model, stdlib_sources, pooling),
                    stdlib_paths,
                )
                print(f"{name} [{pooling}]: {json.dumps(results[f'{name} [{pooling}]'])}", flush=True)
            del model
        except Exception as error:  # One broken model shouldn't lose the other results.
            print(f"{name}: FAILED {type(error).__name__}: {error}", flush=True)
            results[name] = {"error": f"{type(error).__name__}: {error}"}
        OUTPUT.parent.mkdir(exist_ok=True)
        OUTPUT.write_text(json.dumps(results, indent=2), encoding="utf-8")

    scored = {key: value for key, value in results.items() if "error" not in value}
    best = max(scored, key=lambda key: (scored[key]["recall_dev"], scored[key]["auc_wrong_pairs"]))
    print(f"\nBest on dev half: {best}")
    print(f"Recall on the unseen half: {scored[best]['recall_test']:.0%}")


if __name__ == "__main__":
    main()
