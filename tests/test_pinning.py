"""Separate no-profile pinning from persistent bounds and weight source runs equally."""
from pathlib import Path

import pytest


@pytest.fixture
def pinning(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "analysis"))
    import pinning_by_judge
    return pinning_by_judge


def test_subgroup_weights_runs_equally(pinning):
    rows = [{"source_run": "a", "pag": 0}, {"source_run": "a", "pag": 1},
            {"source_run": "b", "pag": -1}]
    assert pinning.subgroup(rows) == {"n_stimuli": 3, "n_source_runs": 2, "PAG": -0.25}
    assert pinning.subgroup([])["PAG"] is None


def test_registered_classes_and_persistent_ceiling(pinning):
    units, stimuli, predictions = pinning.sol.load(pinning.ROOT / "second_judge/results")
    results = pinning.summarize(units, stimuli, predictions)
    assert (results["matched"], results["applicable"]) == (8, 8)
    weak = results["cells"]["overall|weak"]
    assert weak["n_C"] == 30
    high = weak["by_bound_across_all_arms"]["high"]
    assert high["at_bound"]["n_stimuli"] == 24
    assert high["rest"]["n_stimuli"] == 6
    strong = results["cells"]["overall|strong"]
    assert strong["by_no_profile_class"]["neither"]["PAG"] == pytest.approx(-8 / 9)
