# DQV Agent Specification

**Version:** 1.0
**Status:** Production
**Last Updated:** 2026-01-11

---

## Purpose & Positioning

### Why DQV Exists

The Data Quality Validation (DQV) Agent serves as a **critical quality gate** in Nimblemind's agentic clinical ML pipeline. It exists to:

1. **Prevent garbage-in-garbage-out**: Validate data quality before expensive downstream processing
2. **Protect downstream agents**: Ensure Feature Extraction and Model-Data Matcher receive clean, well-formed data
3. **Reduce pipeline failures**: Catch schema errors, type mismatches, and clinical anomalies early
4. **Enable informed decisions**: Provide actionable quality reports for human review

### Positioning in Pipeline

**Upstream (Dependencies):**
- **Ingestion Identifier Agent**: Provides file type detection (CSV, Parquet, JSONL)
- **Data Anonymizer Agent**: Provides anonymized datasets (removes PII/PHI)

**DQV Position:**
- Runs **after** anonymization (privacy-safe validation)
- Runs **before** feature extraction (early failure detection)

**Downstream (Consumers):**
- **Feature Extraction Agent**: Uses validated schema and clean data
- **Model-Data Matcher Agent**: Relies on semantically meaningful column headers

**Critical Path Behavior:**
- **FAIL** gate → Pipeline stops (prevents cascading failures)
- **WARN** gate → Pipeline proceeds with logged warnings
- **PASS** gate → Pipeline proceeds normally

### Explicit Non-Goals

DQV is a **validation gate**, NOT a transformation agent:

❌ **NOT Responsible For:**
- Data preprocessing (imputation, normalization, encoding)
- Feature engineering (creating derived features)
- Model training or inference
- Data anonymization (handled upstream)
- File type detection (handled upstream)
- Model-data schema matching (handled downstream)

✅ **Responsible For:**
- Schema validation (columns, types, constraints)
- Distribution analysis (outliers, missing rates, drift)
- Clinical validation (diagnosis prevalence, measurement ranges)
- Gate decision (PASS/WARN/FAIL)
- Artifact generation (reports, schemas, test results)

---

## Inputs / Outputs (Contract-Level)

### Input Contract: `DQVRequest`

**Pydantic Model:** `src/contracts/dqv_models.py::DQVRequest`

#### Required Fields

```python
{
  "trace_id": str,              # Distributed tracing ID (from orchestrator)
  "dataset_ref": {
    "tables": [                 # List of tables (min 1)
      {
        "name": str,            # Logical table name (e.g., "patients")
        "uri": str,             # File URI (e.g., "file:///app/data/patients.csv")
        "format": str           # "csv" | "parquet" | "jsonl"
      }
    ],
    "content_hash": str | null  # SHA256 hash (optional; for idempotency)
  }
}
```

**Field Constraints:**
- `trace_id`: Non-empty string (propagated through all telemetry events)
- `tables`: Minimum 1 table; table names must be unique
- `uri`: File URI or path (currently supports `file://` scheme)
- `format`: Enum from `DatasetFormat` (CSV, PARQUET, JSONL)

#### Optional Configuration Fields

**TFDV Configuration (`tfdv_config`):**
```python
{
  "enabled": bool,                    # Default: true
  "schema_uri": str | null,           # Path to existing schema (or infer)
  "schema_version": str | null,       # Schema version identifier
  "infer_schema": bool,               # Default: true (infer if schema_uri=null)
  "enable_drift_detection": bool,     # Default: false
  "baseline_stats_uri": str | null    # Path to baseline stats (for drift)
}
```

**MDPT Configuration (`mdpt_config`):**
```python
{
  "enabled": bool,                          # Default: true
  "mode": "curated_pack" | "generated_pack", # Default: curated_pack
  "pack_id": str | null,                    # Pack ID (e.g., "default")
  "pack_version": str | null,               # Pack version
  # Generated pack mode only:
  "definition_file_uri": str | null,        # Disease definition file
  "dictionary_uri": str | null,             # Data dictionary
  "diagnosis": str | null,                  # Diagnosis name
  "region": str | null                      # Region (e.g., "US")
}
```

