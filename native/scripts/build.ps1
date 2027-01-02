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
    & $Blood --frozen pkg fetch
    if ($LASTEXITCODE) { throw 'Cannot verify locked dependencies' }
    & $Blood --db $db check
    if ($LASTEXITCODE) { throw 'Blood check failed' }
    & $Blood --db $db build qiming_native.main --release -o $exe
    if ($LASTEXITCODE) { throw 'Native build failed' }
    $expected = (Get-Content VERSION -Raw).Trim()
    $banner = & $exe --version
    if ($LASTEXITCODE -or $banner -ne "qiming-native $expected") { throw 'Bad native version' }
    $info = & $exe version | ConvertFrom-Json
    if ($LASTEXITCODE -or $info.result.native_version -ne $expected) { throw 'Bad version protocol' }
    $reply = '{"events":[{"id":"e","text":"please sort","subject":"draft","source":"owner","authorized":true,"reversible":true}]}' |
        & $exe reforge refine | ConvertFrom-Json
    if ($LASTEXITCODE -or $reply.action -ne 'queue') { throw 'Native policy failed' }
    $banner
    Get-FileHash -Algorithm SHA256 $exe
} finally {
    Pop-Location
    $env:BLOOD_TOOLCHAIN_AUTO, $env:BLOOD_CPU = $oldAuto, $oldCpu
}
