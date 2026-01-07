---
name: Lane B Real Execution
overview: Replace Lane B curated_pack mock results with real MDPT/DFtest subprocess execution in isolated temp workdir, add JSONL execution logs as telemetry sink artifact, and add deterministic large fixture generation at test-time without repo bloat.
todos:
  - id: test-pack-validator
    content: Write tests for PackValidator (valid, missing manifest, missing entrypoint, bad entrypoint, extra keys, version hash)
    status: completed
  - id: impl-pack-validator
    content: Implement PackValidator with AST parsing, Pydantic manifest, SHA256 version
    status: completed
    dependencies:
      - test-pack-validator
  - id: test-subprocess-executor
    content: Write tests for SubprocessExecutor (success, missing outputs, nonzero exit, timeout, isolation, traversal)
    status: completed
  - id: impl-subprocess-executor
    content: Implement SubprocessExecutor with temp workdir, timeout, stdout/stderr persistence
    status: completed
    dependencies:
      - test-subprocess-executor
  - id: test-runner-changes
    content: Write regression test for deleted mock + curated pack real execution tests
    status: pending
  - id: create-hypertension-pack
    content: Copy Hypertension_Massachusetts from mdpt-main, create pack_manifest.json
    status: completed
    dependencies:
      - impl-pack-validator
  - id: update-runner-delete-mock
    content: Delete _generate_mock_results(), update _run_curated_pack() to use SubprocessExecutor
    status: completed
    dependencies:
      - impl-subprocess-executor
      - create-hypertension-pack
      - test-runner-changes
  - id: test-execution-log-writer
    content: Write tests for JSONL existence, lane events, gate event, subscriber exception, cache hit stability
    status: completed
  - id: impl-telemetry-subscriber
    content: Add subscriber mechanism to TelemetryImpl with fail-open behavior
    status: completed
  - id: impl-execution-log-writer
    content: Implement ExecutionLogWriter as JSONL sink, integrate with service
    status: completed
    dependencies:
      - impl-telemetry-subscriber
      - test-execution-log-writer
  - id: test-noisy-dataset-smoke
    content: Add external_data smoke test for DQV_NOISY_DATASET_DIR
    status: completed
  - id: fixture-generator-and-corruption
    content: Implement DeterministicFixtureGenerator and CorruptionInjector with 3 types
    status: pending
  - id: test-large-fixtures-slow
    content: Add @pytest.mark.slow tests for 200+ rows and corruption evidence
    status: completed
    dependencies:
      - fixture-generator-and-corruption
  - id: pin-dftest
    content: Update requirements.txt to dftest==0.5.4
    status: completed
  - id: final-docker-verification
    content: Run full suite in Docker, verify coverage >=90%, tier checks pass
    status: completed
    dependencies:
      - update-runner-delete-mock
      - impl-execution-log-writer
      - test-large-fixtures-slow
      - pin-dftest
---

# Lane B Real Execution - Final Plan

## Ground Truth Summary

Mock method to delete: [`src/lane_b_mdpt_dftest_runner/runner.py`](src/lane_b_mdpt_dftest_runner/runner.py) lines 242-310 (`_generate_mock_results`)Preserve unchanged: `mapper.py`, `results.py`, `MDPTOutcome` model, cache hit behavior in `service.py`---

## Part 1: Pack Validator (AST-based, No Execution)

### 1.1 Pack Directory Contract

Curated packs live at: `src/lane_b_mdpt_dftest_runner/packs/<pack_id>/`Required files:| File | Required | Description ||------|----------|-------------|| `pack_manifest.json` | YES | Strict Pydantic model with keys below || `data_eval_*.py` | YES | Must export `data_eval(data_df, measurement_df, drug_df)` || `pecking_order_*.py` | OPTIONAL | If referenced by data_eval |**pack_manifest.json schema** (strict, forbid extras):

```json
{
  "pack_id": "hypertension_ma",
  "diagnosis": "Hypertension",
  "region": "Massachusetts",
  "coding": "SNOMED-CT",
  "pack_version": "sha256:abc123...",
  "entrypoint": "data_eval_Hypertension_Massachusetts.py",
  "expected_outputs": ["test_results_*.json"]
}
```



