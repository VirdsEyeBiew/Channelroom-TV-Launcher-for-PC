param([Parameter(Mandatory=$true)][string]$InstallRoot, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath($InstallRoot)
$launcher = Join-Path $root 'Channelroom.exe'
$runtime = (Join-Path $root 'runtime') + '\'

function Get-OwnedProcesses {
    Get-CimInstance Win32_Process -Filter "SessionId = $((Get-Process -Id $PID).SessionId)" |
        Where-Object { $_.ExecutablePath -and ($_.ExecutablePath -eq $launcher -or
            $_.ExecutablePath.StartsWith($runtime, [StringComparison]::OrdinalIgnoreCase)) }
}

function Test-LauncherAvailable {
    if (![IO.File]::Exists($launcher)) { return $true }
    try {
        $handle = [IO.File]::Open($launcher, 'Open', 'ReadWrite', 'None')
        $handle.Dispose()
        return $true
    } catch [IO.IOException] { return $false }
}

try {
    $owned = @(Get-OwnedProcesses)
    if ($CheckOnly) {
        if ($owned.Count -or !(Test-LauncherAvailable)) { exit 10 }
        exit 0
    }
    foreach ($entry in $owned) {
        try {
            $process = Get-Process -Id $entry.ProcessId -ErrorAction SilentlyContinue
            if ($process -and $process.Path -eq $entry.ExecutablePath -and $process.MainWindowHandle) {
                [void]$process.CloseMainWindow()
            }
        } catch {
            # Recheck ownership below if the process exits while its window is queried.
            Write-Output $_.Exception.Message
        }
    }
    if ($owned.Count) { Start-Sleep -Seconds 2 }
    $deadline = [DateTime]::UtcNow.AddSeconds(12)
    do {
        $owned = @(Get-OwnedProcesses)
        if (!$owned.Count -and (Test-LauncherAvailable)) { exit 0 }
        foreach ($entry in $owned) {
            try {
                $process = Get-Process -Id $entry.ProcessId -ErrorAction SilentlyContinue
                if ($process -and $process.Path -eq $entry.ExecutablePath) {
                    $process.Kill()
                }
            } catch {
                Write-Output $_.Exception.Message
            }
        }
        Start-Sleep -Milliseconds 300
    } while ([DateTime]::UtcNow -lt $deadline)
    Write-Output "Channelroom files are still in use in $root"
    exit 1
} catch {
    Write-Output $_.Exception.Message
    exit 1
}
