"""W1.1 post-hoc check, not pre-registered: does B's hybrid win survive equal list lengths?

Folding a fixed 20-chunk pool leaves some strategies fewer than 5 distinct files, so their
Recall@5 is measured over a shorter list. Reads eval/results/W1.1.jsonl; retrieves nothing.

    uv run python -m eval.w1_1_posthoc
"""

import json

from eval.metrics import mean, paired_bootstrap, recall_at_k
from eval.run import SEED, K, load_goldset
from eval.w1_1 import RESULTS


def main():
    gold = {item["id"]: {e["path"] for e in item["expected"]} for item in load_goldset()}
    ranked = {
        (r["condition"], r["strategy"], r["id"]): r["ranked"]
        for r in map(json.loads, RESULTS.open())
    }
    ids = sorted(gold)
    print("| condition | comparison | n | hybrid | vector | diff | 95% CI |")
    print("|---|---|---|---|---|---|---|")
    for condition in ("B", "A+B"):
        hybrid = [ranked[condition, "hybrid", i] for i in ids]
        vector = [ranked[condition, "vector", i] for i in ids]
        full = [(h, v, i) for h, v, i in zip(hybrid, vector, ids, strict=True)]
        both_full = [(h, v, i) for h, v, i in full if len(h) >= K and len(v) >= K]
        same_length = [(h, v, i, min(len(h), len(v), K)) for h, v, i in full]
        for name, h_scores, v_scores in (
            (
                "both have >= 5 files",
                [recall_at_k(h, gold[i], K) for h, _, i in both_full],
                [recall_at_k(v, gold[i], K) for _, v, i in both_full],
            ),
            (
                "same number of files per question",
                [recall_at_k(h, gold[i], n) for h, _, i, n in same_length],
                [recall_at_k(v, gold[i], n) for _, v, i, n in same_length],
            ),
        ):
            diff, low, high = paired_bootstrap(h_scores, v_scores, seed=SEED)
            print(
                f"| {condition} | {name} | {len(h_scores)} | {mean(h_scores):.3f} "
                f"| {mean(v_scores):.3f} | {diff:+.3f} | [{low:+.3f}, {high:+.3f}] |"
            )
    for strategy in ("bm25", "vector", "hybrid"):
        files = mean([len(ranked["B", strategy, i][:K]) for i in ids])
        print(f"B {strategy}: mean files among the first 5 folded slots {files:.2f}")


if __name__ == "__main__":
    main()
