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
$modes = @(
    @{ Name = "SQLite"; Mode = "sqlite" },
    @{ Name = "MySQL"; Mode = "mysql" }
)

foreach ($item in $modes) {
    $dirName = "$($item.Name)-v$version"
    $distDir = Join-Path $distRoot $dirName
    $suffix = 2
    while (Test-Path $distDir) {
        $distDir = Join-Path $distRoot "$dirName-$suffix"
        $suffix++
    }
    New-Item -ItemType Directory -Path $distDir -Force | Out-Null

    $workDir = Join-Path $buildRoot $item.Name
    $env:DATAPILOT_BUILD_MODE = $item.Mode
    $env:DATAPILOT_BUILD_LAYOUT = "onefile"

    Write-Host "Building DataPilot $dirName (excluding data/, logs/, .env)..."
    & $python.Source -m PyInstaller --noconfirm --clean --distpath "$distDir" --workpath "$workDir" "$spec"
    if ($LASTEXITCODE -ne 0) {
        Remove-Item Env:DATAPILOT_BUILD_MODE -ErrorAction SilentlyContinue
        Remove-Item Env:DATAPILOT_BUILD_LAYOUT -ErrorAction SilentlyContinue
        throw "DataPilot $dirName build failed"
    }

    $exe = Join-Path $distDir "DataPilot.exe"
    if (-not (Test-Path $exe)) {
        Remove-Item Env:DATAPILOT_BUILD_MODE -ErrorAction SilentlyContinue
        Remove-Item Env:DATAPILOT_BUILD_LAYOUT -ErrorAction SilentlyContinue
        throw "Build output not found: $exe"
    }

    & $python.Source -c "import json,sys; from PyInstaller.archive.readers import CArchiveReader; a=CArchiveReader(sys.argv[1]); names=[str(n).replace(chr(92), '/') for n in a.toc]; bad=[n for n in names if n == '.env' or n.startswith('data/') or n.startswith('logs/')]; required={'webui_static':'db_auto_router/webui/static/index.html','icon':'tools/mcp-app-icon.ico','profile':'datapilot-build-profile.json','mysqldump':'mysql-client/mysqldump.exe','mysql_license':'mysql-client/LICENSE','pg_dump':'pg-client/pg_dump.exe','pg_license':'pg-client/LICENSE'}; missing=[k for k,v in required.items() if v not in names]; profile=json.loads(a.extract('datapilot-build-profile.json')) if 'datapilot-build-profile.json' in names else {}; print('Forbidden entries: ' + ', '.join(bad) if bad else 'Package check passed: no data/, logs/, .env'); print('Missing resources: ' + ', '.join(missing) if missing else 'Required resources: Web UI, icon, profile, mysqldump, pg_dump'); print('Embedded mode:', profile.get('mode')); sys.exit(1 if bad or missing or profile.get('mode') != sys.argv[2] else 0)" $exe $item.Mode
    if ($LASTEXITCODE -ne 0) {
        Remove-Item Env:DATAPILOT_BUILD_MODE -ErrorAction SilentlyContinue
        Remove-Item Env:DATAPILOT_BUILD_LAYOUT -ErrorAction SilentlyContinue
        throw "DataPilot $dirName package verification failed"
    }

    Write-Host "Build completed: $exe"
    Write-Host ""
}

Remove-Item Env:DATAPILOT_BUILD_MODE -ErrorAction SilentlyContinue
Remove-Item Env:DATAPILOT_BUILD_LAYOUT -ErrorAction SilentlyContinue
Write-Host "All DataPilot executables were built successfully."
