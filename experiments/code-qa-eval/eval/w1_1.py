"""W1.1: why did hybrid (RRF) not beat vector alone in W1?

A: BM25 indexes chunk text without its field labels (`file:`, `symbol:` ...); vector text
   is unchanged.
B: chunk ranks are folded into file ranks (each file at its first chunk's rank) before
   scoring, because the gold set is file-level.

Refuses to run unless the report's pre-registration section and the code that measures
and judges are committed at HEAD. Every attempt, stopped or not, appends a record with
that section's SHA-256 and the call time to eval/results/W1.1.runs.jsonl.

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
from eval.run import DEPTH, SEED, STRATEGIES, K, load_goldset

RESULTS = Path("eval/results/W1.1.jsonl")
RUN_LOG = Path("eval/results/W1.1.runs.jsonl")
W1_RESULTS = "eval/results/W1.jsonl"
# Everything that decides a number or a verdict; must be unchanged from HEAD to run.
MEASURED_PATHS = ("src", "eval/*.py", "eval/goldset.jsonl", W1_RESULTS)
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
    """Baseline rows that differ from W1's committed top 5 or metrics, or are missing."""
    committed = git("show", f"HEAD:./{W1_RESULTS}").splitlines()
    w1 = {(r["id"], r["strategy"]): r for r in map(json.loads, committed)}
    baseline = {(r["id"], r["strategy"]) for r in rows if r["condition"] == "baseline"}
    missing = [f"{i}/{s} missing" for i, s in sorted(w1.keys() ^ baseline)]
    return missing + [
        f"{r['id']}/{r['strategy']}"
        for r in rows
        if r["condition"] == "baseline"
        and (r["id"], r["strategy"]) in w1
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


def above_zero(intervals: dict[str, Interval]) -> bool:
    """Some decision metric's interval lies above 0 and none lies below 0."""
    return any(intervals[m].low > 0 for m in DECISION_METRICS) and not any(
        intervals[m].high < 0 for m in DECISION_METRICS
    )


def verdict(t1: dict[str, Interval], t2: dict[str, Interval]) -> str:
    if above_zero(t1):
        return "explains"
    if above_zero(t2):
        return "partly explains"
    return "does not explain"


def explained_by(verdicts: dict[str, str]) -> str:
    """The pre-registered one-line answer to "A or B?"."""
    a, b, ab = (verdicts[c] == "explains" for c in ("A", "B", "A+B"))
    if a or b:
        return "both" if a and b else ("A" if a else "B")
    if ab:
        return "jointly (A+B only)"
    partly = [c for c in ("A", "B", "A+B") if verdicts[c] == "partly explains"]
    return f"neither (partly: {', '.join(partly)})" if partly else "neither"


def analyse(rows: list[dict]) -> dict:
    zeros = [0.0] * len(gap(rows, "baseline", "rr"))
    tests = {}
    for condition in CONDITIONS:
        t1 = {m: interval(gap(rows, condition, m), zeros) for m in METRICS}
        t2 = {m: interval(gap(rows, condition, m), gap(rows, "baseline", m)) for m in METRICS}
        tests[condition] = {
            "t1": t1,
            "t2": t2,
            "hybrid_beats_vector": above_zero(t1),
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
    verdicts = {c: t["verdict"] for c, t in tests.items() if c != "baseline"}
    return {"tests": tests, "effect_of_a": effect_of_a, "explained_by": explained_by(verdicts)}


def fmt(i: Interval) -> str:
    excludes = "yes" if i.low > 0 or i.high < 0 else "no"
    return f"{i.diff:+.3f} | [{i.low:+.3f}, {i.high:+.3f}] | {excludes}"


def report(rows: list[dict], analysis: dict) -> str:
    lines = ["| condition | strategy | Recall@5 | Hit@5 | MRR@10 |", "|---|---|---|---|---|"]
    for condition in CONDITIONS:
        for strategy in STRATEGIES:
            means = [mean(per_question(rows, condition, strategy, m)) for m in METRICS]
            cells = " | ".join(f"{v:.3f}" for v in means)
            lines.append(f"| {condition} | {strategy} | {cells} |")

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
    lines += ["", f"Which hypothesis explained: **{analysis['explained_by']}**"]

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


def refusal(prereg: Path, section: str | None) -> str | None:
    if section is None:
        return f"{prereg} has no Pre-registration section"
    if preregistration_section(git("show", f"HEAD:./{prereg}")) != section:
        return "commit the Pre-registration section before running"
    if git("status", "--porcelain", "--", *MEASURED_PATHS):
        return f"commit changes under {', '.join(MEASURED_PATHS)} before running"
    return None


def missing_index(service: AgentService, repo_ids: list[str]) -> list[str]:
    """W1's index is the object under study, so this script never builds one."""
    return [repo_id for repo_id in repo_ids if not service.store.load_chunks(repo_id)]


def vector_changed_by_a(items: list[dict], chunk_paths: dict) -> list[str]:
    return [
        item["id"]
        for item in items
        if chunk_paths[True, item["id"], "vector"] != chunk_paths[False, item["id"], "vector"]
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prereg", required=True, type=Path)
    prereg = parser.parse_args().prereg

    section = preregistration_section(prereg.read_text())
    if reason := refusal(prereg, section):
        print(reason, file=sys.stderr)
        return 1

    settings = get_settings()
    service = build_service(settings)
    items = load_goldset()
    repo_ids = sorted({item["repo_id"] for item in items})
    if missing := missing_index(service, repo_ids):
        print(f"not indexed: {missing}; index with eval.run as in W1", file=sys.stderr)
        return 1
    services = {False: service, True: label_free_service(service, repo_ids)}

    called_at = datetime.now(UTC).isoformat()
    chunk_paths = retrieve_all(services, items)
    finished_at = datetime.now(UTC).isoformat()
    rows = score(items, chunk_paths)
    stops = {
        "w1BaselineMismatches": w1_mismatches(rows),
        "vectorChangedByA": vector_changed_by_a(items, chunk_paths),
    }
    stopped = any(stops.values())

    record = {
        "calledAt": called_at,
        "finishedAt": finished_at,
        "preregistration": {"file": str(prereg), "sha256": sha256(section)},
        "gitHead": git("rev-parse", "HEAD").strip(),
        "status": "stopped" if stopped else "ok",
        **stops,
        "questions": len(items),
        "k": K,
        "depth": DEPTH,
        "chunkPool": POOL,
        "hybridCandidates": HYBRID_CANDIDATES,
        "rrfK": service.rrf_k,
        "bootstrap": {"resamples": 10_000, "seed": SEED},
        "embedding": settings.embedding_model,
    }
    with RUN_LOG.open("a") as log:
        log.write(json.dumps(record) + "\n")
    print(json.dumps(record, indent=2), "\n")
    if stopped:
        print("a stop check failed; no results written", file=sys.stderr)
        return 1
    RESULTS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(report(rows, analyse(rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
