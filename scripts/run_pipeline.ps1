<#
 End-to-end AtmoSync run: reset -> simulate -> Kafka -> Snowflake -> dbt -> verify -> alerts.
 Usage:  .\scripts\run_pipeline.ps1                      (normal day, fault multiplier 1.5)
         .\scripts\run_pipeline.ps1 -FaultMultiplier 3   (incident scenario)
 Requires: Docker Desktop running, .env filled in, .venv and .venv-dbt created.
 WARNING: wipes the synthetic demo data (raw telemetry and alert tables) first.
#>
param(
    [int]$Containers = 10,
    [int]$Ticks = 60,
    [double]$FaultMultiplier = 1.5,
    [int]$Seed = 7
)

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

$py     = Join-Path $root ".venv\Scripts\python.exe"
$dbtpy  = Join-Path $root ".venv-dbt\Scripts\python.exe"
$dbtdir = Join-Path $root "dbt\atmosync_dbt"

foreach ($p in @($py, $dbtpy)) {
    if (-not (Test-Path $p)) { throw "Missing $p - create the virtual environments first" }
}

function Run-Step([string]$Name, [scriptblock]$Cmd) {
    Write-Host "`n=== $Name ===" -ForegroundColor Cyan
    & $Cmd
    if ($LASTEXITCODE -ne 0) { throw "FAILED: $Name (exit code $LASTEXITCODE)" }
}

& (Join-Path $PSScriptRoot "load_env.ps1")

$kafka = docker inspect -f '{{.State.Health.Status}}' atmosync-kafka
if ($kafka -ne "healthy") { throw "atmosync-kafka is not healthy (status: '$kafka'). Run: docker compose up -d" }

Run-Step "1/6 Reset synthetic demo data" { & $py -m scripts.reset_telemetry --yes }

Run-Step "2/6 Simulate $Containers containers x $Ticks ticks (fault multiplier $FaultMultiplier) into Kafka" {
    & $py -m simulator.producer --containers $Containers --seed $Seed --max-ticks $Ticks --interval 0.1 --fault-multiplier $FaultMultiplier
}

Run-Step "3/6 Load Kafka into Snowflake" { & $py -m consumer.consumer --sink snowflake --idle-exit 15 }

Run-Step "4/6 dbt build (models, data tests, unit test)" {
    & $py -m scripts.sync_dbt_seeds
    & $dbtpy -m dbt.cli.main build --project-dir $dbtdir --profiles-dir $dbtdir
}

Run-Step "5/6 Verify pipeline results" {
    & $py -m scripts.verify_pipeline --expected-rows ($Containers * $Ticks) --containers $Containers
}

Run-Step "6/6 Send alerts for high-risk containers" { & $py -m alerts.alert_service --once }

Write-Host "`nPipeline complete. Open the dashboard: http://localhost:8089" -ForegroundColor Green