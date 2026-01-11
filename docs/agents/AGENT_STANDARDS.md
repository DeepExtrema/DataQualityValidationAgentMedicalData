# Nimblemind Agent Platform Standards

**Version:** 1.0
**Status:** Mandatory for All Agents
**Last Updated:** 2026-01-11

---

## Purpose

This document defines the **minimum requirements** that EVERY agent in the Nimblemind agentic ML pipeline must satisfy. These standards ensure:

1. **Interoperability**: Agents can communicate reliably
2. **Observability**: Workflows can be traced and debugged
3. **Reliability**: Failures are predictable and recoverable
4. **Security**: Data and privacy are protected
5. **Maintainability**: Agents can evolve independently

**Scope:** All agents (DQV, Feature Extraction, Model-Data Matcher, etc.)

---

## 1. Agent Documentation Template (MUST-HAVE)

Every agent MUST provide documentation with these sections:

### 1.1 Agent Purpose

- **2-5 bullet responsibilities**: What this agent does
- **Explicit non-goals**: What this agent does NOT do
- **Positioning in pipeline**: Where it fits (upstream/downstream dependencies)

**Example (DQV):**
```markdown
### Purpose
- Validate dataset schema and types (Lane A: TFDV)
- Validate clinical data quality (Lane B: MDPT)
- Produce gate decision (PASS/WARN/FAIL)

### Non-Goals
- ❌ Data preprocessing (handled by Preprocessing Implementor)
- ❌ Feature extraction (handled by Feature Extraction Agent)
```

---

### 1.2 Inputs / Outputs

- **Stable schema**: Inputs/outputs defined via Pydantic models or JSON schema
- **Example payloads**: Concrete JSON examples for both success and error cases
- **Field constraints**: Min/max lengths, allowed values, required vs optional

**Example:**
```python
# Input
class AgentRequest(BaseModel):
    trace_id: str = Field(..., min_length=1)
    input_data: dict = Field(...)

# Output
class AgentSuccessResponse(BaseModel):
    trace_id: str
    run_id: str
    result: dict
```

---

### 1.3 Determinism & Reproducibility

- **What is deterministic vs stochastic**: Declare non-deterministic components (LLMs, random sampling)
- **Seed handling**: If using randomness, support seed configuration
- **Versioning**: Model/prompt versions must be tracked

**Example:**
```markdown
### Determinism
- **Lane A (TFDV)**: Fully deterministic (same input → same output)
- **Lane B (Generated Pack Mode)**: Non-deterministic (LLM-driven test generation)
  - Mitigation: Curated pack mode is deterministic (default in production)
```

---

### 1.4 Failure Modes

- **Expected errors**: Known error conditions (file not found, invalid schema)
- **Safe fallback behavior**: What happens on error (retry, skip, fail)
- **What triggers STOP vs CONTINUE**: When does agent block the pipeline

**Example:**
```markdown
### Failure Modes
| Error Type          | Behavior                | Retryable | Blocks Pipeline |
| ------------------- | ----------------------- | --------- | --------------- |
| FILE_NOT_FOUND      | Return ERROR response   | Yes       | Yes (FAIL)      |
| SCHEMA_MISMATCH     | Return FAIL gate        | No        | Yes             |
| PACK_MISSING        | Skip Lane B (WARN)      | No        | No (proceeds)   |
```

---

### 1.5 Artifacts

- **What files/records are produced**: List all output artifacts
- **Where stored**: Artifact paths (local filesystem, S3, etc.)
- **Naming conventions**: Deterministic, no timestamps in filenames

**Example:**
```markdown
### Artifacts Produced
- `dqv_gate.json`: Gate decision (PASS/WARN/FAIL)
- `tfdv_schema.pbtxt`: Inferred schema (Protocol Buffer format)
- `execution_log.jsonl`: Event log (JSONL format)

### Path Structure
```
artifacts/{trace_id}/{idempotency_key}/{filename}
```
```

---

### 1.6 Observability

- **Structured logs**: JSON or JSONL format (not free text)
- **Trace/run IDs**: Propagate `trace_id` through all logs
- **Metrics**: Latency, error rate, success rate

