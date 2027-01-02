# Run from a Windows x64 developer shell with Blood, Clang and lld-link.
[CmdletBinding()]
param(
    [string]$BuildDir = (Join-Path $PSScriptRoot '..\build'),
    [string]$Blood = 'blood'
)
$ErrorActionPreference = 'Stop'
$native = Split-Path $PSScriptRoot
$dir = (New-Item -ItemType Directory -Force -Path $BuildDir).FullName
$db = Join-Path $dir 'store'
$exe = Join-Path $dir 'qiming.exe'
$oldAuto, $oldCpu = $env:BLOOD_TOOLCHAIN_AUTO, $env:BLOOD_CPU
Push-Location $native
try {
    $env:BLOOD_TOOLCHAIN_AUTO = '0'
    if (!$env:BLOOD_CPU) { $env:BLOOD_CPU = 'generic' }
    $expected = (Get-Content -LiteralPath VERSION -Raw) -replace '\r?\n\z', ''
    $number = '(0|[1-9][0-9]*)'
    $part = '[0-9A-Za-z-]+'
    if ($expected -cnotmatch "^$number\.$number\.$number(-$part(\.$part)*)?(\+$part(\.$part)*)?\z" -or
        (($expected -split '\+', 2)[0] -replace '^[^-]+-?', '') -match '(^|\.)0[0-9]+(\.|$)') {
        throw 'Invalid native/VERSION'
    }
    $pkg = @(Get-Content -LiteralPath package.blood | Where-Object { $_ -cmatch '^    version:' })
    $main = @(Get-Content -LiteralPath src/main.blood | Where-Object { $_ -cmatch '^pub fn native_version\(' })
    if ($pkg.Count -ne 1 -or $pkg[0] -cne ('    version: "' + $expected + '"') -or
        $main.Count -ne 1 -or $main[0] -cne ('pub fn native_version() -> str { "' + $expected + '" }')) {
        throw 'Version drift. Refresh the Blood declarations with native/tools/sync_version.py.'
    }
    & $Blood --frozen pkg fetch
    if ($LASTEXITCODE) { throw 'Cannot verify locked dependencies' }
    & $Blood --db $db check
    if ($LASTEXITCODE) { throw 'Blood check failed' }
    & $Blood --db $db build qiming_native.main --release --opt z -o $exe
    if ($LASTEXITCODE) { throw 'Native build failed' }
    $banner = & $exe --version
    if ($LASTEXITCODE -or $banner -cne "qiming-native $expected") { throw 'Bad native version' }
    $info = & $exe version | ConvertFrom-Json
    if ($LASTEXITCODE -or $info.result.native_version -cne $expected -or $info.result.package.version -cne $expected) { throw 'Bad version protocol' }
    $reply = '{"events":[{"id":"e","text":"please sort","subject":"draft","source":"owner","authorized":true,"reversible":true}]}' |
        & $exe reforge refine | ConvertFrom-Json
    if ($LASTEXITCODE -or $reply.action -ne 'queue') { throw 'Native policy failed' }
    $banner
    Get-FileHash -Algorithm SHA256 $exe
} finally {
    Pop-Location
    $env:BLOOD_TOOLCHAIN_AUTO, $env:BLOOD_CPU = $oldAuto, $oldCpu
}
