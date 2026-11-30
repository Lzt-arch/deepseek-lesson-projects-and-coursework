$studyRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$studyPython = Join-Path (Split-Path -Parent $studyRoot) '.venv\Scripts\python.exe'
$studyServer = Join-Path $studyRoot 'scripts\learning_server.py'
try { $response = Invoke-WebRequest 'http://127.0.0.1:8055/api/status' -TimeoutSec 2 -UseBasicParsing } catch {
  Start-Process -FilePath $studyPython -ArgumentList @('"' + $studyServer + '"') -WorkingDirectory $studyRoot -WindowStyle Hidden
  Start-Sleep -Seconds 2
}
Start-Process 'http://127.0.0.1:8055'