**Example:**
```markdown
### Telemetry Events
- `agent.started` (trace_id, run_id)
- `agent.completed` (latency_ms, status)
- `agent.error` (error_type, retryable)

### Metrics
- `agent.latency_ms` (histogram)
- `agent.error_rate` (counter by error_type)
```

---

### 1.7 Security & Privacy

- **What sensitive fields it may see**: PII, PHI, credentials
- **How PHI is avoided/minimized**: Anonymization requirements
- **Data retention policy**: How long outputs are kept

**Example:**
```markdown
### Privacy
- **Assumption**: Data is pre-anonymized by Data Anonymizer Agent
- **Logging**: Never log raw patient data (only aggregates)
- **Retention**: Artifacts deleted after 90 days
```

---

### 1.8 Config

- **Which thresholds/policies are configurable**: Expose via request schema
- **Default values**: Production-safe defaults
- **Environment variables**: For deployment-specific config

**Example:**
```markdown
### Configuration
- `policy_config.fail_threshold`: 0.7 (default)
- `tfdv_config.infer_schema`: true (default)
- Environment: `DQV_MDPT_MODE=curated_pack`
```

---

### 1.9 Tests

- **Unit tests**: Core logic tested in isolation
- **Integration tests**: Multi-component interactions
- **Golden files for reports**: Regression tests for artifact format

**Example:**
```markdown
### Test Coverage
- Unit: ≥90% (pytest)
- Integration: ≥80%
- E2E: 100% (full workflow)
```

---

## 2. Minimum Runtime Contract (ALL AGENTS MUST SATISFY)

### 2.1 Typed Boundary

**Requirement:** Every agent MUST use validated input/output objects (Pydantic, JSON Schema, or Protocol Buffers).

**Rationale:** Prevents type errors, enables auto-validation, improves debuggability.

**Implementation:**
```python
# ✅ GOOD
class DQVRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # Reject unknown fields
    trace_id: str = Field(..., min_length=1)

# ❌ BAD
def validate(request_dict: dict):  # No validation
    trace_id = request_dict.get("trace_id")  # Might be None or wrong type
```

---

### 2.2 No Silent Failures

**Requirement:** Errors MUST be surfaced to orchestrator (never swallowed).

**Rationale:** Silent failures corrupt downstream processing without visibility.

**Implementation:**
```python
# ✅ GOOD
try:
    result = process_data(data)
except FileNotFoundError as e:
    return AgentErrorResponse(
        error_type="FILE_NOT_FOUND",
        message=str(e),
        retryable=True
    )

# ❌ BAD
try:
    result = process_data(data)
except Exception:
    return AgentSuccessResponse(result={})  # Swallows error!
```

---

### 2.3 Idempotency

**Requirement:** Agents MUST be safe to retry (same input → same output).

**Rationale:** Orchestrator may retry on transient failures (network, timeout).

**Implementation:**
- Use **content-based fingerprinting** (hash of input) for artifact paths
- Check cache before expensive computation
- Deterministic artifact paths (no timestamps in filenames)

**Example:**
```python
idempotency_key = compute_sha256(request.dataset_ref + request.config)
artifact_path = f"artifacts/{trace_id}/{idempotency_key}/dqv_gate.json"
```

---

### 2.4 Artifact-First

**Requirement:** Every run MUST produce a queryable record (even on FAIL).

**Rationale:** Enables debugging, audit trails, and observability.

**Implementation:**
```python
# Even on error, write partial artifacts
try:
    lane_a_result = run_lane_a()
    lane_b_result = run_lane_b()
except Exception as e:
    # Still write execution log
    write_execution_log(event_type="error", error=str(e))
    raise
```

---

### 2.5 Policy-Driven

**Requirement:** Thresholds and modes MUST come from config (not hardcoded).

**Rationale:** Enables tuning without code changes (e.g., stricter validation in production).

