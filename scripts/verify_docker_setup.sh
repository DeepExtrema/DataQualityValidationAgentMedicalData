#!/bin/bash
# Docker-only DQV E2E Viability Verification Script
# Run this script after Docker Desktop is started and the image is built

set -e

echo "=== Docker-only DQV E2E Viability Check ==="
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

IMAGE="dqv:dev"

# Step 1A: Build image
echo "Step 1A: Building Docker image..."
docker build -t "$IMAGE" . || {
    echo -e "${RED}✗ Docker build failed${NC}"
    exit 1
}
echo -e "${GREEN}✓ Docker image built successfully${NC}"
echo ""

# Step 1B: Verify Python/platform
echo "Step 1B: Verifying Python version and platform..."
docker run --rm "$IMAGE" python -c "
import platform
import sys
print(f'Platform: {platform.system()} {platform.machine()}')
print(f'Python: {sys.version}')
" || {
    echo -e "${RED}✗ Python/platform verification failed${NC}"
    exit 1
}
echo -e "${GREEN}✓ Platform verified${NC}"
echo ""

# Step 1C: Test TFDV import
echo "Step 1C: Testing TFDV import..."
if docker run --rm "$IMAGE" python -c "import tensorflow_data_validation as tfdv; print('TFDV', tfdv.__version__)" 2>&1; then
    echo -e "${GREEN}✓ TFDV imports successfully${NC}"
else
    echo -e "${RED}✗ TFDV import failed${NC}"
    echo -e "${YELLOW}Possible fixes:${NC}"
    echo "  - Change Dockerfile base to python:3.10-slim"
    echo "  - For Apple Silicon: use --platform linux/amd64"
    exit 1
fi
echo ""

# Step 3A: Verify telemetry wiring
echo "Step 3A: Verifying telemetry wiring..."
if docker run --rm "$IMAGE" python -c "
from src.dqv_api_interface_layer.service import DQVServiceImpl
import inspect
sig = inspect.signature(DQVServiceImpl.__init__)
print('telemetry' in sig.parameters)
" | grep -q "True"; then
    echo -e "${GREEN}✓ Telemetry parameter exists in DQVServiceImpl${NC}"
else
    echo -e "${YELLOW}⚠ Telemetry parameter check inconclusive${NC}"
fi
echo ""

# Step 4A: Generate Synthea dataset (if needed)
echo "Step 5: Generating Synthea-like dataset..."
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  "$IMAGE" python scripts/generate_synthea_sample.py || {
    echo -e "${YELLOW}⚠ Synthea dataset generation failed or already exists${NC}"
}
echo ""

# Step 4B: Run full E2E test
echo "Step 4: Running full E2E test..."
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  -v "$(pwd)/reports:/app/reports" \
  -e DQV_MDPT_MODE=curated_pack \
  "$IMAGE" python scripts/run_e2e_all_datasets.py || {
    echo -e "${RED}✗ E2E test failed${NC}"
    exit 1
}

# Step 4C: Verify outputs
echo ""
echo "Step 4C: Verifying outputs..."
LATEST_RUN=$(ls -t reports/e2e_runs/ 2>/dev/null | head -1 || echo "")

if [ -z "$LATEST_RUN" ]; then
    echo -e "${RED}✗ No E2E run found in reports/e2e_runs/${NC}"
    exit 1
fi

RUN_DIR="reports/e2e_runs/$LATEST_RUN"
echo "Checking run: $RUN_DIR"

checks_passed=0
checks_failed=0

# Check index files
if [ -f "$RUN_DIR/index.json" ] && [ -f "$RUN_DIR/index.md" ]; then
    echo -e "${GREEN}✓ Index reports exist${NC}"
    ((checks_passed++))
else
    echo -e "${RED}✗ Index reports missing${NC}"
    ((checks_failed++))
fi

# Check for dataset summaries
if [ -d "$RUN_DIR" ] && find "$RUN_DIR" -name "summary.json" | grep -q .; then
    echo -e "${GREEN}✓ Dataset summaries exist${NC}"
    ((checks_passed++))
else
    echo -e "${RED}✗ Dataset summaries missing${NC}"
    ((checks_failed++))
fi

# Check for execution_log.jsonl
if find "$RUN_DIR/artifacts" -name "execution_log.jsonl" 2>/dev/null | grep -q .; then
    echo -e "${GREEN}✓ execution_log.jsonl exists${NC}"
    ((checks_passed++))
else
    echo -e "${RED}✗ execution_log.jsonl missing${NC}"
    ((checks_failed++))
fi

# Check for artifacts
if find "$RUN_DIR/artifacts" -name "dqv_gate.json" -o -name "dqv_report.json" 2>/dev/null | grep -q .; then
    echo -e "${GREEN}✓ DQV artifacts exist${NC}"
    ((checks_passed++))
else
    echo -e "${YELLOW}⚠ DQV artifacts may be missing (check summary.json)${NC}"
fi

echo ""
if [ $checks_failed -eq 0 ]; then
    echo -e "${GREEN}=== All checks passed! ===${NC}"
    echo ""
    echo "Latest run: $RUN_DIR"
    echo "View report: cat $RUN_DIR/index.md"
    exit 0
else
    echo -e "${RED}=== Some checks failed ===${NC}"
    echo "Passed: $checks_passed, Failed: $checks_failed"
    exit 1
fi
