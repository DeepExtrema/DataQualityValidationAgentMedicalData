"""DQV API/Interface Layer - main service implementation.

Provides:
- Boundary validation
- Idempotency handling
- Telemetry emission
- Core engine orchestration
"""

from __future__ import annotations

import time
import uuid
from typing import TYPE_CHECKING

from src.contracts.common_models import (
    ComponentName,
    ErrorPayload,
    ErrorType,
    GateDecision,
    TelemetryEventType,
    TelemetryStatus,
)
from src.contracts.dqv_models import (
    DQVErrorResponse,
    DQVRequest,
    DQVSuccessResponse,
)
from src.dqv_api_interface_layer.validators import RequestValidator
from src.dqv_core_engine.engine import CoreEngine
from src.dqv_core_engine.fingerprint import compute_idempotency_key


if TYPE_CHECKING:
    from src.artifact_store_adapter.store import LocalArtifactStore
    from src.cache_result_registry.registry import InMemoryCacheRegistry
    from src.observability.telemetry import TelemetryImpl
    from src.protocols.mdpt_runner import MDPTRunner
    from src.protocols.tfdv_runner import TFDVRunner


class DQVServiceImpl:
    """DQV Service implementation.

    Primary interface: dqv.validate(request) -> response
    """

    def __init__(
        self,
        *,
        tfdv_runner: "TFDVRunner | None" = None,
        mdpt_runner: "MDPTRunner | None" = None,
        artifact_store: "LocalArtifactStore | None" = None,
        cache_registry: "InMemoryCacheRegistry | None" = None,
        telemetry: "TelemetryImpl | None" = None,
        artifact_base_path: str = "artifacts",
    ) -> None:
        """Initialize the DQV service.

        Args:
            tfdv_runner: Lane A runner
            mdpt_runner: Lane B runner
            artifact_store: Artifact storage
            cache_registry: Idempotency cache
            telemetry: Telemetry emitter
            artifact_base_path: Base path for artifacts
        """
        self._validator = RequestValidator()
        self._cache = cache_registry
        self._telemetry = telemetry
        self._artifact_base_path = artifact_base_path

        self._core_engine = CoreEngine(
            tfdv_runner=tfdv_runner,
            mdpt_runner=mdpt_runner,
            artifact_store=artifact_store,
            telemetry=telemetry,
            artifact_base_path=artifact_base_path,
        )

    def validate(
        self, request: DQVRequest
    ) -> DQVSuccessResponse | DQVErrorResponse:
        """Validate a dataset and return gate decision with artifacts.

        Args:
            request: The validation request

        Returns:
            DQVSuccessResponse on successful validation
            DQVErrorResponse on errors
        """
        start_time = time.time()
        run_id = str(uuid.uuid4())[:8]

        # Emit start event
        self._emit_event(
            TelemetryEventType.DQV_STARTED,
            trace_id=request.trace_id,
            run_id=run_id,
            status=TelemetryStatus.STARTED,
        )

        try:
            # 1. Validate request
            validation_result = self._validator.validate(request)
            if not validation_result.valid:
                return self._create_error_response(
                    trace_id=request.trace_id,
                    run_id=run_id,
                    error=validation_result.error,  # type: ignore[arg-type]
                    start_time=start_time,
                )

            # 2. Compute idempotency key
            idempotency_key = compute_idempotency_key(request)

            # 3. Check cache for existing result
            if self._cache is not None:
                cached_response = self._cache.get(idempotency_key)
                if cached_response is not None:
                    self._emit_event(
                        TelemetryEventType.DQV_CACHE_HIT,
                        trace_id=request.trace_id,
                        run_id=run_id,
                        idempotency_key=idempotency_key,
                        status=TelemetryStatus.OK,
                    )
                    # Return cached response with updated run_id and cached flag
                    return DQVSuccessResponse(
                        trace_id=cached_response.trace_id,
                        run_id=run_id,  # Use new run_id for this invocation
                        idempotency_key=cached_response.idempotency_key,
                        gate=cached_response.gate,
                        quality_score=cached_response.quality_score,
                        lane_a_result=cached_response.lane_a_result,
                        lane_b_result=cached_response.lane_b_result,
                        artifacts=cached_response.artifacts,
                        total_latency_ms=int((time.time() - start_time) * 1000),
                        cached=True,
                    )

                # Try to acquire lock
                if not self._cache.set_in_progress(idempotency_key, run_id):
                    # Another process is working on this
                    # Wait briefly and check cache again
                    import time as t

                    t.sleep(0.1)
                    cached = self._cache.get(idempotency_key)
                    if cached is not None:
                        return DQVSuccessResponse(
                            trace_id=cached.trace_id,
                            run_id=run_id,
                            idempotency_key=cached.idempotency_key,
                            gate=cached.gate,
                            quality_score=cached.quality_score,
                            lane_a_result=cached.lane_a_result,
                            lane_b_result=cached.lane_b_result,
                            artifacts=cached.artifacts,
                            total_latency_ms=int((time.time() - start_time) * 1000),
                            cached=True,
                        )

            # 4. Run core engine
            response = self._core_engine.run(request, run_id=run_id)

            # 5. Cache the result
            if self._cache is not None:
                self._cache.set(idempotency_key, response)

            # 6. Emit completion event
            event_type = (
                TelemetryEventType.DQV_GATE_FAIL
                if response.gate == GateDecision.FAIL
                else TelemetryEventType.DQV_COMPLETED
            )
            self._emit_event(
                event_type,
                trace_id=request.trace_id,
                run_id=run_id,
                idempotency_key=idempotency_key,
                status=TelemetryStatus.OK,
                latency_ms=response.total_latency_ms,
            )

            return response

        except Exception as e:
            # Handle unexpected errors
            latency_ms = int((time.time() - start_time) * 1000)

            self._emit_event(
                TelemetryEventType.DQV_ERROR,
                trace_id=request.trace_id,
                run_id=run_id,
                status=TelemetryStatus.ERROR,
                message=str(e),
                latency_ms=latency_ms,
            )

            return DQVErrorResponse(
                trace_id=request.trace_id,
                run_id=run_id,
                error=ErrorPayload(
                    error_type=ErrorType.POLICY_FAILURE,
                    message=f"Unexpected error: {e}",
                    retryable=False,
                ),
            )

    def _create_error_response(
        self,
        trace_id: str,
        run_id: str,
        error: ErrorPayload,
        start_time: float,
    ) -> DQVErrorResponse:
        """Create an error response."""
        latency_ms = int((time.time() - start_time) * 1000)

        self._emit_event(
            TelemetryEventType.DQV_ERROR,
            trace_id=trace_id,
            run_id=run_id,
            status=TelemetryStatus.ERROR,
            message=error.message,
            latency_ms=latency_ms,
        )

        return DQVErrorResponse(
            trace_id=trace_id,
            run_id=run_id,
            error=error,
        )

    def _emit_event(
        self,
        event_type: TelemetryEventType,
        *,
        trace_id: str,
        run_id: str,
        status: TelemetryStatus,
        idempotency_key: str | None = None,
        message: str | None = None,
        latency_ms: int = 0,
    ) -> None:
        """Emit a telemetry event."""
        if self._telemetry is None:
            return

        self._telemetry.emit_simple(
            event_type,
            trace_id=trace_id,
            run_id=run_id,
            component=ComponentName.DQV_API_INTERFACE_LAYER,
            status=status,
            idempotency_key=idempotency_key or "",
            message=message,
            latency_ms=latency_ms,
        )