**Implementation:**
```python
# ✅ GOOD
class PolicyConfig(BaseModel):
    fail_threshold: float = 0.7  # Configurable

def compute_gate(score: float, config: PolicyConfig):
    if score < config.fail_threshold:
        return "FAIL"

# ❌ BAD
def compute_gate(score: float):
    if score < 0.7:  # Hardcoded threshold
        return "FAIL"
```

---

## 3. Agent Interoperability Rules

### 3.1 Shared IDs

**Requirement:** ALL agents MUST use these identifiers:

| ID               | Scope          | Purpose                              | Example                     |
| ---------------- | -------------- | ------------------------------------ | --------------------------- |
| `trace_id`       | Pipeline-wide  | Correlate events across agents       | `trace-2026-01-11-001`      |
| `run_id`         | Agent-specific | Correlate events within agent        | `9f44bbab`                  |
| `dataset_id`     | Per dataset    | Identify dataset across pipeline     | `synthea_example`           |
| `artifact_root`  | Per run        | Base path for artifacts              | `/app/artifacts/trace-001/` |

**Implementation:**
```python
# Orchestrator generates trace_id
trace_id = f"trace-{datetime.now().isoformat()}-{uuid.uuid4()[:8]}"

# Each agent generates run_id
run_id = str(uuid.uuid4())[:8]

# Propagate trace_id in all requests
request = AgentRequest(trace_id=trace_id, ...)
```

---

### 3.2 Shared Vocabulary

**Requirement:** Agents MUST use consistent enums for statuses and decisions.

**Example Enums (from `src/contracts/common_models.py`):**
```python
class GateDecision(str, Enum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"

class LaneStatus(str, Enum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    SKIPPED = "SKIPPED"
    ERROR = "ERROR"
```

**Rationale:** Prevents integration errors (e.g., agent A returns "PASSED", agent B expects "PASS").

---

### 3.3 Data Passing by Reference

**Requirement:** Agents MUST pass data via **URIs**, not by copying data.

**Rationale:** Large datasets (GBs) should not be serialized in requests.

**Implementation:**
```python
# ✅ GOOD
request = FeatureExtractionRequest(
    dataset_uri="file:///app/data/patients.csv",  # Reference
    schema_uri="file:///app/artifacts/.../tfdv_schema.pbtxt"
)

# ❌ BAD
request = FeatureExtractionRequest(
    dataset_bytes=b"patient_id,age,gender\n..."  # Copies data!
)
```

---

## 4. Error Recovery & Resilience

### 4.1 Transient vs Permanent Errors

**Requirement:** Agents MUST classify errors as retryable or not.

| Error Type              | Retryable | Example                                  |
| ----------------------- | --------- | ---------------------------------------- |
| INVALID_REQUEST         | No        | Pydantic validation failed               |
| FILE_NOT_FOUND          | Yes*      | Transient network issue (retry with backoff)|
| SCHEMA_MISMATCH         | No        | Fundamental data incompatibility         |
| TIMEOUT                 | Yes       | Subprocess exceeded timeout              |

**Implementation:**
```python
class ErrorPayload(BaseModel):
    error_type: str
    message: str
    retryable: bool
```

---

### 4.2 Graceful Degradation

**Requirement:** If a non-critical component fails, agent SHOULD continue with reduced functionality.

**Example (DQV):**
- Lane B pack missing → Skip Lane B (WARN), but Lane A still runs
- Cache lookup fails → Continue without cache (log warning)
- Telemetry fails → Log locally, don't crash

**Anti-Pattern:**
```python
# ❌ BAD
if not cache.get(key):
    raise CacheError("Cache unavailable")  # Crashes on cache failure

# ✅ GOOD
result = cache.get(key)
if result is None:
    logger.warning("Cache miss, recomputing...")
    result = expensive_computation()
```

---

## 5. Versioning & Compatibility

### 5.1 Semantic Versioning

**Requirement:** Agent APIs MUST use semantic versioning (MAJOR.MINOR.PATCH).

- **MAJOR**: Breaking changes (incompatible API)
- **MINOR**: Backward-compatible features
- **PATCH**: Backward-compatible bug fixes

