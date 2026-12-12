[CmdletBinding()]
param(
    [ValidateRange(10, 3600)]
    [int]$IntervalSeconds = 30,
    [switch]$Once
)

$ErrorActionPreference = "Stop"
$TargetBranch = "Working-branch"
$Remote = "origin"

function Invoke-Git {
    param([Parameter(Mandatory = $true)][string[]]$GitArgs)
    $output = & git @GitArgs 2>&1
    $exitCode = $LASTEXITCODE
    [pscustomobject]@{
        ExitCode = $exitCode
        Output   = ($output | Out-String).Trim()
    }
}

$rootResult = Invoke-Git -GitArgs @("rev-parse", "--show-toplevel")
if ($rootResult.ExitCode -ne 0 -or [string]::IsNullOrWhiteSpace($rootResult.Output)) {
    throw "Run this script from inside an ExportSarthi Git working tree."
}
$RepoRoot = $rootResult.Output
Set-Location -LiteralPath $RepoRoot

$branchResult = Invoke-Git -GitArgs @("branch", "--show-current")
if ($branchResult.ExitCode -ne 0) { throw "Could not determine the current Git branch." }
if ($branchResult.Output -ne $TargetBranch) {
    throw "Safety stop: current branch is '$($branchResult.Output)'. This watcher only operates on '$TargetBranch'."
}

$pausePathResult = Invoke-Git -GitArgs @("rev-parse", "--git-path", "exportsarthi-sync.pause")
if ($pausePathResult.ExitCode -ne 0) { throw "Could not resolve Git metadata path." }
$PausePath = $pausePathResult.Output
if (-not [System.IO.Path]::IsPathRooted($PausePath)) {
    $PausePath = Join-Path $RepoRoot $PausePath
}

Write-Host ""
Write-Host "ExportSarthi Git sync watcher" -ForegroundColor Cyan
Write-Host "Repository : $RepoRoot"
Write-Host "Branch     : $TargetBranch"
Write-Host "Remote     : $Remote"
Write-Host "Interval   : $IntervalSeconds seconds"
Write-Host "Pause file : $PausePath"
Write-Host "Stop       : Ctrl+C"
Write-Host ""

do {
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $refspec = "+refs/heads/$TargetBranch" + ":refs/remotes/$Remote/$TargetBranch"
    $fetch = Invoke-Git -GitArgs @("fetch", "--prune", $Remote, $refspec)

    if ($fetch.ExitCode -ne 0) {
        Write-Host "[$timestamp] FETCH FAILED: $($fetch.Output)" -ForegroundColor Red
    }
    elseif (Test-Path -LiteralPath $PausePath) {
        Write-Host "[$timestamp] FETCHED; AUTO-PULL PAUSED by sentinel file." -ForegroundColor Yellow
    }
    else {
        $status = Invoke-Git -GitArgs @("status", "--porcelain=v1", "--untracked-files=all")
        if ($status.ExitCode -ne 0) {
            Write-Host "[$timestamp] STATUS CHECK FAILED: $($status.Output)" -ForegroundColor Red
        }
        elseif (-not [string]::IsNullOrWhiteSpace($status.Output)) {
            Write-Host "[$timestamp] FETCHED; PULL DEFERRED because local edits/untracked files exist." -ForegroundColor Yellow
        }
        else {
            $counts = Invoke-Git -GitArgs @("rev-list", "--left-right", "--count", "HEAD...$Remote/$TargetBranch")
            if ($counts.ExitCode -ne 0) {
                Write-Host "[$timestamp] AHEAD/BEHIND CHECK FAILED: $($counts.Output)" -ForegroundColor Red
            }
            else {
                $parts = @($counts.Output -split "\s+" | Where-Object { $_ -ne "" })
                $ahead = [int]$parts[0]
                $behind = [int]$parts[1]

                if ($behind -gt 0 -and $ahead -eq 0) {
                    $merge = Invoke-Git -GitArgs @("merge", "--ff-only", "$Remote/$TargetBranch")
                    if ($merge.ExitCode -eq 0) {
                        $latest = Invoke-Git -GitArgs @("log", "-1", "--format=%h %s")
                        Write-Host "[$timestamp] UPDATED LOCAL FILES: $($latest.Output)" -ForegroundColor Green
                    }
                    else {
                        Write-Host "[$timestamp] FAST-FORWARD STOPPED: $($merge.Output)" -ForegroundColor Red
                        Write-Host "Resolve manually; watcher will not reset or force-update work." -ForegroundColor Yellow
                    }
                }
                elseif ($ahead -gt 0 -and $behind -gt 0) {
                    Write-Host "[$timestamp] BRANCH DIVERGED (ahead $ahead / behind $behind). Manual rebase required." -ForegroundColor Yellow
                }
                elseif ($ahead -gt 0) {
                    Write-Host "[$timestamp] LOCAL COMMITS AWAITING PUSH (ahead $ahead). No pull attempted." -ForegroundColor Yellow
                }
                else {
                    Write-Host "[$timestamp] UP TO DATE." -ForegroundColor DarkGray
                }
            }
        }
    }

    if ($Once) { break }
    Start-Sleep -Seconds $IntervalSeconds
} while ($true)
