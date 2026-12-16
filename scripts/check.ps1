param(
    [Parameter(Mandatory)][string]$RefRoot,
    [Parameter(Mandatory)][string]$GnsInclude,
    [ValidateSet('VisualStudio', 'Ninja', 'Cached')][string]$NativeBuild = 'VisualStudio'
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
Push-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
try {
    npm ci --prefix web --ignore-scripts --no-audit --no-fund
    if ($LASTEXITCODE) { throw 'Web dependency install failed' }
    npm run build --prefix web
    if ($LASTEXITCODE) { throw 'REFF page build failed' }
    $bin = "$PWD/native/build/Release"
    if ($NativeBuild -ne 'Cached') {
        $generator = @('-A', 'x64')
        if ($NativeBuild -eq 'Ninja') {
            $vswhere = "${env:ProgramFiles(x86)}/Microsoft Visual Studio/Installer/vswhere.exe"
            $vs = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
            & "$vs/Common7/Tools/Launch-VsDevShell.ps1" -Arch amd64 -HostArch amd64 -SkipAutomaticLocation
            $generator = @('-G', 'Ninja Multi-Config')
        }
        cmake -S native -B native/build @generator "-DREF_ROOT=$RefRoot" "-DGNS_INCLUDE=$GnsInclude"
        if ($LASTEXITCODE) { throw 'CMake configuration failed' }
        cmake --build native/build --config Release --parallel
        if ($LASTEXITCODE) { throw 'Native build failed' }
    }
    if (!(Test-Path -LiteralPath "$bin/import_test.exe")) { throw 'Native import test host missing' }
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
