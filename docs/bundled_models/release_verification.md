# Evaluator and study release evidence

[Documentation index](../index.md) | [Developer verification](../release_verification.md)

## What the checks establish

The software-check package is `basin_bmp_sim.verification`. It verifies the
plain evaluator and primary study workflow used by the framework:

- A factory receives `(parameters, input_files)` and returns an evaluator
  called as `(inventory, rng)`.
- Evaluator results satisfy the configured metric contract. Repeating the same
  inventory and random seed after a different inventory produces the same
  result, and a fresh evaluator instance reproduces it.
- The existing optional `close()` hook is called after successful work and
  after an injected caller failure. A plain function does not need a cleanup
  method. This observes invocation and successful return, not the release of
  an opaque external resource.
- A configured streaming study produces identical scientific summaries and
  retained records when run serially and with actual spawned workers on the
  current host.
- Resuming an already completed checkpoint preserves its files, and completed
  analyses and figures are generated without changing the existing run files.

There is no separate model clock, grid or variable-access protocol for these
checks. Additional models implement the [inventory evaluator contract](../model_integration.md).
The selected factory is trusted executable code. A factory that raises before
returning an evaluator owns cleanup of its partially allocated resources.

These checks establish software behavior for the declared workload. They do
not establish calibration, empirical scientific accuracy, conformance to an
external scientific standard, or the adequacy of every possible input. The
illustrative evaluator demonstrates integration, not watershed hydrology.

## Regression and configuration checks

From the repository root, install the appropriate optional dependencies and
run the tests:

```bash
python -m pip install -e ".[native,dev]"
python -m pytest tests
python -m pytest scripts/test_documentation.py
```

The ordinary suite uses synthetic inputs. The documentation checks depend on
shipped example files and remain opt-in. Preserve golden results and RNG draw
order during a behavior-preserving refactor. Review changes to annual
hydrology, BMP response, mass ledgers, pathway accounting and outlet reductions
independently of integration verification.

The separate configured annual smoke test is:

```bash
python -m pytest tests_cfg/test_user_config_integration.py --model-config examples/east_fork/plet_rusle/deterministic/formulation.yaml
```

For the actual spawned-study integration test, set
`BASIN_BMP_PORTABILITY_STUDY` to a small streaming study YAML and run:

```bash
python -m pytest tests_cfg/test_study_spawn_integration.py
```

A missing-input or missing-dependency skip is not a successful check.

## Collect evidence on the current host

The bundled independent study is small enough for routine verification and
requires only the framework and reporting dependencies:

```bash
python -m pip install -e ".[dev,reporting]"
python -m basin_bmp_sim.verification.local_verification examples/independent/study.yaml evidence --workers 2
```

Run the same command on **Windows** and **Linux**. The command records the
actual operating system; there is no option to impersonate another platform.
It writes `evidence/acceptance.json` and the current host's
`evidence/windows.json` or `evidence/linux.json`. A single-host collection
returns `pending_evidence`.

The example selects 12 inventories, three parameter sets and four replicates,
so it performs 144 evaluations in each complete serial or spawned run.
Acceptance separately executes five evaluations for each strategy/parameter
set using the first two selected inventories and replicate 1. The example has
one strategy, so acceptance executes 15 evaluations in total. Every configured
study strategy is included; the command does not silently shrink the workload.

For an expensive model formulation, prepare a deliberately small study using
the ordinary study/evaluation/strategy inputs. Copy the complete parameterization
directory if needed to preserve relative scientific-file references. Select
at least **two inventories per strategy**, use a streaming `batch_size` of at
least **two**, and select at least **two workers** for verification. Use the
normal `experiment.inventory_ids`, `parameter_sets`, `replicates` and strategy
`n_realizations` settings to specify the workload. Worker counts from two to
64 are accepted by this verifier. Portability checks require `workflow:
streaming`; the acceptance-only command also accepts a decoupled study.

Temporary simulation and reporting outputs are removed when the check finishes.
The evidence files record counts, checks, identities and content digests. To
inspect a study's complete scientific outputs yourself, run its normal two
commands separately:

```bash
basin-bmp-run examples/independent/study.yaml outputs/independent
basin-bmp-report outputs/independent
```

## Separate the checks when useful

The collection command combines these two operations:

```bash
python -m basin_bmp_sim.verification.acceptance examples/independent/study.yaml evidence/acceptance.json
python -m basin_bmp_sim.verification.portability examples/independent/study.yaml evidence/linux.json --workers 2
```

Use `evidence/windows.json` for the second command on Windows. A filename does
not establish platform identity: the report records the actual host, and the
gate rejects a report supplied in the wrong platform slot.

The corresponding Python APIs are:

```python
from basin_bmp_sim.verification.acceptance import accept_study
from basin_bmp_sim.verification.portability import verify_portability
from basin_bmp_sim.verification.local_verification import run_local_verification

acceptance = accept_study("examples/independent/study.yaml")
portability = verify_portability("examples/independent/study.yaml", workers=2)
result = run_local_verification("examples/independent/study.yaml", "evidence", workers=2)
```

