param(
    [switch]$SkipInstallCheck
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Get-Command python -ErrorAction Stop
& $python.Source -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    if ($SkipInstallCheck) {
        throw "PyInstaller is not installed. Run: python -m pip install pyinstaller"
    }
    Write-Host "Installing PyInstaller..."
    & $python.Source -m pip install pyinstaller
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller installation failed"
    }
}

Write-Host "Checking database drivers..."
& $python.Source -c "import mysql.connector, dmPython, psycopg2, oracledb" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "Missing database drivers. Run: python -m pip install mysql-connector-python dmPython psycopg2-binary oracledb"
}

$mysqldump = Join-Path $root "packaging\vendor\mysql-client\mysqldump.exe"
if (-not (Test-Path $mysqldump)) {
    throw "Bundled mysqldump not found: $mysqldump"
}
Write-Host "Bundled mysqldump:"
& $mysqldump --version
if ($LASTEXITCODE -ne 0) {
    throw "Bundled mysqldump failed to run"
}

$pgDump = Join-Path $root "packaging\vendor\pg-client\pg_dump.exe"
if (-not (Test-Path $pgDump)) {
    throw "Bundled pg_dump not found: $pgDump"
}
Write-Host "Bundled pg_dump:"
& $pgDump --version
if ($LASTEXITCODE -ne 0) {
    throw "Bundled pg_dump failed to run"
}

$version = (& $python.Source -c "from db_auto_router.config import MCP_SERVER_INFO; print(MCP_SERVER_INFO['version'])").Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($version)) {
    throw "Cannot read project version from db_auto_router.config.MCP_SERVER_INFO"
}

$distRoot = Join-Path $root "packaging\dist"
$spec = Join-Path $root "packaging\data-pilot.spec"
$buildRoot = Join-Path $root "packaging\build"
$helper = Join-Path $root "packaging\build_cached_package.py"
$icon = Join-Path $root "tools\mcp-app-icon.ico"
$modes = @(
    @{ Name = "SQLite"; Mode = "sqlite" },
    @{ Name = "MySQL"; Mode = "mysql" }
)

foreach ($item in $modes) {
    $dirName = "$($item.Name)-v$version-cached"
    $distDir = Join-Path $distRoot $dirName
    $suffix = 2
    while (Test-Path $distDir) {
        $distDir = Join-Path $distRoot "$dirName-$suffix"
        $suffix++
    }
    New-Item -ItemType Directory -Path $distDir -Force | Out-Null

    $workDir = Join-Path $buildRoot "Cached$($item.Name)"
    $stageRoot = Join-Path $workDir "stage"
    if (Test-Path $stageRoot) {
        Remove-Item -LiteralPath $stageRoot -Recurse -Force
    }
    New-Item -ItemType Directory -Path $stageRoot -Force | Out-Null

    $env:DATAPILOT_BUILD_MODE = $item.Mode
    $env:DATAPILOT_BUILD_LAYOUT = "onedir"

    Write-Host "Building cached DataPilot $dirName (single launcher, persistent cache)..."
    & $python.Source -m PyInstaller --noconfirm --clean --distpath "$stageRoot" --workpath "$workDir" "$spec"
    if ($LASTEXITCODE -ne 0) {
        Remove-Item Env:DATAPILOT_BUILD_MODE -ErrorAction SilentlyContinue
        Remove-Item Env:DATAPILOT_BUILD_LAYOUT -ErrorAction SilentlyContinue
        throw "DataPilot $dirName staged build failed"
    }

    $stage = Join-Path $stageRoot "DataPilot"
    $exe = Join-Path $distDir "DataPilot.exe"
    & $python.Source "$helper" --stage "$stage" --output "$exe" --icon "$icon" --mode $item.Mode
    if ($LASTEXITCODE -ne 0) {
        Remove-Item Env:DATAPILOT_BUILD_MODE -ErrorAction SilentlyContinue
        Remove-Item Env:DATAPILOT_BUILD_LAYOUT -ErrorAction SilentlyContinue
        throw "DataPilot $dirName cache launcher build failed"
    }
    if (-not (Test-Path $exe)) {
        Remove-Item Env:DATAPILOT_BUILD_MODE -ErrorAction SilentlyContinue
        Remove-Item Env:DATAPILOT_BUILD_LAYOUT -ErrorAction SilentlyContinue
        throw "Cache launcher not found: $exe"
    }

    $extra = Get-ChildItem -LiteralPath $distDir -File | Where-Object { $_.Name -ne "DataPilot.exe" }
    if ($extra) {
        Remove-Item Env:DATAPILOT_BUILD_MODE -ErrorAction SilentlyContinue
        Remove-Item Env:DATAPILOT_BUILD_LAYOUT -ErrorAction SilentlyContinue
        throw "Cached distribution must contain only DataPilot.exe"
    }

    Write-Host "Build completed: $exe"
    Write-Host ""
}

Remove-Item Env:DATAPILOT_BUILD_MODE -ErrorAction SilentlyContinue
Remove-Item Env:DATAPILOT_BUILD_LAYOUT -ErrorAction SilentlyContinue
Write-Host "All cached DataPilot launchers were built successfully."