**Example:**
```python
# pyproject.toml
[project]
name = "dqv"
version = "0.1.1"  # MAJOR.MINOR.PATCH
```

---

### 5.2 Backward Compatibility

**Requirement:** New versions MUST support old request schemas (grace period: 1 release).

**Example:**
```python
class DQVRequest(BaseModel):
    # Old field (deprecated but still supported)
    schema_uri: str | None = Field(default=None, deprecated=True)

    # New field (preferred)
    tfdv_config: TFDVConfig = Field(default_factory=TFDVConfig)

    @model_validator(mode="after")
    def migrate_old_schema_uri(self):
        # Backward compatibility: map old field to new
        if self.schema_uri and not self.tfdv_config.schema_uri:
            self.tfdv_config = self.tfdv_config.model_copy(
                update={"schema_uri": self.schema_uri}
            )
        return self
```

---

## 6. Platform Integration Hooks

### 6.1 Health Check Endpoint

**Requirement:** Agents MUST expose a `/health` endpoint (or equivalent).

**Response:**
```json
{
  "status": "healthy" | "degraded" | "unhealthy",
  "version": "0.1.1",
  "dependencies": {
    "tfdv": "healthy",
    "mdpt": "healthy"
  }
}
```

---

### 6.2 Shutdown Hook

**Requirement:** Agents MUST flush artifacts and close connections on SIGTERM.

**Implementation:**
```python
import signal

def shutdown_handler(signum, frame):
    logger.info("Received SIGTERM, flushing artifacts...")
    artifact_store.flush()
    telemetry.flush()
    sys.exit(0)

signal.signal(signal.SIGTERM, shutdown_handler)
```

---

## 7. Testing Standards

### 7.1 Minimum Test Coverage

| Test Type     | Coverage | Required For |
| ------------- | -------- | ------------ |
| Unit          | ≥80%     | All agents   |
| Integration   | ≥70%     | All agents   |
| E2E           | ≥1 test  | All agents   |

### 7.2 Contract Tests

**Requirement:** Every Pydantic model MUST have a contract test.

**Example:**
```python
def test_dqv_request_validation():
    """Test DQVRequest rejects invalid inputs."""
    with pytest.raises(ValidationError):
        DQVRequest(trace_id="")  # Empty trace_id should fail

    with pytest.raises(ValidationError):
        DQVRequest(
            trace_id="valid",
            dataset_ref={"tables": []}  # Empty tables should fail
        )
```

---

## 8. Deployment Standards

### 8.1 Docker-First

**Requirement:** All agents MUST provide a `Dockerfile`.

**Rationale:** Reproducible builds, dependency isolation.

### 8.2 Environment Variables

**Requirement:** Config MUST be externalized (not hardcoded).

**Example:**
```dockerfile
ENV DQV_ARTIFACT_ROOT=/app/artifacts
ENV DQV_MDPT_MODE=curated_pack
```

---

## 9. Documentation Standards

### 9.1 README Sections

Every agent MUST have:
- Quickstart (3 steps to run)
- API usage example
- Artifact layout
- Development setup

### 9.2 Changelog

**Requirement:** Maintain `CHANGELOG.md` with version history.

**Format:** Keep a Changelog (https://keepachangelog.com/)

---

## 10. Compliance Checklist

Use this checklist to validate agent compliance:

- [ ] Documentation template completed (sections 1.1-1.9)
- [ ] Typed boundary (Pydantic models)
- [ ] No silent failures (all errors surfaced)
- [ ] Idempotent (safe to retry)
- [ ] Artifact-first (always produces record)
- [ ] Policy-driven (configurable thresholds)
- [ ] Shared IDs (`trace_id`, `run_id`)
- [ ] Data passing by reference (URIs, not bytes)
- [ ] Error classification (retryable vs not)
- [ ] Graceful degradation (non-critical failures)
- [ ] Semantic versioning (MAJOR.MINOR.PATCH)
- [ ] Health check endpoint
- [ ] Test coverage ≥80% (unit), ≥70% (integration)
- [ ] Dockerfile provided
- [ ] README with quickstart

---

**End of Agent Standards Document**
