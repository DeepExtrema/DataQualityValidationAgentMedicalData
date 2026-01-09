# E2E DQV System Test - Docker-Only Execution Guide

## Overview

The E2E test script (`run_e2e_all_datasets.py`) validates all datasets in `/app/data` using both Lane A (TFDV) and Lane B (MDPT curated_pack), generates comprehensive reports, and validates caching/idempotency.

**⚠️ IMPORTANT: This script MUST be run inside Docker. It will fail fast if run outside Docker.**

## Prerequisites

1. **Docker Desktop running** (on Windows/Mac) or Docker Engine (on Linux)
2. **Docker image built**: `docker build -t dqv:dev .`
3. **Data directory**: Place datasets under `data/` folder (will be mounted to `/app/data` in container)
4. **Reports directory**: Will be created at `reports/` (mounted to `/app/reports` in container)

## Quick Start

### 1. Build Docker Image

```bash
docker build -t dqv:dev .
```

### 2. Verify TFDV Installation

```bash
docker run --rm dqv:dev python -c "import tensorflow_data_validation as tfdv; print('TFDV', tfdv.__version__)"
```

**Expected output:** `TFDV 1.x.x` (version number)

**If this fails:**
- Check Python version compatibility (may need to change Dockerfile to `python:3.10-slim`)
- On Apple Silicon: try `docker build --platform linux/amd64 -t dqv:dev .`

### 3. Generate Synthea Test Dataset (Optional)

To test Lane B with a compatible dataset:

```bash
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  dqv:dev python scripts/generate_synthea_sample.py
```

This creates `data/synthea_example/` with:
- `patients.csv` (required for Lane B)
- `observations.csv` (optional)
- `medications.csv` (optional)

### 4. Run E2E Test

**Linux/Mac (bash):**
```bash
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  -v "$(pwd)/reports:/app/reports" \
  -e DQV_MDPT_MODE=curated_pack \
  dqv:dev python scripts/run_e2e_all_datasets.py
```

**Windows PowerShell:**
```powershell
docker run --rm `
  -v "${PWD}/data:/app/data" `
  -v "${PWD}/reports:/app/reports" `
  -e DQV_MDPT_MODE=curated_pack `
  dqv:dev python scripts/run_e2e_all_datasets.py
```

### 5. Verify Results

Check the generated reports:

```bash
# View latest run report
cat reports/e2e_runs/$(ls -t reports/e2e_runs/ | head -1)/index.md

# Or in PowerShell:
Get-Content (Get-ChildItem reports\e2e_runs | Sort-Object LastWriteTime -Descending | Select-Object -First 1)\index.md
```

## Automated Verification

Run the verification script (Linux/Mac only, requires bash):

```bash
chmod +x scripts/verify_docker_setup.sh
./scripts/verify_docker_setup.sh
```

This script:
- Builds the Docker image
- Tests TFDV import
- Verifies telemetry wiring
- Generates Synthea dataset
- Runs full E2E test
- Validates all outputs

## Expected Outputs

After running, you should see:

```
reports/e2e_runs/<timestamp>/
├── index.json              # JSON summary with statistics
├── index.md                # Human-readable report
├── artifacts/              # DQV validation artifacts
│   └── <trace_id>/
│       └── <idempotency_key>/
│           ├── dqv_gate.json
│           ├── execution_log.jsonl
│           └── tfdv_*.pbtxt (if Lane A succeeds)
└── <dataset_id>/          # Per-dataset folder
    ├── summary.json        # Dataset-specific summary
    └── run.log             # Execution logs
```

## Success Criteria

✅ **Go criteria (all must pass):**
1. TFDV imports successfully in Docker
2. Script exits immediately with clear message when run outside Docker
3. E2E script runs in Docker and produces:
   - `index.json` and `index.md`
   - Per-dataset `summary.json` and `run.log`
   - Artifacts folder with `execution_log.jsonl`
   - Cache validation shows hit on second run
4. Lane A (TFDV) executes and produces statistics/schema artifacts (not ERROR)
5. Lane B runs on Synthea dataset (with `patients` table) or skips with explicit reason

## Troubleshooting

### "ERROR: This script must be run inside Docker"
- **Cause:** Script detected non-Docker environment
- **Solution:** Run using the Docker commands above

### "TFDV not available: No module named 'tensorflow_data_validation'"
- **Cause:** TFDV not installed in Docker image
- **Solution:** 
  - Rebuild image: `docker build -t dqv:dev .`
  - If still fails, try Python 3.10: Change Dockerfile base to `python:3.10-slim`

### "No datasets found!"
- **Cause:** No datasets in `data/` folder
- **Solution:** Add CSV/Parquet/JSONL files to `data/` or generate Synthea dataset

### Lane B always skipped
- **Cause:** Dataset missing `patients` table or no valid pack found
- **Solution:** Use Synthea dataset (`scripts/generate_synthea_sample.py`) or ensure dataset has required tables

## Dataset Format Requirements

### For Lane B to Run

**Required:**
- `patients.csv` table with columns:
  - `Id` or `PATIENT_ID` (patient identifier)
  - `GENDER` (gender)
  - `BIRTHDATE` (birth date)
  - `RACE` (optional but recommended)
  - `ETHNICITY` (optional but recommended)

**Optional (improves testing):**
- `observations.csv` with `PATIENT`, `DATE`, `CODE`, `VALUE` columns
- `medications.csv` with `PATIENT`, `START`, `CODE` columns

### Supported Formats

- CSV (`.csv`)
- Parquet (`.parquet`)
- JSONL (`.jsonl` - newline-delimited JSON)
- JSON (`.json` - only if JSONL-compatible)

### Dataset Discovery

- **Manifest-based:** Place `dataset.yaml` in folder (see `src/contracts/dataset_models.py` for schema)
- **Auto-discovery:** Script automatically detects CSV/Parquet/JSONL files in folders
- **Zip archives:** `.zip` files are automatically extracted to `reports/e2e_runs/<timestamp>/extracted/`

## Environment Variables

- `DQV_MDPT_MODE=curated_pack` (default) - Use curated packs from `src/lane_b_mdpt_dftest_runner/packs/`
- `DQV_ARTIFACT_ROOT` - Base path for artifacts (default: `/app/reports/e2e_runs/<timestamp>/artifacts`)
- `DQV_DOCKER=1` - Set automatically in Dockerfile (used for Docker detection)

## Cache Validation

The script runs each dataset **twice** to verify idempotency:
- First run: Produces artifacts and execution log
- Second run: Should hit cache (identical artifacts, execution_log.jsonl mtime unchanged)

Cache hit is detected via:
1. Same `idempotency_key`
2. Same artifact URIs in response
3. `response2.cached` flag (if available)
4. `execution_log.jsonl` mtime unchanged
5. `dqv_report.json` or `dqv_gate.json` content hash identical

## See Also

- `README.md` - General DQV agent documentation
- `scripts/run_e2e_all_datasets.py` - E2E script source code
- `src/contracts/dataset_models.py` - Dataset manifest schema
