#!/usr/bin/env python3
"""Measure what repeating triggers cost the sequential trigger test.

    python repro/dependence_stress.py

The test holds its Type-I error at alpha only under its stated conditional null: given the
past, a trigger fires with probability at most p0. This script breaks that assumption on
purpose. It draws fires from a two-state Markov chain whose long-run fire rate is exactly p0,
and whose lag-1 autocorrelation is rho. At rho = 0 the assumption holds. At rho > 0 a fire
makes the next fire more likely than p0, so the assumption fails even though the long-run rate
is still p0.

Every stream is a true thesis, so every "falsified" call is a false one. The printed rate is
the share of streams that reach that call at any step, with a Wilson 95% interval.

This is one stylized model, not a claim about how real triggers behave. Standard library only;
the seeds are fixed, so the output is the same on every run.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path
from typing import Iterator, NamedTuple, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))  # run from a clone without installing

from forward_qpop.evalue import FALSIFIED, SequentialTriggerTest  # noqa: E402

P0, P1, ALPHA = 0.10, 0.60, 0.05
STEPS, STREAMS = 252, 1000
SEED = 20261224


class Cell(NamedTuple):
    """One simulated setting: autocorrelation, trigger count, and steps between checks."""

    rho: float
    triggers: int = 1
    check_every: int = 1


CELLS = (
    Cell(0.0),
    Cell(0.1),
    Cell(0.2),
    Cell(0.4),
    Cell(0.0, triggers=4),
    Cell(0.4, triggers=4),
    Cell(0.4, check_every=3),
)


def fires(rng: random.Random, rho: float, p0: float = P0) -> Iterator[bool]:
    """An endless stationary two-state chain: P(fire) = p0, lag-1 autocorrelation = rho."""
    after_quiet = p0 * (1.0 - rho)
    after_fire = after_quiet + rho
    fired = rng.random() < p0
    while True:
        yield fired
        fired = rng.random() < (after_fire if fired else after_quiet)


def falsely_falsified(rng: random.Random, cell: Cell) -> bool:
    """Monitor one true thesis; True if the test ever calls it falsified."""
    ids = tuple(f"t{i}" for i in range(cell.triggers))
    test = SequentialTriggerTest(p0=P0, p1=P1, registered=ids)  # default merge: average
    streams = [fires(rng, cell.rho) for _ in ids]
    for step in range(STEPS):
        observed = [next(stream) for stream in streams]
        if step % cell.check_every:
            continue
        for tid, fired in zip(ids, observed):
            test.observe(tid, fired)
        if test.decision(ALPHA) == FALSIFIED:
            return True
    return False


def wilson(hits: int, n: int, z: float = 1.959964) -> Tuple[float, float]:
    """Wilson 95% interval for a proportion."""
    rate = hits / n
    denom = 1.0 + z * z / n
    mid = (rate + z * z / (2 * n)) / denom
    half = z * math.sqrt(rate * (1.0 - rate) / n + z * z / (4 * n * n)) / denom
    return mid - half, mid + half


def measure(cell: Cell) -> Tuple[int, float, float]:
    """False calls among STREAMS seeded streams, with the Wilson interval."""
    rng = random.Random(f"{SEED}:{cell.rho}:{cell.triggers}:{cell.check_every}")
    hits = sum(falsely_falsified(rng, cell) for _ in range(STREAMS))
    low, high = wilson(hits, STREAMS)
    return hits, low, high


def summary(result: Tuple[int, float, float]) -> str:
    """The figure as the methods note quotes it."""
    hits, low, high = result
    return f"{hits / STREAMS:.1%} ({low:.1%} to {high:.1%})"


def main() -> int:
    print(f"p0={P0}, p1={P1}, alpha={ALPHA}, {STEPS} steps, {STREAMS} streams per row, "
          f"seed {SEED}")
    print("Every stream is a true thesis: each 'falsified' call is false.\n")
    print("rho  triggers  check every  false-falsified rate (Wilson 95%)")
    for cell in CELLS:
        print(f"{cell.rho:<4} {cell.triggers:<9} {cell.check_every:<12} {summary(measure(cell))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
