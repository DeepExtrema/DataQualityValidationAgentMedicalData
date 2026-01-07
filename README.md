# Data Quality Validation Agent (DQV)

A **gate + artifact generator** that validates tabular datasets using two validation lanes:

- **Lane A: TFDV Runner** — TensorFlow Data Validation for schema/statistics/anomaly detection
- **Lane B: MDPT/DFtest Runner** — Medical Data Profiling Tests for domain-specific validation

## Quick Start

```bash
# Build (Docker is the source of truth)
docker build -t dqv:dev .

# Run tests with artifacts mounted
docker run --rm -v ./artifacts:/app/artifacts dqv:dev pytest -q

# Or use the Makefile
make test
```

## API Usage

```python
from dqv_api_interface_layer.service import DQVService
from contracts.dqv_models import DQVRequest

# Create service
service = DQVService()

# Validate a dataset
request = DQVRequest(
    trace_id="trace-123",
    dataset_ref=DatasetRef(
        uri="file://./data/patients.csv",
        format="csv",
    ),
    # ... other config
)

response = service.validate(request)
# response.gate -> PASS | WARN | FAIL
# response.artifacts -> URIs to reports, schemas, etc.
```

## Artifact Layout

Artifacts are written to a deterministic path based on `idempotency_key`:

```
artifacts/{trace_id}/{idempotency_key}/
├── dqv_gate.json           # Overall gate decision
├── dqv_report.json         # Machine-readable report
├── dqv_report.md           # Human-readable report
├── tfdv_schema.pbtxt       # Lane A: inferred/validated schema
├── tfdv_stats.pbtxt        # Lane A: computed statistics
├── tfdv_anomalies.pbtxt    # Lane A: detected anomalies
├── test_results_*.json     # Lane B: MDPT test results
└── ...
```

## Gating Policy

| Lane A Result | Lane B Result | Overall Gate |
|---------------|---------------|--------------|
| PASS          | PASS          | **PASS**     |
| PASS          | WARN          | **WARN**     |
| PASS          | SKIPPED       | **WARN**     |
| WARN          | any           | **WARN**     |
| FAIL          | any           | **FAIL**     |

- Lane A critical anomalies → **FAIL**
- Lane B failures → **WARN** (unless elevated by policy)
- Lane B skip never upgrades beyond **WARN**

## Development

### Docker (Source of Truth)

All builds and tests run in Linux Docker for reproducibility:

```bash
make build        # Build image
make test         # Run tests with coverage
make lint         # Run ruff linter
make typecheck    # Run mypy --strict
make all          # Run all checks
make shell        # Interactive shell
```

### Local Development

For quick iteration (Docker is canonical):

```bash
pip install -e ".[dev]"
pytest -q
mypy --strict src
ruff check .
```

### Running External Tests (Generated Pack Mode)

External tests require Azure/Bing API keys:

1. Copy `.env.example` to `.env`
2. Fill in your API keys
3. Run: `make test-external`

## Project Structure

```
src/
├── contracts/              # Pydantic v2 boundary models
├── protocols/              # Protocols/ABCs
├── observability/          # OpenTelemetry + logging
├── evaluation_harness/     # OOP test harness
├── dqv_api_interface_layer/# API/Interface Layer
├── dqv_core_engine/        # Core Engine + policy
├── data_access_adapters/   # CSV/Parquet readers
├── lane_a_tfdv_runner/     # TFDV glue
├── lane_b_mdpt_dftest_runner/ # MDPT glue
├── artifact_store_adapter/ # Artifact persistence
└── cache_result_registry/  # Idempotency cache

tests/
├── unit/                   # Unit tests per component
├── contract/               # Contract/boundary tests
├── integration/            # Integration tests
├── e2e/                    # End-to-end workflow tests
└── fixtures/               # Test data fixtures
```

## Idempotency

The `idempotency_key` is computed from:
- Dataset fingerprint (paths + content hash)
- Schema version/URI
- Policy config version
- MDPT pack version

Same `idempotency_key` → same artifact paths, cached response on retry.

## Error Types

| Error Type            | Retryable |
|-----------------------|-----------|
| INVALID_REQUEST       | No        |
| DATASET_UNREADABLE    | Yes       |
| CORRUPT_INPUT         | No        |
| TFDV_FAILURE          | IO only   |
| MDPT_FAILURE          | System    |
| ARTIFACT_STORE_FAILURE| Yes       |
| CACHE_FAILURE         | Yes       |
| POLICY_FAILURE        | No        |

## License

MIT

