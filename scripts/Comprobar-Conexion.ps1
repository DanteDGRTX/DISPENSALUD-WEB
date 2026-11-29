param([string]$Salida)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Net.Http
if($PSVersionTable.PSVersion.Major -lt 6){[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12}
$kitRoot=Split-Path $PSScriptRoot -Parent
if(-not $Salida){$Salida=Join-Path $kitRoot ('resultados\servidor-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.json')}
$handler=New-Object System.Net.Http.HttpClientHandler
$handler.AllowAutoRedirect=$false
$client=New-Object System.Net.Http.HttpClient($handler)
$client.Timeout=[TimeSpan]::FromSeconds(20)
function Read-PublicStatus([string]$Path) {
    $url='https://www.dispensalud.site'+$Path
    try {
        $response=$client.GetAsync($url).GetAwaiter().GetResult()
        try {
            $healthy=$null
            if($Path -eq '/salud/' -and [int]$response.StatusCode -eq 200){
                $body=$response.Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json
                $healthy=$body.status -eq 'ok'
            }
            return [ordered]@{url=$url;status=[int]$response.StatusCode;healthOk=$healthy}
        } finally {$response.Dispose()}
    } catch {return [ordered]@{url=$url;status=$null;error='No se pudo comprobar HTTPS/red o formato de respuesta.'}}
}
try {
    $health=Read-PublicStatus '/salud/'
    $api=Read-PublicStatus '/api/devices/v1/'
    $routesReady=$health.status -eq 200 -and $health.healthOk -and $api.status -eq 401
    $report=[ordered]@{checkedAt=(Get-Date -Format 'o');health=$health;api=$api;protectedRoutesAvailable=$routesReady;
        firestoreVerified=$false;esp32Verified=$false;credentialsSent=$false}
    $destination=[IO.Path]::GetFullPath($Salida)
    New-Item -ItemType Directory -Path (Split-Path $destination -Parent) -Force | Out-Null
    $report | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $destination -Encoding utf8
    Write-Host ('Salud: '+$health.status+' | API sin token: '+$api.status)
    Write-Host ('Resultado guardado: '+$destination)
    if($routesReady){Write-Host 'RUTAS DISPONIBLES. Falta crear el equipo, comprobar Firestore y probar ESP32.';exit 0}
    if($api.status -eq 404){Write-Host 'FALTA DESPLEGAR LA API o revisar su proxy. No es un error de clave del ESP32.'}
    else {Write-Host 'RUTAS NO VERIFICADAS. Revisar servicio, HTTPS y dominio canonico antes de probar el equipo.'}
    exit 2
} finally {$client.Dispose();$handler.Dispose()}
