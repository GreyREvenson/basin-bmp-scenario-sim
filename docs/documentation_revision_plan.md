# Documentation completion plan

[Current framework architecture](framework_architecture.md) | [Back to README](../readme.md)

## Objective and sequencing

Maintain a single consistent, current description of the framework, scientific
formulations, inputs/outputs and supported execution paths. Update directly
impacted documentation with each remaining implementation patch. After the
architecture and correctness work stabilizes, perform a dedicated full-document
revision before merging/releasing the branch. Do not treat the collection of
phase notes as the user manual or imply that every historical interface is still
supported.

## Complete existing documentation inventory and disposition

| Group | Existing documents | Planned work |
|---|---|---|
| Entry point and contributor guidance | `readme.md`, `contributing.md` | Reorganize around installation, native/selected-backend quick starts, science, users and developers; document tests and extension boundaries. |
| Scientific concepts | `model_overview.md`, `statistical_mode.md`, `plet_rusle_mode.md`, `bmp_simulation.md` | Verify equations, units, supported pathways, annual semantics, BMP eligibility/stacking, routing, scope and limitations against current assemblies and tests. |
| AFO science and examples | `animal_feeding_operations.md`, `afo_mass_based.md`, `afo_example_geopackage_reference.md`, `afo_example_metadata.md` | Reconcile method options, feedlot runoff, inventory/excretion, allocation, export, recovery, source-specific mass accounting and bundled example tables. Clearly distinguish the current configuration default (`concentration_increment`, PLET-only), the explicit `mass_based` method, and the default constant-export vs opt-in runoff-adjusted export within `mass_based`. |
| Inputs, outputs and utilities | `configuration.md`, `input_distributions.md`, `input_output_reference.md`, `create_parcel_up_usgs.md` | Verify current CLI, YAML/CSV/GeoPackage schemas, scoping, defaults, validation, output filenames/units, and current connectivity utility rather than obsolete `parcel_up` guidance. |
| Reproducibility and validation | `reproducibility_validation.md` | Reconcile RNG ownership, replay, seed scheduling, parallelism, checkpoint/provenance safeguards, limitations and test evidence. |
| Architecture history | `architecture_refactor_status.md`, `architecture_refactor_phase18_status.md`, `phase4_*` through `phase10_*` | Preserve historical intent/evidence, label as historical, redirect readers to canonical architecture and BMI guides. Remove misleading current-tense obsolete API claims from active guidance. |
| Backend operation | `phase11_*`, `phase12_*`, `phase13_*`, `phase19_*`, `phase20_*`, `phase21_*` | Consolidate current backend selection, startup, annual exchange, lifecycle and interoperability into a maintained backend/BMI guide; cross-reference versioned schemas. |
| Analysis and decision support | `phase14_*`, `phase15_*`, `phase16_*`, `phase17_*`, `phase18_*` | Consolidate supported analyses, command examples, assumptions, output schemas and interpretation into a maintained analysis guide. |
| Release evidence | `phase22_*`, `phase23_*`, `phase24_*`, `phase25_*`, `phase26_*` | Reconcile portability, provenance, acceptance and release checks; avoid equating technical certification with scientific validation. |
| Package evolution | `phase27_*`, `phase28_*`, `phase29_*`, `phase30_*`, `phase31_*`, `phase32_*`, `phase33_*` and later phases | Preserve as migration/history notes; link to current package map and canonical import owners. |

All `docs/*.md` files present in Phase 33 are covered by these groups. Review
example READMEs, script/utility help and public docstrings as well. Historical
license and third-party reference documents are not scientific documentation to
rewrite. Do not modify original citations or external standards.

## Completion checks

- Cross-check every current path, CLI flag, configuration key, public BMI
  variable, unit and schema against implementation, example files and tests.
- Verify scientific equations and assumptions against the current source and
  cited references; preserve limitations and distinguish default vs opt-in
  modes. No new scientific claims without evidence.
- Walk through current native and selected-backend quick starts on clean
  installations, including representative statistical, PLET/RUSLE, AFO and
  structural BMP cases. Validate example file references and output schemas.
- Run the complete regression suite, numerical goldens, replay/serial-parallel
  comparisons and available public BMI contract acceptance checks. Record any
  dependencies or platform-specific checks that remain unverified.
- Run a documentation link and obsolete-import-path audit; distinguish clearly
  marked history from active references. Maintain a concise index from the
  README so users do not need to reconstruct the framework from 33+ patch notes.

The documentation work is not complete merely because this plan exists. Phase
33 adds the current architecture reference and revises the affected input/state
ownership explanations; the full scientific and user-manual reconciliation
remains a release prerequisite.

Phase 34 updates the current architecture and both AFO scientific guides for
prepared sampling records. The external GeoPackage/CSV schema is unchanged.
The comprehensive user, scientific and developer documentation revision
remains a release prerequisite after the structural and integrity patches.

Phase 35 updates the framework reference and records the consolidated BMI
transaction, explicit full-domain PLET initialization, and resolved scientific
methods. The current patch does not replace the comprehensive documentation
audit. Next: checkpoint/output integrity (Phase 36), then the full user,
scientific and developer documentation revision (Phase 37), followed by release
verification (Phase 38).

Phase 36 adds output-directory ownership, checkpoint invalidation and software
provenance, and rejects ambiguous configuration keys. The comprehensive
documentation reconciliation is now the next planned phase (37), followed by
final release verification (38). Phase 36 updates the affected operational
guides but does not claim to complete the broader scientific documentation audit.
