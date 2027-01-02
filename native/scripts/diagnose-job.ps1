#requires -Version 7.5
# Hook one terminal check per distinct head, from authenticated host metadata.
# Use a private directory per repository. Exclude reserved groups upstream.
# This adapter never retries, approves or publishes a build.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Engine,
    [Parameter(Mandatory)][string]$Directory,
    [Parameter(Mandatory)][string]$Repository,
    [Parameter(Mandatory)][long]$Workflow,
    [Parameter(Mandatory)][long]$RunId,
    [Parameter(Mandatory)][long]$JobId,
    [Parameter(Mandatory)][int]$Attempt,
    [Parameter(Mandatory)][string]$Revision,
    [Parameter(Mandatory)][string]$Conclusion
)
$ErrorActionPreference = 'Stop'
if ($Repository -cnotmatch '\A[A-Za-z0-9-]+/[A-Za-z0-9_.-]+\z' -or
    ($Repository.Split('/')[1] -in '.','..') -or $Revision -cnotmatch '\A[0-9a-f]{40}\z' -or
    $Workflow -lt 1 -or $RunId -lt 1 -or $JobId -lt 1 -or $Attempt -ne 1 -or
    $Conclusion -cnotin 'failure','cancelled') { throw 'Expected an original, terminal check' }
$binary = (Get-Item -LiteralPath $Engine).FullName
$service = (Get-Command gh -CommandType Application | Select-Object -First 1).Source
$scopeName = "gha.$Workflow"
function Invoke-LocalProbe([string]$Mode, $Row) {
    $out = ($Row | ConvertTo-Json -Compress) | & $binary reforge loop $Mode --home $Directory --scope $scopeName
    if ($LASTEXITCODE -ne 0 -or $out -isnot [string]) { throw "Native $Mode failed" }
    ConvertFrom-Json -InputObject $out -DateKind String
}
function Read-CheckSource([int]$Kind) {
    $path = if ($Kind -eq 0) { "actions/jobs/$JobId" } else { "check-runs/$JobId/annotations?per_page=100" }
    $body = & $service api --hostname github.com "repos/$Repository/$path"
    if ($LASTEXITCODE -ne 0) { throw "Unavailable check evidence" }
    $v = ConvertFrom-Json -InputObject ($body -join [Environment]::NewLine) -NoEnumerate -DateKind String
    if ($Kind -eq 0) {
        if ($v.id -ne $JobId -or $v.run_id -ne $RunId -or $v.head_sha -cne $Revision -or
            $v.run_attempt -ne 1 -or $v.status -cne 'completed' -or $v.conclusion -cne $Conclusion) {
            throw 'Check identity changed'
        }
        $steps = @($v.steps | Where-Object { $_.conclusion -ceq 'failure' -and ![string]::IsNullOrWhiteSpace($_.name) })
        if ($steps.Count) { return "failed-step-$($steps[0].number)" }
    } else {
        if ($v -isnot [array] -or $v.Count -ge 100) { throw 'Incomplete annotation set' }
        # Match a provider diagnosis, never execute or return annotation text.
        $answers = @($v | ForEach-Object {
            if ($_.message -match '^The job was not acquired by Runner\b') { 'unassigned' }
            elseif ($_.message -match '^The job has exceeded the maximum execution time\b') { 'timeout' }
        } | Sort-Object -Unique)
        if ($answers.Count -eq 1) { return $answers[0] }
    }
    return ''
}
$signal = [int]($Conclusion -ceq 'cancelled')
$pin = Invoke-LocalProbe probe @{task=$Revision; signal=$signal}
$first = [int]$pin.first
if ($first -notin 0,1 -or $pin.policy -cnotmatch '\A[0-9a-f]{64}\z') { throw 'Invalid policy receipt' }
$results = @($null,$null)
$elapsed = @($null,$null)
$queries = 0
$feedback = $null
# Cold start collects paired evidence. Keep a deterministic audit sample after activation.
$audit = $pin.mask -eq 0 -or $Revision.EndsWith('0')
foreach ($source in @($first,(1-$first))) {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $results[$source] = Read-CheckSource $source
    $elapsed[$source] = $timer.ElapsedMilliseconds
    $queries++
    if ($results[$source] -and !$audit) { break }
}
$diagnosis = 'unknown'
if ([bool]$results[0] -xor [bool]$results[1]) {
    $winner = [int][bool]$results[1]
    $diagnosis = $results[$winner]
    if ($queries -eq 2) {
        $proof = @($Repository,$Workflow,$RunId,$JobId,$Revision,$Conclusion,$results[0],$results[1]) | ConvertTo-Json -Compress
        $digest = [Convert]::ToHexStringLower([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($proof)))
        $feedback = Invoke-LocalProbe probe-verify @{task=$Revision; signal=$signal; winner=$winner; evidence=$digest}
    }
}
[ordered]@{scope=$scopeName; task=$Revision; job=$JobId; decision=$pin; diagnosis=$diagnosis
    queries=$queries; first_hit=[bool]$results[$first]; elapsed_ms=$elapsed; feedback=$feedback} | ConvertTo-Json -Depth 5 -Compress
