import re

from agent.indexer.chunker import chunk_file
from agent.models import SkeletonFile, SkeletonImport, SkeletonSymbol
from eval.metrics import hit_at_k, paired_bootstrap, recall_at_k, reciprocal_rank
from eval.swe_qa import build, mentioned_paths, resolve
from eval.w1_1 import (
    Interval,
    explained_by,
    fold_to_files,
    preregistration_section,
    strip_labels,
    verdict,
)

FILES = {"src/requests/sessions.py", "src/requests/models.py", "tests/test_requests.py"}


def test_mentioned_paths_keeps_first_mention_order_and_strips_dot_slash():
    answer = "See `./src/a.py` (lines 3-9), then b.py, /src/c.py and src/a.py again. Not a.pyc."

    assert mentioned_paths(answer) == ["src/a.py", "b.py", "src/c.py"]


def test_resolve_accepts_exact_or_unique_suffix_only():
    assert resolve("src/requests/sessions.py", FILES) == "src/requests/sessions.py"
    assert resolve("sessions.py", FILES) == "src/requests/sessions.py"
    assert resolve("requests/models.py", FILES) == "src/requests/models.py"
    assert resolve("missing.py", FILES) is None


def test_resolve_rejects_ambiguous_suffix():
    files = {"src/flask/app.py", "examples/tutorial/app.py"}

    assert resolve("app.py", files) is None


def test_build_dedupes_resolved_paths_and_keeps_unresolved():
    rows = [
        {"question": "q", "answer": "In sessions.py and src/requests/sessions.py; also gone.py"}
    ]

    [item] = build("requests", "46e939b", rows, FILES)

    assert item["id"] == "requests-01" and item["repo_id"] == "requests@46e939b"
    assert item["expected"] == [{"path": "src/requests/sessions.py"}]
    assert item["unresolved"] == ["gone.py"]


def test_file_level_metrics():
    ranked = ["a.py", "a.py", "x.py", "b.py", "y.py", "c.py"]
    expected = {"b.py", "c.py"}

    assert recall_at_k(ranked, expected, 5) == 0.5
    assert hit_at_k(ranked, expected, 5) == 1.0
    assert reciprocal_rank(ranked, expected) == 0.25
    assert reciprocal_rank(["x.py"], expected) == 0.0


def test_paired_bootstrap_is_deterministic_and_brackets_the_mean():
    a, b = [1.0, 1.0, 0.0, 1.0] * 10, [0.0, 1.0, 0.0, 0.0] * 10

    first = paired_bootstrap(a, b, resamples=2000, seed=1)
    again = paired_bootstrap(a, b, resamples=2000, seed=1)

    diff, low, high = first
    assert first == again
    assert low <= diff <= high and diff == 0.5


def test_strip_labels_removes_line_leading_field_labels_only():
    text = (
        "file: src/a.py\nsymbol: Session.get (method)\nsignature: def get(self, url)\n"
        "doc: Reads the file: a.py\nimports: os, sys"
    )

    assert strip_labels(text) == (
        "src/a.py\nSession.get (method)\ndef get(self, url)\nReads the file: a.py\nos, sys"
    )


def test_fold_to_files_keeps_each_file_at_its_first_rank():
    assert fold_to_files(["a.py", "a.py", "b.py", "a.py", "c.py"]) == ["a.py", "b.py", "c.py"]


def test_preregistration_section_runs_to_the_next_h2():
    doc = "# T\n\n## Pre-registration\n\nrule\n\n### sub\n\nmore\n\n## Results\n\nx"

    assert preregistration_section(doc) == "## Pre-registration\n\nrule\n\n### sub\n\nmore\n"
    assert preregistration_section("# T\n\n## Results\n") is None


def test_strip_labels_leaves_no_label_in_any_chunk_the_chunker_writes():
    method = SkeletonSymbol(name="get", kind="method", signature="def get(self)", docstring="d")
    cls = SkeletonSymbol(
        name="Session", kind="class", badges=["exported"], docstring="d", children=[method]
    )
    imports = [SkeletonImport(source="os"), SkeletonImport(source=".x", specifiers=["y"])]
    with_symbols = SkeletonFile(path="a.py", language="python", symbols=[cls], imports=imports)
    module_only = SkeletonFile(path="b.py", language="python", imports=imports)

    chunks = chunk_file("r", with_symbols) + chunk_file("r", module_only)
    labelled = [line for c in chunks for line in c.text.split("\n") if ": " in line]
    stripped = [line for c in chunks for line in strip_labels(c.text).split("\n")]

    assert {line.split(": ")[0] for line in labelled} == {
        "file",
        "symbol",
        "signature",
        "badges",
        "doc",
        "methods",
        "imports",
    }
    assert not [line for line in stripped if re.match(r"[a-z]+: ", line)]


ABOVE = Interval(0.05, 0.01, 0.09)
SPANS = Interval(0.0, -0.03, 0.03)
BELOW = Interval(-0.05, -0.09, -0.01)


def intervals(recall, rr):
    return {"recall@5": recall, "hit@5": SPANS, "rr": rr}


def test_verdict_follows_the_preregistered_rule():
    assert verdict(intervals(ABOVE, SPANS), intervals(SPANS, SPANS)) == "explains"
    assert verdict(intervals(ABOVE, BELOW), intervals(ABOVE, SPANS)) == "partly explains"
    assert verdict(intervals(SPANS, SPANS), intervals(SPANS, ABOVE)) == "partly explains"
    assert verdict(intervals(SPANS, SPANS), intervals(ABOVE, BELOW)) == "does not explain"
    assert verdict(intervals(SPANS, SPANS), intervals(SPANS, SPANS)) == "does not explain"


def test_explained_by_names_the_hypothesis_or_neither():
    no, partly, yes = "does not explain", "partly explains", "explains"

    assert explained_by({"A": yes, "B": partly, "A+B": yes}) == "A"
    assert explained_by({"A": no, "B": yes, "A+B": yes}) == "B"
    assert explained_by({"A": yes, "B": yes, "A+B": yes}) == "both"
    assert explained_by({"A": partly, "B": no, "A+B": yes}) == "jointly (A+B only)"
    assert explained_by({"A": partly, "B": no, "A+B": partly}) == "neither (partly: A, A+B)"
    assert explained_by({"A": no, "B": no, "A+B": no}) == "neither"
