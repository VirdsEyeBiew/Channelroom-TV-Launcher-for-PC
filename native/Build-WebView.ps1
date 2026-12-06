param(
    [Parameter(Mandatory)][string]$SdkInclude,
    [Parameter(Mandatory)][string]$VcVars,
    [Parameter(Mandatory)][string]$Output
)

$ErrorActionPreference = 'Stop'
$include = (Resolve-Path -LiteralPath $SdkInclude).Path
$vc = (Resolve-Path -LiteralPath $VcVars).Path
$destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
if (!(Test-Path -LiteralPath (Join-Path $include 'WebView2.h'))) {
    throw 'The SDK include directory must contain WebView2.h.'
}

$stage = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ('cr-web-' + [IO.Path]::GetRandomFileName()))
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'host.c'), (Join-Path $PSScriptRoot 'host_iids.h') -Destination $stage.FullName
$script = Join-Path $PSScriptRoot '../TvLauncher-1.5/assets/player-keys.js'
$literals = Get-Content -LiteralPath $script -Encoding UTF8 | ForEach-Object {
    'L' + (ConvertTo-Json -InputObject ($_ + "`n") -Compress -EscapeHandling EscapeNonAscii)
}
Set-Content -LiteralPath (Join-Path $stage.FullName 'player_keys.h') -Value $literals -Encoding ascii

$variables = & $env:ComSpec /d /c "call `"$vc`" >nul && set"
if ($LASTEXITCODE) { throw "MSVC setup failed with exit code $LASTEXITCODE." }
foreach ($line in $variables) {
    if ($line -match '^(PATH|INCLUDE|LIB|LIBPATH)=(.*)$') {
        [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], 'Process')
    }
}
Push-Location -LiteralPath $stage.FullName
try {
    & cl.exe /nologo /LD /O2 /utf-8 "/I$include" host.c /link "/OUT:$destination" ole32.lib shlwapi.lib user32.lib uuid.lib
    if ($LASTEXITCODE) { throw "WebView2 bridge build failed with exit code $LASTEXITCODE." }
} finally {
    Pop-Location
}
Get-Item -LiteralPath $destination