### 1.2 PackValidator Implementation

**New file**: [`src/lane_b_mdpt_dftest_runner/pack_validator.py`](src/lane_b_mdpt_dftest_runner/pack_validator.py)

```python
class PackManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    
    pack_id: str
    diagnosis: str
    region: str
    coding: str
    pack_version: str
    entrypoint: str
    expected_outputs: list[str]

class PackValidationError(Exception):
    pass

class PackValidator:
    def validate(self, pack_path: Path, packs_root: Path) -> PackManifest:
        # 1. Assert pack_path is under packs_root (prevent traversal)
        # 2. Load and validate pack_manifest.json with Pydantic
        # 3. Parse entrypoint with ast.parse (NO execution)
        # 4. Verify data_eval function exists with 3 parameters
        # 5. Compute expected pack_version from SHA256 of all files
        ...
```



### 1.3 Tests FIRST

**New file**: [`tests/unit/test_pack_validator.py`](tests/unit/test_pack_validator.py)

```python
class TestPackValidator:
    def test_valid_pack_passes(self, valid_pack_fixture):
        ...
    
    def test_missing_manifest_fails(self, pack_without_manifest):
        with pytest.raises(PackValidationError, match="manifest"):
            ...
    
    def test_missing_entrypoint_fails(self, pack_without_entrypoint):
        ...
    
    def test_entrypoint_missing_data_eval_fails(self, pack_with_bad_entrypoint):
        # data_eval function not defined
        ...
    
    def test_manifest_extra_keys_fails(self, pack_with_extra_keys):
        # strict=True, extra="forbid"
        ...
    
    def test_manifest_missing_required_keys_fails(self):
        ...
    
    def test_pack_version_changes_when_file_changes(self):
        ...
    
    def test_path_traversal_rejected(self, packs_root):
        # pack_path = "../../../etc/passwd"
        ...
```

---

## Part 2: SubprocessExecutor (Isolated DFtest Execution)

### 2.1 Execution Flow

```mermaid
flowchart TD
    A[SubprocessExecutor.execute] --> B[Create temp workdir]
    B --> C[Assert pack_path under packs_root]
    C --> D[Copy pack files to workdir]
    D --> E[Write CSVs with deterministic column order]
    E --> F[Run subprocess with timeout]
    F --> G[Persist stdout/stderr to artifact store]
    G --> H{Exit code 0?}
    H -->|No| I[Return ERROR with stderr]
    H -->|Yes| J{Expected outputs exist?}
    J -->|No| K[Return ERROR: missing outputs]
    J -->|Yes| L[Move JSONs to artifact root]
    L --> M[Cleanup workdir]
    M --> N[Return SUCCESS]
```



### 2.2 SubprocessExecutor Implementation

**New file**: [`src/lane_b_mdpt_dftest_runner/subprocess_executor.py`](src/lane_b_mdpt_dftest_runner/subprocess_executor.py)

```python
@dataclass(frozen=True)
class ExecutionResult:
    status: Literal["SUCCESS", "ERROR", "TIMEOUT"]
    output_paths: list[str] = field(default_factory=list)
    error_message: str | None = None
    stdout_artifact: str | None = None
    stderr_artifact: str | None = None

class SubprocessExecutor:
    def __init__(
        self,
        artifact_store: LocalArtifactStore,
        timeout_seconds: int = 300,
    ) -> None:
        ...
    
    def execute(
        self,
        pack_path: Path,
        packs_root: Path,
        manifest: PackManifest,
        data_df: pd.DataFrame,
        measurement_df: pd.DataFrame,
        drug_df: pd.DataFrame,
        artifact_root: str,
    ) -> ExecutionResult:
        # 1. Assert pack_path.is_relative_to(packs_root)
        # 2. Create temp workdir
        # 3. Copy pack files
        # 4. Write CSVs (sorted columns for determinism)
        # 5. Run subprocess with minimal env
        # 6. ALWAYS persist stdout/stderr to artifact store
        # 7. Check exit code
        # 8. Verify expected_outputs exist (glob patterns from manifest)
        # 9. Move outputs to artifact_root
        # 10. Cleanup workdir
        ...
```



