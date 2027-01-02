#requires -Version 7.5
# Offline projection of trusted GitHub API exports. Never reads a checkout,
# invokes a workflow, follows links in a PR, or emits commit/PR contents.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Directory,
    [Parameter(Mandatory)][ValidatePattern('^[a-zA-Z0-9._-]{1,64}$')][string]$Source,
    [Parameter(Mandatory)][string]$Workflow,
    [Parameter(Mandatory)][string]$TestStep
)
$ErrorActionPreference = 'Stop'
function ConvertTo-EpochMs([string]$Value) {
    [DateTimeOffset]::Parse($Value, [CultureInfo]::InvariantCulture).ToUnixTimeMilliseconds()
}
function Get-RecordDigest([object]$Record) {
    $json = ConvertTo-Json -InputObject $Record -Depth 12 -Compress
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($json))).ToLowerInvariant()
}
$pulls = Get-Content -Raw -LiteralPath (Join-Path $Directory 'ghprs.json') | ConvertFrom-Json -DateKind String
$runs = Get-Content -LiteralPath (Join-Path $Directory 'ghruns.jsonl') | ConvertFrom-Json -DateKind String
foreach ($pr in ($pulls | Sort-Object created_at, number)) {
    $sha = $pr.head_sha
    if ($sha -cnotmatch '^[a-f0-9]{40}$' -or [long]$pr.number -lt 1 -or !$pr.head_ref) {continue}
    if (@($pulls | Where-Object head_sha -CEQ $sha).Count -ne 1) {continue}
    $request = ConvertTo-EpochMs $pr.created_at
    $candidates = @($runs | Where-Object {
        $_.name -ceq $Workflow -and $_.event -ceq 'pull_request' -and
        $_.head_sha -ceq $sha -and $_.head_branch -ceq $pr.head_ref -and
        (ConvertTo-EpochMs $_.created_at) -ge $request
    })
    if ($candidates.Count -ne 1) {continue}
    $r = $candidates[0]
    if ($r.status -cne 'completed' -or [long]$r.id -lt 1 -or [long]$r.run_attempt -lt 1) {continue}
    if ($r.prs.Count -gt 0 -and ($r.prs.Count -ne 1 -or $r.prs[0] -ne $pr.number)) {continue}
    $file = Join-Path $Directory "ghjobs/$([long]$r.id).json"
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) {continue}
    $data = Get-Content -LiteralPath $file -Raw | ConvertFrom-Json -DateKind String
    $jobs = $data.jobs
    if (!$jobs.Count -or $jobs.Count -ne $data.total_count -or
        @($jobs.id | Sort-Object -Unique).Count -ne $jobs.Count) {continue}
    $start = ConvertTo-EpochMs $r.created_at
    $end = ConvertTo-EpochMs $r.updated_at
    $last = $start
    $ok = $true
    $failed = $false
    $ran = $false
    $valid = $true
    foreach ($job in $jobs) {
        if ($job.head_sha -cne $sha -or $job.run_id -ne $r.id -or $job.status -cne 'completed' -or
            [long]$job.id -lt 1 -or !$job.started_at -or !$job.completed_at) {$valid = $false; break}
        $a = ConvertTo-EpochMs $job.started_at
        $b = ConvertTo-EpochMs $job.completed_at
        if ($a -lt $start -or $b -lt $a -or $b -gt $end) {$valid = $false; break}
        $last = [Math]::Max($last, $b)
        $executed = @($job.steps | Where-Object {
            $_.status -ceq 'completed' -and $_.conclusion -cin 'success','failure'
        })
        if ($executed.name -ccontains $TestStep) {$ran = $true}
        if ($job.conclusion -ceq 'failure' -and $executed.conclusion -ccontains 'failure') {$failed = $true}
        if ($job.conclusion -cne 'success' -or !$executed.Count -or $executed.conclusion -ccontains 'failure') {$ok = $false}
    }
    if (!$valid) {continue}
    $observed = if ($ran -and $failed) {'failure'} elseif ($ran -and $ok) {'success'} else {'unknown'}
    $result = if ($observed -cne $r.conclusion) {'unknown'} elseif ($observed -ceq 'success') {'pass'} elseif ($observed -ceq 'failure') {'fail'} else {'unknown'}
    $task = "pr-$([long]$pr.number)"
    $run = "actions-$([long]$r.id)-$([int]$r.run_attempt)"
    $row = [ordered]@{
        source=$Source; origin='retrospective'; goal="workflow-$([long]$r.workflow_id)"
        task=$task; revision=$sha; request_ms=$request; excluded=$false
        work=[ordered]@{task=$task; revision=$sha; run=$run; actor='runner'; start_ms=$start
                         finish_ms=$last; digest=(Get-RecordDigest $data)}
        check=[ordered]@{task=$task; revision=$sha; run=$run; judge='workflow'; at_ms=$end
                          digest=(Get-RecordDigest $r); result=$result}
    }
    ConvertTo-Json -InputObject @{outcome=$row} -Depth 5 -Compress
}
