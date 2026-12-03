"""Versioned identities and scope of annual software-verification evidence.

Version 4 changes report terminology while retaining the existing annual BMI
checks. It does not represent removal of that execution path or new scientific
validation. Earlier report versions must be regenerated under current code.
"""
from __future__ import annotations

from typing import Any, Literal

ACCEPTANCE_REPORT_SCHEMA_VERSION = 4
PORTABILITY_REPORT_SCHEMA_VERSION = 4
GATE_SCHEMA_VERSION = 4
ACCEPTANCE_SCOPE = "project_annual_bmi_black_box_verification"
PORTABILITY_SCOPE = "project_annual_bmi_serial_parallel_spawn_and_resume_verification"
IDENTITY_FIELDS = (
    "selection_sha256", "startup_sha256", "model_config_sha256",
    "public_contract_sha256", "framework_source_sha256", "scientific_inputs_sha256",
    "external_backend_source_sha256", "additional_scientific_input_count",
)


def validate_report_contract(data: dict[str, Any], kind: Literal["acceptance", "portability"]) -> None:
    """Reject old or mismatched evidence before interpreting its check results."""
    version, scope = {
        "acceptance": (ACCEPTANCE_REPORT_SCHEMA_VERSION, ACCEPTANCE_SCOPE),
        "portability": (PORTABILITY_REPORT_SCHEMA_VERSION, PORTABILITY_SCOPE),
    }[kind]
    actual = data.get(f"{kind}_schema_version")
    if type(actual) is not int or actual != version or data.get("scope") != scope:
        raise ValueError(
            f"{kind.capitalize()} report schema or scope is incompatible; expected schema {version}. "
            "Regenerate verification evidence with the current framework and "
            "basin_bmp_sim.verification.local_verification on each required operating system. "
            "Keep historical reports unchanged; editing their labels does not rerun the checks."
        )
