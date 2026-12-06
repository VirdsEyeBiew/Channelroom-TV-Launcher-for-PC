param([Parameter(Mandatory=$true)][string]$PortableFolder)
$ErrorActionPreference = 'Stop'
$payload = (Resolve-Path $PortableFolder).Path
foreach ($file in @('Channelroom.exe','runtime/pythonw.exe','runtime/start.py','runtime/webview2/WebView2Loader.dll','runtime/webview2/ChannelroomWebView.dll','runtime/app/modules/channelroom_release.py')) {
    if (!(Test-Path (Join-Path $payload $file))) { throw "Incomplete portable build. Missing $file" }
}
$bootstrap = Join-Path $PSScriptRoot 'webview.exe'
Invoke-WebRequest 'https://go.microsoft.com/fwlink/p/?LinkId=2124703' -OutFile $bootstrap
$sig = Get-AuthenticodeSignature $bootstrap
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation,') { throw 'WebView2 installer signature verification failed.' }
$command = Get-Command makensis.exe -ErrorAction SilentlyContinue
$compiler = if ($command) { $command.Source } else { "${env:ProgramFiles(x86)}\NSIS\makensis.exe" }
& $compiler "/DPAYLOAD=$payload" (Join-Path $PSScriptRoot 'Channelroom.nsi')
if ($LASTEXITCODE -ne 0) { throw "Installer compilation failed ($LASTEXITCODE)." }
