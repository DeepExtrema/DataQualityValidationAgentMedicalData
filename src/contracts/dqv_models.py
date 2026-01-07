"""DQV Request/Response models - Pydantic v2 boundary contracts.

This module defines:
- DQVRequest: input DTO for validate()
- DQVSuccessResponse: successful validation result
- DQVErrorResponse: error response
- Supporting models: DatasetRef, TFDVConfig, MDPTConfig, PolicyConfig
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.contracts.common_models import (
    ArtifactURI,
    ErrorPayload,
    GateDecision,
    LaneStatus,
)


class DatasetFormat(str, Enum):
    """Supported dataset formats."""

    CSV = "csv"
    XLSX = "xlsx"
    PARQUET = "parquet"
    JSONL = "jsonl"


class MDPTMode(str, Enum):
    """MDPT reference pack modes."""

    CURATED_PACK = "curated_pack"
    GENERATED_PACK = "generated_pack"


class TableRef(BaseModel):
    """Reference to a single table within a dataset."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(..., description="Logical table name (e.g., 'patients')")
    uri: str = Field(..., description="URI to the table file")
    format: DatasetFormat = Field(..., description="File format")


class DatasetRef(BaseModel):
    """Reference to a dataset (one or more tables)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tables: list[TableRef] = Field(
        ..., min_length=1, description="List of table references"
    )
    content_hash: str | None = Field(
        default=None, description="SHA256 hash of dataset content (for idempotency)"
    )

    @field_validator("tables")
    @classmethod
    def validate_unique_table_names(cls, v: list[TableRef]) -> list[TableRef]:
        """Ensure table names are unique."""
        names = [t.name for t in v]
        if len(names) != len(set(names)):
            msg = "Table names must be unique"
            raise ValueError(msg)
        return v


class TFDVConfig(BaseModel):
    """Configuration for Lane A: TFDV Runner."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = Field(default=True, description="Whether Lane A is enabled")
    schema_uri: str | None = Field(
        default=None, description="URI to existing schema (if not inferring)"
    )
    schema_version: str | None = Field(
        default=None, description="Version of the schema"
    )
    infer_schema: bool = Field(
        default=True, description="Whether to infer schema if not provided"
    )
    enable_drift_detection: bool = Field(
        default=False, description="Whether to check for drift against baseline"
    )
    baseline_stats_uri: str | None = Field(
        default=None, description="URI to baseline statistics for drift detection"
    )


class MDPTConfig(BaseModel):
    """Configuration for Lane B: MDPT/DFtest Runner."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = Field(default=True, description="Whether Lane B is enabled")
    mode: MDPTMode = Field(
        default=MDPTMode.CURATED_PACK, description="curated_pack or generated_pack"
    )
    pack_id: str | None = Field(
        default=None, description="ID of the curated pack to use"
    )
    pack_version: str | None = Field(
        default=None, description="Version of the pack"
    )

    # Required only for generated_pack mode
    definition_file_uri: str | None = Field(
        default=None, description="URI to disease definition file (generated_pack only)"
    )
    dictionary_uri: str | None = Field(
        default=None, description="URI to data dictionary (generated_pack only)"
    )
    diagnosis: str | None = Field(
        default=None, description="Diagnosis name (generated_pack only)"
    )
    region: str | None = Field(
        default=None, description="Region (generated_pack only)"
    )

    @model_validator(mode="after")
    def validate_generated_pack_requirements(self) -> "MDPTConfig":
        """Ensure required fields are present for generated_pack mode."""
        if self.mode == MDPTMode.GENERATED_PACK and self.enabled:
            required = ["definition_file_uri", "dictionary_uri", "diagnosis", "region"]
            missing = [f for f in required if getattr(self, f) is None]
            if missing:
                msg = f"generated_pack mode requires: {', '.join(missing)}"
                raise ValueError(msg)
        return self


class PolicyConfig(BaseModel):
    """Configuration for gating policy and thresholds."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: str = Field(default="1.0", description="Policy config version")
    warn_threshold: float = Field(
        default=0.4, ge=0.0, le=1.0, description="Score threshold for WARN"
    )
    fail_threshold: float = Field(
        default=0.7, ge=0.0, le=1.0, description="Score threshold for FAIL"
    )
    shadow_mode: bool = Field(
        default=False, description="Run but don't gate (compute only)"
    )
    stop_on_fail: bool = Field(
        default=True, description="Whether to stop pipeline on FAIL"
    )
    lane_b_skip_on_missing: bool = Field(
        default=True, description="Skip Lane B (WARN) if pack missing vs FAIL"
    )
    elevate_lane_b_to_fail: bool = Field(
        default=False, description="Treat Lane B failures as FAIL (not just WARN)"
    )


