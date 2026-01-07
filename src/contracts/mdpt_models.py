"""MDPT/DFtest-specific models for Lane B."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from src.contracts.common_models import ArtifactURI, LaneStatus
from src.contracts.dqv_models import MDPTMode


class ReferencePackRef(BaseModel):
    """Reference to a reference test pack."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pack_id: str = Field(..., description="Pack identifier")
    pack_version: str = Field(..., description="Pack version")
    mode: MDPTMode = Field(..., description="curated_pack or generated_pack")
    diagnosis: str | None = Field(default=None, description="Diagnosis name")
    region: str | None = Field(default=None, description="Region")


class MDPTTestResult(BaseModel):
    """Result from a single MDPT test."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    test_name: str = Field(..., description="Name of the test")
    test_type: str = Field(..., description="Type: diagnoses, measurements, or drugs")
    passed: bool = Field(..., description="Whether the test passed")
    expected_value: str | None = Field(default=None, description="Expected value")
    actual_value: str | None = Field(default=None, description="Actual value")
    message: str | None = Field(default=None, description="Test message (PII-safe)")
    severity: str = Field(default="INFO", description="Severity if failed")


class MDPTResultsSummary(BaseModel):
    """Summary of MDPT test results."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_tests: int = Field(default=0, ge=0, description="Total number of tests")
    passed: int = Field(default=0, ge=0, description="Number of passed tests")
    failed: int = Field(default=0, ge=0, description="Number of failed tests")
    skipped: int = Field(default=0, ge=0, description="Number of skipped tests")
    pass_rate: float = Field(default=0.0, ge=0.0, le=1.0, description="Pass rate")

    # By category
    diagnoses_passed: int = Field(default=0, ge=0)
    diagnoses_failed: int = Field(default=0, ge=0)
    measurements_passed: int = Field(default=0, ge=0)
    measurements_failed: int = Field(default=0, ge=0)
    drugs_passed: int = Field(default=0, ge=0)
    drugs_failed: int = Field(default=0, ge=0)


class MDPTArtifacts(BaseModel):
    """All artifacts produced by MDPT lane."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    diagnoses_results: ArtifactURI | None = Field(
        default=None, description="test_results_diagnoses_*.json"
    )
    measurements_results: ArtifactURI | None = Field(
        default=None, description="test_results_measurements_*.json"
    )
    drugs_results: ArtifactURI | None = Field(
        default=None, description="test_results_drugs_*.json"
    )
    latex_report: ArtifactURI | None = Field(
        default=None, description="Optional LaTeX report"
    )
    generated_suite: ArtifactURI | None = Field(
        default=None, description="Cached generated test suite (for generated_pack)"
    )


class MDPTInputFrames(BaseModel):
    """Input dataframes expected by MDPT.

    These are mapped from Synthea-like tables.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    data_df_path: str = Field(..., description="Path to data_df (patient demographics)")
    measurement_df_path: str = Field(
        ..., description="Path to measurement_df (observations)"
    )
    drug_df_path: str = Field(..., description="Path to drug_df (medications)")


class MDPTOutcome(BaseModel):
    """Outcome from running MDPT lane."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: LaneStatus = Field(..., description="Lane status")
    artifacts: MDPTArtifacts = Field(
        default_factory=MDPTArtifacts, description="Produced artifacts"
    )
    summary: MDPTResultsSummary = Field(
        default_factory=MDPTResultsSummary, description="Results summary"
    )
    test_results: list[MDPTTestResult] = Field(
        default_factory=list, description="Individual test results"
    )
    reference_pack: ReferencePackRef | None = Field(
        default=None, description="Reference pack used"
    )
    score: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Quality score (pass rate)"
    )
    latency_ms: int = Field(default=0, ge=0, description="Execution time")
    message: str | None = Field(default=None, description="Status message")