### 2.3 Tests FIRST

**New file**: [`tests/unit/test_subprocess_executor.py`](tests/unit/test_subprocess_executor.py)

```python
class TestSubprocessExecutor:
    def test_success_path_produces_json_outputs(self, valid_pack, sample_dfs):
        ...
    
    def test_missing_output_files_returns_error(self, pack_no_output):
        # Pack runs but writes nothing
        result = executor.execute(...)
        assert result.status == "ERROR"
        assert "missing" in result.error_message.lower()
    
    def test_subprocess_nonzero_exit_returns_error(self, pack_raises):
        result = executor.execute(...)
        assert result.status == "ERROR"
        assert result.stderr_artifact is not None  # stderr persisted
    
    def test_subprocess_timeout_returns_error(self, pack_infinite_loop):
        result = executor.execute(...)
        assert result.status == "TIMEOUT"
    
    def test_workdir_isolation_no_writes_to_pack_source(self, valid_pack):
        # Assert pack_path files unchanged after execution
        ...
    
    def test_path_traversal_rejected(self, packs_root):
        with pytest.raises(ValueError, match="traversal"):
            executor.execute(pack_path=Path("../outside"), ...)
    
    def test_stdout_stderr_always_persisted(self, pack_with_output):
        result = executor.execute(...)
        assert result.stdout_artifact is not None
        assert result.stderr_artifact is not None
```

---

## Part 3: Update Lane B Runner (Delete Mock)

### 3.1 Changes to runner.py

**Modify**: [`src/lane_b_mdpt_dftest_runner/runner.py`](src/lane_b_mdpt_dftest_runner/runner.py)

1. **DELETE** `_generate_mock_results()` method (lines 242-310)
2. **UPDATE** `__init__` to accept `PackValidator` and `SubprocessExecutor`
3. **UPDATE** `_run_curated_pack()` to use real execution:
```python
def _run_curated_pack(self, ...) -> MDPTOutcome:
    pack_path = self._packs_root / (config.pack_id or "default")
    
    # 1. Validate pack
    try:
        manifest = self._validator.validate(pack_path, self._packs_root)
    except PackValidationError as e:
        return MDPTOutcome(status=LaneStatus.ERROR, message=f"Invalid pack: {e}")
    
    # 2. Execute via subprocess
    result = self._executor.execute(
        pack_path=pack_path,
        packs_root=self._packs_root,
        manifest=manifest,
        data_df=data_df,
        measurement_df=measurement_df,
        drug_df=drug_df,
        artifact_root=artifact_root,
    )
    
    if result.status == "ERROR":
        return MDPTOutcome(status=LaneStatus.ERROR, message=result.error_message)
    if result.status == "TIMEOUT":
        return MDPTOutcome(status=LaneStatus.ERROR, message="Pack execution timed out")
    
    # 3. Collect and normalize results
    test_results = self._results_collector.collect_from_directory(artifact_root)
    ...
```




### 3.2 Tests FIRST

**New file**: [`tests/unit/test_lane_b_runner_real.py`](tests/unit/test_lane_b_runner_real.py)

```python
class TestLaneBRunnerReal:
    def test_mock_results_method_deleted(self):
        """Regression: _generate_mock_results must not exist."""
        assert not hasattr(MDPTRunnerImpl, "_generate_mock_results")
    
    def test_curated_pack_runs_executor_produces_artifacts(self, real_pack):
        ...
    
    def test_mapper_failure_returns_skipped_with_reason(self, malformed_dataset):
        # Missing patients table
        result = runner.run(...)
        assert result.status == LaneStatus.SKIPPED
        assert "patients" in result.message.lower()
    
    def test_pack_missing_returns_error(self):
        result = runner.run(..., config=MDPTConfig(pack_id="nonexistent"))
        assert result.status == LaneStatus.ERROR
```

---

## Part 4: Create Initial Curated Pack

### 4.1 Copy from mdpt-main Example

Copy from `mdpt-main/example_results/Hypertension_Massachusetts/output/`:

