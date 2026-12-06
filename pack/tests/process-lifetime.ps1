# Run on Windows against a built portable layout, including its runtime folder.
param([Parameter(Mandatory=$true)][string]$Payload)
$ErrorActionPreference = 'Stop'
$fixture = Join-Path $env:TEMP ("channelroom-lifetime-" + [guid]::NewGuid())
$runtime = Join-Path $fixture runtime
$null = New-Item -ItemType Directory -Path $runtime
try {
    Copy-Item (Join-Path $Payload Channelroom.exe) $fixture
    foreach ($name in 'pythonw.exe','python312.dll','python3.dll','python312.zip','vcruntime140.dll','vcruntime140_1.dll','_winapi.pyd') {
        $file = Join-Path "$Payload\runtime" $name
        if (Test-Path $file) { Copy-Item $file $runtime }
    }
    @'
import os, sys, subprocess, time
from pathlib import Path
if len(sys.argv) == 1:
    worker = subprocess.Popen([sys.executable, __file__, "worker"])
    Path("pids").write_text(f"{os.getpid()} {worker.pid}")
    while not Path("exit").exists():
        time.sleep(.05)
else:
    time.sleep(90)
'@ | Set-Content (Join-Path $runtime start.py) -Encoding ASCII
    foreach ($mode in 'normal','runtime crash','supervisor termination') {
        $launcher = Start-Process (Join-Path $fixture Channelroom.exe) -PassThru
        $deadline = [DateTime]::UtcNow.AddSeconds(10)
        do {
            Start-Sleep -Milliseconds 100
            $ready = Test-Path "$runtime\pids"
        } until ($ready -or $launcher.HasExited -or [DateTime]::UtcNow -gt $deadline)
        if (!$ready) { throw "Runtime did not start during $mode" }
        $ids = (Get-Content "$runtime\pids") -split ' '
        $main = Get-Process -Id $ids[0]
        $worker = Get-Process -Id $ids[1]
        switch ($mode) {
            'normal' { Set-Content "$runtime\exit" 'exit' }
            'runtime crash' { $main.Kill() }
            'supervisor termination' { $launcher.Kill() }
        }
        foreach ($proc in $main,$worker,$launcher) {
            if (!$proc.WaitForExit(10000)) { throw "Process survived $mode" }
        }
        Remove-Item "$runtime\pids"
        if (Test-Path "$runtime\exit") { Remove-Item "$runtime\exit" }
    }
    Write-Output 'Passed normal exit, runtime crash and supervisor termination.'
} finally {
    if ($launcher -and !$launcher.HasExited) { $launcher.Kill(); $launcher.WaitForExit() }
    Remove-Item -Recurse -Force $fixture
}
