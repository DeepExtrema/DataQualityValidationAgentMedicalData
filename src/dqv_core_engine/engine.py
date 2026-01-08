"""DQV Core Engine - orchestration of Lane A and Lane B.

Runs both validation lanes, aggregates results, persists artifacts,
and returns the final gate decision.
"""

from __future__ import annotations

import time
import uuid
from typing import TYPE_CHECKING, Any

from src.contracts.common_models import (
    ArtifactURI,
    ComponentName,
    GateDecision,
    LaneStatus,
    TelemetryEventType,
    TelemetryStatus,
)
from src.contracts.dqv_models import (
    DQVArtifacts,
    DQVSuccessResponse,
    LaneResult,
)
from src.dqv_core_engine.fingerprint import compute_idempotency_key
from src.dqv_core_engine.policy import PolicyEngine


if TYPE_CHECKING:
    from src.artifact_store_adapter.store import LocalArtifactStore
    from src.contracts.dqv_models import DQVRequest
    from src.observability.telemetry import TelemetryImpl
    from src.protocols.mdpt_runner import MDPTRunner
    from src.protocols.tfdv_runner import TFDVRunner


class CoreEngine:
    """DQV Core Engine - orchestrates validation lanes.

    Responsibilities:
    - Run Lane A (TFDV) and Lane B (MDPT)
    - Aggregate results
    - Apply gating policy
    - Persist artifacts
    - Return final response
    """

    def __init__(
        self,
        *,
        tfdv_runner: "TFDVRunner | None" = None,
        mdpt_runner: "MDPTRunner | None" = None,
        artifact_store: "LocalArtifactStore | None" = None,
        telemetry: "TelemetryImpl | None" = None,
        artifact_base_path: str = "artifacts",
    ) -> None:
        """Initialize the core engine.

        Args:
            tfdv_runner: Lane A runner (optional)
            mdpt_runner: Lane B runner (optional)
            artifact_store: Artifact store for persistence
            telemetry: Telemetry for events
            artifact_base_path: Base path for artifacts
        """
        self._tfdv_runner = tfdv_runner
        self._mdpt_runner = mdpt_runner
        self._artifact_store = artifact_store
        self._telemetry = telemetry
        self._artifact_base_path = artifact_base_path

    def run(
        self,
        request: "DQVRequest",
        *,
        run_id: str | None = None,
    ) -> DQVSuccessResponse:
        """Run the core validation engine.

        Args:
            request: DQV request
            run_id: Optional run ID (generated if not provided)

        Returns:
            DQVSuccessResponse with gate decision and artifacts
        """
        start_time = time.time()

        # Generate run_id if not provided
        if run_id is None:
            run_id = str(uuid.uuid4())[:8]

        # Compute idempotency key
        idempotency_key = compute_idempotency_key(request)

        # Emit start event
        self._emit_event(
            TelemetryEventType.DQV_ENGINE_STARTED,
            trace_id=request.trace_id,
            run_id=run_id,
            idempotency_key=idempotency_key,
        )

        # Create policy engine
        policy_engine = PolicyEngine.from_config(request.policy_config)

        # Build artifact root
        artifact_root = f"{self._artifact_base_path}/{request.trace_id}/{idempotency_key}"

        # Run Lane A (TFDV)
        lane_a_result = self._run_lane_a(
            request=request,
            trace_id=request.trace_id,
            run_id=run_id,
            artifact_root=artifact_root,
        )

        # Run Lane B (MDPT)
        lane_b_result = self._run_lane_b(
            request=request,
            trace_id=request.trace_id,
            run_id=run_id,
            artifact_root=artifact_root,
        )

        # Compute gate decision
        gate, rationale = policy_engine.compute_gate(lane_a_result, lane_b_result)
        quality_score = policy_engine.compute_quality_score(lane_a_result, lane_b_result)

        # Build artifacts
        artifacts = self._build_artifacts(lane_a_result, lane_b_result, artifact_root)

        # Persist gate decision
        self._persist_gate_decision(
            artifact_root=artifact_root,
            gate=gate,
            rationale=rationale,
            quality_score=quality_score,
        )

        # Calculate latency
        total_latency_ms = int((time.time() - start_time) * 1000)

        # Emit completion event
        event_type = TelemetryEventType.DQV_GATE_FAIL if gate == GateDecision.FAIL else TelemetryEventType.DQV_ENGINE_COMPLETED
        self._emit_event(
            event_type,
            trace_id=request.trace_id,
            run_id=run_id,
            idempotency_key=idempotency_key,
            latency_ms=total_latency_ms,
            metadata={"gate": gate.value, "rationale": rationale},
        )

        return DQVSuccessResponse(
            trace_id=request.trace_id,
            run_id=run_id,
            idempotency_key=idempotency_key,
            gate=gate,
            quality_score=quality_score,
            lane_a_result=lane_a_result,
            lane_b_result=lane_b_result,
            artifacts=artifacts,
            total_latency_ms=total_latency_ms,
            cached=False,
        )

    def _run_lane_a(
        self,
        request: "DQVRequest",
        trace_id: str,
        run_id: str,
        artifact_root: str,
    ) -> LaneResult | None:
        """Run Lane A (TFDV) validation."""
        if not request.tfdv_config.enabled:
            return None

        if self._tfdv_runner is None:
            # No runner configured - skip
            return LaneResult(
                lane_name="lane_a",
                status=LaneStatus.SKIPPED,
                message="TFDV runner not configured",
            )

        start_time = time.time()

        try:
            outcome = self._tfdv_runner.run(
                dataset_ref=request.dataset_ref,
                config=request.tfdv_config,
                trace_id=trace_id,
                run_id=run_id,
                artifact_root=artifact_root,
            )

            # Convert outcome to LaneResult
            artifact_uris: dict[str, ArtifactURI] = {}
            if outcome.artifacts.statistics:
                artifact_uris["statistics"] = outcome.artifacts.statistics.uri
            if outcome.artifacts.schema_ref:
                artifact_uris["schema"] = outcome.artifacts.schema_ref.uri
            if outcome.artifacts.anomalies:
                artifact_uris["anomalies"] = outcome.artifacts.anomalies.uri

            latency_ms = int((time.time() - start_time) * 1000)

            return LaneResult(
                lane_name="lane_a",
                status=outcome.status,
                score=outcome.score,
                artifact_uris=artifact_uris,
                message=outcome.message,
                latency_ms=latency_ms,
            )

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            return LaneResult(
                lane_name="lane_a",
                status=LaneStatus.ERROR,
                message=f"TFDV error: {e}",
                latency_ms=latency_ms,
            )

    def _run_lane_b(
        self,
        request: "DQVRequest",
        trace_id: str,
        run_id: str,
        artifact_root: str,
    ) -> LaneResult | None:
        """Run Lane B (MDPT) validation."""
        if not request.mdpt_config.enabled:
            return None

        if self._mdpt_runner is None:
            # No runner configured - return SKIPPED with message
            return LaneResult(
                lane_name="lane_b",
                status=LaneStatus.SKIPPED,
                message="MDPT runner not configured",
            )

        # Check prerequisites
        prereqs_met, prereq_reason = self._mdpt_runner.check_prerequisites(
            request.mdpt_config
        )
        if not prereqs_met:
            return LaneResult(
                lane_name="lane_b",
                status=LaneStatus.SKIPPED,
                message=f"MDPT prerequisites not met: {prereq_reason}",
            )

        start_time = time.time()

        try:
            outcome = self._mdpt_runner.run(
                dataset_ref=request.dataset_ref,
                config=request.mdpt_config,
                trace_id=trace_id,
                run_id=run_id,
                artifact_root=artifact_root,
            )

            # Convert outcome to LaneResult
            artifact_uris: dict[str, ArtifactURI] = {}
            if outcome.artifacts.diagnoses_results:
                artifact_uris["diagnoses"] = outcome.artifacts.diagnoses_results
            if outcome.artifacts.measurements_results:
                artifact_uris["measurements"] = outcome.artifacts.measurements_results
            if outcome.artifacts.drugs_results:
                artifact_uris["drugs"] = outcome.artifacts.drugs_results

            latency_ms = int((time.time() - start_time) * 1000)

            return LaneResult(
                lane_name="lane_b",
                status=outcome.status,
                score=outcome.score,
                artifact_uris=artifact_uris,
                findings=[r.model_dump() for r in outcome.test_results[:10]],  # Convert to dicts
                message=outcome.message,
                latency_ms=latency_ms,
            )

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            return LaneResult(
                lane_name="lane_b",
                status=LaneStatus.ERROR,
                message=f"MDPT error: {e}",
                latency_ms=latency_ms,
            )

    def _build_artifacts(
        self,
        lane_a_result: LaneResult | None,
        lane_b_result: LaneResult | None,
        artifact_root: str,
    ) -> DQVArtifacts:
        """Build artifacts container from lane results."""
        artifacts = DQVArtifacts()

        # Lane A artifacts
        if lane_a_result and lane_a_result.artifact_uris:
            if "schema" in lane_a_result.artifact_uris:
                artifacts = artifacts.model_copy(
                    update={"tfdv_schema": lane_a_result.artifact_uris["schema"]}
                )
            if "statistics" in lane_a_result.artifact_uris:
                artifacts = artifacts.model_copy(
                    update={"tfdv_stats": lane_a_result.artifact_uris["statistics"]}
                )
            if "anomalies" in lane_a_result.artifact_uris:
                artifacts = artifacts.model_copy(
                    update={"tfdv_anomalies": lane_a_result.artifact_uris["anomalies"]}
                )

        # Lane B artifacts
        if lane_b_result and lane_b_result.artifact_uris:
            mdpt_results = list(lane_b_result.artifact_uris.values())
            artifacts = artifacts.model_copy(update={"mdpt_results": mdpt_results})

        return artifacts

    def _persist_gate_decision(
        self,
        artifact_root: str,
        gate: GateDecision,
        rationale: str,
        quality_score: float | None,
    ) -> None:
        """Persist the gate decision as dqv_gate.json."""
        if self._artifact_store is None:
            return

        gate_data = {
            "gate": gate.value,
            "rationale": rationale,
            "quality_score": quality_score,
        }

        uri = f"{artifact_root}/dqv_gate.json"
        self._artifact_store.put_json(uri, gate_data)

    def _emit_event(
        self,
        event_type: TelemetryEventType,
        *,
        trace_id: str,
        run_id: str,
        idempotency_key: str | None = None,
        latency_ms: int = 0,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Emit a telemetry event."""
        if self._telemetry is None:
            return

        self._telemetry.emit_simple(
            event_type,
            trace_id=trace_id,
            run_id=run_id,
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key=idempotency_key or "",
            latency_ms=latency_ms,
            metadata=metadata,
        )