class DQVRequest(BaseModel):
    """Input DTO for DQV.validate().

    Required fields:
    - trace_id: for distributed tracing
    - dataset_ref: reference to the dataset to validate
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Required
    trace_id: str = Field(..., min_length=1, description="Trace ID for distributed tracing")
    dataset_ref: DatasetRef = Field(..., description="Reference to dataset tables")

    # Optional configs
    tfdv_config: TFDVConfig = Field(
        default_factory=TFDVConfig, description="Lane A configuration"
    )
    mdpt_config: MDPTConfig = Field(
        default_factory=MDPTConfig, description="Lane B configuration"
    )
    policy_config: PolicyConfig = Field(
        default_factory=PolicyConfig, description="Gating policy configuration"
    )

    # Schema reference (optional)
    schema_uri: str | None = Field(
        default=None, description="URI to expected schema (overrides tfdv_config.schema_uri)"
    )
    schema_version: str | None = Field(
        default=None, description="Schema version"
    )


class LaneResult(BaseModel):
    """Result from a single validation lane."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    lane_name: str = Field(..., description="Lane identifier (lane_a or lane_b)")
    status: LaneStatus = Field(..., description="Lane status")
    score: float | None = Field(default=None, ge=0.0, le=1.0, description="Quality score")
    artifact_uris: dict[str, ArtifactURI] = Field(
        default_factory=dict, description="Artifacts produced by this lane"
    )
    findings: list[dict[str, Any]] = Field(
        default_factory=list, description="Findings/anomalies (PII-safe)"
    )
    message: str | None = Field(default=None, description="Status message")
    latency_ms: int = Field(default=0, ge=0, description="Lane execution time")


class DQVArtifacts(BaseModel):
    """URIs to all artifacts produced by DQV validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dqv_gate: ArtifactURI | None = Field(default=None, description="dqv_gate.json")
    dqv_report_json: ArtifactURI | None = Field(
        default=None, description="dqv_report.json"
    )
    dqv_report_md: ArtifactURI | None = Field(
        default=None, description="dqv_report.md"
    )

    # Lane A artifacts
    tfdv_schema: ArtifactURI | None = Field(default=None, description="TFDV schema")
    tfdv_stats: ArtifactURI | None = Field(default=None, description="TFDV statistics")
    tfdv_anomalies: ArtifactURI | None = Field(
        default=None, description="TFDV anomalies"
    )

    # Lane B artifacts
    mdpt_results: list[ArtifactURI] = Field(
        default_factory=list, description="MDPT result files"
    )


class DQVSuccessResponse(BaseModel):
    """Successful DQV validation response."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Identifiers
    trace_id: str = Field(..., description="Trace ID from request")
    run_id: str = Field(..., description="Unique run ID for this invocation")
    idempotency_key: str = Field(..., description="Computed idempotency key")
    timestamp: datetime = Field(
        default_factory=datetime.utcnow, description="Response timestamp"
    )

    # Gate result
    gate: GateDecision = Field(..., description="Overall gate decision")
    quality_score: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Aggregate quality score"
    )

    # Lane results
    lane_a_result: LaneResult | None = Field(
        default=None, description="Lane A (TFDV) result"
    )
    lane_b_result: LaneResult | None = Field(
        default=None, description="Lane B (MDPT) result"
    )

    # Artifacts
    artifacts: DQVArtifacts = Field(
        default_factory=DQVArtifacts, description="Artifact URIs"
    )

    # Metrics
    total_latency_ms: int = Field(default=0, ge=0, description="Total execution time")
    cached: bool = Field(default=False, description="Whether result was from cache")


class DQVErrorResponse(BaseModel):
    """Error response from DQV validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Identifiers
    trace_id: str = Field(..., description="Trace ID from request")
    run_id: str = Field(..., description="Unique run ID for this invocation")
    idempotency_key: str | None = Field(
        default=None, description="Idempotency key (if computed)"
    )
    timestamp: datetime = Field(
        default_factory=datetime.utcnow, description="Response timestamp"
    )

    # Error info
    error: ErrorPayload = Field(..., description="Error details")

    # Partial results (if available)
    gate: GateDecision = Field(
        default=GateDecision.FAIL, description="Gate defaults to FAIL on error"
    )
    partial_artifacts: DQVArtifacts | None = Field(
        default=None, description="Partial artifacts (if any were written)"
    )

