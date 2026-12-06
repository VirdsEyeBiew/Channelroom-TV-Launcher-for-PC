param([Parameter(Mandatory=$true)][string]$InstallRoot)
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
public static class ChannelroomShell {
    [DllImport("shell32.dll", CharSet=CharSet.Unicode)]
    public static extern void SHChangeNotify(int eventId, uint flags, string path, System.IntPtr unused);
}
'@
$shell = New-Object -ComObject WScript.Shell
$target = [IO.Path]::GetFullPath((Join-Path $InstallRoot 'Channelroom.exe'))
$folders = @([Environment]::GetFolderPath('DesktopDirectory'), [Environment]::GetFolderPath('CommonDesktopDirectory'), (Join-Path $env:USERPROFILE 'Desktop'))
foreach ($cloud in @($env:OneDrive, $env:OneDriveCommercial, $env:OneDriveConsumer)) {
    if ($cloud) { $folders += Join-Path $cloud 'Desktop' }
}
foreach ($folder in ($folders | Where-Object { $_ } | Select-Object -Unique)) {
    if (!(Test-Path -LiteralPath $folder -PathType Container)) { continue }
    foreach ($link in Get-ChildItem -LiteralPath $folder -Filter '*.lnk' -File -Force) {
        $destination = $shell.CreateShortcut($link.FullName).TargetPath
        if ($destination -and [IO.Path]::IsPathRooted($destination) -and [IO.Path]::GetFullPath($destination) -eq $target) {
            Remove-Item -LiteralPath $link.FullName -Force
            [ChannelroomShell]::SHChangeNotify(4, 0x1005, $link.FullName, [IntPtr]::Zero)
        }
    }
    # Refresh even when a previous uninstall already removed the .lnk on disk.
    [ChannelroomShell]::SHChangeNotify(0x1000, 0x1005, $folder, [IntPtr]::Zero)
}
exit 0
