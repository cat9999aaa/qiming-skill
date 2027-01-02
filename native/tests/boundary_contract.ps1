#requires -Version 7.5
# Pass two trusted compatible preview executables in increasing SemVer order.
# Exercises the installed native engines, not a simulated update service.
param([Parameter(Mandatory)][string]$Older, [Parameter(Mandatory)][string]$Newer)
$ErrorActionPreference = 'Stop'
$adapter = Join-Path $PSScriptRoot '../scripts/boundary.ps1'
$work = [IO.Directory]::CreateTempSubdirectory('boundary-').FullName
$catalog = Join-Path $work 'approved releases'
$state = Join-Path $work 'private state'
function Add-Release([string]$Path) {
    $hash = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    $dir = Join-Path $catalog $hash
    $null = [IO.Directory]::CreateDirectory($dir)
    $bin = Join-Path $dir 'qiming.exe'
    [IO.File]::Copy((Get-Item -LiteralPath $Path).FullName,$bin)
    $version = & $bin --version
    if ($LASTEXITCODE -or $version -cnotmatch '^qiming-native (\S+)$') { throw 'CLI identity failed' }
    @{version=$Matches[1]; sha256=$hash}
}
function Write-Catalog($Initial,$Releases) {
    $manifest = @{initial=$Initial.version; releases=$Releases} | ConvertTo-Json -Depth 4
    [IO.File]::WriteAllText((Join-Path $catalog 'approved.json'), $manifest)
}
function Send-Event($Task,$Uid,[switch]$Auto,[switch]$Stable,[string]$Text='Review') {
    # Untrusted extra keys must never enable updates or choose a binary.
    $line = @{task_id=$Task; call_id=$Uid; kind='input'; text=$Text; AutoUpdate=$true; version='999.0.0'; path='../outside'} |
        ConvertTo-Json -Compress
    $channel = if ($Stable) { 'stable' } else { 'preview' }
    $line | & $adapter -Catalog $catalog -State $state -Channel $channel -AutoUpdate:$Auto | ConvertFrom-Json
}
function Assert-Reply($Reply,$Release,$Change,$Load) {
    if ($Reply.change -cne $Change -or $Reply.event.load -cne $Load -or
        $Reply.version -cne $Release.version -or $Reply.event.engine -cne $Release.sha256) {
        throw "Unexpected result $($Reply | ConvertTo-Json -Depth 10 -Compress)"
    }
}
function Assert-Blocked([scriptblock]$Call) {
    try { $null = & $Call } catch { return }
    throw 'Expected rejection'
}
try {
    $old = Add-Release $Older
    $new = Add-Release $Newer
    if ([semver]::new($old.version) -ge [semver]::new($new.version) -or
        ![semver]::new($new.version).PreReleaseLabel) { throw 'Expected a newer preview release' }
    Write-Catalog $old @($old)
    $a = Send-Event taskA a -Auto
    Assert-Reply $a $old unchanged loaded
    Write-Catalog $old @($new,$old)
    $off = Send-Event off a
    Assert-Reply $off $old unchanged loaded
    if ($off.available -cne $new.version) { throw 'Missing local update' }
    $stable = Send-Event stable a -Auto -Stable
    Assert-Reply $stable $old unchanged loaded
    if ($stable.available) { throw 'Preview offered on stable' }

    $exe = Join-Path $catalog "$($new.sha256)/qiming.exe"
    [IO.File]::WriteAllText($exe,'invalid')
    $bad = Send-Event damaged a -Auto
    Assert-Reply $bad $old rejected loaded
    $broken = (Get-FileHash -LiteralPath $exe).Hash.ToLowerInvariant()
    $dir = [IO.Directory]::CreateDirectory((Join-Path $catalog $broken))
    [IO.File]::Copy($exe, (Join-Path $dir.FullName 'qiming.exe'))
    Write-Catalog $old @($old,@{version=$new.version;sha256=$broken})
    $startup = Send-Event startup a -Auto
    Assert-Reply $startup $old rejected loaded
    [IO.File]::Copy((Get-Item -LiteralPath $Newer).FullName,$exe,$true)
    Write-Catalog $old @($old,@{version='999.0.0';sha256=$new.sha256})
    $wrong = Send-Event mismatch a -Auto
    Assert-Reply $wrong $old rejected loaded
    if ($bad.reason -ne 'digest' -or $startup.reason -ne 'startup' -or $wrong.reason -ne 'version') { throw 'Incorrect rejection reason' }
    Write-Catalog $old @($old,@{version='999.0.0';sha256='../outside'})
    Assert-Blocked { Send-Event escape a -Auto }
    Write-Catalog $old @($new,$old)

    $b = Send-Event taskB a -Auto
    Assert-Reply $b $new updated loaded
    $again = Send-Event taskA b -Auto
    Assert-Reply $again $old pinned pinned
    $same = Send-Event taskC a -Auto
    Assert-Reply $same $new unchanged loaded
    if ($same.available -or $a.event.pack -cne $b.event.pack -or $again.event.pack -cne $a.event.pack) { throw 'Binding drift' }
    Write-Catalog $old @($old)
    Assert-Blocked { Send-Event stale a -Auto }
    Write-Catalog $old @($new,$old)
    Assert-Blocked { Send-Event taskB a -Text Different -Auto }
    $dupe = Send-Event taskB a -Auto
    Assert-Reply $dupe $new pinned loaded
    if (!$dupe.duplicate) { throw 'Replay was not deduplicated' }
    $invalid = '{"task_id":"bad","task_id":"other","call_id":"b","kind":"input"}'
    Assert-Blocked { $invalid | & $adapter -Catalog $catalog -State $state }
    Assert-Blocked { @($invalid,$invalid) | & $adapter -Catalog $catalog -State $state }

    # An installed release becomes unreadable. Never rebind its ongoing task.
    [IO.File]::WriteAllText($exe,'damaged after update')
    Assert-Blocked { Send-Event taskB b -Auto }
    $recovered = Send-Event recovery a -Auto
    Assert-Reply $recovered $old restored loaded
    [IO.File]::Copy((Get-Item -LiteralPath $Newer).FullName,$exe,$true)
    $resumed = Send-Event taskB b -Auto
    Assert-Reply $resumed $new pinned pinned
    if ($resumed.duplicate) { throw 'Failed probe dispatched an event' }
    $race = @('a','b') | ForEach-Object -Parallel {
        $ErrorActionPreference = 'Stop'
        $line = @{task_id='parallel'; call_id=$_; kind='input'; text='Review'} | ConvertTo-Json -Compress
        $line | & $using:adapter -Catalog $using:catalog -State $using:state -AutoUpdate -Channel preview | ConvertFrom-Json
    } -ThrottleLimit 2
    $back = @($race | Where-Object change -eq updated)
    $continued = @($race | Where-Object change -eq pinned)
    if ($back.Count -ne 1 -or $continued.Count -ne 1) { throw 'Concurrent binding failed' }
    Assert-Reply $back[0] $new updated loaded
    Assert-Reply $continued[0] $new pinned pinned
    $records = foreach ($r in $a,$off,$stable,$bad,$startup,$wrong,$b,$again,$same,$dupe,$recovered,$resumed,$back[0],$continued[0]) {
        [ordered]@{task=$r.event.task; uid=$r.event.uid; version=$r.version; change=$r.change; available=$r.available
            reason=$r.reason; duplicate=$r.duplicate; engine=$r.event.engine; policy=$r.event.policy; pack=$r.event.pack
            reward=$r.event.reward; load=$r.event.load; host_ns=$r.event.host_ns}
    }
    [ordered]@{synthetic=$true; platform='windows'; powershell=$PSVersionTable.PSVersion.ToString()
        checks=@('opt-in','stable','digest','version','startup','path','no downgrade','pin','conflict','duplicate','single line','restore','concurrent callbacks')
        records=$records} | ConvertTo-Json -Compress -Depth 5
} finally {
    # Only this randomly created test folder is disposable.
    if ([IO.Path]::GetDirectoryName($work) -eq [IO.Path]::TrimEndingDirectorySeparator([IO.Path]::GetTempPath()) -and
        [IO.Path]::GetFileName($work).StartsWith('boundary-')) { [IO.Directory]::Delete($work,$true) }
}
