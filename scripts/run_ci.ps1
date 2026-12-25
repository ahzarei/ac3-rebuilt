# Local CI Verification Runner
$ErrorActionPreference = "Stop"

Write-Host "=== 1. Core Unit, Property, CCT, Plotting & CLI Tests ==="
python -m pytest tests/test_units.py tests/test_io.py tests/test_validation.py tests/test_heat_transfer.py tests/test_metallurgy.py tests/test_hardness.py tests/test_ansys_and_xls.py tests/test_tools.py tests/test_verification.py tests/test_cct_diagram.py tests/test_plotting.py tests/test_cli.py tests/test_properties.py -q

Write-Host "=== 2. Golden Manifest Integrity + 3-Tier Scorecard ==="
python -m pytest tests/test_golden_suite.py -k "manifest or invariants" -q
python tools/scorecard.py

Write-Host "=== 3. Runnable Examples Smoke Test ==="
Get-ChildItem examples/*.py | ForEach-Object {
    Write-Host "Running $($_.Name)..."
    python $_.FullName
}
Write-Host "=== CI COMPLETE ==="