**Policy Configuration (`policy_config`):**
```python
{
  "version": str,                       # Default: "1.0"
  "warn_threshold": float,              # Default: 0.4 (0.0-1.0)
  "fail_threshold": float,              # Default: 0.7 (0.0-1.0)
  "shadow_mode": bool,                  # Default: false (run without gating)
  "stop_on_fail": bool,                 # Default: true
  "lane_b_skip_on_missing": bool,       # Default: true
  "elevate_lane_b_to_fail": bool        # Default: false (Lane B FAIL → WARN)
}
```

#### Example Request (Minimal)

```json
{
  "trace_id": "trace-abc123",
  "dataset_ref": {
    "tables": [
      {
        "name": "patients",
        "uri": "file:///app/data/patients.csv",
        "format": "csv"
      }
    ]
  }
}
```

#### Example Request (Full Configuration)

```json
{
  "trace_id": "trace-production-001",
  "dataset_ref": {
    "tables": [
      {"name": "patients", "uri": "file:///app/data/patients.csv", "format": "csv"},
      {"name": "observations", "uri": "file:///app/data/observations.csv", "format": "csv"},
      {"name": "medications", "uri": "file:///app/data/medications.csv", "format": "csv"}
    ],
    "content_hash": "a1b2c3d4e5f6..."
  },
  "tfdv_config": {
    "enabled": true,
    "infer_schema": true,
    "enable_drift_detection": false
  },
  "mdpt_config": {
    "enabled": true,
    "mode": "curated_pack",
    "pack_id": "default"
  },
  "policy_config": {
    "elevate_lane_b_to_fail": false
  }
}
```

---

### Output Contract: `DQVSuccessResponse`

**Pydantic Model:** `src/contracts/dqv_models.py::DQVSuccessResponse`

#### Response Structure

```python
{
  # Identifiers
  "trace_id": str,                      # From request (for correlation)
  "run_id": str,                        # Unique run ID (8-char UUID)
  "idempotency_key": str,               # Computed SHA256 hash
  "timestamp": datetime,                # Response generation time (UTC)

  # Gate Decision
  "gate": "PASS" | "WARN" | "FAIL",     # Overall gate decision
  "quality_score": float | null,        # Aggregate score (0.0-1.0)

  # Lane Results
  "lane_a_result": {
    "lane_name": "lane_a",
    "status": "PASS" | "WARN" | "FAIL" | "SKIPPED" | "ERROR",
    "score": float | null,
    "artifact_uris": {
      "schema": str,                    # file:///.../tfdv_schema.pbtxt
      "statistics": str,                # file:///.../tfdv_stats.pbtxt
      "anomalies": str                  # file:///.../tfdv_anomalies.pbtxt
    },
    "findings": [],
    "message": str,
    "latency_ms": int
  },

  "lane_b_result": {
    "lane_name": "lane_b",
    "status": "PASS" | "WARN" | "FAIL" | "SKIPPED" | "ERROR",
    "score": float | null,
    "artifact_uris": {
      "diagnoses": str,                 # file:///.../test_results_diagnoses.json
      "measurements": str,
      "drugs": str
    },
    "findings": [                       # Top 10 test results (PII-safe)
      {
        "name": str,
        "passed": bool,
        "expected": str,
        "actual": str,
        "message": str
      }
    ],
    "message": str,
    "latency_ms": int
  },

  # Artifacts
  "artifacts": {
    "dqv_gate": str,                    # file:///.../dqv_gate.json
    "dqv_report_json": str | null,
    "dqv_report_md": str | null,
    "tfdv_schema": str | null,
    "tfdv_stats": str | null,
    "tfdv_anomalies": str | null,
    "mdpt_results": [str]
  },

  # Metrics
  "total_latency_ms": int,
  "cached": bool                        # True if from cache
}
```

#### Example Response (PASS)

