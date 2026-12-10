# Validate the actual legacy dump without touching the existing Botty database.
# The temporary PostgreSQL container has no mounted volumes and is deleted on exit.
[CmdletBinding()]
param(
    [string]$DumpPath = (Join-Path (Get-Location) "botty-before-rebuild.dump"),
    [int]$HostPort = 55432
)

$ErrorActionPreference = "Stop"
$resolvedDump = (Resolve-Path -LiteralPath $DumpPath).Path
$repoRoot = Split-Path -Parent $PSScriptRoot
$containerName = "botty-legacy-validation-$PID"
$validationPassword = [Guid]::NewGuid().ToString("N")

$environmentNames = @(
    "POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER",
    "POSTGRES_PASSWORD", "BOTTYRPG_DATABASE_URL", "LEGACY_DATABASE_URL",
    "LEGACY_SOURCE_LABEL"
)
$previousEnvironment = @{}
foreach ($name in $environmentNames) {
    $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, "Process")
}

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$Program,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    $output = & $Program @Arguments 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "$Program failed (exit $LASTEXITCODE): $($output -join [Environment]::NewLine)"
    }
    return ($output -join [Environment]::NewLine)
}

try {
    if (Get-NetTCPConnection -LocalPort $HostPort -State Listen -ErrorAction SilentlyContinue) {
        throw "Local port $HostPort is already in use. Choose another -HostPort."
    }

    Push-Location $repoRoot
    try {
        Invoke-Checked -Program "docker" -Arguments @("info") | Out-Null
        Invoke-Checked -Program "docker" -Arguments @(
            "run", "--detach",
            "--name", $containerName,
            "--env", "POSTGRES_USER=postgres",
            "--env", "POSTGRES_PASSWORD=$validationPassword",
            "--env", "POSTGRES_DB=postgres",
            "--publish", "127.0.0.1:$($HostPort):5432",
            "postgres:16-alpine"
        ) | Out-Null

        $ready = $false
        for ($attempt = 0; $attempt -lt 60; $attempt++) {
            & docker exec $containerName pg_isready -U postgres -d postgres *> $null
            if ($LASTEXITCODE -eq 0) {
                $ready = $true
                break
            }
            Start-Sleep -Seconds 1
        }
        if (-not $ready) {
            throw "Temporary PostgreSQL did not become ready within 60 seconds."
        }

        Invoke-Checked -Program "docker" -Arguments @(
            "cp", $resolvedDump, "$($containerName):/tmp/legacy.dump"
        ) | Out-Null
        Invoke-Checked -Program "docker" -Arguments @(
            "exec", $containerName, "createdb", "-U", "postgres", "legacy_restore"
        ) | Out-Null
        Invoke-Checked -Program "docker" -Arguments @(
            "exec", $containerName, "createdb", "-U", "postgres", "bottyrpg_validation"
        ) | Out-Null
        Invoke-Checked -Program "docker" -Arguments @(
            "exec", $containerName, "pg_restore",
            "--exit-on-error", "--no-owner", "--no-acl",
            "-U", "postgres", "-d", "legacy_restore", "/tmp/legacy.dump"
        ) | Out-Null

        $env:POSTGRES_HOST = "127.0.0.1"
        $env:POSTGRES_PORT = "$HostPort"
        $env:POSTGRES_DB = "bottyrpg_validation"
        $env:POSTGRES_USER = "postgres"
        $env:POSTGRES_PASSWORD = $validationPassword
        $env:BOTTYRPG_DATABASE_URL = "postgresql://postgres:$validationPassword@127.0.0.1:$HostPort/bottyrpg_validation"
        $env:LEGACY_DATABASE_URL = "postgresql://postgres:$validationPassword@127.0.0.1:$HostPort/legacy_restore"
        $env:LEGACY_SOURCE_LABEL = "owner-backup-disposable-validation"

        Write-Host "`nApplying BottyRPG migrations to the temporary destination..."
        Invoke-Checked -Program "python" -Arguments @("-m", "bottyrpg", "migrate")

        Write-Host "`nArchiving the restored backup into the temporary destination..."
        $archiveOutput = Invoke-Checked -Program "python" -Arguments @("scripts/import_legacy.py", "--apply")
        $archive = $archiveOutput | ConvertFrom-Json
        $batchId = [int]$archive.batch_id

        Write-Host "`nRunning read-only reference and row-count preflight..."
        $preflightOutput = Invoke-Checked -Program "python" -Arguments @(
            "scripts/plan_legacy_materialization.py", "--batch-id", "$batchId"
        )
        $preflight = $preflightOutput | ConvertFrom-Json
        if (-not $preflight.ready_for_normalization) {
            Write-Host ($preflightOutput)
            throw "The actual backup has blocking reference or archive-count issues. No normalized rows were written."
        }

        Write-Host "`nRunning normalized materializer in dry-run mode only..."
        $materializerOutput = Invoke-Checked -Program "python" -Arguments @(
            "scripts/materialize_legacy.py", "--batch-id", "$batchId"
        )
        $materializer = $materializerOutput | ConvertFrom-Json

        Write-Host "`nActual-backup validation summary"
        Write-Host "Archive batch: $batchId"
        Write-Host "Archived rows: $($archive.archived_rows)"
        Write-Host "Preflight ready: $($preflight.ready_for_normalization)"
        Write-Host "Materializer writes performed: $($materializer.writes_performed)"
        Write-Host "Source table counts:"
        foreach ($property in $archive.tables.PSObject.Properties | Sort-Object Name) {
            Write-Host ("  {0,-42} {1,6}" -f $property.Name, $property.Value)
        }
        Write-Host "`nExpected special cases:"
        $preflight.expected_special_cases | ConvertTo-Json -Depth 8
        Write-Host "`nValidation complete. The actual dump was restored only into a disposable container."
        Write-Host "No normalized player data was materialized, and the original Botty database was not contacted."
    }
    finally {
        Pop-Location -ErrorAction SilentlyContinue
    }
}
finally {
    & docker inspect $containerName *> $null
    if ($LASTEXITCODE -eq 0) {
        & docker rm --force $containerName *> $null
    }
    foreach ($name in $environmentNames) {
        [Environment]::SetEnvironmentVariable($name, $previousEnvironment[$name], "Process")
    }
}
