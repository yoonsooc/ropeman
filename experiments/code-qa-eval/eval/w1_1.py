"""W1.1: why did hybrid (RRF) not beat vector alone in W1?

A: BM25 indexes chunk text without its field labels (`file:`, `symbol:` ...); vector text
   is unchanged.
B: chunk ranks are folded into file ranks (each file at its first chunk's rank) before
   scoring, because the gold set is file-level.

Refuses to run unless the report's pre-registration section is committed at HEAD, and
writes that section's SHA-256 and the call time into the run record.

    uv run python -m eval.w1_1 --prereg eval/reports/W1.1.md
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from agent.config import get_settings
from agent.main import build_service
from agent.retrieval.bm25 import BM25Retriever
from agent.service import HYBRID_CANDIDATES, AgentService
from eval.metrics import hit_at_k, mean, paired_bootstrap, recall_at_k, reciprocal_rank
from eval.run import DEPTH, SEED, STRATEGIES, K, ensure_indexed, load_goldset

RESULTS = Path("eval/results/W1.1.jsonl")
RUN_RECORD = Path("eval/results/W1.1.run.json")
W1_RESULTS = Path("eval/results/W1.jsonl")
# Asking for more chunks than this would also widen hybrid's candidate lists.
POOL = HYBRID_CANDIDATES
LABEL = re.compile(r"^(?:file|symbol|signature|badges|doc|methods|imports): ", re.MULTILINE)
METRICS = ("recall@5", "hit@5", "rr")
DECISION_METRICS = ("recall@5", "rr")
METRIC_NAMES = {"recall@5": "Recall@5", "hit@5": "Hit@5", "rr": "MRR@10"}


class Condition(NamedTuple):
    strip_labels: bool
    fold_files: bool


CONDITIONS = {
    "baseline": Condition(strip_labels=False, fold_files=False),
    "A": Condition(strip_labels=True, fold_files=False),
    "B": Condition(strip_labels=False, fold_files=True),
    "A+B": Condition(strip_labels=True, fold_files=True),
}


class Interval(NamedTuple):
    diff: float
    low: float
    high: float


def strip_labels(text: str) -> str:
    return LABEL.sub("", text)


def fold_to_files(paths: list[str]) -> list[str]:
    """Each file once, at the rank of its first chunk."""
    return list(dict.fromkeys(paths))


def preregistration_section(markdown: str) -> str | None:
    """From the `## ` heading that names Pre-registration up to the next `## ` heading."""
    lines = markdown.split("\n")
    start = next(
        (
            i
            for i, line in enumerate(lines)
            if line.startswith("## ") and "Pre-registration" in line
        ),
        None,
    )
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return "\n".join(lines[start:end])


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def label_free_service(service: AgentService, repo_ids: list[str]) -> AgentService:
    """Same store, embedder and RRF as `service`; only BM25's corpus text loses its labels."""
    twin = AgentService(
        store=service.store,
        embedder=service.embedder,
        answerer=service.answerer,
        rrf_k=service.rrf_k,
    )
    for repo_id in repo_ids:
        chunks = service.store.load_chunks(repo_id)
        # Seeding the BM25 cache keeps every strategy on AgentService.retrieve.
        twin._bm25[repo_id] = BM25Retriever(
            [chunk.model_copy(update={"text": strip_labels(chunk.text)}) for chunk in chunks]
        )
    return twin


def retrieve_all(services: dict[bool, AgentService], items: list[dict]) -> dict:
    """(strip_labels, question id, strategy) -> paths of the top POOL chunks."""
    return {
        (strip, item["id"], strategy): [
            hit.chunk.path
            for hit in service.retrieve(item["repo_id"], item["question"], strategy, POOL)
        ]
        for strip, service in services.items()
        for item in items
        for strategy in STRATEGIES
    }