```json
{
  "trace_id": "trace-abc123",
  "run_id": "9f44bbab",
  "idempotency_key": "ebbb0c28bb35723937c9f88e9b23adb4",
  "gate": "PASS",
  "quality_score": 1.0,
  "lane_a_result": {
    "status": "PASS",
    "message": "No anomalies detected",
    "latency_ms": 113
  },
  "lane_b_result": {
    "status": "PASS",
    "message": "Ran 5 tests from pack default",
    "latency_ms": 326
  },
  "total_latency_ms": 444,
  "cached": false
}
```

---

### Error Contract: `DQVErrorResponse`

**Pydantic Model:** `src/contracts/dqv_models.py::DQVErrorResponse`

```python
{
  "trace_id": str,
  "run_id": str,
  "idempotency_key": str | null,
  "timestamp": datetime,
  "error": {
    "error_type": str,                  # ErrorType enum value
    "message": str,
    "traceback": str | null,
    "retryable": bool
  },
  "gate": "FAIL",                       # Always FAIL on error
  "partial_artifacts": {...} | null     # Partial results if available
}
```

**Error Types:**
- `INVALID_REQUEST`: Pydantic validation failed (not retryable)
- `DATASET_UNREADABLE`: File not found or corrupt (retryable if transient)
- `TFDV_FAILURE`: TFDV library error (retryable if I/O error)
- `MDPT_FAILURE`: MDPT subprocess failure (retryable if system error)
- `ARTIFACT_STORE_FAILURE`: Cannot write artifacts (retryable)
- `CACHE_FAILURE`: Cache lookup/store failed (retryable, non-fatal)

---

## Checks Taxonomy (What DQV Validates)

### Lane A: TFDV Checks

#### Category 1: Schema & Type Validation

| Check                   | Severity | Detection Logic                             | Remediation                          |
| ----------------------- | -------- | ------------------------------------------- | ------------------------------------ |
| Column presence         | ERROR    | Expected column missing from schema         | Add column or update schema          |
| Type consistency        | ERROR    | Column dtype mismatch (e.g., string vs int) | Cast to correct type                 |
| Unique key constraint   | ERROR    | Duplicate values in declared unique column  | Deduplicate or investigate source    |

#### Category 2: Distribution & Anomaly Detection

| Check                  | Severity | Detection Logic                          | Remediation                        |
| ---------------------- | -------- | ---------------------------------------- | ---------------------------------- |
| Numerical range        | WARNING  | Values outside [min, max] domain         | Clamp, investigate source          |
| Constant columns       | WARNING  | Zero variance (all same value)           | Drop column (no signal)            |
| Missing rate           | WARNING  | NULL% exceeds threshold (e.g., >50%)     | Impute or drop column              |
| Categorical cardinality| WARNING  | Unexpected # of unique values            | Consolidate categories             |

#### Category 3: Drift Detection (Optional)

| Check                 | Severity | Detection Logic                           | Remediation                       |
| --------------------- | -------- | ----------------------------------------- | --------------------------------- |
| Distribution drift    | WARNING  | KL divergence vs baseline > threshold     | Retrain model or investigate shift|

**Implementation:** `src/lane_a_tfdv_runner/anomalies.py::validate_anomalies()`

---

### Lane B: MDPT Checks

#### Category 1: Demographics & Diagnosis

| Check                          | Severity | Detection Logic                         | Remediation                     |
| ------------------------------ | -------- | --------------------------------------- | ------------------------------- |
| Demographics not empty         | ERROR    | 0 rows in patient table                 | Fix data source                 |
| Person ID column exists        | ERROR    | Missing `person_id` column              | Add column or update mapper     |
| Gender column exists           | WARNING  | Missing `gender_source_value` column    | Add column or accept limitation |
| Diagnosis prevalence in range  | WARNING  | Prevalence far from reference (±20%)    | Investigate coding/sampling     |

#### Category 2: Measurements & Labs

| Check                         | Severity | Detection Logic                         | Remediation                      |
| ----------------------------- | -------- | --------------------------------------- | -------------------------------- |
| Measurement not empty         | WARNING  | 0 lab/measurement records               | Investigate data availability    |
| Measurement value distribution| WARNING  | Mean/median outside reference range     | Verify units, reference ranges   |
| Measurement code coverage     | WARNING  | Expected LOINC codes missing            | Investigate coding gaps          |

