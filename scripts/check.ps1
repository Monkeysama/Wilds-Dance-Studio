param(
    [Parameter(Mandatory)][string]$RefRoot,
    [Parameter(Mandatory)][string]$GnsInclude
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
Push-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
try {
    npm ci --prefix web --ignore-scripts --no-audit --no-fund
    if ($LASTEXITCODE) { throw 'Web dependency install failed' }
    npm run build --prefix web
    if ($LASTEXITCODE) { throw 'REFF page build failed' }
    cmake -S native -B native/build -A x64 "-DREF_ROOT=$RefRoot" "-DGNS_INCLUDE=$GnsInclude"
    if ($LASTEXITCODE) { throw 'CMake configuration failed' }
    cmake --build native/build --config Release --parallel
    if ($LASTEXITCODE) { throw 'Native build failed' }
    $bin = "$PWD/native/build/Release"
    & "$bin/identity_test.exe"
    if ($LASTEXITCODE) { throw 'Partner identity test failed' }
    $env:WDS_IMPORT_TEST = "$bin/import_test.exe"
    # Local research tests can depend on archived scripts and private captures.
    $tests = git ls-files 'tests/test_*.py' | ForEach-Object { $_.Substring(0,$_.Length-3).Replace('/','.') }
    if ($LASTEXITCODE -or -not $tests) { throw 'No tracked tests found' }
    python -B -m unittest $tests
    if ($LASTEXITCODE) { throw 'Player tests failed' }
    python -B -m tools.package_player "$bin/WDSImport.dll" --link "$bin/WDSLink.dll" --core
    if ($LASTEXITCODE) { throw 'Core packaging failed' }
} finally {
    Pop-Location
}
