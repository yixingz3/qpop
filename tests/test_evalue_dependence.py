"""Documents a limit of the sequential trigger test: the cost of breaking its stated assumption.

The Type-I guarantee needs ``P(fire_t = 1 | past) <= p0``. These tests run the seeded simulation in
``repro/dependence_stress.py``, where fires repeat (lag-1 autocorrelation ``rho``) while the
long-run fire rate stays exactly ``p0``. They pin that the rate holds at ``rho = 0`` and does not
hold at ``rho = 0.4``, and that the methods note quotes the figures that the script prints.

A change to the rule that makes it robust to repeating triggers would turn the ``rho = 0.4`` test
red. That would be good news: update the note and this file together.
"""
import random
import re
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "repro"))

import dependence_stress as stress  # noqa: E402

NOTE = ROOT / "research" / "docs" / "EVALUE_METHODS.md"
FIGURE = re.compile(r"\d+\.\d% \(\d+\.\d% to \d+\.\d%\)")


@lru_cache(maxsize=None)
def _measured(cell):
    return stress.measure(cell)


@pytest.mark.parametrize("rho", [0.0, 0.4])
def test_chain_has_the_stated_rate_and_autocorrelation(rho):
    stream = stress.fires(random.Random(1), rho)
    x = [next(stream) for _ in range(100_000)]
    mean = sum(x) / len(x)
    lag1 = sum((a - mean) * (b - mean) for a, b in zip(x, x[1:])) / len(x) / (mean * (1 - mean))
    assert mean == pytest.approx(stress.P0, abs=0.01)
    assert lag1 == pytest.approx(rho, abs=0.02)


def test_rate_stays_under_alpha_when_the_assumption_holds():
    hits, _, _ = _measured(stress.Cell(0.0))
    assert hits / stress.STREAMS <= stress.ALPHA


def test_rate_exceeds_alpha_when_fires_repeat():
    _, low, _ = _measured(stress.Cell(0.4))
    assert low > stress.ALPHA, "even the lower end of the interval should be above alpha"


def test_recording_only_the_start_of_a_fire_can_hide_a_broken_thesis():
    """The note's warning: a trigger that fires once and stays fired never reaches Falsified."""
    fired = [step >= 10 for step in range(stress.STEPS)]
    starts = [now and not before for before, now in zip([False] + fired, fired)]
    assert sum(starts) == 1

    def ever_falsified(checks):
        test = stress.SequentialTriggerTest(p0=stress.P0, p1=stress.P1, registered=("t",))
        for check in checks:
            test.observe("t", check)
            if test.decision(stress.ALPHA) == stress.FALSIFIED:
                return True
        return False

    assert ever_falsified(fired)
    assert not ever_falsified(starts)
    assert not ever_falsified([True] + [False] * (stress.STEPS - 1)), "not even from the first step"
    one_fire, threshold = stress.P1 / stress.P0, 1 / stress.ALPHA
    assert f"one fire multiplies `e` by {one_fire:.0f}, the threshold is {threshold:.0f}" in _bullet()


def _bullet():
    text = " ".join(NOTE.read_text(encoding="utf-8").split())
    return text.split("**Repeating triggers can raise the error rate")[1].split("- **The `\"evalue\"`")[0]


def test_methods_note_names_the_simulated_setting():
    setting = (
        f"one trigger, `p0 = {stress.P0:g}`, `p1 = {stress.P1:g}`, `α = {stress.ALPHA:g}`, "
        f"{stress.STEPS} steps, {stress.STREAMS:,} true-thesis streams per figure"
    )
    assert setting in _bullet()
    assert len(FIGURE.findall(_bullet())) == len(stress.CELLS), "each figure needs a row in CELLS"


@pytest.mark.parametrize("cell", stress.CELLS, ids=lambda c: f"rho{c.rho:g}-n{c.triggers}-every{c.check_every}")
def test_methods_note_quotes_the_measured_figure(cell):
    """Each figure stands beside the setting that gives it its meaning."""
    figure, rho = stress.summary(_measured(cell)), f"`rho = {cell.rho:g}`"
    bullet = _bullet()
    if cell.check_every > 1:
        every = {3: "third"}[cell.check_every]
        assert f"one trigger at {rho}, recorded only at every {every} step, gave {figure}" in bullet
    elif cell.triggers > 1:
        count = {4: "four"}[cell.triggers]
        sentence = bullet.split(f"With {count} triggers, independent of each other,")[1].split("Checking")[0]
        assert f"{figure} at {rho}" in sentence
    else:
        holds = " (the assumption holds)" if cell.rho == 0 else ""
        assert f"- {rho}{holds}: {figure}" in bullet
