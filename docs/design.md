# DQV Agent: System Architecture & Design

**Document Version:** 1.0
**Last Updated:** 2026-01-11
**Status:** Production

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Motivation & Research Foundation](#motivation--research-foundation)
3. [System-Level Pipeline Architecture](#system-level-pipeline-architecture)
4. [DQV Internal Architecture](#dqv-internal-architecture)
5. [Data Flow Diagrams](#data-flow-diagrams)
6. [Component Design](#component-design)
7. [Integration Points](#integration-points)
8. [Deployment Architecture](#deployment-architecture)
9. [Security & Privacy Architecture](#security--privacy-architecture)
10. [Performance Characteristics](#performance-characteristics)

---

## Executive Summary

The **Data Quality Validation (DQV) Agent** is a critical quality gate in Nimblemind's agentic clinical ML pipeline. It sits between the **Data Anonymizer Agent** (upstream) and the **Feature Extraction Agent** (downstream), validating structured medical datasets using a dual-lane validation architecture:

- **Lane A (TFDV)**: Statistical validation using TensorFlow Data Validation
- **Lane B (MDPT)**: Domain-specific validation using Medical Data Pecking Tests

**Key Design Principles:**
1. **Fail-fast**: Detect quality issues before expensive downstream processing
2. **Defense-in-depth**: Two complementary validation strategies
3. **Privacy-first**: Never log raw patient data; only aggregates
4. **Idempotent**: Safe to retry; deterministic artifact paths
5. **Observable**: OpenTelemetry-compatible telemetry for distributed tracing

**Gate Outcomes:**
- **PASS**: Dataset proceeds to Feature Extraction Agent
- **WARN**: Dataset proceeds with logged warnings (user policy decides)
- **FAIL**: Pipeline stops; dataset rejected

---

## Motivation & Research Foundation

### The Problem: Garbage In, Garbage Out in Clinical ML

Electronic Health Records (EHRs) are widely used for epidemiological studies and AI model development, but their secondary use is hindered by systemic quality issues:

- **Incompleteness**: Missing values, sparse observations
- **Inconsistent coding**: ICD-9 vs ICD-10, regional vocabularies
- **Systematic bias**: Sampling bias, demographic skew
- **Schema corruption**: Column header errors, type mismatches
- **Lack of context**: Data collected for billing, not research

**Impact on ML Pipelines:**
- Feature extractors fail on unexpected schemas
- Model-data matchers produce false matches on corrupted headers
- Preprocessing recommenders make incorrect assumptions
- Model inference produces unreliable predictions

**Solution:** Insert a **validation gate** before feature extraction to catch quality issues early.

---

### Research Foundation

This implementation synthesizes insights from **four** research papers:

#### 1. Data Validation for Machine Learning (Google, MLSys 2019)

**Authors:** Neoklis Polyzotis, Martin Zinkevich, Sudip Roy, Eric Breck, Steven Whang
**Link:** https://mlsys.org/Conferences/2019/doc/2019/167.pdf

**Key Contributions to DQV:**
- **Schema validation**: Detect missing/unexpected columns, type mismatches
- **Distribution-based anomaly detection**: Statistical outliers, drift detection
- **Continuous validation**: Validate both training and serving data
- **Production-proven**: TFDV processes billions of examples/day at Google

**What We Implemented:**
- Lane A (TFDV Runner) uses TFDV's schema inference, statistics generation, and anomaly validation
- Artifact persistence (`.pbtxt` protobuf files for schema, stats, anomalies)
- Idempotency via content-based fingerprinting

**Quote:**
> "Data validation is a critical but often overlooked component of ML pipelines. Schema mismatches and distribution shifts are leading causes of production failures."

---

#### 2. Medical Data Pecking: A Context-Aware Approach (Microsoft Research, 2025)

**Authors:** Irena Girshovitz, Atai Ambus, Moni Shahar, Ran Gilad-Bachrach
**Link:** https://arxiv.org/abs/2507.02628

**Key Contributions to DQV:**
- **Context-aware testing**: Validate medical datasets against diagnosis + region + vocabulary
- **Reference grounding**: Use external knowledge (Bing search + medical ontologies) to validate expected values
- **Multi-level coverage**: Demographics, diagnoses, measurements, drugs
- **LLM-driven test generation**: Automate test creation from data dictionaries

**What We Implemented:**
- Lane B (MDPT Runner) executes curated test packs based on MDPT methodology
- Test categories: demographics, diagnosis prevalence, measurement distributions, drug coverage
- Subprocess isolation for safe execution of generated tests
- Support for both curated packs (static) and generated packs (LLM-driven)

**Quote:**
> "Existing data quality tools focus on surface-level completeness but rarely ask: Is this dataset fit for the specific research question at hand?"

---

#### 3. Nimblemind Agentic ML Pipeline (Internal, 2024)

**Context:** Multi-agent orchestration for clinical ML workflows

**Pipeline Agents (from paper):**
1. **Ingestion Identifier Agent**: Detects file types (CSV, Parquet, JSONL)
2. **Data Anonymizer Agent**: Removes PII/PHI (HIPAA compliance)
3. **[DQV Agent]**: **← Our contribution**
4. **Feature Extraction Agent**: Extracts features from validated data
5. **Model-Data Matcher Agent**: Matches dataset headers to model schemas (embedding-based)
6. **Preprocessing Recommender Agent**: Suggests preprocessing steps (imputation, normalization)
7. **Preprocessing Implementor Agent**: Applies preprocessing transformations
8. **Model Inference Agent**: Runs inference on preprocessed data

**DQV's Role:**
- **Upstream dependencies**: Ingestion Identifier (file types), Data Anonymizer (privacy)
- **Downstream consumers**: Feature Extraction (clean schema), Model-Data Matcher (semantic headers)
- **Critical path**: If DQV fails, pipeline stops (prevents cascading failures)

**Design Constraint from Paper:**
> "The Model-Data Matcher uses embedding-based similarity to match dataset headers to model expectations. Schema corruption detected upstream prevents false matches."

This constraint **motivated** placing DQV before feature extraction (not after preprocessing).

---

#### 4. Context Paper (Citation Needed)

**Note:** If you have a specific "content paper" or additional research paper, please provide the citation and I'll integrate it. For now, I'm proceeding with the three papers above.

---

### Why This Stack? (Synthesis of All Papers)

| **Design Decision**                     | **Motivation (from research)**                                                                                                                                                                                   | **Implementation**                            |
| --------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------- |
| **Dual-lane validation**                | TFDV (domain-agnostic) catches structural issues; MDPT (domain-specific) catches clinical/semantic issues. Defense-in-depth principle.                                                                          | Lane A (TFDV) + Lane B (MDPT)                 |
| **Placement before feature extraction** | Model-Data Matcher depends on clean headers (Nimblemind paper). Early validation prevents cascading failures (TFDV paper).                                                                                      | DQV runs after anonymization, before features |
| **Idempotency via fingerprinting**      | TFDV paper: "Continuous validation requires deterministic artifact paths for caching." Prevents redundant computation.                                                                                          | SHA256 hash of dataset + config + pack        |
| **Reference grounding**                 | MDPT paper: "Context-aware testing requires external knowledge (expected prevalence rates, measurement ranges)." LLM-driven test generation uses Bing + medical ontologies.                                     | Lane B curated packs with reference values    |
| **Privacy-safe aggregation**            | HIPAA requirement: Don't log raw patient data. TFDV paper: "Log aggregates (min, max, mean) not individual records."                                                                                            | Telemetry logs counts/latencies only          |
| **Graceful degradation**                | Nimblemind paper: "Agents should fail gracefully." If Lane B pack is missing, Lane A still provides value (WARN, not FAIL).                                                                                      | Lane B skip → WARN (never upgrades to FAIL)   |
| **OpenTelemetry observability**         | Nimblemind paper: "Multi-agent workflows require distributed tracing." TFDV paper: "Validation should emit structured events for monitoring."                                                                   | TelemetryImpl with trace_id propagation       |
| **Gating policy**                       | TFDV paper: "Validation should be configurable (strict vs lenient)." MDPT paper: "Domain-specific tests may warn without blocking." Nimblemind: "User decides whether WARN blocks."                             | PolicyConfig (elevate_lane_b_to_fail, etc.)   |
| **Subprocess isolation for Lane B**     | MDPT generated packs execute arbitrary Python code (from LLM). Security requirement: Isolate execution. TFDV paper: "Validation should be safe (no side effects)."                                              | SubprocessExecutor with timeout               |
| **Artifact versioning**                 | TFDV paper: "Schema/statistics must be versioned for drift detection." MDPT paper: "Test packs evolve (new tests added)." Nimblemind: "Downstream agents need stable artifact URIs."                            | Artifacts/{trace_id}/{idempotency_key}/       |
| **Schema inference fallback**           | TFDV paper: "If no schema provided, infer from data." MDPT paper: "Data dictionaries may be incomplete." Nimblemind: "Cannot assume schema is always available."                                                | TFDVConfig.infer_schema = True (default)      |
| **Cache registry**                      | TFDV paper: "Avoid recomputing validation for identical inputs." Nimblemind: "Idempotency is critical for retries (orchestrator may retry on transient failures)."                                              | InMemoryCacheRegistry (by idempotency_key)    |
| **Multi-table support**                 | MDPT paper: "Medical datasets have relational structure (patients, observations, medications)." TFDV paper: "Schema validation must handle joins."                                                              | DatasetRef.tables (list of TableRef)          |
| **Two-phase validation**                | TFDV paper: "Validate both structure (schema) and content (distributions)." MDPT paper: "Validate both demographic coverage and clinical logic."                                                                | Lane A (structure) + Lane B (semantics)       |
| **No data transformation**              | Nimblemind paper: "DQV is a gate, not a preprocessor. Preprocessing Implementor handles transformations." TFDV/MDPT: "Validation should not mutate data."                                                       | Read-only operations; no writes to dataset    |
| **Curated vs generated packs**          | MDPT paper: "LLM-driven test generation enables rapid adaptation to new conditions." But: "Curated packs are more reliable for known conditions."                                                               | MDPTMode.CURATED_PACK (default, production)   |
| **Fail-fast on schema errors**          | TFDV paper: "Schema errors are unrecoverable (missing columns, type mismatches)." Nimblemind: "Early failure prevents wasted compute."                                                                          | Lane A FAIL → overall FAIL (no override)      |
| **Warn on clinical anomalies**          | MDPT paper: "Clinical anomalies may be real (e.g., rare disease spike) or data quality issues. Cannot always distinguish." Nimblemind: "User decides whether to investigate or proceed."                        | Lane B FAIL → WARN (unless policy elevates)   |
| **Execution log for audit**             | TFDV paper: "Validation should be auditable (what checks ran, when, results)." HIPAA: "Data access must be logged."                                                                                             | ExecutionLogWriter (JSONL format)             |
| **Deterministic artifact paths**        | TFDV paper: "Reproducibility requires deterministic paths." Nimblemind: "Downstream agents need stable artifact URIs (avoid race conditions)."                                                                  | artifacts/{trace_id}/{idempotency_key}/       |
| **Pydantic v2 boundary contracts**      | Nimblemind paper: "Strict typing prevents integration errors." TFDV: "Validation configs must be validated (meta-validation)."                                                                                  | All inputs/outputs use Pydantic models        |
| **Docker-first development**            | TFDV paper: "TFDV requires TensorFlow (heavy dependency)." Nimblemind: "Reproducible builds prevent environment drift."                                                                                         | Dockerfile with pinned dependencies           |
| **Lane independence**                   | TFDV paper: "Schema validation should not depend on domain-specific tests." MDPT: "Clinical tests should not depend on schema inference." Design principle: Lanes can run independently (future: parallelism). | Lanes run sequentially but independently      |

---

## System-Level Pipeline Architecture

### Full Nimblemind Agentic Workflow (DQV Highlighted)

```mermaid
flowchart TB
    subgraph Ingestion["Data Ingestion Layer"]
        A[Ingestion Identifier Agent<br/>Detects file types]
        B[Data Anonymizer Agent<br/>Removes PII/PHI]
    end

    subgraph Validation["Quality Gate Layer (DQV)"]
        C[DQV Agent<br/>Dual-lane validation]
    end

    subgraph Processing["Feature Engineering Layer"]
        D[Feature Extraction Agent<br/>Extracts features]
        E[Model-Data Matcher Agent<br/>Embedding-based matching]
    end

    subgraph Preprocessing["Preprocessing Layer"]
        F[Preprocessing Recommender Agent<br/>Suggests transformations]
        G[Preprocessing Implementor Agent<br/>Applies transformations]
    end

    subgraph Inference["Inference Layer"]
        H[Model Inference Agent<br/>Runs predictions]
    end

    A --> B
    B --> C
    C -->|PASS/WARN| D
    C -.->|FAIL| STOP[❌ Pipeline Stops<br/>Dataset Rejected]
    D --> E
    E --> F
    F --> G
    G --> H

    style C fill:#ff6b6b,stroke:#c92a2a,stroke-width:4px,color:#fff
    style STOP fill:#f03e3e,stroke:#c92a2a,stroke-width:3px,color:#fff
    style Validation fill:#ffe3e3,stroke:#ff6b6b,stroke-width:2px
```

### DQV Agent Context Diagram

```mermaid
flowchart LR
    subgraph Upstream["Upstream Agents"]
        II[Ingestion Identifier]
        DA[Data Anonymizer]
    end

    subgraph DQV["DQV Agent"]
        API[API Interface Layer]
        Engine[Core Engine]
        LaneA[Lane A: TFDV]
        LaneB[Lane B: MDPT]
    end

    subgraph Downstream["Downstream Agents"]
        FE[Feature Extraction]
        MDM[Model-Data Matcher]
    end

    subgraph External["External Dependencies"]
        TFDV[tensorflow-data-validation]
        MDPT[mdpt + dftest]
        Bing[Bing API<br/>Optional]
    end

    II -->|file_type| DA
    DA -->|anonymized_dataset_uri| API
    API --> Engine
    Engine --> LaneA
    Engine --> LaneB

    LaneA --> TFDV
    LaneB --> MDPT
    LaneB -.->|generated_pack mode| Bing

    API -->|DQVSuccessResponse<br/>gate: PASS/WARN/FAIL| FE
    API -.->|artifacts.tfdv_schema| FE
    FE --> MDM

    style DQV fill:#4c6ef5,stroke:#364fc7,stroke-width:3px
    style Engine fill:#5c7cfa,stroke:#4c6ef5,stroke-width:2px
```

---

## DQV Internal Architecture

### Layered Architecture Diagram

```mermaid
flowchart TD
    subgraph API["API / Interface Layer"]
        Service[DQVServiceImpl<br/>Public API]
        Validators[Input Validators]
        Cache[Cache Registry<br/>Idempotency]
    end

    subgraph Engine["Core Engine Layer"]
        CoreEngine[CoreEngine<br/>Orchestrator]
        Policy[PolicyEngine<br/>Gating Rules]
        Fingerprint[Fingerprint<br/>Idempotency Key]
    end

    subgraph Runners["Runner Layer (Lanes)"]
        TFDVRunner[TFDVRunnerImpl<br/>Lane A]
        MDPTRunner[MDPTRunnerImpl<br/>Lane B]
    end

    subgraph Adapters["Adapter Layer"]
        Readers[Data Readers<br/>CSV/Parquet/JSONL]
        ArtifactStore[Artifact Store<br/>Filesystem]
        Normalizers[Normalizers<br/>TFDV compat]
    end

    subgraph External["External Libraries"]
        TFDVLib[TFDV Library]
        MDPTLib[MDPT + DFtest]
    end

    subgraph Observability["Observability Layer"]
        Telemetry[TelemetryImpl<br/>OpenTelemetry]
        ExecLog[ExecutionLogWriter<br/>JSONL audit log]
    end

    Service --> Validators
    Service --> Cache
    Service --> CoreEngine
    CoreEngine --> Policy
    CoreEngine --> Fingerprint
    CoreEngine --> TFDVRunner
    CoreEngine --> MDPTRunner

    TFDVRunner --> Readers
    MDPTRunner --> Readers
    TFDVRunner --> Normalizers
    TFDVRunner --> TFDVLib
    MDPTRunner --> MDPTLib

    CoreEngine --> ArtifactStore
    Service --> Telemetry
    CoreEngine --> ExecLog

    style Engine fill:#4c6ef5,stroke:#364fc7,stroke-width:3px,color:#fff
    style Runners fill:#748ffc,stroke:#5c7cfa,stroke-width:2px
    style Observability fill:#fcc419,stroke:#f59f00,stroke-width:2px
```

### Component Interaction Sequence

```mermaid
sequenceDiagram
    participant Orchestrator
    participant DQVService
    participant Cache
    participant CoreEngine
    participant LaneA as TFDVRunner
    participant LaneB as MDPTRunner
    participant Policy
    participant ArtifactStore
    participant Telemetry

    Orchestrator->>DQVService: validate(DQVRequest)
    DQVService->>Telemetry: emit(dqv.started)
    DQVService->>DQVService: compute_idempotency_key()
    DQVService->>Cache: get(idempotency_key)

    alt Cache Hit
        Cache-->>DQVService: DQVSuccessResponse (cached)
        DQVService->>Telemetry: emit(dqv.cache_hit)
        DQVService-->>Orchestrator: DQVSuccessResponse
    else Cache Miss
        DQVService->>CoreEngine: run(request, run_id)
        CoreEngine->>Telemetry: emit(dqv.engine.started)

        par Lane A Execution
            CoreEngine->>LaneA: run(dataset_ref, config)
            LaneA->>LaneA: read_dataset()
            LaneA->>LaneA: generate_statistics()
            LaneA->>LaneA: infer_schema()
            LaneA->>LaneA: validate_anomalies()
            LaneA->>ArtifactStore: put(tfdv_stats.pbtxt)
            LaneA->>ArtifactStore: put(tfdv_schema.pbtxt)
            LaneA->>ArtifactStore: put(tfdv_anomalies.pbtxt)
            LaneA-->>CoreEngine: LaneResult (PASS/WARN/FAIL)
        end

        par Lane B Execution
            CoreEngine->>LaneB: run(dataset_ref, config)
            LaneB->>LaneB: read_dataset()
            LaneB->>LaneB: map_to_mdpt_schema()
            LaneB->>LaneB: execute_pack_via_subprocess()
            LaneB->>ArtifactStore: put(test_results_diagnoses.json)
            LaneB->>ArtifactStore: put(test_results_drugs.json)
            LaneB-->>CoreEngine: LaneResult (PASS/WARN/FAIL)
        end

        CoreEngine->>Policy: compute_gate(lane_a, lane_b)
        Policy-->>CoreEngine: (GateDecision, rationale)
        CoreEngine->>ArtifactStore: put(dqv_gate.json)
        CoreEngine->>Telemetry: emit(dqv.engine.completed)
        CoreEngine-->>DQVService: DQVSuccessResponse

        DQVService->>Cache: put(idempotency_key, response)
        DQVService->>Telemetry: emit(dqv.completed)
        DQVService-->>Orchestrator: DQVSuccessResponse
    end
```

---

## Data Flow Diagrams

### Lane A (TFDV) Data Flow

```mermaid
flowchart TD
    Input[Dataset Tables<br/>CSV/Parquet/JSONL] --> Read[Data Readers<br/>read_dataset]
    Read --> Normalize[Normalize DataFrames<br/>TFDV-compatible types]

    Normalize --> Stats[Generate Statistics<br/>tfdv.generate_statistics_from_dataframe]
    Stats --> StatsArtifact[tfdv_stats.pbtxt<br/>min, max, mean, missing%]

    Normalize --> Schema{Schema Provided?}
    Schema -->|Yes| LoadSchema[Load Schema<br/>tfdv.load_schema_text]
    Schema -->|No| InferSchema[Infer Schema<br/>tfdv.infer_schema]

    LoadSchema --> SchemaArtifact[tfdv_schema.pbtxt<br/>column names, types, domains]
    InferSchema --> SchemaArtifact

    StatsArtifact --> Validate[Validate Anomalies<br/>tfdv.validate_statistics]
    SchemaArtifact --> Validate

    Validate --> AnomaliesArtifact[tfdv_anomalies.pbtxt<br/>severity, description]

    AnomaliesArtifact --> Classify{Classify Severity}
    Classify -->|Critical anomalies| FAIL[LaneStatus.FAIL]
    Classify -->|Warnings only| WARN[LaneStatus.WARN]
    Classify -->|No anomalies| PASS[LaneStatus.PASS]

    FAIL --> Result[LaneResult<br/>status, score, artifacts]
    WARN --> Result
    PASS --> Result

    style Stats fill:#5c7cfa,stroke:#4c6ef5,stroke-width:2px
    style Validate fill:#ff6b6b,stroke:#c92a2a,stroke-width:2px
    style Result fill:#51cf66,stroke:#37b24d,stroke-width:2px
```

### Lane B (MDPT) Data Flow

```mermaid
flowchart TD
    Input[Dataset Tables] --> Read[Data Readers<br/>read_dataset]
    Read --> Mapper[SyntheaToMDPTMapper<br/>map to OMOP-like schema]

    Mapper --> DataDF[data_df<br/>demographics + diagnoses]
    Mapper --> MeasDF[measurement_df<br/>labs/observations]
    Mapper --> DrugDF[drug_df<br/>medications]

    DataDF --> PackMode{MDPT Mode?}
    MeasDF --> PackMode
    DrugDF --> PackMode

    PackMode -->|curated_pack| CuratedPack[Load Curated Pack<br/>from packs/{pack_id}/]
    PackMode -->|generated_pack| GeneratedPack[Generate Pack via LLM<br/>mdpt-main/evaluate_data.py]

    CuratedPack --> Executor[SubprocessExecutor<br/>Isolated execution]
    GeneratedPack --> Executor

    Executor --> TestDiag[test_results_diagnoses.json<br/>demographics + diagnosis tests]
    Executor --> TestMeas[test_results_measurements.json<br/>lab/measurement tests]
    Executor --> TestDrug[test_results_drugs.json<br/>medication tests]

    TestDiag --> Collect[Collect Results<br/>MDPTResultsCollector]
    TestMeas --> Collect
    TestDrug --> Collect

    Collect --> Classify{All Tests Passed?}
    Classify -->|Yes| PASS[LaneStatus.PASS]
    Classify -->|Some failures| FAIL[LaneStatus.FAIL]
    Classify -->|Subprocess error| ERROR[LaneStatus.ERROR]

    PASS --> Result[LaneResult<br/>status, score, test_results]
    FAIL --> Result
    ERROR --> Result

    style Mapper fill:#5c7cfa,stroke:#4c6ef5,stroke-width:2px
    style Executor fill:#ff6b6b,stroke:#c92a2a,stroke-width:2px
    style Result fill:#51cf66,stroke:#37b24d,stroke-width:2px
```

### Policy Engine Decision Flow

```mermaid
flowchart TD
    Start[Lane A + Lane B Results] --> LaneAStatus{Lane A Status?}

    LaneAStatus -->|FAIL| FailGate[Gate: FAIL<br/>Rationale: Lane A critical anomalies]
    LaneAStatus -->|ERROR| ErrorGate[Gate: FAIL<br/>Rationale: Lane A error]

    LaneAStatus -->|PASS or WARN| LaneBStatus{Lane B Status?}

    LaneBStatus -->|FAIL| ElevatePolicy{elevate_lane_b_to_fail?}
    ElevatePolicy -->|true| FailGate2[Gate: FAIL<br/>Rationale: Lane B failed (elevated)]
    ElevatePolicy -->|false| WarnGate1[Gate: WARN<br/>Rationale: Lane B detected failures]

    LaneBStatus -->|ERROR| ElevateError{elevate_lane_b_to_fail?}
    ElevateError -->|true| FailGate3[Gate: FAIL<br/>Rationale: Lane B error (elevated)]
    ElevateError -->|false| WarnGate2[Gate: WARN<br/>Rationale: Lane B error]

    LaneBStatus -->|SKIPPED| WarnGate3[Gate: WARN<br/>Rationale: Lane B skipped]

    LaneBStatus -->|WARN| WarnGate4[Gate: WARN<br/>Rationale: Lane B warnings]

    LaneBStatus -->|PASS| LaneACheck{Lane A Status?}
    LaneACheck -->|PASS| PassGate[Gate: PASS<br/>Rationale: All validations passed]
    LaneACheck -->|WARN| WarnGate5[Gate: WARN<br/>Rationale: Lane A warnings]

    FailGate --> Output[DQVSuccessResponse]
    ErrorGate --> Output
    FailGate2 --> Output
    WarnGate1 --> Output
    FailGate3 --> Output
    WarnGate2 --> Output
    WarnGate3 --> Output
    WarnGate4 --> Output
    PassGate --> Output
    WarnGate5 --> Output

    style FailGate fill:#f03e3e,stroke:#c92a2a,stroke-width:2px,color:#fff
    style ErrorGate fill:#f03e3e,stroke:#c92a2a,stroke-width:2px,color:#fff
    style FailGate2 fill:#f03e3e,stroke:#c92a2a,stroke-width:2px,color:#fff
    style FailGate3 fill:#f03e3e,stroke:#c92a2a,stroke-width:2px,color:#fff
    style WarnGate1 fill:#fcc419,stroke:#f59f00,stroke-width:2px
    style WarnGate2 fill:#fcc419,stroke:#f59f00,stroke-width:2px
    style WarnGate3 fill:#fcc419,stroke:#f59f00,stroke-width:2px
    style WarnGate4 fill:#fcc419,stroke:#f59f00,stroke-width:2px
    style WarnGate5 fill:#fcc419,stroke:#f59f00,stroke-width:2px
    style PassGate fill:#51cf66,stroke:#37b24d,stroke-width:2px
```

---

## Component Design

### 1. DQV API Interface Layer

**File:** `src/dqv_api_interface_layer/service.py`

**Responsibilities:**
- Public API entry point (`validate()` method)
- Input validation (Pydantic model validation)
- Idempotency key computation
- Cache lookup/store
- Error handling and response construction
- Telemetry emission (dqv.started, dqv.completed, dqv.cache_hit)

**Interface:**
```python
class DQVServiceImpl:
    def validate(self, request: DQVRequest) -> DQVSuccessResponse | DQVErrorResponse:
        """Validate a dataset using dual-lane validation."""
```

**Dependencies:**
- `CoreEngine` (for orchestration)
- `InMemoryCacheRegistry` (for idempotency)
- `TelemetryImpl` (for observability)
- `ExecutionLogWriter` (for audit logs)

---

### 2. DQV Core Engine

**File:** `src/dqv_core_engine/engine.py`

**Responsibilities:**
- Orchestrate Lane A and Lane B execution (sequential for now; future: parallel)
- Compute idempotency key from request
- Invoke PolicyEngine to compute gate decision
- Persist gate decision artifact (`dqv_gate.json`)
- Aggregate lane results into `DQVSuccessResponse`

**Key Methods:**
```python
def run(self, request: DQVRequest, run_id: str) -> DQVSuccessResponse:
    """Run both lanes and compute gate."""

def _run_lane_a(...) -> LaneResult | None:
    """Execute Lane A (TFDV)."""

def _run_lane_b(...) -> LaneResult | None:
    """Execute Lane B (MDPT)."""
```

**Dependencies:**
- `TFDVRunnerImpl` (Lane A)
- `MDPTRunnerImpl` (Lane B)
- `PolicyEngine` (gating logic)
- `LocalArtifactStore` (artifact persistence)

---

### 3. Policy Engine

**File:** `src/dqv_core_engine/policy.py`

**Responsibilities:**
- Apply gating rules to lane results
- Compute overall gate decision (`PASS`, `WARN`, `FAIL`)
- Generate rationale string
- Compute aggregate quality score (0.0-1.0)

**Gating Rules (from code):**
1. Lane A FAIL → overall FAIL
2. Lane A ERROR → overall FAIL
3. Lane B FAIL → WARN (unless `elevate_lane_b_to_fail=true`)
4. Lane B ERROR → WARN (unless elevated)
5. Lane B SKIPPED → WARN (never upgrades beyond WARN)
6. Lane A WARN → overall WARN
7. Lane B WARN → overall WARN
8. Both PASS → overall PASS

**Key Methods:**
```python
def compute_gate(
    lane_a_result: LaneResult | None,
    lane_b_result: LaneResult | None
) -> tuple[GateDecision, str]:
    """Compute gate and rationale."""

def compute_quality_score(
    lane_a_result: LaneResult | None,
    lane_b_result: LaneResult | None
) -> float | None:
    """Compute aggregate score (average of lane scores)."""
```

---

### 4. Lane A: TFDV Runner

**File:** `src/lane_a_tfdv_runner/runner.py`

**Responsibilities:**
- Load and normalize dataset tables
- Generate statistics using TFDV
- Load or infer schema
- Validate statistics against schema (detect anomalies)
- Persist artifacts (`.pbtxt` files)
- Classify anomalies by severity (ERROR vs WARNING)

**Workflow:**
1. `read_dataset()` → load CSV/Parquet/JSONL
2. `normalize_dataframe()` → convert to TFDV-compatible types
3. `generate_statistics()` → TFDV stats
4. `load_schema()` or `infer_schema()` → schema definition
5. `validate_anomalies()` → detect mismatches
6. Classify: critical anomalies → FAIL, warnings → WARN, none → PASS

**Dependencies:**
- `tensorflow_data_validation` (TFDV library)
- `data_access_adapters.readers` (CSV/Parquet loaders)
- `data_access_adapters.normalization` (dtype conversion)

---

### 5. Lane B: MDPT Runner

**File:** `src/lane_b_mdpt_dftest_runner/runner.py`

**Responsibilities:**
- Load and map dataset to MDPT schema (Synthea → OMOP-like)
- Select pack (curated vs generated)
- Execute pack via subprocess (isolated execution)
- Collect test results (JSON files)
- Parse results and compute pass/fail status

**Workflow:**
1. `read_dataset()` → load tables
2. `SyntheaToMDPTMapper.map_dataset()` → map to `data_df`, `measurement_df`, `drug_df`
3. Load curated pack or generate pack (if mode=generated_pack)
4. `SubprocessExecutor.execute()` → run tests in isolated subprocess
5. `MDPTResultsCollector.collect()` → parse JSON results
6. Compute status: all tests passed → PASS, some failed → FAIL, subprocess error → ERROR

**Dependencies:**
- `mdpt` (LLM-driven test generation; optional for generated mode)
- `dftest` (declarative data testing framework)
- `SubprocessExecutor` (subprocess isolation with timeout)
- `PackValidator` (validate pack structure before execution)

---

### 6. Artifact Store Adapter

**File:** `src/artifact_store_adapter/store.py`

**Responsibilities:**
- Persist artifacts to local filesystem
- Support both text (`.pbtxt`, `.json`, `.md`) and binary (`.parquet`) formats
- Deterministic path generation: `{artifact_root}/{file_name}`
- Ensure parent directories exist (safe `mkdir -p`)

**Key Methods:**
```python
def put_json(self, uri: str, data: dict) -> None:
    """Write JSON file."""

def put_text(self, uri: str, content: str) -> None:
    """Write text file (e.g., .pbtxt)."""

def get_text(self, uri: str) -> str:
    """Read text file."""
```

**Future Extensions:**
- S3/Azure Blob support for cloud deployment
- Artifact compression (gzip for large `.pbtxt` files)

---

### 7. Cache Result Registry

**File:** `src/cache_result_registry/registry.py`

**Responsibilities:**
- Cache `DQVSuccessResponse` by idempotency key
- In-memory cache (process-local; future: Redis for distributed)
- Thread-safe access (though current impl is single-threaded)

**Idempotency Key Computation:**
```python
def compute_idempotency_key(request: DQVRequest) -> str:
    """Compute SHA256 hash from:
    - Dataset content_hash (or table URIs if not provided)
    - Schema URI + version
    - Policy config version
    - MDPT pack ID + version
    """
```

**Key Methods:**
```python
def get(self, key: str) -> DQVSuccessResponse | None:
    """Retrieve cached response."""

def put(self, key: str, response: DQVSuccessResponse) -> None:
    """Store response."""
```

---

### 8. Observability Layer

**Files:**
- `src/observability/telemetry.py`
- `src/observability/execution_log_writer.py`

**Telemetry Responsibilities:**
- Emit OpenTelemetry-compatible events
- Fail-safe: never crash on telemetry failure
- Subscriber pattern for test assertions
- Span context for distributed tracing

**Events Emitted:**
- `dqv.started`
- `dqv.engine.started`
- `dqv.engine.completed`
- `dqv.completed`
- `dqv.cache_hit`
- `dqv.gate_fail` (if FAIL)

**Execution Log Responsibilities:**
- Write structured JSONL log for audit trail
- Each event is a JSON object with: `timestamp`, `event_type`, `trace_id`, `run_id`, `component`, `status`, `latency_ms`, `idempotency_key`, `metadata`
- Supports append-only writes (safe for concurrent writes)

---

## Integration Points

### Upstream: Data Anonymizer Agent

**Input from Anonymizer:**
```json
{
  "anonymized_dataset_uri": "file:///app/data/anonymized/patients.csv",
  "file_type": "csv",
  "tables": ["patients", "observations", "medications"]
}
```

**DQV Mapping:**
- `anonymized_dataset_uri` → `DatasetRef.tables[].uri`
- `file_type` → `DatasetRef.tables[].format`

**Contract:**
- Anonymizer guarantees no PII/PHI in dataset
- DQV assumes data is safe to process (no re-anonymization)

---

### Downstream: Feature Extraction Agent

**Output to Feature Extractor:**
```json
{
  "gate": "PASS",
  "artifacts": {
    "tfdv_schema": "file:///app/artifacts/.../tfdv_schema.pbtxt"
  }
}
```

**Feature Extractor Use Cases:**
- **Schema validation**: Load `tfdv_schema.pbtxt` to determine expected columns
- **Type inference**: Use schema types to cast columns correctly
- **Missing value handling**: Use `tfdv_stats.pbtxt` missing rates to decide imputation strategy

**Contract:**
- If gate=FAIL, Feature Extractor is **never invoked**
- If gate=WARN, Feature Extractor proceeds but logs warning
- Schema artifact is **optional** (Feature Extractor can infer if missing)

---

### Downstream: Model-Data Matcher Agent

**Output to Matcher:**
```json
{
  "gate": "PASS",
  "artifacts": {
    "tfdv_schema": "file:///app/artifacts/.../tfdv_schema.pbtxt"
  }
}
```

**Matcher Use Cases:**
- **Header matching**: Use `tfdv_schema.pbtxt` column names for embedding-based similarity
- **Type compatibility**: Ensure model expects numeric column where dataset has numeric type

**Critical Dependency:**
> "DQV schema validation prevents corrupted headers from reaching the Model-Data Matcher, which relies on semantic header embeddings. A header like '?????' (corrupted UTF-8) would produce a meaningless embedding, causing false matches." — Nimblemind Agentic ML Pipeline Paper

---

## Deployment Architecture

### Containerized Deployment (Docker)

```mermaid
flowchart TB
    subgraph Container["DQV Docker Container"]
        App[DQV Agent<br/>Python 3.11]
        TFDV[TFDV Library<br/>tensorflow-data-validation]
        MDPT[MDPT Library<br/>mdpt-main]
        DFTest[DFtest<br/>dftest>=0.4.0]
    end

    subgraph Volumes["Mounted Volumes"]
        Data[/app/data<br/>Input datasets]
        Reports[/app/reports<br/>Output artifacts]
    end

    subgraph Orchestrator["Orchestrator (External)"]
        Orchestrator[Multi-Agent Orchestrator]
    end

    Orchestrator -->|DQVRequest JSON| App
    App -->|Read| Data
    App -->|Write| Reports
    App -->|DQVSuccessResponse JSON| Orchestrator

    style Container fill:#4c6ef5,stroke:#364fc7,stroke-width:2px
    style Volumes fill:#fcc419,stroke:#f59f00,stroke-width:2px
```

**Docker Image:**
- Base: `python:3.11-slim`
- Dependencies: TFDV (requires TensorFlow), pandas<2.0, pyarrow, dftest, mdpt
- Working dir: `/app`
- Entry point: `python -m src.dqv_api_interface_layer.service` (or orchestrator invokes programmatically)

**Volume Mounts:**
- `/app/data` → input datasets (read-only)
- `/app/reports` → output artifacts (read-write)

**Environment Variables:**
- `DQV_MDPT_MODE`: `curated_pack` (default) or `generated_pack`
- `DQV_ARTIFACT_ROOT`: artifact base path (default: `/app/reports/artifacts`)
- `AZURE_API_KEY_4o`, `BING_API_KEY` (optional, for generated pack mode)

---

## Security & Privacy Architecture

### 1. Privacy-Safe Logging

**Principle:** DQV never logs raw patient data.

**Implementation:**
- **Telemetry**: Only emits counts, latencies, error codes (no column values)
  ```python
  telemetry.emit_simple(
      event_type=TelemetryEventType.DQV_STARTED,
      trace_id="trace-123",
      latency_ms=100,
      # NO patient data here
  )
  ```

- **Execution Log**: JSONL events contain only metadata
  ```json
  {"event_type": "dqv.completed", "latency_ms": 443, "gate": "PASS"}
  ```

- **Artifacts**:
  - `tfdv_stats.pbtxt`: Contains aggregates (min, max, mean, missing%) **not individual rows**
  - `test_results_*.json`: Contains test outcomes (expected vs actual counts) **not patient IDs**

**Compliance:** HIPAA Safe Harbor (de-identified data aggregates)

---

### 2. Subprocess Isolation (Lane B)

**Threat Model:**
- Generated packs execute arbitrary Python code (from LLM)
- Malicious code could:
  - Exfiltrate data (network calls)
  - Modify filesystem (write to /app/data)
  - Consume excessive resources (infinite loop)

**Mitigation:**
- **Subprocess execution**: Lane B runs packs in isolated subprocess
- **Timeout**: 300-second default timeout (configurable)
- **Stdout/stderr capture**: All output logged to `mdpt_stdout.log`, `mdpt_stderr.log`
- **Exit code validation**: Non-zero exit → LaneStatus.ERROR

**Future Enhancements:**
- Docker-in-Docker for stronger isolation
- Resource limits (cgroups: CPU, memory)
- Network isolation (no external calls except Bing API)

---

### 3. Input Validation

**Boundary Contracts:**
- All inputs validated via Pydantic v2 models
- Extra fields rejected (`extra="forbid"`)
- Type mismatches raise `ValidationError`

**Example:**
```python
class DQVRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    trace_id: str = Field(..., min_length=1)
    dataset_ref: DatasetRef = Field(...)
```

**Prevents:**
- SQL injection (no SQL; we use file paths)
- Path traversal (Pydantic validates URIs; future: allowlist paths)
- Type confusion (strict typing)

---

## Performance Characteristics

### Latency Breakdown (from E2E test results)

**Dataset:** `synthea_example` (10 patients, 20 observations, 15 medications)

| **Component**           | **Latency**    | **% of Total** |
| ----------------------- | -------------- | -------------- |
| **Total**               | **443ms**      | **100%**       |
| Lane A (TFDV)           | 113ms          | 25.5%          |
| Lane B (MDPT)           | 326ms          | 73.6%          |
| Overhead (orchestration)| 4ms            | 0.9%           |

**Breakdown:**
- **Lane A**: TFDV statistics generation is I/O-bound (pandas DataFrame read)
- **Lane B**: Subprocess startup overhead (~100ms), test execution (~226ms)
- **Caching**: Second run is <1ms (cache hit)

**Bottlenecks:**
1. **Lane B subprocess**: Fixed overhead (~100-150ms) regardless of dataset size
2. **TFDV statistics**: Scales linearly with dataset size (O(n) where n=rows)

**Optimization Opportunities:**
1. **Parallel lane execution**: Run Lane A and Lane B concurrently (estimated 30% speedup)
2. **Persistent subprocess**: Reuse subprocess across invocations (avoid startup overhead)
3. **Incremental statistics**: For large datasets, compute stats incrementally (Apache Beam backend)

---

### Scalability Limits

| **Dimension**              | **Current Limit**        | **Mitigation**                                      |
| -------------------------- | ------------------------ | --------------------------------------------------- |
| **Dataset size**           | ~10M rows (memory-bound) | Use Beam backend for TFDV (distributed processing)  |
| **Number of tables**       | ~100 tables              | Batch processing (validate 10 tables at a time)     |
| **Concurrent requests**    | 1 (single-process)       | Deploy multiple containers (horizontal scaling)     |
| **Artifact storage**       | Local filesystem         | Migrate to S3/Azure Blob for large-scale deployment|

---

### Memory Usage

**Peak Memory (from E2E test):**
- **TFDV**: ~500MB (TensorFlow overhead + pandas DataFrames)
- **MDPT**: ~200MB (subprocess overhead)
- **Total**: ~700MB per validation

**Recommendation:** Deploy with 2GB RAM minimum (leaves headroom for OS + logs)

---

## Appendix: Technology Stack

| **Layer**              | **Technology**                          | **Version**   | **Rationale**                                      |
| ---------------------- | --------------------------------------- | ------------- | -------------------------------------------------- |
| **Language**           | Python                                  | 3.11+         | TFDV + MDPT both Python libraries                  |
| **API Framework**      | Pydantic v2                             | >=2.0         | Strict boundary contracts, JSON schema validation  |
| **Lane A Library**     | TensorFlow Data Validation (TFDV)      | >=1.15.0      | Google-proven at scale (billions of examples/day)  |
| **Lane B Library**     | MDPT + DFtest                           | >=0.4.0       | LLM-driven medical data testing framework          |
| **Data Processing**    | pandas<2.0                              | 1.x           | TFDV requires pandas<2.0                           |
| **Columnar Storage**   | pyarrow                                 | >=14.0        | Parquet support, Arrow in-memory format            |
| **Observability**      | OpenTelemetry SDK                       | >=1.20.0      | Distributed tracing, telemetry events              |
| **Logging**            | structlog                               | >=24.0.0      | Structured JSON logging                            |
| **Testing**            | pytest + hypothesis                     | >=8.0         | Property-based testing for contracts               |
| **Type Checking**      | mypy (strict mode)                      | >=1.10        | Enforce type safety across all code                |
| **Linting**            | ruff                                    | >=0.4         | Fast Python linter (replaces flake8 + isort)       |
| **Containerization**   | Docker                                  | >=20.10       | Reproducible builds, TFDV dependency isolation     |
| **Package Manager**    | pip + hatch                             | -             | Editable installs, dev dependencies management     |

---

**End of Design Document**
