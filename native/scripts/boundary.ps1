#requires -Version 7.5
# Windows, offline, one Codex callback per invocation. The caller supplies
# two disjoint absolute paths. Use an exclusive private State for this adapter.
# Only the trusted host publishes Catalog/approved.json by atomic replacement
# after authenticating each immutable Catalog/<lowercase SHA-256>/qiming.exe.
# {"initial":"1.0.0","releases":[{"version":"1.0.0","sha256":"..."}]}
# Keep prior entries for rollback and task continuations. Removing an approval
# revokes that executable. These hashes do not authenticate a writable catalog.
# '{"task_id":"t","call_id":"a","kind":"input","text":"Review"}' |
#     ./boundary.ps1 -Catalog $trusted -State $private -AutoUpdate -Channel preview
param([string]$Catalog, [string]$State, [switch]$AutoUpdate, [string]$Channel = 'stable')
$ErrorActionPreference = 'Stop'
if (!$IsWindows -or $Channel -cnotin 'stable','preview' -or $args.Count) { throw 'Invalid host configuration' }
$rows = @($input)
if ($rows.Count -ne 1 -or $rows[0] -isnot [string] -or $rows[0] -match '[\r\n]' -or
    [Text.Encoding]::UTF8.GetByteCount($rows[0]) -gt 4194304) { throw 'Expected one JSON line' }
$line = $rows[0]
$doc = [Text.Json.JsonDocument]::Parse($line)
try {
    $names = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($field in $doc.RootElement.EnumerateObject()) {
        if (!$names.Add($field.Name) -or $field.Name -in 'protocol','event_id') { throw 'Expected an unambiguous Codex callback' }
    }
    $task = $doc.RootElement.GetProperty('task_id').GetString()
    $uid = $doc.RootElement.GetProperty('call_id').GetString()
    foreach ($id in $task,$uid) {
        if ($id -cnotmatch '\A[A-Za-z0-9_.:-]{1,80}\z') { throw 'Invalid task or event identity' }
    }
} finally { $doc.Dispose() }