- `data_eval_Hypertension_Massachusetts.py`
- `pecking_order_Hypertension_Massachusetts.py`

To: `src/lane_b_mdpt_dftest_runner/packs/hypertension_ma/`

### 4.2 Create pack_manifest.json

```json
{
  "pack_id": "hypertension_ma",
  "diagnosis": "Hypertension",
  "region": "Massachusetts",
  "coding": "SNOMED-CT",
  "pack_version": "sha256:<computed>",
  "entrypoint": "data_eval_Hypertension_Massachusetts.py",
  "expected_outputs": [
    "test_results_diagnoses_demography_*.json",
    "test_results_measurements_*.json",
    "test_results_drugs_*.json"
  ]
}
```



### 4.3 Update Default Pack

Either delete `packs/default/` or convert it to proper format with a simple `data_eval_default.py`.---

## Part 5: Execution Logs as JSONL Telemetry Sink

### 5.1 ExecutionLogEntry Model (Strict)

**New file**: [`src/observability/execution_log_writer.py`](src/observability/execution_log_writer.py)

```python
class ExecutionLogEntry(BaseModel):
    """Strict model for each JSONL line."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    
    schema_version: Literal["1.0"] = "1.0"
    timestamp: datetime
    trace_id: str
    run_id: str
    component: ComponentName
    event_name: str
    status: TelemetryStatus
    latency_ms: int = 0
    idempotency_key: str | None = None
    message: str | None = None
    # NO dict[str, Any] at boundary

class ExecutionLogWriter:
    def __init__(self, artifact_store: LocalArtifactStore) -> None:
        self._store = artifact_store
        self._buffer: list[ExecutionLogEntry] = []
        self._flushed = False
    
    def on_event(self, event: TelemetryEvent) -> None:
        """Subscriber callback - buffer events."""
        if self._flushed:
            return  # Already flushed, ignore late events
        
        entry = ExecutionLogEntry(
            timestamp=datetime.utcnow(),
            trace_id=event.trace_id,
            run_id=event.run_id,
            component=event.component,
            event_name=event.event_name,
            status=event.status,
            latency_ms=event.latency_ms,
            idempotency_key=event.idempotency_key,
            message=event.message,
        )
        self._buffer.append(entry)
    
    def flush(self, artifact_root: str) -> None:
        """Write JSONL to artifact store. Called once at end of producing run."""
        if self._flushed or not self._buffer:
            return
        
        jsonl = "\n".join(e.model_dump_json() for e in self._buffer)
        uri = f"{artifact_root}/execution_log.jsonl"
        self._store.put_text(uri, jsonl)
        self._flushed = True
```



### 5.2 Add Subscriber to TelemetryImpl

**Modify**: [`src/observability/telemetry.py`](src/observability/telemetry.py)

```python
class TelemetryImpl:
    def __init__(self, ...) -> None:
        ...
        self._subscribers: list[Callable[[TelemetryEvent], None]] = []
    
    def subscribe(self, callback: Callable[[TelemetryEvent], None]) -> None:
        self._subscribers.append(callback)
    
    def emit(self, event: TelemetryEvent) -> None:
        # Existing logging...
        
        # Notify subscribers (fail-open)
        for subscriber in self._subscribers:
            try:
                subscriber(event)
            except Exception:
                pass  # Never crash on subscriber error
```



### 5.3 Integration in Service

On cache hit: emit telemetry, do NOT call writer.flush()On producing run: call writer.flush(artifact_root) after engine.run()

### 5.4 Tests FIRST

**New file**: [`tests/unit/test_execution_log_writer.py`](tests/unit/test_execution_log_writer.py)

```python
class TestExecutionLogWriter:
    def test_jsonl_exists_after_run(self, tmp_path):
        ...
    
    def test_jsonl_contains_lane_events(self, tmp_path):
        # lane_a.started, lane_a.completed, lane_b.started, etc.
        ...
    
    def test_jsonl_contains_gate_event(self, tmp_path):
        ...
    
    def test_subscriber_exception_swallowed(self):
        # Subscriber raises, validate() still succeeds
        ...
    
    def test_cache_hit_does_not_modify_jsonl(self, tmp_path):
        # Run 1: produces execution_log.jsonl
        # Run 2: cache hit, log unchanged (check mtime)
        ...
```

