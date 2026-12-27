# Anytime-valid sequential trigger test (paper §7 Decision Rules)

*Implements the decision rule the paper's plan specifies: outcome
decisions over one hypothesis's registered exit triggers use a sequential test with
anytime-valid Type-I error control (an e-value formulation from the safe-testing literature). The
guarantee is **per-hypothesis only** — nothing here controls multiplicity across positions/
hypotheses (book-wide control is future work). **Defect-closure note (WI-40, 2026-07-25):** the two
defects named by the v2 review (2026-07-24) are fixed with regression tests — in registered
(fixed-membership) mode every registered trigger's e-process initializes at 1 with fixed mixture
weights from step 0 (late/never-reporting registered triggers stay in the average at e=1), and
trigger values are strictly type-checked (`bool` only; `"false"` is rejected, never coerced to
fired). In registered mode — which the ledger runner always uses, deriving membership from the
admission's exit-trigger contract — the implementation matches the rule, so the per-hypothesis
anytime-valid property holds under the stated assumptions below; the paper's v2.1 revision carries the closure. **WI-44 (2026-07-28):** the ledger runner verifies the hash chain BEFORE evaluating, replays the verified ledger from each admission on every run (the state sidecar is a regenerated derived inspection snapshot with no decision authority — never read back; tampered, legacy, or rewound sidecars are simply overwritten), validates the raw exit-trigger contract (no row silently dropped; checks validated by presence, not truthiness), and decides on the persisted running maximum (the rejection event is sup_t e_t >= 1/alpha, so a crossing within the verified recorded history is never forgotten — deleting a SUFFIX of the chain leaves a valid prefix that chain-only verification cannot distinguish from the true head, so rollback detection needs an anchored/expected head via the anchor feature / --expected-head). Additional stated assumption: the decision to report or skip a scheduled check must be predictable from past information and independent of the current unseen outcome — outcome-dependent selective reporting (e.g., reporting only fires) voids the guarantee (demonstrated by an adversarial regression).* Module:
[`src/forward_qpop/evalue.py`](../../src/forward_qpop/evalue.py); tests:
[`tests/test_evalue.py`](../../tests/test_evalue.py) (the standalone e-process, 25 tests)
and [`tests/test_evalue_ledger.py`](../../tests/test_evalue_ledger.py) (the ledger wiring,
45 tests — see [§"How the ledger integrates it"](#how-the-ledger-integrates-it-wi-29-wired-2026-07-09) below).

## The problem it solves

A Forward-QPOP position is judged against **several** pre-registered exit triggers, and
each trigger is re-checked at **every** monitoring step. Calling a thesis *Falsified* the
first time any check fires — and re-checking after every step — is a repeated-looks
multiple-comparisons problem: it inflates the false-"Falsified" rate exactly like the
factor-zoo problem, here in its *prospective, continuously-monitored* form. A fixed-n
significance test does not license peeking after every observation; an **anytime-valid**
test does.

## The null model and the bet

Per trigger, register — **before** the evaluation window — a binary null and a point
alternative for the per-step fire probability:

- **H0 (thesis holds):** `P(fire) <= p0` — the trigger rarely/never fires if the thesis
  is right.
- **H1 (thesis broken):** `P(fire) = p1`, with `p1 > p0`.

At each observation `fired ∈ {True, False}` we multiply a running **betting martingale**
(an *e-process*) by the likelihood ratio of the point alternative over the null boundary
`p0`:

```
fired      ->  e *= p1 / p0
not fired  ->  e *= (1 - p1) / (1 - p0)
```

Under H0 with per-step fire probability exactly `p0`, the per-step expected multiplier is

```
E[LR | fire ~ Bernoulli(p0)] = p0 * (p1/p0) + (1-p0) * ((1-p1)/(1-p0)) = p1 + (1-p1) = 1,
```

so `e_n` is a **nonnegative martingale with `E[e_n] = 1`**; for any `P(fire) < p0` it is a
**supermartingale** (`E[e_n] <= 1`).

## Ville's inequality → anytime-valid Type-I control

Because `e_n` is a nonnegative (super)martingale starting at 1, **Ville's inequality**
gives, for any `α ∈ (0, 1)`,

```
P_H0( sup_n e_n >= 1/α ) <= α.
```

So the decision rule

> call **Falsified** only when `e >= 1/α`, otherwise **continue**

controls the Type-I (false-"Falsified") error at `α` **at any stopping time** — continuous
monitoring and optional stopping included. You may re-evaluate `decision(α)` after every
trigger check and still keep the false-"Falsified" rate at `α`. This is exactly the
guarantee a fixed-sample test lacks. *(The property holds under the stated assumptions — the
conditional null `P(fire_t = 1 | past) <= p0`, non-overlapping observation periods, no
re-counting of a persistent fired state, and fixed mixture weights over all registered triggers.
Registered mode implements exactly those requirements since WI-40, 2026-07-25 — see the header
note; legacy lazy mode remains exploratory-only.)*

**Simulation check (in the test suite).** Under the null (`p0 = 0.15`, `p1 = 0.6`,
4 triggers, horizon 60, `α = 0.10`), across 400 optional-stopping paths that stop the
instant the rule would fire, the empirical false-"Falsified" rate is **0.050**
(averaging) / **0.0375** (product) — both `<= α`. Under a true alternative
(`P(fire) = p1`) the test falsifies on **100/100** paths (power sanity).

## Combining triggers (within one hypothesis)

E-values merge cleanly, and the merge choice is a dependence assumption:

- **product** — valid when the component e-processes are **independent**; the product is
  again an e-process (`E[∏] <= 1` under the joint null).
- **average** (arithmetic mean) — **the default** — is a valid e-value under **arbitrary
  dependence** between the component e-values (Vovk & Wang: the arithmetic average is the
  admissible symmetric merge of arbitrarily-dependent e-values).

Exit triggers on one position are typically
**correlated** (a supply shock trips several at once). Product would double-count that
shared evidence and break Type-I control; averaging stays valid regardless of the
dependence structure. We therefore **default to averaging** and expose product only for
the genuinely-independent case, to be chosen explicitly at the call site. **Averaging within one
hypothesis does not address multiplicity across hypotheses/positions:** testing many positions
each at `α` still inflates the book-wide false-"Falsified" rate; a global e-process, alpha
allocation, or an e-value multiple-testing procedure would be needed for across-position control,
and none is provided here.

## How the ledger integrates it (WI-29, wired 2026-07-09)

The exit triggers are already the pre-registered contract in the admission entry
(`exit_triggers`, see [`schemas/exit_trigger.schema.json`](../../schemas/exit_trigger.schema.json)).
The sequential test rides on top of that contract via two additive, schema-compatible
fields (neither requires a breaking schema change — the ledger's `admission` /
`belief_update` entry variants don't set `additionalProperties: false`, so both are
ordinary domain-specific payload, hashed like every other frozen field):

1. **At registration** — pass `p0`, `p1`, and the combiner as a top-level `"evalue"`
   field via `fields`:

   ```python
   led.register(
       "H-1", "claim", ...,
       exit_triggers=[{"id": "supply_easing", "metric": "...", "op": "reverses",
                       "data_source": {"tier": "secondary"}}],
       fields={"evalue": {"p0": 0.1, "p1": 0.6, "combine": "average"}},
   )
   ```

   This is the pre-registration commitment: `p0`/`p1`/`combine` are frozen into the
   admission entry's content hash, so they cannot be tuned after the window opens.
2. **At each monitoring step** — record a belief_update with a top-level
   `"trigger_checks"` field mapping the triggers checked this step to whether they fired:

   ```python
   led.update("H-1", evidence=[...], fields={"trigger_checks": {"supply_easing": False}})
   ```

   Every trigger id named here must already be in the admission's `exit_triggers`
   contract — an unregistered id is a loud `EvalueLedgerError`, not a silent no-op.
3. **`forward-qpop evalue <ledger.jsonl>`** (or `run_ledger_evalue()` from Python; both are
   [in `main`, not in PyPI 0.1.2](../../README.md#what-pypi-has-and-what-needs-main)) walks
   the ledger, replays each hypothesis's `trigger_checks` stream through its own
   `SequentialTriggerTest`, and reports the merged e-value, the `1/α` threshold
   (`--alpha`, default `0.05`), and the decision (`continue` / `falsified`). Hypotheses
   with no `"evalue"` config are reported as `no_config` — **skipped, not fabricated**.
4. **The sidecar is a derived inspection snapshot, not an authority (WI-44/45).** It is
   regenerated on every run and never read back. Every run verifies the hash
   chain and re-derives each hypothesis from its admission; the sidecar is regenerated
   (with the running maximum `max_e`) purely for inspection.
   Historical note (past design, no longer in the code) — the pre-WI-44 runner resumed from
   the sidecar: Each run persists
   `SequentialTriggerTest.to_state()` plus the last-processed `entry_hash` per hypothesis
   in a JSON **sidecar** (`<ledger>.evalue-state.json` by default — `--state` to
   override). The next run loads that sidecar via `SequentialTriggerTest.from_state()`
   and folds in only the belief_update entries appended since — resumption folds each
   observation in exactly once, so the registered-mode per-hypothesis guarantee carries
   across repeated command invocations under the header note's assumptions (legacy lazy
   mode remains exploratory). If
   the ledger is ever rewritten/truncated out from under a sidecar (its recorded
   `last_entry_hash` can no longer be found), the command fails loudly rather than
   silently re-deriving or double-counting.
5. **The decision is advisory, not self-executing.** A `"falsified"` report is a signal
   for the operator (or an automation) to `close(id, "falsified", observed={...})` with
   the e-value and per-trigger state recorded in `observed` — `run_ledger_evalue` never
   calls `close()` itself. If the window ends without crossing `1/α`, the outcome is
   still decided by the other pre-registered gates (Supported / Weakened), never by an
   after-the-fact narrative.

```bash
# not in PyPI 0.1.2: install from the repository first
forward-qpop evalue ledger.jsonl                       # table report, default alpha=0.05
forward-qpop evalue ledger.jsonl --alpha 0.1 --json     # JSON report to stdout
forward-qpop evalue ledger.jsonl --out report.json      # also write the JSON report to a file
forward-qpop evalue ledger.jsonl --no-persist            # dry run: compute, don't touch the sidecar
```

Tests: [`tests/test_evalue_ledger.py`](../../tests/test_evalue_ledger.py) — fresh run,
resumed run (state round-trip, including "resume matches a from-scratch replay"),
falsified-at-threshold, and five loud-failure cases (missing `p0`/`p1`, malformed
`trigger_checks`, unregistered trigger id, invalid `alpha`, rewritten-ledger/sidecar
mismatch), plus CLI-level table/JSON/`--out`/failure-exit-code coverage.

## Limitations (v1)

- **Binary checks only** — fired / not-fired per step. A metric-valued or
  one-sided-mean (test-supermartingale) formulation is future work.
- **`p0`, `p1` must be pre-registered** — fixed in the admission entry before the window,
  never tuned to observed data. A point alternative (fixed `p1`) is the simplest
  calibrated GRO-style bet; a mixture / plug-in over `p1` is a documented future
  extension.
- **Directionality** — the null is "the trigger rarely fires if the thesis holds," so the
  test accrues evidence *against* the thesis as fires accumulate. Triggers whose *absence*
  falsifies a thesis must be encoded so that the falsifying event is the "fire."
- **`alpha` is a report-time parameter, not a frozen one** — `decision(alpha)` (and the CLI's
  `--alpha`) can be re-evaluated at any threshold without touching the ledger, matching
  Ville's inequality (valid at any `alpha` simultaneously); it is not itself hashed into
  the admission entry the way `p0`/`p1`/`combine` are. Treat the reporting `alpha` as
  operationally pre-registered in the surrounding process (e.g. a fixed project-wide
  default) rather than picked after seeing the data.
- **Repeating triggers can raise the error rate above `α` (measured December 24, 2026)** — the
  guarantee needs the conditional null stated above, `P(fire_t = 1 | past) <= p0`, with no
  re-counting of a persistent fired state. This is what breaking that assumption cost in one
  simulated setting: one trigger, `p0 = 0.1`, `p1 = 0.6`, `α = 0.05`, 252 steps, 1,000 true-thesis
  streams per figure. Fires came from a two-state Markov chain whose long-run fire rate is exactly
  `p0` and whose lag-1 autocorrelation is `rho`. False-"Falsified" rate, with Wilson 95% intervals:
  - `rho = 0` (the assumption holds): 2.2% (1.5% to 3.3%)
  - `rho = 0.1`: 3.5% (2.5% to 4.8%)
  - `rho = 0.2`: 7.2% (5.8% to 9.0%)
  - `rho = 0.4`: 12.5% (10.6% to 14.7%)

  Averaging does not repair this. With four triggers, independent of each other, the rate was 3.1%
  (2.2% to 4.4%) at `rho = 0` and 26.4% (23.8% to 29.2%) at `rho = 0.4`. Checking less often helped:
  one trigger at `rho = 0.4`, recorded only at every third step, gave 3.6% (2.6% to 4.9%). That is a
  result for this one setting, not a guarantee. This is one stylized model; it does not say how
  strongly real triggers repeat. If yours can stay fired from one check to the next, a registered
  `p0` (below `p1`) that also covers the rate right after a fire keeps to the null, but each fire
  then counts for less, so a broken thesis takes more fires to detect. Recording a fire only when it
  starts has a larger cost: a trigger that fires once and stays fired then counts as one fire. At
  these settings one fire multiplies `e` by 6, the threshold is 20, and the test never reaches
  *Falsified*. The power of these three changes was not measured. Reproduce the figures with
  [`repro/dependence_stress.py`](../../repro/dependence_stress.py).
- **The `"evalue"` / `"trigger_checks"` fields are a convention, not schema-enforced** —
  `schemas/qpop_entry.schema.json` permits them (no `additionalProperties: false` at the
  top level) but doesn't require or validate their shape; malformed input is caught by
  `run_ledger_evalue`'s own checks (`EvalueLedgerError`), not by JSON Schema validation.

## References (mark for citation-verification before paper use)

- Ramdas, A., Grünwald, P., Vovk, V., & Shafer, G. (2023). *Game-Theoretic Statistics and
  Safe Anytime-Valid Inference.* Statistical Science 38(4), 576–601. arXiv:2210.01948.
  (e-processes, Ville's inequality, anytime-valid Type-I control.)
- Shafer, G. (2021). *Testing by Betting: A Strategy for Statistical and Scientific
  Communication.* Journal of the Royal Statistical Society, Series A, 184(2), 407–431.
  (the betting-martingale framing of a test.)
- Vovk, V., & Wang, R. (2021). *E-values: calibration, combination and applications.*
  Annals of Statistics 49(3), 1736–1754. (arithmetic averaging as the admissible merge of
  arbitrarily-dependent e-values — the dependence-safe combiner used here.)

*Citation-verification note: titles, authors, venues, volumes and page ranges above were
drafted from the implementer's knowledge and should be verified against the primary
sources before they enter `research/paper/`.*
