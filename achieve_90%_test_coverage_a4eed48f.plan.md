---
name: Achieve 90% Test Coverage
overview: Add comprehensive tests for all uncovered modules including Lane A TFDV runner (with real TFDV integration), evaluation harness, protocols, and improve coverage on partially covered modules. This will bring coverage from 47% to 90%+.
todos:
  - id: phase1-stats
    content: Add tests for TFDV statistics generation (stats.py)
    status: completed
  - id: phase1-schema
    content: Add tests for TFDV schema loading/inference (schema.py)
    status: completed
    dependencies:
      - phase1-stats
  - id: phase1-anomalies
    content: Add tests for TFDV anomaly validation (anomalies.py)
    status: completed
    dependencies:
      - phase1-schema
  - id: phase1-runner
    content: Add integration tests for TFDVRunnerImpl (runner.py)
    status: completed
    dependencies:
      - phase1-anomalies
  - id: phase2-checks
    content: Add tests for evaluation harness checks (checks.py)
    status: completed
  - id: phase2-scenarios
    content: Add tests for evaluation scenarios (scenarios.py)
    status: completed
    dependencies:
      - phase2-checks
  - id: phase2-suites
    content: Add tests for test suites (test_suites.py)
    status: completed
    dependencies:
      - phase2-scenarios
  - id: phase3-logging
    content: Add comprehensive logging tests (logging.py)
    status: completed
  - id: phase3-normalization
    content: Add normalization and hash tests (normalization.py)
    status: completed
  - id: phase4-protocols
    content: Add protocol import and verification tests
    status: completed
  - id: phase5-paths
    content: Add artifact path utility tests
    status: completed
  - id: verify-coverage
    content: Run full test suite and verify 90% coverage
    status: in_progress
    dependencies:
      - phase1-runner
      - phase2-suites
      - phase3-normalization
      - phase4-protocols
      - phase5-paths
---

# Comprehensive Test Coverage Plan (47% to 90%)

## Current Coverage Analysis

| Module Category | Current Coverage | Statements to Cover |

|-----------------|------------------|---------------------|

| Lane A TFDV Runner | 0% | ~184 |

| Evaluation Harness | 0% | ~279 |

| Protocols | 0% | ~98 |

| Observability/Logging | 16% | ~39 |

| Data Normalization | 12% | ~24 |

| Artifact Paths | 48% | ~19 |---

## Phase 1: Lane A TFDV Runner Tests (Priority: High)

Create [`tests/unit/test_lane_a_tfdv.py`](tests/unit/test_lane_a_tfdv.py) with real TFDV integration:**1.1 Statistics Generation Tests** (`src/lane_a_tfdv_runner/stats.py`)

- Test `generate_statistics()` with clean DataFrame
- Test multi-table statistics generation
- Test output file writing
- Test `StatsGeneratorError` for invalid input

**1.2 Schema Tests** (`src/lane_a_tfdv_runner/schema.py`)

- Test `infer_schema()` from statistics
- Test `load_schema()` from file URI
- Test schema file writing
- Test `SchemaError` for missing files and invalid schemas

**1.3 Anomaly Validation Tests** (`src/lane_a_tfdv_runner/anomalies.py`)

- Test `validate_anomalies()` with schema violations
- Test `_normalize_anomalies()` output format
- Test severity classification (`_get_severity`)
- Test anomaly type extraction (`_get_anomaly_type`)
- Test output file writing

**1.4 TFDV Runner Integration Tests** (`src/lane_a_tfdv_runner/runner.py`)

- Test full pipeline: load -> normalize -> stats -> schema -> anomalies
- Test with `infer_schema=True` and `infer_schema=False`
- Test with provided `schema_uri`
- Test error handling for each failure mode

---

## Phase 2: Evaluation Harness Tests (Priority: Medium)

Create [`tests/unit/test_evaluation_harness.py`](tests/unit/test_evaluation_harness.py):**2.1 Checks Tests** (`src/evaluation_harness/checks.py`)

