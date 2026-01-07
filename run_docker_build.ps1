# PowerShell script to build Docker image with clean cache
Write-Host "Step 1: Pruning Docker build cache..." -ForegroundColor Yellow
docker builder prune -af

Write-Host "`nStep 2: Building Docker image with --no-cache..." -ForegroundColor Yellow
docker build --no-cache -t dqv:dev .

Write-Host "`nStep 3: If build succeeded, run tests..." -ForegroundColor Yellow
if ($LASTEXITCODE -eq 0) {
    docker run --rm dqv:dev pytest -q --cov=src --cov-report=json --cov-report=term-missing --cov-fail-under=90
    
    Write-Host "`nStep 4: Running tier script..." -ForegroundColor Yellow
    docker run --rm dqv:dev python scripts/check_coverage_tiers.py
} else {
    Write-Host "Build failed! Check output above." -ForegroundColor Red
}

