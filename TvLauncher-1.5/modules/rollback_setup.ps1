param(
    [string]$Installer,
    [string]$ConfigPath,
    [int]$LauncherPid,
    [string]$TargetVersion,
    [string]$Digest
)

$ErrorActionPreference = 'Stop'
$backup = $null
$root = $null
$paused = $false
$success = $false
$originalConfig = $null
$registry = $null
$exchange = $env:CHANNELROOM_HANDOFF
$closing = $false
$launcherClosed = $false
$registryPath = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\Channelroom'
try {
    if (!$exchange -or !(Test-Path -LiteralPath $exchange -PathType Container)) {
        throw 'The rollback handoff folder is unavailable.'
    }
    $launcher = Get-Process -Id $LauncherPid -ErrorAction SilentlyContinue
    if (!$launcher) {
        throw 'The running Channelroom session could not be found.'
    }
    $stream = [IO.File]::OpenRead($Installer)
    $sha256 = [Security.Cryptography.SHA256]::Create()
    try {
        $actualDigest = [BitConverter]::ToString($sha256.ComputeHash($stream)).Replace('-', '')
    } finally {
        $sha256.Dispose()
        $stream.Dispose()
    }
    if ($actualDigest -ne $Digest) {
        throw 'Installer verification failed.'
    }
    $hkcu = [Microsoft.Win32.RegistryKey]::OpenBaseKey('CurrentUser', 'Registry32')
    $registry = $hkcu.OpenSubKey($registryPath, $true)
    $originalVersion = $registry.GetValue('DisplayVersion')
    $root = $hkcu.OpenSubKey('Software\ChannelroomSetup').GetValue('Path')
    $exe = Join-Path $root 'Channelroom.exe'
    if (!(Test-Path -LiteralPath $exe -PathType Leaf) -or
        [version]$originalVersion -le [version]$TargetVersion) {
        throw 'The installed version changed. Open Channelroom and select a release again.'
    }
    $backup = Join-Path $root ('rollback-' + [guid]::NewGuid())
    New-Item -ItemType Directory -Path $backup | Out-Null
    Copy-Item -LiteralPath $exe, (Join-Path $root 'Uninstall.exe') -Destination $backup
    $pausedConfig = [IO.File]::ReadAllBytes((Join-Path (Split-Path $Installer) 'rollback.ini'))
    [IO.File]::WriteAllText((Join-Path $exchange 'ready'), '')
    $deadline = [DateTime]::UtcNow.AddSeconds(60)
    while (!(Test-Path -LiteralPath (Join-Path $exchange 'continue'))) {
        if ($launcher.HasExited -or [DateTime]::UtcNow -ge $deadline) {
            throw 'The running app did not finish the rollback handoff.'
        }
        Start-Sleep -Milliseconds 150
    }
    [IO.File]::WriteAllText((Join-Path $exchange 'closing'), '')
    $closing = $true
    if (!$launcher.WaitForExit(20000)) {
        throw 'Channelroom is still open.'
    }
    $launcherClosed = $true
    [IO.Directory]::Move((Join-Path $root 'runtime'), (Join-Path $backup 'runtime'))

    if (Test-Path -LiteralPath $ConfigPath) {
        $originalConfig = [IO.File]::ReadAllBytes($ConfigPath)
    }
    $paused = $true
    [IO.File]::WriteAllBytes($ConfigPath, $pausedConfig)
    # Released installers compare DisplayVersion before replacing the application.
    $registry.SetValue('DisplayVersion', '0.0.0')
    Remove-Item Env:CHANNELROOM_HANDOFF -ErrorAction SilentlyContinue
    $process = Start-Process -FilePath $Installer -ArgumentList '/S', '/CHANNELROOMUPDATE' -PassThru
    $process.WaitForExit()
    if ($process.ExitCode -ne 0 -or $registry.GetValue('DisplayVersion') -ne $TargetVersion) {
        throw "Setup exited with code $($process.ExitCode)."
    }
    $success = $true
} catch {
    $failure = $_.Exception.Message
    if (!$closing -and $exchange -and (Test-Path -LiteralPath $exchange -PathType Container)) {
        [IO.File]::WriteAllText((Join-Path $exchange 'error'), $failure)
        exit 1
    }
    try {
        if ($backup -and (Test-Path -LiteralPath (Join-Path $backup 'runtime'))) {
            $runtime = Join-Path $root 'runtime'
            if (Test-Path -LiteralPath $runtime) {
                [IO.Directory]::Move($runtime, (Join-Path $backup 'failed-runtime'))
            }
            [IO.Directory]::Move((Join-Path $backup 'runtime'), $runtime)
            Copy-Item -LiteralPath (Join-Path $backup 'Channelroom.exe'), (Join-Path $backup 'Uninstall.exe') -Destination $root -Force
            $registry.SetValue('DisplayVersion', $originalVersion)
        }
        if ($paused) {
            if ($null -eq $originalConfig) {
                [IO.File]::Delete($ConfigPath)
            } else {
                [IO.File]::WriteAllBytes($ConfigPath, $originalConfig)
            }
        }
        if ($launcherClosed -and $exe) {
            Remove-Item Env:CHANNELROOM_HANDOFF -ErrorAction SilentlyContinue
            Start-Process -FilePath $exe
        }
    } catch {
        $failure += "`nRecovery files are in $backup. $($_.Exception.Message)"
    }
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show($failure, 'Channelroom rollback could not finish')
} finally {
    if ($registry) { $registry.Dispose() }
    if (($success -or !$closing) -and $backup) {
        # This unique directory was created by this invocation.
        Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction SilentlyContinue
    }
}