Put calls that spawn processes inside the usual `if __name__ == "__main__":`
guard in an importable Python script. The module CLIs already have this guard.

## Combine Windows and Linux evidence

Use the same framework source, evaluator entrypoint, configuration and declared
scientific inputs on both hosts. Prefer portable relative paths in the YAMLs.
After collecting one host, copy its platform report into the other host's
`evidence` directory before running collection there. Alternatively, collect
both hosts in separate directories and combine the reports afterward.

The local collector preflights any existing opposite-platform report. It
rejects obsolete, stale or incompatible evidence before executing the new
checks or replacing existing local reports. All new checks and identity
comparisons finish before publication. Reports are replaced atomically one
file at a time, not as a transactional bundle; an OS failure between writes
can still leave a partial bundle requiring another gate review.

Run the gate with all three reports:

```bash
python -m basin_bmp_sim.verification.release_gate --acceptance evidence/acceptance.json --windows evidence/windows.json --linux evidence/linux.json --report evidence/readiness.json --require-ready
```

A complete result is `ready_for_architecture_release_review`. Missing evidence
produces `pending_evidence`; with `--require-ready` this exits nonzero while
still writing the pending review. Malformed or inconsistent evidence is an
error and does not replace a previous review report. The gate also performs a
static import check of the illustrative evaluator to confirm it uses only the
public evaluation contract from the framework.

The reports are unsigned local JSON. Reviewers must corroborate their actual
origin and platform runs. A Windows-shaped test fixture, a renamed Linux
report or a claimed platform field is not substitute evidence. Unit tests use
synthetic reports to test rejection and gate logic; release collection must
execute on both hosts.

## Identity and comparison rules

Every acceptance and portability report records five SHA-256 identities:

| Field | Content identified |
|---|---|
| `configuration_sha256` | Study, evaluation and file-backed strategy YAML content; inline strategies are included in the study content |
| `scientific_inputs_sha256` | Every declared evaluation and landscape input, including directory members and recognized dataset sidecars |
| `evaluation_contract_sha256` | Inventory, metric/result and evaluator execution contract source |
| `framework_source_sha256` | Installed framework Python source and bundled JSON/CSV data |
| `evaluator_source_sha256` | Selected evaluator factory entrypoint file |

Absolute checkout/output locations are excluded from the identities, but an
absolute path explicitly written into a configuration is still configuration
content. Configuration text and framework/Python entrypoint source normalize
CRLF to LF. Declared scientific assets require identical bytes. Asset labels
and relative member names preserve the identities of directory contents.

The gate requires matching identities across reports and checks the current
installed framework, evaluator contract and evaluator entrypoint source.
Collection rechecks inputs and source after execution, so files modified
during verification invalidate that collection. Runtime Python and core
library versions are recorded for review. Undeclared transitive evaluator
modules, native libraries and assets are not exhaustively discovered; declare
scientific assets in `input_files` and document the environment needed by an
external evaluator.

Serial/spawned comparisons are exact **within each host** and cover the full
scientific summary plus every record retained by the selected retention mode.
Summary-only retention does not store each individual prediction, so it
cannot provide individual-record comparisons. Cross-platform floating-point
byte identity is not required by this gate; Windows and Linux are checked
independently against their own serial runs.

Resume evidence covers an **already completed checkpoint**. Interrupted-batch
recovery and abrupt worker failures have separate regression tests; this
report does not claim to inject those faults into every external model.
Reporting evidence checks the completion manifest, referenced figure files
and preservation of completed run files. It does not judge figure appearance
or scientific usefulness.

## Verification report migration

The current evidence contract is version **5**:

| Report | Version field and required value | Required scope |
|---|---|---|
| Acceptance | `acceptance_schema_version: 5` | `inventory_evaluator_repeatability_and_lifetime_verification` |
| Portability | `portability_schema_version: 5` | `study_serial_spawn_completed_resume_and_reporting_verification` |
| Release gate | `release_gate_schema_version: 5` | Review of matching acceptance and Windows/Linux study reports |

The filenames remain `acceptance.json`, `windows.json` and `linux.json`.
Historical version-4 evidence exercised a retired interface and cannot
qualify for the current gate. Preserve old reports as historical records,
then collect fresh evidence in a new directory. Do not edit version fields,
scopes, operating systems or hashes to make old evidence appear current.

This migration is separate from completed scientific outputs. Their public
schemas and filenames are unchanged; compatible completed studies remain
analyzable and plottable under the normal manifest checks. Partial checkpoints
remain tied to their recorded source identity. See [run integrity](run_integrity.md).

## Package and release review

Build a wheel, install it and its selected dependencies into a separate
environment outside the repository, and verify all installed commands. Check
that the wheel includes the callable reference evaluator, bundled reference
CSV and MIT license. Run a copied independent example in that environment.
The [developer verification guide](../release_verification.md#package-verification)
lists the commands.

Collect actual Windows and Linux evidence, inspect the recorded environments
and counts, and separately assess scientific validity and undeclared
integration dependencies. Hosted CI is optional; genuine platform evidence
is required for this local architecture review.
