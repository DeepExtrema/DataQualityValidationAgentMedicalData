---
name: DQV microservice build
overview: Create a Python 3.11+ DQV microservice/library that matches your Mermaid architecture, with two validation lanes (TFDV and MDPT/DFtest), strict typed Pydantic v2 boundaries, idempotency cache, pluggable artifact store, and first-class observability—implemented test-first with one full end-to-end workflow test.
todos:
  - id: mdpt-path
    content: Receive MDPT monorepo relative path and add it as a path/editable dependency in pyproject.toml.
    status: pending
  - id: bootstrap-project
    content: Create pyproject/mypy/ruff/README and the package directory skeleton under src/ and tests/.
    status: pending
    dependencies:
      - mdpt-path
  - id: contracts-protocols-tests
    content: Write tests and implement Pydantic v2 boundary models + Protocols/ABCs (no untyped dicts across boundaries).
    status: pending
    dependencies:
      - bootstrap-project
  - id: harness-tests
    content: Write tests and implement evaluation_harness (ContractSpecs, TestSuites, Scenarios, Checks/Invariants).
    status: pending
    dependencies:
      - contracts-protocols-tests
  - id: infra-adapters-tests
    content: Write tests then implement ArtifactStore adapter, Cache/Result registry, Observability hooks, and Data Access Adapters with synthea-like fixtures.
    status: pending
    dependencies:
      - harness-tests
  - id: lane-a-tfdv-tests
    content: "Write tests then implement Lane A (TFDV via tfx): stats/schema/anomalies glue and integration tests on fixtures."
    status: pending
    dependencies:
      - infra-adapters-tests
  - id: lane-b-mdpt-tests
    content: "Write tests then implement Lane B (MDPT/DFtest): mapper, curated pack manager, results collector, runner."
    status: pending
    dependencies:
      - infra-adapters-tests
      - mdpt-path
  - id: engine-api-wiring
    content: Write tests then implement Core Engine + API Interface Layer wiring, including idempotency cache hit path and artifact persistence.
    status: pending
    dependencies:
      - lane-a-tfdv-tests
      - lane-b-mdpt-tests
  - id: e2e
    content: Implement the single E2E workflow test with failure injection and idempotency assertions.
    status: pending
    dependencies:
      - engine-api-wiring
---

# DataQualityValidationAgent (DQV) — Implementation Plan

## Scope

- Implement **one Python 3.11+ microservice/library** named `DataQualityValidationAgent` matching your component list and Mermaid diagrams.
- Build **test-first**: write tests for each component module before minimal implementation, plus **one full E2E** workflow test.
- Enforce **strict typing** (`mypy --strict`), **Pydantic v2** boundary models, and **no untyped dicts across boundaries**.
- Use **TFDV via `tfx`** for Lane A and **MDPT/DFtest via your monorepo path dependency** for Lane B (no re-implementations).

## Prerequisites (needed before execution)

- You will paste the **relative path** from this repo to the MDPT monorepo root (so we can add a path/editable dependency in `pyproject.toml`).

## Repo bootstrap (empty workspace)

- Create project skeleton and configs:
- [`pyproject.toml`](pyproject.toml) with pinned runtime/test/tooling deps (Python 3.11, `pydantic>=2`, `tfx`), plus a **path dependency** to MDPT once you provide it.
- [`mypy.ini`](mypy.ini) with `strict = True` and explicit module/package settings.
- [`ruff.toml`](ruff.toml) (or ruff config inside `pyproject.toml`) for lint/format.
- [`README.md`](README.md) describing the callable interface, local dev commands, and artifact layout.

## Package structure (matches your spec)

Create the directories exactly as specified, rooted under `src/`:

- [`src/contracts/`](src/contracts/) (Pydantic v2 boundary models)
- [`src/protocols/`](src/protocols/) (Protocols/ABCs)
- [`src/observability/`](src/observability/) (OTel + logging helpers)
- [`src/evaluation_harness/`](src/evaluation_harness/) (OOP harness: specs/suites/scenarios/checks)
- [`src/dqv_api_interface_layer/`](src/dqv_api_interface_layer/) (API/Interface Layer)
- [`src/dqv_core_engine/`](src/dqv_core_engine/) (Core Engine + policy + fingerprint)
- [`src/data_access_adapters/`](src/data_access_adapters/) (readers + normalization)
- [`src/lane_a_tfdv_runner/`](src/lane_a_tfdv_runner/) (TFDV glue: stats/schema/anomalies)
- [`src/lane_b_mdpt_dftest_runner/`](src/lane_b_mdpt_dftest_runner/) (MDPT glue: mapper/packs/results)
- [`src/artifact_store_adapter/`](src/artifact_store_adapter/) (fsspec-backed artifact store)
- [`src/cache_result_registry/`](src/cache_result_registry/) (in-memory + sqlite registry)
- [`tests/`](tests/) laid out per your unit/contract/integration/e2e matrix.

## Test-first implementation order (mirrors your “Recommended build order”)

1. **Contracts + Protocols**

- Implement Pydantic models in:
    - [`src/contracts/dqv_models.py`](src/contracts/dqv_models.py)
    - [`src/contracts/common_models.py`](src/contracts/common_models.py)
    - [`src/contracts/tfdv_models.py`](src/contracts/tfdv_models.py)
    - [`src/contracts/mdpt_models.py`](src/contracts/mdpt_models.py)