def score(items: list[dict], chunk_paths: dict) -> list[dict]:
    rows = []
    for name, condition in CONDITIONS.items():
        for item in items:
            expected = {e["path"] for e in item["expected"]}
            for strategy in STRATEGIES:
                paths = chunk_paths[condition.strip_labels, item["id"], strategy]
                ranked = (fold_to_files(paths) if condition.fold_files else paths)[:DEPTH]
                rows.append(
                    {
                        "id": item["id"],
                        "repo": item["repo"],
                        "condition": name,
                        "strategy": strategy,
                        "recall@5": recall_at_k(ranked, expected, K),
                        "hit@5": hit_at_k(ranked, expected, K),
                        "rr": reciprocal_rank(ranked, expected),
                        "ranked": ranked,
                    }
                )
    return rows


def w1_mismatches(rows: list[dict]) -> list[str]:
    """Baseline rows that differ from W1's recorded top 5 or metrics."""
    w1 = {(r["id"], r["strategy"]): r for r in map(json.loads, W1_RESULTS.open())}
    return [
        f"{r['id']}/{r['strategy']}"
        for r in rows
        if r["condition"] == "baseline"
        and (
            r["ranked"][:K] != w1[r["id"], r["strategy"]]["top_paths"]
            or any(r[m] != w1[r["id"], r["strategy"]][m] for m in METRICS)
        )
    ]


def per_question(rows: list[dict], condition: str, strategy: str, metric: str) -> list[float]:
    picked = [r for r in rows if r["condition"] == condition and r["strategy"] == strategy]
    return [r[metric] for r in sorted(picked, key=lambda r: r["id"])]


def gap(rows: list[dict], condition: str, metric: str) -> list[float]:
    """Per question, hybrid minus vector."""
    hybrid = per_question(rows, condition, "hybrid", metric)
    vector = per_question(rows, condition, "vector", metric)
    return [h - v for h, v in zip(hybrid, vector, strict=True)]


def interval(a: list[float], b: list[float]) -> Interval:
    return Interval(*paired_bootstrap(a, b, seed=SEED))


def hybrid_beats_vector(t1: dict[str, Interval]) -> bool:
    """Pre-registered: some decision metric's interval is above 0 and none is below 0."""
    return any(t1[m].low > 0 for m in DECISION_METRICS) and not any(
        t1[m].high < 0 for m in DECISION_METRICS
    )


def verdict(t1: dict[str, Interval], t2: dict[str, Interval]) -> str:
    if hybrid_beats_vector(t1):
        return "explains"
    if any(t2[m].low > 0 for m in DECISION_METRICS):
        return "partly explains"
    return "does not explain"


def analyse(rows: list[dict]) -> dict:
    zeros = [0.0] * len(gap(rows, "baseline", "rr"))
    tests = {}
    for condition in CONDITIONS:
        t1 = {m: interval(gap(rows, condition, m), zeros) for m in METRICS}
        t2 = {m: interval(gap(rows, condition, m), gap(rows, "baseline", m)) for m in METRICS}
        tests[condition] = {
            "t1": t1,
            "t2": t2,
            "hybrid_beats_vector": hybrid_beats_vector(t1),
            "verdict": None if condition == "baseline" else verdict(t1, t2),
        }
    effect_of_a = {
        strategy: {
            m: interval(
                per_question(rows, "A", strategy, m), per_question(rows, "baseline", strategy, m)
            )
            for m in METRICS
        }
        for strategy in ("bm25", "hybrid")
    }
    return {"tests": tests, "effect_of_a": effect_of_a}


def fmt(i: Interval) -> str:
    excludes = "yes" if i.low > 0 or i.high < 0 else "no"
    return f"{i.diff:+.3f} | [{i.low:+.3f}, {i.high:+.3f}] | {excludes}"