function Assert-LocalPath([string]$Path) {
    if ($Path -notmatch '^[A-Za-z]:[\\/]' -or $Path.Substring(2).Contains(':')) { throw 'Expected an absolute local path' }
    $full = [IO.Path]::GetFullPath($Path)
    $root = [IO.Path]::GetPathRoot($full)
    if ([IO.DriveInfo]::new($root).DriveType -ne 'Fixed' -or $full -eq $root) { throw 'Expected a local disk directory' }
    $p = $root
    foreach ($part in $full.Substring($root.Length).Split('\', [StringSplitOptions]::RemoveEmptyEntries)) {
        $p = [IO.Path]::Combine($p, $part)
        try { $attributes = [IO.File]::GetAttributes($p) }
        catch [IO.FileNotFoundException], [IO.DirectoryNotFoundException] { break }
        if ($attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unexpected path redirection' }
    }
    $full.TrimEnd('\')
}
function Save-Record([string]$Path, $Data) {
    $temporary = Join-Path $State ([IO.Path]::GetRandomFileName())
    $stream = [IO.File]::Open($temporary, 'CreateNew', 'Write', 'None')
    try {
        $stream.Write([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json $Data -Compress -Depth 5)))
        $stream.Flush($true)
    } finally { $stream.Dispose() }
    [IO.File]::Move($temporary, $Path, $true)
}
function Invoke-Engine([string]$Binary, [string[]]$Arguments, [string]$Message = '') {
    $p = [Diagnostics.Process]::new()
    $info = $p.StartInfo
    $info.FileName = $Binary
    $info.WorkingDirectory = [IO.Path]::GetDirectoryName($Binary)
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.Environment['QIMING_UPDATES'] = 'off'
    foreach ($arg in $Arguments) { $info.ArgumentList.Add($arg) }
    $info.RedirectStandardInput = $info.RedirectStandardOutput = $info.RedirectStandardError = $true
    $info.StandardInputEncoding = $info.StandardOutputEncoding = [Text.UTF8Encoding]::new($false, $true)
    try {
        if (!$p.Start()) { throw 'Engine unavailable' }
        $stdout = $p.StandardOutput.ReadToEndAsync()
        $stderr = $p.StandardError.ReadToEndAsync()
        $write = $p.StandardInput.WriteAsync($Message)
        if (!$write.Wait(10000)) { $p.Kill(); throw 'Engine input timeout' }
        $p.StandardInput.Close()
        if (!$p.WaitForExit(30000)) { $p.Kill(); throw 'Engine timeout' }
        if ($p.ExitCode -ne 0 -or $stderr.Result) { throw "Engine failed ($($p.ExitCode))" }
        $result = $stdout.Result.TrimEnd([char[]]"`r`n")
        if (!$result -or $result -match '[\r\n]') { throw 'Invalid engine output' }
        $result
    } finally { $p.Dispose() }
}
function Open-Release($Release) {
    $sha = $Release.sha256
    if ($sha -isnot [string] -or !$approved.ContainsKey($sha) -or
        $Release.version -cne $approved[$sha].version) { throw 'Release not approved' }
    $binary = Assert-LocalPath (Join-Path $Catalog "$sha/qiming.exe")
    $handle = [IO.File]::Open($binary, 'Open', 'Read', 'Read')
    try {
        $digest = [Convert]::ToHexStringLower([Security.Cryptography.SHA256]::HashData($handle))
        if ($digest -cne $sha) { throw 'Digest mismatch' }
        if ((Invoke-Engine $binary @('--version')) -cne "qiming-native $($Release.version)") { throw 'Version mismatch' }
        if (!$pinned) {
            $status = Invoke-Engine $binary @('reforge','loop','status','--home',$State,'--client','codex') | ConvertFrom-Json
            if ($status.engine -cne $sha) { throw 'Startup probe failed' }
        }
        $handle
    } catch { $handle.Dispose(); throw }
}

$Catalog = Assert-LocalPath $Catalog
$State = Assert-LocalPath $State
if ("$State\".StartsWith("$Catalog\", [StringComparison]::OrdinalIgnoreCase) -or
    "$Catalog\".StartsWith("$State\", [StringComparison]::OrdinalIgnoreCase)) { throw 'Separate catalog and state directories required' }
$null = [IO.Directory]::CreateDirectory($State)
$lockPath = Assert-LocalPath (Join-Path $State 'boundary.lock')
$timer = [Diagnostics.Stopwatch]::StartNew()
while ($true) {
    try { $guard = [IO.File]::Open($lockPath,'OpenOrCreate','ReadWrite','None'); break }
    catch [IO.IOException] { if ($timer.Elapsed.TotalSeconds -gt 15) { throw }; Start-Sleep -Milliseconds 50 }
}
$opened = $null
try {
    $manifest = [IO.File]::ReadAllText((Assert-LocalPath (Join-Path $Catalog 'approved.json'))) | ConvertFrom-Json -DateKind String
    $approved = @{}
    $versions = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    $initial = $null
    foreach ($entry in $manifest.releases) {
        $v = $entry.version
        $sha = $entry.sha256
        if ($sha -isnot [string] -or $sha -cnotmatch '\A[a-f0-9]{64}\z' -or $approved.ContainsKey($sha) -or
            $v -isnot [string] -or [semver]::new($v).ToString() -cne $v -or !$versions.Add($v)) { throw 'Invalid release catalog' }
        $approved[$sha] = @{version=$v; sha256=$sha}
        if ($v -ceq $manifest.initial) { $initial = $approved[$sha] }
    }
    $pointer = Assert-LocalPath (Join-Path $State 'boundary.json')
    $key = [Convert]::ToHexStringLower([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($task)))
    $pin = Assert-LocalPath (Join-Path $State "bind-$key.json")
    $pinned = [IO.File]::Exists($pin)
    $change = 'unchanged'
    $available = $null
    $reason = $null
    if ($pinned) {
        $selected = [IO.File]::ReadAllText($pin) | ConvertFrom-Json -DateKind String
        $opened = Open-Release $selected
        $change = 'pinned'
    } else {
        if ([IO.File]::Exists($pointer)) {
            $head = [IO.File]::ReadAllText($pointer) | ConvertFrom-Json -DateKind String
        } else {
            if (!$initial) { throw 'Missing approved installed version' }
            $head = @{active=$initial; previous=$null}
        }
        $selected = $head.active
        $next = $approved.Values | Where-Object {
            $version = [semver]::new($_.version)
            ($Channel -eq 'preview' -or !$version.PreReleaseLabel) -and $version -gt [semver]::new($selected.version)
        } | Sort-Object { [semver]::new($_.version) } -Descending | Select-Object -First 1
        if ($next) {
            $available = $next.version
            if ($AutoUpdate) {
                try { $opened = Open-Release $next }
                catch {
                    $change = 'rejected'
                    $reason = switch ($_.Exception.Message) {
                        'Digest mismatch' { 'digest' }
                        'Version mismatch' { 'version' }
                        default { 'startup' }
                    }
                }
                if ($opened) {
                    $head = @{active=$next; previous=$selected}
                    $selected = $next
                    $change = 'updated'
                }
            }
        }
        if (!$opened) {
            if (!$approved.ContainsKey($selected.sha256)) { throw 'Current release no longer approved' }
            try { $opened = Open-Release $selected }
            catch {
                if (!$head.previous) { throw }
                $selected = $head.previous
                $opened = Open-Release $selected
                $head = @{active=$selected; previous=$null}
                $change = 'restored'
                $reason = 'active_unavailable'
            }
        }
        if ($change -in 'updated','restored' -or ![IO.File]::Exists($pointer)) { Save-Record $pointer $head }
        # Reserve the binding before any callback bytes leave this process.
        Save-Record $pin $selected
    }
    # A failed acknowledgement can mean a committed event. Never retry here.
    $reply = Invoke-Engine $opened.Name @('reforge','loop','run','--client','codex','--home',$State) "$line`n" |
        ConvertFrom-Json -DateKind String
    $event = if ($reply.duplicate) { $reply.original } else { $reply }
    if ($event.task -cne $task -or $event.uid -cne $uid -or $event.engine -cne $selected.sha256 -or
        $event.policy -cnotmatch '^[a-f0-9]{64}$' -or $event.pack -cnotmatch '^[a-f0-9]{64}$' -or
        $event.load -cnotin 'loaded','pinned','fallback') { throw 'Engine acknowledgement mismatch' }
    [ordered]@{version=$selected.version; change=$change; available=$available; reason=$reason; duplicate=[bool]$reply.duplicate; event=$event} |
        ConvertTo-Json -Depth 64 -Compress
} finally {
    if ($opened) { $opened.Dispose() }
    $guard.Dispose()
}
