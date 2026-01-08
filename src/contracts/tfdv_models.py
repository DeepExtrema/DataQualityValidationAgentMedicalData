"""TFDV-specific models for Lane A."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from src.contracts.common_models import ArtifactURI, LaneStatus


class TFDVStatisticsRef(BaseModel):
    """Reference to computed TFDV statistics."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    uri: ArtifactURI = Field(..., description="URI to statistics file")
    num_examples: int = Field(default=0, ge=0, description="Number of examples processed")
    num_features: int = Field(default=0, ge=0, description="Number of features")


class TFDVSchemaRef(BaseModel):
    """Reference to a TFDV schema."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    uri: ArtifactURI = Field(..., description="URI to schema file")
    version: str | None = Field(default=None, description="Schema version")
    inferred: bool = Field(
        default=False, description="Whether schema was inferred (vs provided)"
    )


class TFDVAnomalyInfo(BaseModel):
    """Information about a single TFDV anomaly."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    feature_name: str = Field(..., description="Name of the feature with anomaly")
    anomaly_type: str = Field(..., description="Type of anomaly detected")
    severity: str = Field(..., description="Severity: INFO, WARNING, ERROR")
    description: str = Field(..., description="Human-readable description (PII-safe)")
    short_description: str | None = Field(default=None, description="Short description")


class TFDVAnomaliesRef(BaseModel):
    """Reference to TFDV anomalies output."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    uri: ArtifactURI = Field(..., description="URI to anomalies file")
    anomaly_count: int = Field(default=0, ge=0, description="Number of anomalies")
    anomalies: list[TFDVAnomalyInfo] = Field(
        default_factory=list, description="List of detected anomalies"
    )


class TFDVArtifacts(BaseModel):
    """All artifacts produced by TFDV lane."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    statistics: TFDVStatisticsRef | None = Field(
        default=None, description="Computed statistics"
    )
    schema_ref: TFDVSchemaRef | None = Field(
        default=None, description="Schema (inferred or provided)"
    )
    anomalies: TFDVAnomaliesRef | None = Field(
        default=None, description="Validation anomalies"
    )


class TFDVOutcome(BaseModel):
    """Outcome from running TFDV lane."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: LaneStatus = Field(..., description="Lane status")
    artifacts: TFDVArtifacts = Field(
        default_factory=TFDVArtifacts, description="Produced artifacts"
    )
    score: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Quality score"
    )
    critical_anomalies: int = Field(
        default=0, ge=0, description="Count of critical anomalies"
    )
    warning_anomalies: int = Field(
        default=0, ge=0, description="Count of warning anomalies"
    )
    latency_ms: int = Field(default=0, ge=0, description="Execution time")
    message: str | None = Field(default=None, description="Status message")

