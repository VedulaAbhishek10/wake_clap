# Sets up Wake Clap on Windows: a .venv with the Python packages, the Piper
# voice, and a shortcut in your Startup folder so it listens for claps from
# login (no window; logs go to %TEMP%\wake-clap\wake-clap.log).
#
#   powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Voice = if ($env:WAKE_CLAP_VOICE_NAME) { $env:WAKE_CLAP_VOICE_NAME } else { "en_GB-alan-medium" }
Set-Location $Here

$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) { $Python = "py"; $PyArgs = @("-3") } else { $Python = "python"; $PyArgs = @() }
if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
    throw "missing: Python 3.9+ (https://www.python.org/downloads/)"
}
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    Write-Warning "Claude Code (claude) not found on PATH"
}
if (-not (Get-Command mpv -ErrorAction SilentlyContinue)) {
    Write-Host "note: for Back In Black from YouTube without a browser tab, install mpv" `
               "(winget install mpv). Or have the Spotify app installed."
}

Write-Host "==> Python packages (.venv)"
if (-not (Test-Path .venv)) { & $Python @PyArgs -m venv .venv }
$VPy = Join-Path $Here ".venv\Scripts\python.exe"
& $VPy -m pip install -q -r requirements.txt
& $VPy -m pip install -q -U "yt-dlp[default]"   # YouTube changes often

Write-Host "==> voice: $Voice"
if (-not (Test-Path "voices\$Voice.onnx")) {
    $Piper = "piper_tts"
    & $VPy -c "import piper_tts" 2>$null
    if ($LASTEXITCODE -ne 0) { $Piper = "piper" }
    & $VPy -m "$Piper.download_voices" $Voice --data-dir voices
}

Write-Host "==> start at login"
$VPyw = Join-Path $Here ".venv\Scripts\pythonw.exe"
$Startup = [Environment]::GetFolderPath("Startup")
$Shell = New-Object -ComObject WScript.Shell
$Link = $Shell.CreateShortcut((Join-Path $Startup "Wake Clap.lnk"))
$Link.TargetPath = $VPyw
$Link.Arguments = "`"$(Join-Path $Here 'clap_detector.py')`""
$Link.WorkingDirectory = $Here
$Link.Save()

Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'" |
    Where-Object { $_.CommandLine -like "*clap_detector.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Process -FilePath $VPyw -ArgumentList "`"$(Join-Path $Here 'clap_detector.py')`"" -WorkingDirectory $Here

Write-Host "Done. Clap twice to start. Logs: $env:TEMP\wake-clap\wake-clap.log"
Write-Host "Windows asks for Microphone access the first time: allow it"
Write-Host "(Settings > Privacy > Microphone > Let desktop apps access your microphone)."