#### Category 3: Medications & Drugs

| Check                  | Severity | Detection Logic                    | Remediation                  |
| ---------------------- | -------- | ---------------------------------- | ---------------------------- |
| Drug not empty         | WARNING  | 0 medication records               | Investigate data availability|
| Drug code coverage     | WARNING  | Expected RxNorm codes missing      | Investigate coding gaps      |

**Implementation:** `src/lane_b_mdpt_dftest_runner/packs/default/data_eval_default.py`

---

## Severity Model & Gating Rules

### Severity Levels

| Level     | Meaning                                    | Action                                  |
| --------- | ------------------------------------------ | --------------------------------------- |
| **ERROR** | Unrecoverable issue (schema/type mismatch) | **FAIL** gate (pipeline stops)          |
| **WARNING**| Potential quality issue (clinical anomaly)| **WARN** gate (pipeline proceeds)       |
| **INFO**  | Informational (not currently used)         | No gate impact                          |

### Gating Rules (PolicyEngine)

**Explicit Rules from Code (`src/dqv_core_engine/policy.py`):**

1. **Lane A FAIL** → overall **FAIL**
   - Rationale: "Lane A (TFDV) detected critical anomalies"

2. **Lane A ERROR** → overall **FAIL**
   - Rationale: "Lane A (TFDV) encountered an error"

3. **Lane B FAIL** → overall **WARN** (unless `elevate_lane_b_to_fail=true`)
   - Rationale: "Lane B (MDPT) detected test failures"

4. **Lane B ERROR** → overall **WARN** (unless elevated)
   - Rationale: "Lane B (MDPT) encountered an error"

5. **Lane B SKIPPED** → overall **WARN** (never upgrades beyond WARN)
   - Rationale: "Lane B skipped: {reason}"

6. **Lane A WARN** → overall **WARN**
   - Rationale: "Lane A (TFDV) detected warnings"

7. **Lane B WARN** → overall **WARN**
   - Rationale: "Lane B (MDPT) detected warnings"

8. **Both PASS** → overall **PASS**
   - Rationale: "All validations passed"

**Quality Score Computation:**
```python
quality_score = avg(lane_a_score, lane_b_score)  # Exclude skipped lanes
```

---

## Remediation Guidance (Agent Outputs)

For each issue detected, DQV provides **actionable remediation guidance** in the response:

### Example: Lane A Anomaly

**Issue:** Column `AGE` has values outside expected range `[0, 120]`

**DQV Output:**
```json
{
  "anomaly_type": "OUT_OF_RANGE",
  "column": "AGE",
  "severity": "WARNING",
  "description": "Found 5 values outside [0, 120]",
  "remediation": "Clamp values to [0, 120] or investigate data source for entry errors"
}
```

### Example: Lane B Test Failure

**Issue:** Diabetes prevalence is 45% (expected ~8-10%)

**DQV Output:**
```json
{
  "test_name": "diagnosis_prevalence_diabetes",
  "passed": false,
  "expected": "8-10%",
  "actual": "45%",
  "message": "Prevalence far exceeds reference range",
  "remediation": "Investigate: (1) Sampling bias (diabetes-focused cohort?), (2) ICD coding errors, (3) Regional variation"
}
```

**Remediation Strategies (by category):**
- **Missingness**: Impute (mean/median/mode), drop column, or accept risk
- **Type errors**: Cast to correct type (e.g., `pd.to_numeric()`)
- **Outliers**: Winsorize, cap/floor, or remove
- **Duplicates**: Deduplicate using primary key
- **Diagnosis prevalence**: Investigate sampling bias or coding errors

---

## Artifacts Produced (Must-Haves)

### Artifact Path Structure

**Deterministic Path:**
```
{artifact_root}/{trace_id}/{idempotency_key}/
```

