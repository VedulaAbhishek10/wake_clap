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
& $VPy -m pip install -q -e .
& $VPy -m pip install -q -U "yt-dlp[default]"   # YouTube changes often

Write-Host "==> voice: $Voice"
$env:WAKE_CLAP_VOICE_NAME = $Voice
& $VPy -m wake_clap download-voice

Write-Host "==> start at login"
& $VPy -m wake_clap install-service
Write-Host "Done. Clap twice to start. If something doesn't work: .venv\Scripts\wake-clap doctor"
Write-Host "Windows asks for Microphone access the first time: allow it"
Write-Host "(Settings > Privacy > Microphone > Let desktop apps access your microphone)."