def report(rows: list[dict], analysis: dict) -> str:
    lines = ["| condition | strategy | Recall@5 | Hit@5 | MRR@10 |", "|---|---|---|---|---|"]
    for condition in CONDITIONS:
        for strategy in STRATEGIES:
            means = [mean(per_question(rows, condition, strategy, m)) for m in METRICS]
            lines.append(f"| {condition} | {strategy} | " + " | ".join(f"{v:.3f}" for v in means))

    lines += ["", "| condition | test | metric | mean diff | 95% CI | CI excludes 0 |"]
    lines.append("|---|---|---|---|---|---|")
    for condition, test in analysis["tests"].items():
        for key, label in (("t1", "hybrid - vector"), ("t2", "gap change vs baseline")):
            if condition == "baseline" and key == "t2":
                continue
            for m in METRICS:
                lines.append(f"| {condition} | {label} | {METRIC_NAMES[m]} | {fmt(test[key][m])} |")
    lines += ["", "| condition | hybrid beats vector | verdict |", "|---|---|---|"]
    for condition, test in analysis["tests"].items():
        beats = "yes" if test["hybrid_beats_vector"] else "no"
        lines.append(f"| {condition} | {beats} | {test['verdict'] or '-'} |")

    lines += [
        "",
        "| A - baseline | metric | mean diff | 95% CI | CI excludes 0 |",
        "|---|---|---|---|---|",
    ]
    for strategy, by_metric in analysis["effect_of_a"].items():
        for m in METRICS:
            lines.append(f"| {strategy} | {METRIC_NAMES[m]} | {fmt(by_metric[m])} |")

    lines += ["", "| strategy | distinct files in top-5 chunks (baseline) |", "|---|---|"]
    for strategy in STRATEGIES:
        picked = [r for r in rows if r["condition"] == "baseline" and r["strategy"] == strategy]
        lines.append(f"| {strategy} | {mean([len(set(r['ranked'][:K])) for r in picked]):.2f} |")

    lines += [
        "",
        "| condition | strategy | questions with < 5 files | < 10 files |",
        "|---|---|---|---|",
    ]
    for condition, spec in CONDITIONS.items():
        if not spec.fold_files:
            continue
        for strategy in STRATEGIES:
            picked = [r for r in rows if r["condition"] == condition and r["strategy"] == strategy]
            short5 = sum(len(r["ranked"]) < K for r in picked)
            short10 = sum(len(r["ranked"]) < DEPTH for r in picked)
            lines.append(f"| {condition} | {strategy} | {short5} | {short10} |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prereg", required=True, type=Path)
    prereg = parser.parse_args().prereg

    section = preregistration_section(prereg.read_text())
    if section is None:
        print(f"{prereg} has no Pre-registration section", file=sys.stderr)
        return 1
    committed = preregistration_section(git("show", f"HEAD:./{prereg}"))
    if committed != section:
        print("commit the Pre-registration section before running", file=sys.stderr)
        return 1

    settings = get_settings()
    service = build_service(settings)
    items = load_goldset()
    ensure_indexed(service, items)
    repo_ids = sorted({item["repo_id"] for item in items})
    services = {False: service, True: label_free_service(service, repo_ids)}

    called_at = datetime.now(UTC).isoformat()
    chunk_paths = retrieve_all(services, items)
    finished_at = datetime.now(UTC).isoformat()

    changed = [
        i["id"]
        for i in items
        if chunk_paths[True, i["id"], "vector"] != chunk_paths[False, i["id"], "vector"]
    ]
    assert not changed, f"A must not change vector results: {changed}"
    rows = score(items, chunk_paths)
    mismatches = w1_mismatches(rows)

    RESULTS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    record = {
        "calledAt": called_at,
        "finishedAt": finished_at,
        "preregistration": {"file": str(prereg), "sha256": sha256(section)},
        "gitHead": git("rev-parse", "HEAD").strip(),
        "questions": len(items),
        "k": K,
        "depth": DEPTH,
        "chunkPool": POOL,
        "hybridCandidates": HYBRID_CANDIDATES,
        "rrfK": service.rrf_k,
        "bootstrap": {"resamples": 10_000, "seed": SEED},
        "embedding": settings.embedding_model,
        "w1BaselineMismatches": mismatches,
    }
    RUN_RECORD.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2), "\n")
    if mismatches:
        print(f"baseline differs from W1 on {len(mismatches)} rows; stopping", file=sys.stderr)
        return 1
    print(report(rows, analyse(rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
