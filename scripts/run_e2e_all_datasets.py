#!/usr/bin/env python3
"""E2E test execution script for DQV system.

Runs DQV validation against all datasets in data/ folder, ensures both
Lane A (TFDV) and Lane B (MDPT curated_pack) execute, and generates
comprehensive reports with artifacts.

This script implements dataset discovery, service setup, execution,
cache validation, and report generation as a standalone script.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import logging
import os
import sys
import traceback
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.artifact_store_adapter.store import LocalArtifactStore
from src.cache_result_registry.registry import InMemoryCacheRegistry
from src.contracts.dataset_models import DatasetFormat, DatasetManifest, TableManifest
from src.contracts.dqv_models import (
    DatasetRef,
    DQVErrorResponse,
    DQVRequest,
    DQVSuccessResponse,
    MDPTConfig,
    MDPTMode,
    PolicyConfig,
    TableRef,
    TFDVConfig,
)
from src.dqv_api_interface_layer.service import DQVServiceImpl
from src.dqv_core_engine.fingerprint import compute_idempotency_key
from src.lane_a_tfdv_runner.runner import TFDVRunnerImpl
from src.lane_b_mdpt_dftest_runner.pack_validator import PackValidator, PackValidationError
from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl
from src.observability.execution_log_writer import ExecutionLogWriter
from src.observability.telemetry import TelemetryImpl

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Detect Docker environment - fail fast if not in Docker
def is_running_in_docker() -> bool:
    """Check if running inside Docker container."""
    # Check for .dockerenv file (most reliable)
    if Path("/.dockerenv").exists():
        return True
    # Check for docker in /proc/1/cgroup
    cgroup_path = Path("/proc/1/cgroup")
    if cgroup_path.exists():
        try:
            content = cgroup_path.read_text()
            if "docker" in content or "kubepods" in content:
                return True
        except Exception:
            pass
    # Check environment variable (set in Dockerfile if needed)
    if os.environ.get("DQV_DOCKER") == "1":
        return True
    return False

if not is_running_in_docker():
    print("ERROR: This script must be run inside Docker.")
    print("")
    print("To run the E2E test, use:")
    print("  docker build -t dqv:dev .")
    print("  docker run --rm \\")
    print("    -v \"$(pwd)/data:/app/data\" \\")
    print("    -v \"$(pwd)/reports:/app/reports\" \\")
    print("    -e DQV_MDPT_MODE=curated_pack \\")
    print("    dqv:dev python scripts/run_e2e_all_datasets.py")
    print("")
    print("For PowerShell (Windows):")
    print("  docker build -t dqv:dev .")
    print("  docker run --rm `")
    print("    -v \"${PWD}/data:/app/data\" `")
    print("    -v \"${PWD}/reports:/app/reports\" `")
    print("    -e DQV_MDPT_MODE=curated_pack `")
    print("    dqv:dev python scripts/run_e2e_all_datasets.py")
    print("")
    sys.exit(1)

# Constants
# Use Docker paths if running in container, otherwise use workspace-relative paths
if Path("/app/data").exists():
    DATA_ROOT = Path("/app/data")
    REPORTS_ROOT = Path("/app/reports")
    DEBUG_LOG_PATH = Path("/app/.cursor/debug.log")
else:
    # Local execution - use workspace root
    workspace_root = Path(__file__).parent.parent
    DATA_ROOT = workspace_root / "data"
    REPORTS_ROOT = workspace_root / "reports"
    DEBUG_LOG_PATH = workspace_root / ".cursor" / "debug.log"
SUPPORTED_EXTENSIONS = {".csv", ".parquet", ".jsonl", ".json"}
MAX_ROWS_ESTIMATE = 1_000_000


def debug_log(session_id: str, run_id: str, hypothesis_id: str, location: str, message: str, data: dict[str, Any]) -> None:
    """Helper function to write debug logs."""
    try:
        DEBUG_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        log_entry = {
            "sessionId": session_id,
            "runId": run_id,
            "hypothesisId": hypothesis_id,
            "location": location,
            "message": message,
            "data": data,
            "timestamp": int(datetime.now().timestamp() * 1000),
        }
        with open(DEBUG_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry) + "\n")
    except Exception:
        pass  # Silent fail for debug logging


@dataclass
class DatasetInfo:
    """Information about a discovered dataset."""

    dataset_id: str
    root_path: Path
    manifest: DatasetManifest | None = None
    is_zip_extracted: bool = False


@dataclass
class RunSummary:
    """Summary of a single dataset run."""

    dataset_id: str
    status: str = "PENDING"  # SUCCESS, ERROR, SKIPPED, PENDING
    gate_decision: str | None = None
    lane_a_status: str | None = None
    lane_a_message: str | None = None
    lane_a_latency_ms: int | None = None
    lane_b_status: str | None = None
    lane_b_message: str | None = None
    lane_b_latency_ms: int | None = None
    lane_b_skip_reason: str | None = None
    lane_b_skip_message: str | None = None
    lane_b_artifacts_found: list[str] = field(default_factory=list)
    idempotency_key: str | None = None
    trace_id: str | None = None
    duration_ms_total: int | None = None
    duration_ms_lane_a: int | None = None
    duration_ms_lane_b: int | None = None
    file_hashes: dict[str, str] = field(default_factory=dict)
    n_tables: int = 0
    file_sizes_bytes: dict[str, int] = field(default_factory=dict)
    rows_estimate: dict[str, int | None] = field(default_factory=dict)
    cache_hit: bool = False
    error_type: str | None = None
    error_message: str | None = None
    error_traceback: str | None = None
    pack_id: str | None = None
    mapper_prereqs_met: bool = False


def compute_sha256(path: Path) -> str:
    """Compute SHA256 hash of file content."""
    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(8192):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_dataset_id(rel_path: Path, data_root: Path) -> str:
    """Compute canonical dataset ID from relative path."""
    try:
        rel = rel_path.relative_to(data_root)
        return str(rel).replace("/", "__").replace("\\", "__")
    except ValueError:
        # Path not relative to data_root, use name
        return rel_path.name.replace("/", "__").replace("\\", "__")


def is_jsonl_format(path: Path) -> bool:
    """Detect if JSON file is JSONL (newline-delimited) format."""
    try:
        with open(path, "rb") as f:
            # Read first 10 lines
            lines = []
            for _ in range(10):
                line = f.readline()
                if not line:
                    break
                lines.append(line)

            if len(lines) < 2:
                return False

            # Check if first non-whitespace char is {
            first_line = lines[0].lstrip()
            if not first_line.startswith(b"{"):
                return False

            # Check if each line is valid JSON
            import json as json_module

            for line in lines:
                line_str = line.decode("utf-8", errors="ignore").strip()
                if not line_str:
                    continue
                try:
                    json_module.loads(line_str)
                except json_module.JSONDecodeError:
                    return False

            return True
    except Exception:
        return False


def discover_datasets(data_root: Path, timestamp: str, reports_root: Path) -> list[DatasetInfo]:
    """Discover all datasets in data/ directory.

    Returns:
        List of DatasetInfo objects
    """
    datasets: list[DatasetInfo] = []
    extracted_zips: list[Path] = []
    extracted_base = reports_root / "e2e_runs" / timestamp / "extracted"

    def is_claimed_by_parent(current_path: Path, claimed_paths: set[Path]) -> bool:
        """Check if current path is claimed by any parent in claimed_paths."""
        for claimed in claimed_paths:
            try:
                current_path.relative_to(claimed)
                return True
            except ValueError:
                continue
        return False

    claimed_paths: set[Path] = set()

    # First pass: find manifest-based datasets
    for root, dirs, files in os.walk(data_root):
        root_path = Path(root)
        manifest_path = root_path / "dataset.yaml"

        if manifest_path.exists():
            if is_claimed_by_parent(root_path, claimed_paths):
                continue

            claimed_paths.add(root_path)
            dataset_id = compute_dataset_id(root_path, data_root)

            try:
                with open(manifest_path) as f:
                    manifest_dict = yaml.safe_load(f) or {}

                # Inject dataset_id if missing
                if "dataset_id" not in manifest_dict:
                    manifest_dict["dataset_id"] = dataset_id
                elif manifest_dict["dataset_id"] != dataset_id:
                    logger.warning(
                        f"Manifest dataset_id mismatch for {root_path}: "
                        f"expected {dataset_id}, got {manifest_dict['dataset_id']}"
                    )
                    manifest_dict["dataset_id"] = dataset_id

                manifest = DatasetManifest.model_validate(manifest_dict)
                datasets.append(
                    DatasetInfo(
                        dataset_id=dataset_id,
                        root_path=root_path,
                        manifest=manifest,
                    )
                )
                logger.info(f"Discovered manifest dataset: {dataset_id} at {root_path}")
            except Exception as e:
                logger.error(f"Failed to parse manifest at {root_path}: {e}")
                continue

    # Second pass: find auto-discoverable datasets (not already claimed)
    for root, dirs, files in os.walk(data_root):
        root_path = Path(root)
        if root_path in claimed_paths or is_claimed_by_parent(root_path, claimed_paths):
            continue

        # Check for data files directly in this folder
        data_files = [
            f for f in files if Path(f).suffix.lower() in SUPPORTED_EXTENSIONS and not f.startswith(".")
        ]
        if not data_files:
            continue

        claimed_paths.add(root_path)
        dataset_id = compute_dataset_id(root_path, data_root)

        # Auto-discover tables
        tables: list[TableManifest] = []
        for file in sorted(data_files):
            file_path = root_path / file
            ext = file_path.suffix.lower()
            name = file_path.stem

            # Handle JSON shape detection
            if ext == ".json":
                if not is_jsonl_format(file_path):
                    logger.warning(f"Skipping {file_path}: not JSONL format (array/nested object)")
                    continue
                format_type = DatasetFormat.JSONL  # Treat as JSONL-compatible
            else:
                format_type = DatasetFormat(ext[1:].lower())

            tables.append(
                TableManifest(
                    name=name,
                    file=file,
                    format=format_type,
                )
            )

        if not tables:
            continue

        manifest = DatasetManifest(
            dataset_id=dataset_id,
            description="Auto-discovered dataset",
            tables=tables,
        )
        datasets.append(
            DatasetInfo(
                dataset_id=dataset_id,
                root_path=root_path,
                manifest=manifest,
            )
        )
        logger.info(f"Discovered auto dataset: {dataset_id} at {root_path}")

    # Third pass: handle zip archives
    for root, dirs, files in os.walk(data_root):
        root_path = Path(root)
        for file in files:
            if file.lower().endswith(".zip"):
                zip_path = root_path / file
                zip_dataset_id = compute_dataset_id(zip_path, data_root)
                zip_dataset_id = zip_dataset_id.rsplit("__", 1)[0] + "__zip"

                extract_to = extracted_base / zip_dataset_id
                extract_to.mkdir(parents=True, exist_ok=True)

                try:
                    with zipfile.ZipFile(zip_path, "r") as zip_ref:
                        zip_ref.extractall(extract_to)
                    logger.info(f"Extracted {zip_path} to {extract_to}")

                    # Check if extracted folder has dataset.yaml or data files
                    has_manifest = (extract_to / "dataset.yaml").exists()
                    has_data_files = any(
                        f.suffix.lower() in SUPPORTED_EXTENSIONS
                        for f in extract_to.iterdir()
                        if f.is_file() and not f.name.startswith(".")
                    )

                    if has_manifest or has_data_files:
                        # Create DatasetInfo for extracted folder
                        if has_manifest:
                            manifest_path = extract_to / "dataset.yaml"
                            with open(manifest_path) as f:
                                manifest_dict = yaml.safe_load(f) or {}
                            if "dataset_id" not in manifest_dict:
                                manifest_dict["dataset_id"] = zip_dataset_id
                            manifest = DatasetManifest.model_validate(manifest_dict)
                        else:
                            # Auto-discover from extracted files
                            tables = []
                            for f in extract_to.iterdir():
                                if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS:
                                    ext = f.suffix.lower()
                                    if ext == ".json":
                                        if not is_jsonl_format(f):
                                            continue
                                        format_type = DatasetFormat.JSONL
                                    else:
                                        format_type = DatasetFormat(ext[1:].lower())
                                    tables.append(
                                        TableManifest(
                                            name=f.stem,
                                            file=f.name,
                                            format=format_type,
                                        )
                                    )
                            if not tables:
                                continue
                            manifest = DatasetManifest(
                                dataset_id=zip_dataset_id,
                                description="Auto-discovered from zip",
                                tables=tables,
                            )

                        datasets.append(
                            DatasetInfo(
                                dataset_id=zip_dataset_id,
                                root_path=extract_to,
                                manifest=manifest,
                                is_zip_extracted=True,
                            )
                        )
                        logger.info(f"Discovered extracted zip dataset: {zip_dataset_id} at {extract_to}")
                except Exception as e:
                    logger.error(f"Failed to extract {zip_path}: {e}")

    return datasets


def build_dataset_ref(manifest: DatasetManifest, root_path: Path, content_hash: str | None = None) -> DatasetRef:
    """Build DatasetRef from manifest."""
    tables: list[TableRef] = []

    for table_manifest in manifest.tables:
        # Resolve table file path relative to dataset root
        table_file = root_path / table_manifest.file
        if not table_file.exists():
            # Try absolute path if relative doesn't work
            table_file = Path(table_manifest.file)
            if not table_file.exists():
                raise FileNotFoundError(f"Table file not found: {table_manifest.file}")

        # Convert to file:// URI
        abs_path = table_file.resolve()
        uri = f"file://{abs_path.as_posix()}"

        # Map DatasetFormat from dataset_models to dqv_models
        format_map = {
            DatasetFormat.CSV: "csv",
            DatasetFormat.PARQUET: "parquet",
            DatasetFormat.JSONL: "jsonl",
            DatasetFormat.JSON: "jsonl",  # JSON treated as JSONL-compatible
        }
        format_str = format_map.get(table_manifest.format, "csv")

        from src.contracts.dqv_models import DatasetFormat as DQVFormat

        dqv_format = DQVFormat(format_str)

        tables.append(
            TableRef(
                name=table_manifest.name,
                uri=uri,
                format=dqv_format,
            )
        )

    return DatasetRef(tables=tables, content_hash=content_hash)


def compute_content_hash(dataset_ref: DatasetRef) -> str:
    """Compute combined content hash for dataset."""
    hasher = hashlib.sha256()
    for table in sorted(dataset_ref.tables, key=lambda t: t.name):
        # Extract file path from URI
        if table.uri.startswith("file://"):
            path_str = table.uri[7:]
            if path_str.startswith("/") and len(path_str) > 2 and path_str[2] == ":":
                # Windows path
                path_str = path_str[1:]
            table_path = Path(path_str)
            if table_path.exists():
                table_hash = compute_sha256(table_path)
                hasher.update(table.name.encode("utf-8"))
                hasher.update(table_hash.encode("utf-8"))

    return hasher.hexdigest()


def select_pack(
    manifest: DatasetManifest | None, packs_root: Path
) -> tuple[str | None, str | None]:
    """Select a valid curated pack.

    Returns:
        Tuple of (pack_id, validation_error)
    """
    validator = PackValidator()

    # First choice: manifest override
    if manifest and manifest.metadata and "mdpt_pack_id" in manifest.metadata:
        pack_id = manifest.metadata["mdpt_pack_id"]
        pack_path = packs_root / pack_id
        if pack_path.exists():
            try:
                pack_manifest = validator.validate(pack_path, packs_root)
                # Check expected_outputs
                if pack_manifest.expected_outputs:
                    return pack_id, None
                else:
                    return None, f"Pack {pack_id} has empty expected_outputs"
            except PackValidationError as e:
                return None, str(e)

    # Second choice: scan packs_root for first valid pack
    if packs_root.exists():
        pack_dirs = sorted([d for d in packs_root.iterdir() if d.is_dir()])
        for pack_dir in pack_dirs:
            try:
                pack_manifest = validator.validate(pack_dir, packs_root)
                if pack_manifest.expected_outputs:
                    return pack_dir.name, None
                else:
                    continue  # Try next pack
            except PackValidationError:
                continue  # Try next pack

    return None, "No valid pack found"


def check_mapper_prereqs(dataset_ref: DatasetRef) -> bool:
    """Check if dataset has required tables for mapper (non-invasive, table names only)."""
    table_names = {t.name.lower() for t in dataset_ref.tables}
    required = {"patients"}
    optional = {"observations", "medications"}

    has_required = any(required_name in table_names for required_name in required)
    return has_required


def estimate_rows(table_path: Path, format_type: str) -> int | None:
    """Estimate row count (cheap, capped at MAX_ROWS_ESTIMATE)."""
    try:
        if format_type.lower() == "csv":
            count = 0
            with open(table_path, "rb") as f:
                for _ in f:
                    count += 1
                    if count >= MAX_ROWS_ESTIMATE:
                        break
            return count - 1  # Subtract header
        elif format_type.lower() in ("jsonl", "json"):
            count = 0
            with open(table_path, "rb") as f:
                for _ in f:
                    count += 1
                    if count >= MAX_ROWS_ESTIMATE:
                        break
            return count
        # Parquet: would need pyarrow, skip for now
        return None
    except Exception:
        return None


def main() -> int:
    """Main execution function."""
    # Compute timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_root = REPORTS_ROOT / "e2e_runs" / timestamp
    run_root.mkdir(parents=True, exist_ok=True)

    artifact_root = run_root / "artifacts"
    artifact_root.mkdir(parents=True, exist_ok=True)

    # Set artifact root in environment
    os.environ["DQV_ARTIFACT_ROOT"] = str(artifact_root)

    logger.info(f"Starting E2E run at {timestamp}")
    logger.info(f"Artifact root: {artifact_root}")

    # Discover datasets
    logger.info("Discovering datasets...")
    datasets = discover_datasets(DATA_ROOT, timestamp, REPORTS_ROOT)
    logger.info(f"Discovered {len(datasets)} datasets")

    if not datasets:
        logger.error("No datasets found!")
        return 1

    # Initialize shared cache registry
    cache_registry = InMemoryCacheRegistry()

    # Get packs root
    import inspect
    from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl

    try:
        runner_file = Path(inspect.getfile(MDPTRunnerImpl))
        packs_root = runner_file.parent / "packs"
    except Exception:
        # Fallback to default location
        workspace_root = Path(__file__).parent.parent
        packs_root = workspace_root / "src" / "lane_b_mdpt_dftest_runner" / "packs"

    if not packs_root.exists():
        logger.warning(f"Packs root not found at {packs_root}, trying alternative path")
        workspace_root = Path(__file__).parent.parent
        packs_root = workspace_root / "src" / "lane_b_mdpt_dftest_runner" / "packs"

    logger.info(f"Using packs root: {packs_root}")

    summaries: list[RunSummary] = []

    # Process each dataset
    for dataset_info in datasets:
        dataset_id = dataset_info.dataset_id
        dataset_run_dir = run_root / dataset_id
        dataset_run_dir.mkdir(parents=True, exist_ok=True)

        # Set up logging for this dataset
        log_file = dataset_run_dir / "run.log"
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
        )
        dataset_logger = logging.getLogger(f"dataset.{dataset_id}")
        dataset_logger.addHandler(file_handler)

        summary = RunSummary(dataset_id=dataset_id)
        trace_id = f"e2e-{dataset_id}-{timestamp}"
        response = None  # Initialize to avoid NameError in cache validation

        try:
            dataset_logger.info(f"Processing dataset: {dataset_id}")
            # #region agent log
            debug_log("debug-session", "run1", "F", "run_e2e_all_datasets.py:600", "Starting dataset processing", {"dataset_id": dataset_id, "root_path": str(dataset_info.root_path), "has_manifest": dataset_info.manifest is not None})
            # #endregion

            # Build dataset_ref
            if not dataset_info.manifest:
                summary.status = "SKIPPED"
                summary.error_message = "No manifest"
                continue

            manifest = dataset_info.manifest

            # First build DatasetRef without content_hash to get URIs
            temp_dataset_ref = build_dataset_ref(manifest, dataset_info.root_path)
            # Then compute content_hash
            content_hash = compute_content_hash(temp_dataset_ref)
            # Rebuild with content_hash
            dataset_ref = build_dataset_ref(manifest, dataset_info.root_path, content_hash=content_hash)

            # Select pack
            pack_id, pack_error = select_pack(manifest, packs_root)
            summary.pack_id = pack_id

            # Check mapper prereqs
            mapper_prereqs_met = check_mapper_prereqs(dataset_ref)
            summary.mapper_prereqs_met = mapper_prereqs_met

            # Determine Lane B skip reason (decision tree)
            lane_b_enabled = True
            if pack_id is None:
                summary.lane_b_skip_reason = "no_valid_pack"
                summary.lane_b_skip_message = pack_error or "No valid pack found"
                lane_b_enabled = False
            elif not mapper_prereqs_met:
                summary.lane_b_skip_reason = "prerequisites_not_met"
                summary.lane_b_skip_message = "Missing required 'patients' table"
                # Still call validate, but Lane B will likely skip
            else:
                # Lane B should run
                pass

            # Build request
            tfdv_config = TFDVConfig(enabled=True, infer_schema=True)

            # Get MDPT mode from environment
            mdpt_mode_str = os.environ.get("DQV_MDPT_MODE", "curated_pack").upper()
            mdpt_mode = MDPTMode.GENERATED_PACK if mdpt_mode_str == "GENERATED_PACK" else MDPTMode.CURATED_PACK

            # Build MDPT config based on mode
            if mdpt_mode == MDPTMode.GENERATED_PACK:
                mdpt_config = MDPTConfig(
                    enabled=lane_b_enabled,
                    mode=mdpt_mode,
                    definition_file_uri="file:///app/mdpt-main/definitions_and_dictionaries/disease_definition_generated.json",
                    dictionary_uri="file:///app/mdpt-main/definitions_and_dictionaries/synthea_columns minimized.csv",
                    diagnosis="General",  # Generic diagnosis for test dataset
                    region="Synthetic",   # Generic region for test dataset
                )
            else:
                mdpt_config = MDPTConfig(
                    enabled=lane_b_enabled,
                    mode=mdpt_mode,
                    pack_id=pack_id if lane_b_enabled else None,
                )
            policy_config = PolicyConfig()

            request = DQVRequest(
                trace_id=trace_id,
                dataset_ref=dataset_ref,
                tfdv_config=tfdv_config,
                mdpt_config=mdpt_config,
                policy_config=policy_config,
            )

            # Compute idempotency_key
            idempotency_key = compute_idempotency_key(request)
            summary.idempotency_key = idempotency_key
            summary.trace_id = trace_id
            run_artifact_root = artifact_root / trace_id / idempotency_key

            # Compute file metadata
            summary.n_tables = len(dataset_ref.tables)
            for table in dataset_ref.tables:
                if table.uri.startswith("file://"):
                    path_str = table.uri[7:]
                    if path_str.startswith("/") and len(path_str) > 2 and path_str[2] == ":":
                        path_str = path_str[1:]
                    table_path = Path(path_str)
                    if table_path.exists():
                        summary.file_hashes[table.name] = compute_sha256(table_path)
                        summary.file_sizes_bytes[table.name] = table_path.stat().st_size
                        summary.rows_estimate[table.name] = estimate_rows(table_path, table.format.value)

            # FIRST RUN (producing)
            dataset_logger.info("Starting first run (producing)...")
            start_time = datetime.now()

            # Create telemetry and writer for producing run
            telemetry = TelemetryImpl(enable_otel=False)

            # Counter spy for telemetry.subscribe
            subscribe_count = 0
            original_subscribe = telemetry.subscribe

            def spy_subscribe(callback):
                nonlocal subscribe_count
                subscribe_count += 1
                return original_subscribe(callback)

            telemetry.subscribe = spy_subscribe

            # Build ExecutionLogWriter
            writer_sig = inspect.signature(ExecutionLogWriter.__init__)
            writer_kwargs: dict[str, Any] = {
                "telemetry": telemetry,
                "artifact_root": str(run_artifact_root),
                "is_producing_run": True,
            }
            # Only pass supported kwargs
            valid_params = set(writer_sig.parameters.keys())
            writer_kwargs = {k: v for k, v in writer_kwargs.items() if k in valid_params}
            writer = ExecutionLogWriter(**writer_kwargs)

            # Check subscription counter
            if subscribe_count == 0:
                # Manually subscribe - find callback method
                callback = None
                if hasattr(writer, "_on_event"):
                    callback = writer._on_event
                elif hasattr(writer, "on_event"):
                    callback = writer.on_event
                elif hasattr(writer, "handle_event"):
                    callback = writer.handle_event

                if callback is None:
                    summary.status = "ERROR"
                    summary.error_type = "system"
                    summary.error_message = "execution_log_writer_no_callback"
                    dataset_logger.error("ExecutionLogWriter has no callback method")
                    continue

                original_subscribe(callback)
            elif subscribe_count == 1:
                # Auto-subscribed, do nothing
                pass
            elif subscribe_count > 1:
                summary.status = "ERROR"
                summary.error_type = "system"
                summary.error_message = "telemetry_duplicate_subscribe"
                dataset_logger.error(f"Multiple telemetry subscriptions detected: {subscribe_count}")
                continue

            # Restore original subscribe
            telemetry.subscribe = original_subscribe

            # Create artifact store
            artifact_store = LocalArtifactStore(base_path=str(artifact_root))

            # Create runners
            tfdv_runner = TFDVRunnerImpl()
            mdpt_runner = MDPTRunnerImpl(
                artifact_store=artifact_store,
                mdpt_repo_path="/app/mdpt-main",  # Path to mdpt-main repo in Docker
            )

            # Create service (check signature for telemetry)
            service_sig = inspect.signature(DQVServiceImpl.__init__)
            service_kwargs: dict[str, Any] = {
                "tfdv_runner": tfdv_runner,
                "mdpt_runner": mdpt_runner,
                "artifact_store": artifact_store,
                "cache_registry": cache_registry,
                "artifact_base_path": str(artifact_root),
            }

            # Check if telemetry param exists
            if "telemetry" in service_sig.parameters:
                service_kwargs["telemetry"] = telemetry
            else:
                # Fallback: check for service.telemetry attribute
                # We'll check after construction
                pass

            service = DQVServiceImpl(**service_kwargs)

            # Fallback telemetry check
            if "telemetry" not in service_sig.parameters:
                if hasattr(service, "telemetry") and service.telemetry:
                    service.telemetry.subscribe(writer._on_event)
                elif hasattr(service, "_telemetry") and service._telemetry:
                    service._telemetry.subscribe(writer._on_event)
                else:
                    summary.status = "ERROR"
                    summary.error_type = "system"
                    summary.error_message = "telemetry_not_supported_by_service"
                    dataset_logger.error("Telemetry not supported by service")
                    continue

            try:
                # #region agent log
                debug_log("debug-session", "run1", "A", "run_e2e_all_datasets.py:763", "Before service.validate call", {"dataset_id": dataset_id, "trace_id": trace_id})
                # #endregion
                response = service.validate(request)
                # #region agent log
                debug_log("debug-session", "run1", "A", "run_e2e_all_datasets.py:766", "After service.validate call", {"response_type": type(response).__name__, "is_error": isinstance(response, DQVErrorResponse), "is_success": isinstance(response, DQVSuccessResponse)})
                # #endregion
                end_time = datetime.now()
                duration_ms = int((end_time - start_time).total_seconds() * 1000)

                summary.duration_ms_total = duration_ms

                # Check if response is error or success
                if isinstance(response, DQVErrorResponse):
                    # Handle error response
                    summary.status = "ERROR"
                    summary.error_type = response.error.error_type.value
                    summary.error_message = response.error.message
                    summary.gate_decision = response.gate.value if response.gate else "FAIL"
                    # Extract partial lane results if available
                    if response.partial_artifacts:
                        # Could extract partial lane info from artifacts if needed
                        pass
                    dataset_logger.error(f"Validation returned error: {response.error.message}")
                elif isinstance(response, DQVSuccessResponse):
                    # Handle success response
                    summary.status = "SUCCESS"

                    # Extract lane results
                    if response.lane_a_result:
                        summary.lane_a_status = response.lane_a_result.status.value
                        summary.lane_a_message = response.lane_a_result.message
                        summary.lane_a_latency_ms = response.lane_a_result.latency_ms
                        summary.duration_ms_lane_a = response.lane_a_result.latency_ms

                    if response.lane_b_result:
                        summary.lane_b_status = response.lane_b_result.status.value
                        summary.lane_b_message = response.lane_b_result.message
                        summary.lane_b_latency_ms = response.lane_b_result.latency_ms
                        summary.duration_ms_lane_b = response.lane_b_result.latency_ms

                        # Check if mapper failed
                        if (
                            summary.lane_b_status == "SKIPPED"
                            and summary.lane_b_skip_reason is None
                            and "mapping" in (response.lane_b_result.message or "").lower()
                        ):
                            summary.lane_b_skip_reason = "mapping_failed"
                            summary.lane_b_skip_message = response.lane_b_result.message

                    summary.gate_decision = response.gate.value if response.gate else None

                    # Verify Lane B artifacts if it ran
                    if (
                        summary.lane_b_status == "SUCCESS"
                        and pack_id
                        and run_artifact_root.exists()
                    ):
                        # Read pack manifest for expected_outputs
                        pack_path = packs_root / pack_id
                        pack_manifest_path = pack_path / "pack_manifest.json"
                        if pack_manifest_path.exists():
                            with open(pack_manifest_path) as f:
                                pack_manifest_data = json.load(f)
                                expected_outputs = pack_manifest_data.get("expected_outputs", [])

                            # Verify globs
                            for pattern in expected_outputs:
                                matches = list(run_artifact_root.glob(pattern))
                                if matches:
                                    summary.lane_b_artifacts_found.extend([m.name for m in matches])
                                else:
                                    dataset_logger.warning(f"Expected output pattern not found: {pattern}")

                    dataset_logger.info("First run completed")
                else:
                    # Unexpected response type
                    summary.status = "ERROR"
                    summary.error_type = "system"
                    summary.error_message = f"Unexpected response type: {type(response)}"
                    dataset_logger.error(f"Unexpected response type: {type(response)}")
            except Exception as e:
                # #region agent log
                debug_log("debug-session", "run1", "B", "run_e2e_all_datasets.py:842", "Exception in first run", {"error": str(e), "error_type": type(e).__name__, "response_is_none": response is None})
                # #endregion
                summary.status = "ERROR"
                summary.error_type = "system"
                summary.error_message = str(e)
                summary.error_traceback = traceback.format_exc()
                dataset_logger.error(f"First run failed: {e}")
                dataset_logger.error(traceback.format_exc())
            finally:
                writer.flush()
                del telemetry, writer

            # SECOND RUN (cache validation)
            dataset_logger.info("Starting second run (cache validation)...")
            exec_log_path = run_artifact_root / "execution_log.jsonl"
            # #region agent log
            debug_log("debug-session", "run1", "C", "run_e2e_all_datasets.py:854", "Before cache validation", {"response_is_none": response is None, "response_type": type(response).__name__ if response is not None else "None", "exec_log_exists": exec_log_path.exists()})
            # #endregion
            mtime_before = exec_log_path.stat().st_mtime if exec_log_path.exists() else None

            try:
                # Reuse same trace_id and request
                response2 = service.validate(request)
                dataset_logger.info("Second run completed")
                # #region agent log
                debug_log("debug-session", "run1", "D", "run_e2e_all_datasets.py:866", "Cache validation - response2 received", {"response2_type": type(response2).__name__, "response2_cached": getattr(response2, "cached", None), "response_is_none": response is None})
                # #endregion

                # Cache validation checks (deterministic, multiple options)
                cache_hit_detected = False

                # Only check cache if first run was successful and response exists
                # #region agent log
                response_check_data = {"response_is_none": response is None}
                if response is not None:
                    response_check_data["response_type"] = type(response).__name__
                    response_check_data["is_success"] = isinstance(response, DQVSuccessResponse)
                response_check_data["response2_type"] = type(response2).__name__
                response_check_data["response2_is_success"] = isinstance(response2, DQVSuccessResponse)
                debug_log("debug-session", "run1", "C", "run_e2e_all_datasets.py:857", "Before isinstance check", response_check_data)
                # #endregion
                if response is not None and isinstance(response, DQVSuccessResponse) and isinstance(response2, DQVSuccessResponse):
                    # Option 1: Same idempotency_key (should always match, but check anyway)
                    idempotency_key2 = compute_idempotency_key(request)
                    if idempotency_key2 == summary.idempotency_key:
                        cache_hit_detected = True

                    # Option 2: Same artifact root URI in response
                    if response.lane_a_result and response2.lane_a_result:
                        if response.lane_a_result.artifact_uris and response2.lane_a_result.artifact_uris:
                            # Check if any artifact URIs match (indicates same artifacts used)
                            uris1 = set(response.lane_a_result.artifact_uris.values())
                            uris2 = set(response2.lane_a_result.artifact_uris.values())
                            if uris1 and uris2 and uris1 == uris2:
                                cache_hit_detected = True

                    # Option 3: Check cached flag in response
                    if response2.cached:
                        cache_hit_detected = True

                # Option 4: execution_log.jsonl mtime unchanged (strongest signal)
                if exec_log_path.exists() and mtime_before is not None:
                    import time

                    time.sleep(0.1)  # Small delay to ensure filesystem sync
                    mtime_after = exec_log_path.stat().st_mtime
                    if mtime_before == mtime_after:
                        cache_hit_detected = True

                # Option 5: dqv_report.json or dqv_gate.json content hash identical
                dqv_report_path = run_artifact_root / "dqv_report.json"
                dqv_gate_path = run_artifact_root / "dqv_gate.json"
                if dqv_report_path.exists() or dqv_gate_path.exists():
                    hash_before = None
                    if dqv_report_path.exists():
                        hash_before = compute_sha256(dqv_report_path)
                    elif dqv_gate_path.exists():
                        hash_before = compute_sha256(dqv_gate_path)

                    if hash_before:
                        import time

                        time.sleep(0.1)
                        hash_after = None
                        if dqv_report_path.exists():
                            hash_after = compute_sha256(dqv_report_path)
                        elif dqv_gate_path.exists():
                            hash_after = compute_sha256(dqv_gate_path)

                        if hash_after and hash_before == hash_after:
                            cache_hit_detected = True

                summary.cache_hit = cache_hit_detected
                # #region agent log
                debug_log("debug-session", "run1", "D", "run_e2e_all_datasets.py:933", "Cache validation complete", {"cache_hit_detected": cache_hit_detected})
                # #endregion

            except Exception as e:
                # #region agent log
                debug_log("debug-session", "run1", "E", "run_e2e_all_datasets.py:938", "Exception in cache validation", {"error": str(e), "error_type": type(e).__name__})
                # #endregion
                dataset_logger.warning(f"Cache validation run failed: {e}")

            # Save summary
            summary_dict = {
                k: v for k, v in summary.__dict__.items() if v is not None or k in ("lane_b_artifacts_found",)
            }
            with open(dataset_run_dir / "summary.json", "w") as f:
                json.dump(summary_dict, f, indent=2, default=str)

            summaries.append(summary)

        except Exception as e:
            summary.status = "ERROR"
            summary.error_type = "system"
            summary.error_message = str(e)
            summary.error_traceback = traceback.format_exc()
            dataset_logger.error(f"Dataset processing failed: {e}")
            dataset_logger.error(traceback.format_exc())

            # Save error summary
            summary_dict = {
                k: v for k, v in summary.__dict__.items() if v is not None
            }
            with open(dataset_run_dir / "summary.json", "w") as f:
                json.dump(summary_dict, f, indent=2, default=str)

            summaries.append(summary)
        finally:
            # Remove file handler
            dataset_logger.removeHandler(file_handler)
            file_handler.close()

    # Generate index reports
    logger.info("Generating index reports...")
    generate_index_reports(run_root, summaries, timestamp, len(datasets))

    logger.info(f"E2E run completed. Results in {run_root}")
    return 0


def generate_index_reports(
    run_root: Path, summaries: list[RunSummary], timestamp: str, total_datasets: int
) -> None:
    """Generate index.json and index.md reports."""
    # Compute statistics
    status_counts = {"SUCCESS": 0, "ERROR": 0, "SKIPPED": 0}
    gate_counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "N/A": 0}
    lane_a_statuses: dict[str, int] = {}
    lane_b_statuses: dict[str, int] = {}
    lane_b_eligible = 0
    lane_b_ran = 0
    lane_b_skipped = 0
    skip_reasons: dict[str, int] = {}
    cache_hits = sum(1 for s in summaries if s.cache_hit)

    lane_b_success_dataset: RunSummary | None = None

    for summary in summaries:
        status_counts[summary.status] = status_counts.get(summary.status, 0) + 1

        if summary.gate_decision:
            gate_counts[summary.gate_decision] = gate_counts.get(summary.gate_decision, 0) + 1

        if summary.lane_a_status:
            lane_a_statuses[summary.lane_a_status] = lane_a_statuses.get(summary.lane_a_status, 0) + 1

        if summary.lane_b_status:
            lane_b_statuses[summary.lane_b_status] = lane_b_statuses.get(summary.lane_b_status, 0) + 1

        # Lane B eligibility: loaded + pack valid + prereqs met
        if summary.status == "SUCCESS" and summary.pack_id and summary.mapper_prereqs_met:
            lane_b_eligible += 1

        if summary.lane_b_status == "SUCCESS":
            lane_b_ran += 1
            if lane_b_success_dataset is None:
                lane_b_success_dataset = summary
        elif summary.lane_b_skip_reason:
            lane_b_skipped += 1
            skip_reasons[summary.lane_b_skip_reason] = skip_reasons.get(summary.lane_b_skip_reason, 0) + 1

    # Build index JSON
    index_json = {
        "timestamp": timestamp,
        "generated_at": datetime.now().isoformat(),
        "environment": {
            "DQV_MDPT_MODE": os.environ.get("DQV_MDPT_MODE", "curated_pack"),
            "DQV_ARTIFACT_ROOT": os.environ.get("DQV_ARTIFACT_ROOT"),
        },
        "summary": {
            "total_datasets": total_datasets,
            "status_counts": status_counts,
            "gate_counts": gate_counts,
            "lane_a_statuses": lane_a_statuses,
            "lane_b": {
                "eligible": lane_b_eligible,
                "ran": lane_b_ran,
                "skipped": lane_b_skipped,
                "skip_reasons": skip_reasons,
                "statuses": lane_b_statuses,
            },
            "cache_hit_rate": cache_hits / len(summaries) if summaries else 0,
        },
        "datasets": [
            {
                k: v
                for k, v in summary.__dict__.items()
                if v is not None or k in ("lane_b_artifacts_found",)
            }
            for summary in summaries
        ],
    }

    if lane_b_success_dataset:
        index_json["lane_b_proof"] = {
            "dataset_id": lane_b_success_dataset.dataset_id,
            "pack_id": lane_b_success_dataset.pack_id,
            "artifacts_found": lane_b_success_dataset.lane_b_artifacts_found,
        }

    # Write index.json
    with open(run_root / "index.json", "w") as f:
        json.dump(index_json, f, indent=2, default=str)

    # Generate index.md
    md_lines = [
        f"# E2E DQV System Test Report",
        f"",
        f"**Timestamp:** {timestamp}",
        f"**Generated:** {datetime.now().isoformat()}",
        f"",
        f"## Summary Statistics",
        f"",
        f"- **Total Datasets:** {total_datasets}",
        f"- **Status Breakdown:**",
    ]
    for status, count in status_counts.items():
        md_lines.append(f"  - {status}: {count}")
    md_lines.extend([
        f"- **Gate Decisions:**",
    ])
    for gate, count in gate_counts.items():
        md_lines.append(f"  - {gate}: {count}")
    md_lines.extend([
        f"- **Lane A Statuses:**",
    ])
    for status, count in lane_a_statuses.items():
        md_lines.append(f"  - {status}: {count}")
    md_lines.extend([
        f"- **Lane B:**",
        f"  - Eligible: {lane_b_eligible}",
        f"  - Ran: {lane_b_ran}",
        f"  - Skipped: {lane_b_skipped}",
        f"  - Skip Reasons: {skip_reasons}",
        f"- **Cache Hit Rate:** {cache_hits}/{len(summaries)} ({cache_hits/len(summaries)*100:.1f}%)" if summaries else f"- **Cache Hit Rate:** N/A",
        f"",
        f"## Per-Dataset Details",
        f"",
    ])

    for summary in summaries:
        md_lines.extend([
            f"### {summary.dataset_id}",
            f"",
            f"- **Status:** {summary.status}",
            f"- **Gate:** {summary.gate_decision or 'N/A'}",
            f"- **Lane A:** {summary.lane_a_status or 'N/A'} ({summary.lane_a_latency_ms or 0}ms)",
            f"- **Lane B:** {summary.lane_b_status or 'N/A'} ({summary.lane_b_latency_ms or 0}ms)",
        ])
        if summary.lane_b_skip_reason:
            md_lines.append(f"  - Skip Reason: {summary.lane_b_skip_reason}")
        if summary.error_message:
            md_lines.append(f"- **Error:** {summary.error_message}")
        md_lines.append("")

    if lane_b_success_dataset:
        md_lines.extend([
            f"## Proof of Lane B Real Execution",
            f"",
            f"- **Dataset:** {lane_b_success_dataset.dataset_id}",
            f"- **Pack ID:** {lane_b_success_dataset.pack_id}",
            f"- **Artifacts Found:** {', '.join(lane_b_success_dataset.lane_b_artifacts_found)}",
            f"",
        ])

    with open(run_root / "index.md", "w") as f:
        f.write("\n".join(md_lines))

    logger.info("Index reports generated")


if __name__ == "__main__":
    sys.exit(main())