---

## Part 6: Large Fixtures and Corruption Tests

### 6.1 Deterministic Generator (numpy/pandas only)

**New file**: [`tests/fixtures/deterministic_generator.py`](tests/fixtures/deterministic_generator.py)

```python
class DeterministicFixtureGenerator:
    def __init__(self, seed: int = 42) -> None:
        self._rng = np.random.default_rng(seed)
    
    def generate_patients(self, n: int) -> pd.DataFrame:
        ...
    
    def generate_observations(self, patient_ids: list[str], n_per_patient: int = 5) -> pd.DataFrame:
        ...
    
    def generate_medications(self, patient_ids: list[str], n_per_patient: int = 3) -> pd.DataFrame:
        ...
```



### 6.2 Corruption Injector with Contract Table

**New file**: [`tests/fixtures/corruption_injector.py`](tests/fixtures/corruption_injector.py)| Corruption | Expected Lane | Expected Evidence ||------------|---------------|-------------------|| `referential_integrity` | B | person_id missing in joined table || `temporal_inconsistency` | A or B | observation date before birth || `category_explosion` | A | high cardinality categorical |

```python
class CorruptionType(str, Enum):
    REFERENTIAL_INTEGRITY = "referential_integrity"
    TEMPORAL_INCONSISTENCY = "temporal_inconsistency"
    CATEGORY_EXPLOSION = "category_explosion"

CORRUPTION_CONTRACTS: dict[CorruptionType, CorruptionContract] = {...}
```



### 6.3 Noisy Dataset Smoke Test

**New file**: [`tests/external/test_noisy_dataset_smoke.py`](tests/external/test_noisy_dataset_smoke.py)

```python
@pytest.mark.external_data
def test_noisy_dataset_smoke():
    dataset_dir = os.environ.get("DQV_NOISY_DATASET_DIR")
    if not dataset_dir:
        pytest.skip("DQV_NOISY_DATASET_DIR not set")
    
    # Build request, run validate()
    # Assert: no crash, typed response, artifacts exist
    # Assert: execution_log.jsonl exists if producing run
    # Assert: report contains explanation
```



### 6.4 Large Fixture Slow Tests

**New file**: [`tests/integration/test_large_fixtures.py`](tests/integration/test_large_fixtures.py)

```python
@pytest.mark.slow
class TestLargeFixtures:
    def test_dqv_completes_on_200_rows(self, tmp_path):
        generator = DeterministicFixtureGenerator(seed=42)
        # Generate into tmp_path, run DQV, assert completion < 60s
        ...
    
    @pytest.mark.parametrize("corruption", list(CorruptionType))
    def test_corruption_produces_evidence(self, corruption, tmp_path):
        contract = CORRUPTION_CONTRACTS[corruption]
        # Assert evidence exists (anomaly or test failure)
        # Assert gate >= contract.min_gate
        ...
```

---

## Part 7: Dependency Pinning

**Update**: [`requirements.txt`](requirements.txt)

```diff
- dftest>=0.4.0
+ dftest==0.5.4
```

Do NOT add Faker.---

## Build Order (Enforced)

1. Write tests for PackValidator
2. Implement PackValidator
3. Write tests for SubprocessExecutor
4. Implement SubprocessExecutor
5. Write tests for runner changes (including regression)
6. Create hypertension_ma pack from mdpt-main
7. Update runner (delete mock, use executor)
8. Write tests for ExecutionLogWriter
9. Add subscriber to TelemetryImpl
10. Implement ExecutionLogWriter
11. Write noisy dataset smoke test
12. Write large fixture slow tests
13. Run full suite in Docker

---

## Success Criteria

1. `_generate_mock_results()` deleted; regression test prevents reintroduction
2. Real DFtest subprocess execution produces JSON artifacts
3. Pack errors (syntax, runtime, missing output) return ERROR status
4. stdout/stderr always persisted as artifacts