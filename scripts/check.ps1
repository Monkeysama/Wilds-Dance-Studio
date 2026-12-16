param(
    [Parameter(Mandatory)][string]$RefRoot,
    [Parameter(Mandatory)][string]$GnsInclude
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
Push-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
try {
    cmake -S native -B native/build -A x64 "-DREF_ROOT=$RefRoot" "-DGNS_INCLUDE=$GnsInclude"
    if ($LASTEXITCODE) { throw 'CMake configuration failed' }
    cmake --build native/build --config Release --parallel
    if ($LASTEXITCODE) { throw 'Native build failed' }
    $bin = "$PWD/native/build/Release"
    & "$bin/identity_test.exe"
    if ($LASTEXITCODE) { throw 'Partner identity test failed' }
    $env:MHWS_IMPORT_TEST = "$bin/import_test.exe"
    python -B -m unittest discover -s tests -t .
    if ($LASTEXITCODE) { throw 'Player tests failed' }
    python -B -m tools.package_player "$bin/MHWSVmdImport.dll" --link "$bin/MHWSVmdLink.dll" --core
    if ($LASTEXITCODE) { throw 'Core packaging failed' }
} finally {
    Pop-Location
}