- Test `IdempotencyCheck` with matching/mismatching responses
- Test `TracePropagationCheck` with correct/incorrect trace IDs
- Test `ArtifactStabilityCheck` with stable/unstable URIs
- Test `LaneBSkippedVisibilityCheck` scenarios
- Test `GatingPolicyCheck` with various gate decisions

**2.2 Scenarios Tests** (`src/evaluation_harness/scenarios.py`)

- Test `ScenarioStep` execution
- Test `E2EScenario.run()` with passing/failing steps
- Test `create_clean_fixture_scenario()` factory
- Test `create_failure_injection_scenario()` factory

**2.3 Test Suites Tests** (`src/evaluation_harness/test_suites.py`)

- Test `TestCase.run()` success and failure
- Test `ComponentTestSuite.run_all()` and `run_by_tag()`
- Test `create_dqv_api_test_suite()` factory

**2.4 Contract Specs Tests** (`src/evaluation_harness/contract_specs.py`)

- Test contract spec definitions and validation

---

## Phase 3: Observability and Normalization Tests (Priority: Medium)

**3.1 Enhance Logging Tests** - Create [`tests/unit/test_logging.py`](tests/unit/test_logging.py):

- Test `JSONFormatter.format()` with all field types
- Test `DQVLoggerAdapter.process()` context merging
- Test `configure_logging()` with JSON and plain formats
- Test `get_logger()` with and without context

**3.2 Normalization Tests** - Create [`tests/unit/test_normalization.py`](tests/unit/test_normalization.py):

- Test `normalize_dataframe()` with various dtypes
- Test column sorting behavior
- Test nullable integer handling
- Test `compute_content_hash()` determinism
- Test `compute_dataset_fingerprint()` for multi-table

---

## Phase 4: Protocol Coverage (Priority: Low)

Protocols are interface definitions with no executable code beyond type hints. To cover them:**4.1 Import Tests** - Add to existing test files:

```python
# Tests that Protocol classes can be imported
from src.protocols import TFDVRunner, MDPTRunner, ArtifactStore, CacheRegistry
```

**4.2 Protocol Implementation Verification**:

- Verify `TFDVRunnerImpl` satisfies `TFDVRunner` protocol
- Verify `MDPTRunnerImpl` satisfies `MDPTRunner` protocol  
- Verify concrete implementations match protocol signatures

---

## Phase 5: Artifact Paths and Edge Cases (Priority: Low)

**5.1 Artifact Paths Tests** - Create [`tests/unit/test_artifact_paths.py`](tests/unit/test_artifact_paths.py):

- Test path building functions
- Test URI resolution for various schemes
- Test path sanitization

---

## Test Fixtures Required

Add TFDV-specific fixtures to [`tests/fixtures/synthea_like/`](tests/fixtures/synthea_like/):

- Schema file (`expected_schema.pbtxt`) for schema loading tests
- Dataset with known anomalies for anomaly detection tests

---

## Estimated Test Count

| Test File | Estimated Tests |

|-----------|-----------------|

| test_lane_a_tfdv.py | 25-30 |

| test_evaluation_harness.py | 20-25 |

| test_logging.py | 8-10 |

| test_normalization.py | 8-10 |

| test_artifact_paths.py | 5-8 |

| **Total New Tests** | **~70-80** |---

## Execution Order

```mermaid
flowchart TD
    P1[Phase 1: Lane A TFDV] --> P2[Phase 2: Evaluation Harness]
    P2 --> P3[Phase 3: Observability]
    P3 --> P4[Phase 4: Protocols]
    P4 --> P5[Phase 5: Edge Cases]
    P5 --> V[Verify 90% Coverage]
```

---

## CI Verification

After implementation, run:

```bash
docker build -t dqv:dev .
docker run --rm dqv:dev pytest -q --cov=src --cov-fail-under=90

```