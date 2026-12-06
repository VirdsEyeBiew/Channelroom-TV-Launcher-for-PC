param(
    [Parameter(Mandatory)][string]$MakeNsis,
    [Parameter(Mandatory)][string]$Go,
    [Parameter(Mandatory)][string]$WebViewBootstrapper,
    [string]$RuntimeDirectory,
    [string]$WebViewBridge,
    [string]$OutputDirectory = (Join-Path $PSScriptRoot '../dist')
)

$ErrorActionPreference = 'Stop'
$MakeNsis = (Resolve-Path -LiteralPath $MakeNsis).Path
$Go = (Resolve-Path -LiteralPath $Go).Path
$WebViewBootstrapper = (Resolve-Path -LiteralPath $WebViewBootstrapper).Path
$source = Join-Path $PSScriptRoot '../TvLauncher-1.5'
$archive = Join-Path $PSScriptRoot 'runtime.zip'
$output = New-Item -ItemType Directory -Force -Path $OutputDirectory
$staging = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ('cr-' + [IO.Path]::GetRandomFileName()))
$stagingPath = $staging.FullName
Copy-Item -Path (Join-Path $PSScriptRoot 'installer/*') -Destination $stagingPath
Copy-Item -LiteralPath $WebViewBootstrapper -Destination (Join-Path $stagingPath 'webview.exe')
$payload = New-Item -ItemType Directory -Path (Join-Path $stagingPath 'payload')
$runtime = New-Item -ItemType Directory -Path (Join-Path $payload.FullName 'runtime')
if (Test-Path -LiteralPath $archive -PathType Leaf) {
    Expand-Archive -LiteralPath $archive -DestinationPath $runtime.FullName
} elseif ($RuntimeDirectory) {
    Get-ChildItem -LiteralPath $RuntimeDirectory | Where-Object Name -ne 'app' |
        Copy-Item -Destination $runtime.FullName -Recurse
} else {
    throw 'Provide pack/runtime.zip or specify the extracted Windows runtime directory.'
}
if ($WebViewBridge) {
    $bridgeDirectory = New-Item -ItemType Directory -Force -Path (Join-Path $runtime.FullName 'webview2')
    Copy-Item -LiteralPath (Resolve-Path -LiteralPath $WebViewBridge).Path -Destination (Join-Path $bridgeDirectory.FullName 'ChannelroomWebView.dll') -Force
}
if (!(Test-Path -LiteralPath (Join-Path $runtime.FullName 'pythonw.exe')) -or
    !(Test-Path -LiteralPath (Join-Path $runtime.FullName 'webview2/ChannelroomWebView.dll'))) {
    throw 'The runtime must contain Windows Python and the Channelroom WebView2 bridge.'
}

# Build the app from this checkout even when the supplied runtime has an older app.
$app = Join-Path $runtime.FullName 'app'
if (Test-Path -LiteralPath $app) {
    Move-Item -LiteralPath $app -Destination (Join-Path $stagingPath 'previous-app')
}
Copy-Item -LiteralPath $source -Destination $app -Recurse
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'start.py') -Destination $runtime.FullName -Force
Copy-Item -LiteralPath (Join-Path $source 'README.md') -Destination $payload.FullName

$env:GOCACHE = Join-Path $output.FullName '.go-cache'
$env:GOOS = 'windows'
$env:GOARCH = 'amd64'
& $Go build -trimpath -ldflags '-H=windowsgui' -o (Join-Path $payload.FullName 'Channelroom.exe') (Join-Path $PSScriptRoot 'portable_windows.go')
if ($LASTEXITCODE) { throw "Go build failed with exit code $LASTEXITCODE." }
$versionLine = Select-String -LiteralPath (Join-Path $source 'modules/channelroom_release.py') -Pattern '^VERSION = "([0-9.]+)"$'
if (!$versionLine) { throw 'Could not read the Channelroom application version.' }
$version = $versionLine.Matches[0].Groups[1].Value
$setup = Join-Path $output.FullName 'Channelroom-Setup-x64.exe'
Push-Location -LiteralPath $stagingPath
try {
    & $MakeNsis '/V2' "/DVERSION=$version" "/DOUTPUT=$setup" 'setup.nsi'
    if ($LASTEXITCODE) { throw "NSIS build failed with exit code $LASTEXITCODE." }
} finally {
    Pop-Location
}
Get-Item -LiteralPath $setup
