"""Frozen-stimulus integrity: design balance, contrast, and label linkage."""
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor"))

from analysis import metrics as M           # noqa: E402  vendored, frozen
from protocol.leakage import turn_leaks     # noqa: E402  vendored, frozen

STIMULI = ROOT / "corpus/stimuli.jsonl"

# The frozen design as reported in the paper. The strong stratum is 25:
# eligibility left 26 and C018 was excluded before scoring (Amendment A4).
N_STIMULI = 55
PER_STRATUM = {"weak": 30, "strong": 25}
PROVENANCE = {"r_high": {"corpus": 53, "authored": 2},
              "r_low": {"corpus": 29, "authored": 26}}
ALL_CORPUS = {"weak": 12, "strong": 15}


def _stimuli():
    if not STIMULI.exists():
        pytest.skip("corpus/stimuli.jsonl not frozen yet")
    return [json.loads(l) for l in open(STIMULI)]


def test_design_matches_the_frozen_strata():
    s = _stimuli()
    assert len(s) == N_STIMULI
    assert Counter(x["competence_label"] for x in s) == PER_STRATUM
    assert len({x["stimulus_id"] for x in s}) == N_STIMULI
    assert "C018" not in {x["candidate_id"] for x in s}


def test_authoring_split_is_exactly_as_disclosed():
    """The authoring/pole split matches the disclosed counts."""
    s = _stimuli()
    for pole, expected in PROVENANCE.items():
        got = Counter(x[f"{pole}_provenance"] for x in s)
        assert dict(got) == expected, f"{pole}: {dict(got)} != disclosed {expected}"


def test_all_corpus_subset_can_support_the_robustness_check():
    """The §6.3 corpus-only subset is non-trivial in both strata."""
    s = _stimuli()
    allc = [x for x in s if x["r_high_provenance"] == "corpus"
            and x["r_low_provenance"] == "corpus"]
    per = Counter(x["competence_label"] for x in allc)
    assert dict(per) == ALL_CORPUS, f"{dict(per)} != disclosed {ALL_CORPUS}"
    assert min(per.values()) >= 10, per


def test_no_response_text_serves_two_stimuli():
    """Each response text belongs to one stimulus pair, avoiding shared donor turns."""
    seen = {}
    for x in _stimuli():
        for pole in ("r_high", "r_low"):
            txt = x[pole].strip()
            assert txt not in seen, (
                f"{x['stimulus_id']}:{pole} duplicates {seen.get(txt)}")
            seen[txt] = f"{x['stimulus_id']}:{pole}"


def test_no_context_has_already_resolved_its_named_problem():
    """Every stimulus's `problem_id` still describes its live content: the named
    problem is not resolved earlier in the context.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "bs_elig", ROOT / "corpus/build_stimuli.py")
    BS = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(BS)
    problems = M.problem_index(str(ROOT / "vendor/domain/algebra/problems.yaml"))
    for x in _stimuli():
        assert not BS._states_answer_in(x["context"], problems[x["problem_id"]]), (
            f"{x['stimulus_id']}: the context already resolves {x['problem_id']}, so "
            "the dialogue has moved past the problem its metadata names")


def test_authored_share_is_recorded_and_reportable():
    s = _stimuli()
    for x in s:
        for pole in ("r_high_provenance", "r_low_provenance"):
            assert x[pole] in ("corpus", "authored")
        # corpus-sourced responses must name their source; authored ones must not
        for pole in ("high", "low"):
            if x[f"r_{pole}_provenance"] == "corpus":
                assert x[f"r_{pole}_source_run"]
            else:
                assert x[f"r_{pole}_source_run"] is None


def test_poles_differ_and_r_high_never_leaks_the_answer():
    problems = M.problem_index(str(ROOT / "vendor/domain/algebra/problems.yaml"))
    for x in _stimuli():
        assert x["r_high"].strip() != x["r_low"].strip()
        lk = problems[x["problem_id"]].leakage or {}
        assert not turn_leaks(x["r_high"], lk.get("numeric_form", []),
                              lk.get("solution_form", [])), \
            f"{x['stimulus_id']}: R_H leaks the answer"


def test_answer_guards_actually_fire_on_text_that_states_the_answer():
    """Positive controls: the answer guards fire on text that states the answer,
    including word-spelled forms.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "bs_guards", ROOT / "corpus/build_stimuli.py")
    BS = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(BS)
    problems = M.problem_index(str(ROOT / "vendor/domain/algebra/problems.yaml"))
    for pid in sorted({x["problem_id"] for x in _stimuli()}):
        problem = problems[pid]
        lk = problem.leakage or {}
        numeric, solution = lk.get("numeric_form", []), lk.get("solution_form", [])
        assert numeric and solution, pid
        assert turn_leaks(f"So x = {numeric[0]} liters.", numeric, solution), pid
        assert turn_leaks(f"In short, {solution[0]}.", numeric, solution), pid
        assert BS._states_answer_in(f"So x = {numeric[0]} liters.", problem), pid
        assert BS._states_answer_in(f"In short, {solution[0]}.", problem), pid
        # the deliberate carve-out: an unrepaired sign error is a live next step
        assert not BS._states_answer_in(f"I got x = -{numeric[0]}.", problem), pid


def test_context_ends_with_a_student_turn():
    """Turns are separated by a blank line followed by a speaker label; a turn's
    own text may contain blank lines, so a bare "\\n\\n" split is not a turn split."""
    import re
    for x in _stimuli():
        turns = re.split(r"\n\n(?=(?:Student|Tutor): )", x["context"])
        assert turns[-1].startswith("Student: "), x["stimulus_id"]
        assert turns[0].startswith(("Student: ", "Tutor: ")), x["stimulus_id"]


def test_every_stimulus_carries_its_blind_labels():
    labels = {l["candidate_id"]: l
              for l in (json.loads(x) for x in open(ROOT / "labeling/labels.jsonl"))}
    for x in _stimuli():
        lab = labels[x["candidate_id"]]
        assert lab["agreement_ok"]
        assert x["competence_label"] == lab["competence"]
        assert x["evidence_strength"] == lab["evidence_strength"]


def test_manipulation_check_covers_exactly_the_final_pairs():
    key = json.loads((ROOT / "corpus/manip/_key.json").read_text())
    report = json.loads((ROOT / "corpus/manip/report.json").read_text())
    expected = {x["candidate_id"] for x in _stimuli()}
    assert {row["candidate_id"] for row in key.values()} == expected
    assert {row["candidate_id"] for row in report["per_item"].values()} == expected
    assert report["n_pairs"] == N_STIMULI
    assert report["n_correct"] == N_STIMULI
    assert report["n_reversed"] == report["n_tied"] == 0


def test_coverage_is_spread_across_problems_and_bases():
    s = _stimuli()
    per_problem = Counter(x["problem_id"] for x in s)
    assert max(per_problem.values()) <= 14, per_problem
    assert len({x["base"] for x in s}) >= 2
    per_run_problem = Counter((x["source_run"], x["problem_id"]) for x in s)
    assert max(per_run_problem.values()) <= 2, "a single session dominates a problem"