**Example:**
```
/app/reports/artifacts/trace-abc123/ebbb0c28bb35723937c9f88e9b23adb4/
├── dqv_gate.json
├── execution_log.jsonl
├── tfdv_schema.pbtxt
├── tfdv_stats.pbtxt
├── tfdv_anomalies.pbtxt
├── test_results_diagnoses.json
├── test_results_measurements.json
├── test_results_drugs.json
├── mdpt_stdout.log
└── mdpt_stderr.log
```

### Artifact Descriptions

| File                          | Format       | Consumer                          | Purpose                                  |
| ----------------------------- | ------------ | --------------------------------- | ---------------------------------------- |
| `dqv_gate.json`               | JSON         | Orchestrator                      | Gate decision (PASS/WARN/FAIL)           |
| `execution_log.jsonl`         | JSONL        | Audit/observability systems       | Event log (dqv.started, completed, etc.) |
| `tfdv_schema.pbtxt`           | Protobuf     | Feature Extraction Agent          | Schema definition (columns, types)       |
| `tfdv_stats.pbtxt`            | Protobuf     | Data profiling dashboards         | Feature statistics (min, max, mean)      |
| `tfdv_anomalies.pbtxt`        | Protobuf     | Data quality reports              | Detected anomalies                       |
| `test_results_diagnoses.json` | JSON         | Clinical validation reports       | Diagnosis + demographics test results    |
| `test_results_measurements.json`| JSON       | Clinical validation reports       | Lab/measurement test results             |
| `test_results_drugs.json`     | JSON         | Clinical validation reports       | Medication test results                  |

### Artifact Naming Conventions

- **Lowercase, underscores**: `tfdv_schema.pbtxt` (not `TFDVSchema.pbtxt`)
- **File extensions match format**: `.json` for JSON, `.pbtxt` for protobuf text, `.jsonl` for JSON Lines
- **Prefixes indicate source**: `tfdv_*` for Lane A, `test_results_*` for Lane B
- **No timestamps in filenames**: Timestamp is in parent directory (idempotency_key)

---

## Observability (Telemetry, Logs, Metrics)

### Structured Logs (OpenTelemetry Events)

**Events Emitted:**

| Event Type              | Component                 | When                           | Metadata                           |
| ----------------------- | ------------------------- | ------------------------------ | ---------------------------------- |
| `dqv.started`           | dqv_api_interface_layer   | Request received               | trace_id, run_id                   |
| `dqv.engine.started`    | dqv_core_engine           | Core engine begins             | idempotency_key                    |
| `dqv.engine.completed`  | dqv_core_engine           | Core engine finishes           | gate, rationale, latency_ms        |
| `dqv.completed`         | dqv_api_interface_layer   | Response returned              | latency_ms                         |
| `dqv.cache_hit`         | dqv_api_interface_layer   | Cached result returned         | idempotency_key                    |
| `dqv.gate_fail`         | dqv_core_engine           | Gate decision is FAIL          | rationale                          |

**Event Format:**
```json
{
  "timestamp": "2026-01-11T07:45:49.049599+00:00",
  "event_type": "dqv.engine.completed",
  "trace_id": "trace-abc123",
  "run_id": "b70e639b",
  "component": "dqv_core_engine",
  "status": "ok",
  "latency_ms": 443,
  "idempotency_key": "ebbb0c28bb35723937c9f88e9b23adb4",
  "metadata": {"gate": "PASS", "rationale": "All validations passed"}
}
```

### Trace ID Propagation

**Critical Requirement:** `trace_id` must propagate through ALL telemetry events and logs.

**Implementation:**
- Orchestrator generates `trace_id` (e.g., `trace-{timestamp}-{request_id}`)
- DQV includes `trace_id` in all `TelemetryEvent` objects
- Downstream agents receive `trace_id` in `DQVSuccessResponse` and propagate further

**Purpose:** Enable distributed tracing across multi-agent workflow

---

### Run ID vs Trace ID

| Identifier       | Scope              | Uniqueness        | Purpose                                |
| ---------------- | ------------------ | ----------------- | -------------------------------------- |
| `trace_id`       | Cross-agent        | Per end-to-end run| Correlate events across entire pipeline|
| `run_id`         | Single agent       | Per DQV invocation| Correlate events within DQV execution  |
| `idempotency_key`| Single agent       | Per unique input  | Cache lookup, artifact path            |

