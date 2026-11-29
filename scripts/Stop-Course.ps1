$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$statePath=Join-Path $projectRoot 'web\build\course-local\runtime.json'
if (-not (Test-Path -LiteralPath $statePath)) { Write-Host 'No hay una ejecución local registrada.'; return }
$stateJson=Get-Content -LiteralPath $statePath -Raw
$state=$stateJson | ConvertFrom-Json
$originalStamp=[regex]::Match($stateJson,'"startedAt"\s*:\s*"([^"]+)"').Groups[1].Value
if (-not $originalStamp) { throw 'Registro de ejecución inválido; no se detiene ningún proceso.' }
$running=Get-CimInstance Win32_Process -Filter "ProcessId = $([int]$state.pid)"
if (-not $running) { Write-Host 'La ejecución registrada ya terminó.'; return }
$expected=(Join-Path $PSScriptRoot 'course-runtime.mjs').Replace('\','/')
$actual=$running.CommandLine.Replace('\','/')
$difference=[Math]::Abs((([DateTime]$running.CreationDate).ToUniversalTime()-([DateTime]$state.startedAt).ToUniversalTime()).TotalSeconds)
if ($actual.IndexOf($expected,[StringComparison]::OrdinalIgnoreCase) -lt 0 -or $difference -gt 5) {
    throw 'El PID ya no corresponde a esta ejecución. No se detiene ningún proceso.'
}
# Only the verified runtime consumes this request and shuts down its owned children.
$request=@{pid=[int]$state.pid;startedAt=$originalStamp} | ConvertTo-Json
[System.IO.File]::WriteAllText((Join-Path (Split-Path $statePath -Parent) 'stop-request.json'),$request,[System.Text.UTF8Encoding]::new($false))
for ($attempt=0;$attempt -lt 50;$attempt++) {
    if (-not (Get-Process -Id ([int]$state.pid) -ErrorAction SilentlyContinue)) {
        Write-Host 'Se detuvo la ejecución de curso registrada; los archivos locales se conservan.'; return
    }
    Start-Sleep -Milliseconds 300
}
throw 'El runtime no respondió a la parada. No se detiene ningún otro proceso; revisa su terminal.'
