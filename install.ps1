# Downloads the latest CrashTest for Windows, checks it, installs it for this user only, and opens it.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$from = 'https://github.com/pranavshantagiri/crashtest/releases/latest/download/CrashTest-Windows-Setup.exe'
$folder = Join-Path ([IO.Path]::GetTempPath()) ('crashtest-' + [guid]::NewGuid())
New-Item -ItemType Directory $folder | Out-Null
try {
    $file = Join-Path $folder 'CrashTest-Windows-Setup.exe'
    Write-Host 'Downloading CrashTest...'
    Invoke-WebRequest $from -OutFile $file -UseBasicParsing
    Invoke-WebRequest "$from.sha256" -OutFile "$file.sha256" -UseBasicParsing
    $expected = ((Get-Content "$file.sha256" -Raw).Trim() -split '\s+')[0]
    if ((Get-FileHash $file -Algorithm SHA256).Hash -ne $expected) { throw 'The download is damaged. Nothing was installed. Please try again.' }
    Write-Host 'Installing...'
    $setup = Start-Process $file '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
    if ($setup.ExitCode) { throw "The installer stopped with code $($setup.ExitCode)." }
    Start-Process (Join-Path $env:LOCALAPPDATA 'Programs\CrashTest\CrashTest.exe')
    Write-Host 'Done. CrashTest is opening in your browser. Next time, open it from the Start menu.'
} finally { Remove-Item $folder -Recurse -Force -ErrorAction SilentlyContinue }