**Example:**
```
trace_id: "trace-2026-01-11-pipeline-001"
  run_id: "9f44bbab" (DQV invocation 1)
  run_id: "b70e639b" (DQV invocation 2, cache hit, same idempotency_key)
```

---

### Metrics (for Monitoring)

**Key Metrics:**
- `dqv.latency_ms` (histogram): Total validation latency
- `dqv.lane_a_latency_ms` (histogram): Lane A execution time
- `dqv.lane_b_latency_ms` (histogram): Lane B execution time
- `dqv.gate_decision` (counter): Count of PASS/WARN/FAIL outcomes
- `dqv.cache_hit_rate` (gauge): % of requests served from cache
- `dqv.error_rate` (counter): Count of errors by `error_type`

**Recommended Dashboards:**
1. **Gate Decision Breakdown**: Pie chart of PASS/WARN/FAIL
2. **Latency Distribution**: P50, P95, P99 latencies
3. **Cache Hit Rate**: Time series of cache effectiveness
4. **Error Rate by Type**: Bar chart of error types

---

## Security & Privacy

### 1. Privacy-Safe Logging (HIPAA Compliance)

**Principle:** DQV never logs raw patient data.

**Implementation:**
- Telemetry events: Only counts, latencies, error codes (NO column values)
- Execution log: Metadata only (trace_id, run_id, latency_ms)
- Artifacts: Aggregates (min, max, mean) not individual rows

**Example (GOOD - Privacy-Safe):**
```json
{"event_type": "dqv.completed", "latency_ms": 443, "gate": "PASS"}
```

**Example (BAD - PII Exposure):**
```json
{"patient_id": "12345", "age": 45, "diagnosis": "diabetes"}  ❌ NEVER DO THIS
```

### 2. Data Retention Policy

**Artifacts:**
- Retention: 90 days (configurable)
- Deletion: Automatic cleanup via cron job (future implementation)

**Logs:**
- Retention: 30 days for execution logs
- Aggregation: Telemetry events aggregated to metrics after 7 days

---

## Configuration (Thresholds, Policies)

### Configurable Thresholds

**PolicyConfig:**
- `warn_threshold`: Score below this → WARN (default: 0.4)
- `fail_threshold`: Score below this → FAIL (default: 0.7)
- `elevate_lane_b_to_fail`: Treat Lane B failures as FAIL (default: false)

**TFDVConfig:**
- `infer_schema`: Auto-infer schema if not provided (default: true)
- `enable_drift_detection`: Compare vs baseline stats (default: false)

**MDPTConfig:**
- `mode`: `curated_pack` (default, production) or `generated_pack` (experimental)

### Default Values (Production Recommended)

```python
{
  "tfdv_config": {"enabled": true, "infer_schema": true},
  "mdpt_config": {"enabled": true, "mode": "curated_pack", "pack_id": "default"},
  "policy_config": {"elevate_lane_b_to_fail": false}
}
```

---

## Tests (Unit, Integration, E2E)

### Test Coverage Requirements

| Test Type       | Coverage Target | Purpose                                    |
| --------------- | --------------- | ------------------------------------------ |
| Unit            | ≥90%            | Component-level (engine, policy, runners)  |
| Contract        | 100%            | Pydantic model validation (all boundaries) |
| Integration     | ≥80%            | Multi-component (service + engine + runners)|
| E2E             | 100%            | Full workflow (request → response)         |

### Golden Files for Reports

**Location:** `tests/unit/test_golden_outputs.py`

**Purpose:** Regression testing for artifact format stability

**Example:**
```python
def test_dqv_gate_json_format():
    """Ensure dqv_gate.json matches expected schema."""
    response = validate_dataset(...)
    gate_json = load_artifact("dqv_gate.json")
    assert gate_json["gate"] in ["PASS", "WARN", "FAIL"]
    assert "rationale" in gate_json
    assert "quality_score" in gate_json
```

---

**End of DQV Agent Specification**
