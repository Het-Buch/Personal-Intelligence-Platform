# Every five seconds: the memory of these programs with all that they started, the free memory of the laptop and its paging.
param([string]$Roots, [int]$Seconds, [string]$Out)
$until = (Get-Date).AddSeconds($Seconds)
'second,tree_mib,processes,database_processes,free_mib,pages_per_second,biggest_other,biggest_other_mib' | Out-File -Encoding ascii $Out
$begun = Get-Date
while ((Get-Date) -lt $until) {
    $next = (Get-Date).AddSeconds(5)
    $all = Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId, WorkingSetSize, Name
    $tree = @{}
    foreach ($root in $Roots.Split(',')) { $tree[[int]$root] = $true }
    do {
        $size = $tree.Count
        foreach ($one in $all) {
            if ($tree[[int]$one.ParentProcessId] -and [int]$one.ProcessId -ne $PID) { $tree[[int]$one.ProcessId] = $true }
        }
    } while ($tree.Count -gt $size)
    $ours = $all | Where-Object { $tree[[int]$_.ProcessId] }
    $others = $all | Where-Object { -not $tree[[int]$_.ProcessId] } | Group-Object Name | ForEach-Object {
        [pscustomobject]@{ Name = $_.Name; Sum = ($_.Group | Measure-Object WorkingSetSize -Sum).Sum } } |
        Sort-Object Sum -Descending | Select-Object -First 1
    $free = (Get-CimInstance Win32_OperatingSystem -Property FreePhysicalMemory).FreePhysicalMemory / 1024
    $paging = (Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory -Property PagesPersec).PagesPersec
    $sum = ($ours | Measure-Object WorkingSetSize -Sum).Sum / 1MB
    '{0:0},{1:0.0},{2},{3},{4:0},{5},{6},{7:0}' -f ((Get-Date) - $begun).TotalSeconds, $sum, @($ours).Count,
        @($ours | Where-Object Name -eq 'postgres.exe').Count, $free,
        $paging, $others.Name, ($others.Sum / 1MB) | Out-File -Encoding ascii -Append $Out
    $wait = ($next - (Get-Date)).TotalMilliseconds
    if ($wait -gt 0) { Start-Sleep -Milliseconds $wait }
}
