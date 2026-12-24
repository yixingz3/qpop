# Reproducing qpop's claims

Everything below runs from a **clean clone** with **Python 3.9+** (the ledger core has no
dependencies). Two steps need an extra: schema validation needs `jsonschema`; the paper build
needs `pdflatex` + `bibtex`. Total time is under a minute, excluding the paper build.

`make` targets are shown first; the raw command beneath each works without `make`.

## 1. Ledger + anchor integrity — the core claim (~10s)

```bash
make test            # or: python -m pytest -q
```

Expected: every test passes. One is skipped by default: a live-network OpenTimestamps round-trip, which
you opt in to with `QPOP_TEST_LIVE_OTS=1`. Without `jsonschema`, the schema tests are skipped too. Run
`python -m pytest -q -rs` to see each skip and its reason, and `python -m pytest --collect-only -q` to
list the tests.

The suite covers:

- the ledger: field-tamper, insert, delete, reorder, terminal re-registration, tertiary-only blocking;
- drift detection for the local and the external anchor (WI-19);
- the published schemas and fixtures (with `format: date` enforced);
- the e-value module: Monte-Carlo Type-I checks under all-triggers-report and partial-reporting
  patterns, the WI-40 fixed-membership/strict-typing regressions, the WI-44 selective-reporting
  demonstration, and the cost of repeating triggers ([section 7](#7-measure-the-cost-of-repeating-triggers-10s));
- the e-value ledger integration (WI-29): frozen commitments, verified-snapshot replay, lifecycle
  validation, sidecar/alias immunity, log-space sup-decision latching, trigger checks, sidecar state;
- the synthetic walkthrough, the pinned CI actions, and the facts on these public pages.

## 2. Verify the shipped sample ledger (~1s)

```bash
make verify-sample   # or: python scripts/qpop.py verify data/synthetic/qpop_ledger_sample.jsonl
```

Expected: **`OK — 3 entries, integrity verified.`**

## 3. Watch tamper-evidence fire (~3s)

```bash
python repro/tamper_demo.py
```

Expected: step 1 verifies clean; step 2 (after editing one frozen field) reports a
`content_hash mismatch`, and the script prints **`PASS`** (exit 0).

## 4. External timestamp anchor (~1s)

```bash
python scripts/qpop.py anchor        data/synthetic/qpop_ledger_sample.jsonl
python scripts/qpop.py verify-anchor data/synthetic/qpop_ledger_sample.jsonl
```

Expected: **`anchor OK`**. Now append or edit an entry and re-run `verify-anchor`: it reports
the head/digest drift and exits non-zero. The `.anchor.json` is gitignored; add `--ots` to
also OpenTimestamps-stamp it if the client is installed.

The local manifest above proves *what* is anchored, not *when* — for a "registered before the
outcome" claim you need an external, publicly-dated service too:

```bash
python scripts/qpop.py anchor external data/synthetic/qpop_ledger_sample.jsonl --method ots
python scripts/qpop.py verify-external data/synthetic/qpop_ledger_sample.jsonl
```

Expected (with `pip install opentimestamps-client` done and network access): a
`<ledger>.external-anchor.json` sidecar with `"status": "submitted"`, then **`external anchor
OK`**. Without the `ots` client on `PATH` (or offline), the first command exits non-zero with a
clear "not found" / network-failure message and writes no sidecar — it never silently claims
anchored. This step isn't part of `make test` (see [CI: OpenTimestamps live round-trip
(manual)](../.github/workflows/ci.yml), `workflow_dispatch`-gated, since calendar-server
reachability is outside this repo's control).

## 5. Fixtures match the published schemas (~1s, needs `pip install jsonschema`)

```bash
python repro/validate_samples.py
```

Expected: **`ALL SAMPLES VALID`** — every row in `data/synthetic/` validates against
[`schemas/`](../schemas).

## 6. Build the paper (~30s, needs pdflatex + bibtex)

```bash
make paper           # -> research/paper/paper.pdf
```

Expected: a clean 37-page PDF (the v2.1 revision), no undefined references.

## 7. Measure the cost of repeating triggers (~10s)

```bash
python repro/dependence_stress.py
```

The sequential trigger test keeps its error rate only if a fire does not make the next fire more
likely. This seeded simulation breaks that assumption and prints the resulting false-"Falsified"
rates. Expected: the figures in the Limitations section of
[`EVALUE_METHODS.md`](../research/docs/EVALUE_METHODS.md#limitations-v1), which a test compares with
this script.

---

**What is *not* reproducible here, by design:** forward performance (the evaluation window is
open; no return is claimed); the live book (positions and paid feeds are never released); and the
paper's empirical evidence runs — the 38-card candidate batches, per-arm decisions, H5 audit
manifest/labels, discovery-funnel ledger, the H3 config-only engine run, and the production
gate/scoring/domain-templating engine that produced them are all private. What this directory
verifies is the released *mechanics* (ledger, hashes, anchors, schemas, e-value module, paper
build); for the empirical results, the released prompts and sanitized aggregates let you inspect
the protocol and recompute the reported aggregate arithmetic — not audit or rescore individual
decisions.
See the paper's *Reproducibility and Release* table.