- Implement typed Protocols in:
    - [`src/protocols/dqv_api.py`](src/protocols/dqv_api.py)
    - [`src/protocols/artifact_store.py`](src/protocols/artifact_store.py)
    - [`src/protocols/cache_registry.py`](src/protocols/cache_registry.py)
    - [`src/protocols/telemetry.py`](src/protocols/telemetry.py)
    - [`src/protocols/tfdv_runner.py`](src/protocols/tfdv_runner.py)
    - [`src/protocols/mdpt_runner.py`](src/protocols/mdpt_runner.py)
- Write contract/unit tests that enforce boundary validation and invariant enums.

2. **Evaluation harness scaffolding**

- Implement:
    - [`src/evaluation_harness/contract_specs.py`](src/evaluation_harness/contract_specs.py)
    - [`src/evaluation_harness/test_suites.py`](src/evaluation_harness/test_suites.py)
    - [`src/evaluation_harness/scenarios.py`](src/evaluation_harness/scenarios.py)
    - [`src/evaluation_harness/checks.py`](src/evaluation_harness/checks.py)
- Write tests for ContractSpec invariants (idempotency, trace propagation, artifact stability).

3. **Pure logic modules (fast to make green)**

- **Fingerprint + Idempotency Module**: [`src/dqv_core_engine/fingerprint.py`](src/dqv_core_engine/fingerprint.py) + tests (stable key derivation).
- **Policy + Threshold Strategy**: [`src/dqv_core_engine/policy.py`](src/dqv_core_engine/policy.py) + tests (PASS/WARN/FAIL determinism).

4. **Adapters and infra primitives**

- **Artifact Store Adapter** (local filesystem for tests; pluggable interface): [`src/artifact_store_adapter/store.py`](src/artifact_store_adapter/store.py) + tests.
- **Cache/Result Registry** (in-memory for unit; sqlite for integration): [`src/cache_result_registry/registry.py`](src/cache_result_registry/registry.py) + tests.
- **Observability Hooks** (OTel default + safe fallback): [`src/observability/telemetry.py`](src/observability/telemetry.py), [`src/observability/trace.py`](src/observability/trace.py), [`src/observability/logging.py`](src/observability/logging.py) + tests verifying event capture and “sink failure doesn’t crash”.

5. **Data Access Adapters**

- Implement readers and normalization:
    - [`src/data_access_adapters/readers.py`](src/data_access_adapters/readers.py)
    - [`src/data_access_adapters/normalization.py`](src/data_access_adapters/normalization.py)
- Add **Synthea-like multi-table CSV fixtures** under `tests/fixtures/synthea_like/` and corruption variants.

6. **Lane A: TFDV Runner (thin glue only)**

- Implement:
    - [`src/lane_a_tfdv_runner/stats.py`](src/lane_a_tfdv_runner/stats.py)
    - [`src/lane_a_tfdv_runner/schema.py`](src/lane_a_tfdv_runner/schema.py)
    - [`src/lane_a_tfdv_runner/anomalies.py`](src/lane_a_tfdv_runner/anomalies.py)
    - [`src/lane_a_tfdv_runner/runner.py`](src/lane_a_tfdv_runner/runner.py)
- Write integration tests that exercise real TFDV APIs on small fixture data and validate deterministic outputs (no custom anomaly logic).

7. **Lane B: MDPT/DFtest Runner (thin glue + mapper)**

- Create curated packs in-repo (versioned): [`src/lane_b_mdpt_dftest_runner/packs/`](src/lane_b_mdpt_dftest_runner/packs/).
- Implement:
    - [`src/lane_b_mdpt_dftest_runner/mapper.py`](src/lane_b_mdpt_dftest_runner/mapper.py)
    - [`src/lane_b_mdpt_dftest_runner/reference_pack.py`](src/lane_b_mdpt_dftest_runner/reference_pack.py)
    - [`src/lane_b_mdpt_dftest_runner/results.py`](src/lane_b_mdpt_dftest_runner/results.py)
    - [`src/lane_b_mdpt_dftest_runner/runner.py`](src/lane_b_mdpt_dftest_runner/runner.py)
- Write unit/integration tests verifying curated pack execution and normalized results; ensure deterministic “disabled/skip” behavior if the pack is missing.

8. **Core wiring (API + Engine)**

- Implement orchestration:
    - [`src/dqv_core_engine/engine.py`](src/dqv_core_engine/engine.py) (runs Lane A + Lane B, aggregates, persists artifacts, returns gate)
    - [`src/dqv_api_interface_layer/service.py`](src/dqv_api_interface_layer/service.py) and [`src/dqv_api_interface_layer/validators.py`](src/dqv_api_interface_layer/validators.py) (boundary validation, idempotency, telemetry, error mapping)
- Add tests for cache-hit behavior, artifact URI stability, and proper error typing.

9. **One full E2E test**

- Implement [`tests/e2e/test_dqv_full_workflow.py`](tests/e2e/test_dqv_full_workflow.py) implementing `E2E_DQV_TFDV_MDPT_WithFailureInjection`:
    - clean fixtures ⇒ expected PASS
    - injected MDPT pack failure ⇒ WARN (lane B degraded, never silent pass)
    - corrupt CSV ⇒ ERROR retryable
    - repeated call ⇒ cached response + stable artifact URIs

## Acceptance criteria (what “done” means)

- `pytest` green including the single E2E scenario.
- `mypy --strict` green.
- Lane A uses TFDV/TFX APIs (no custom reimplementation of stats/schema/anomaly detection).
- Lane B calls MDPT/DFtest from your repo dependency (no reimplementation of MDPT logic).
- Idempotency works (cache registry + stable key + stable artifact naming).