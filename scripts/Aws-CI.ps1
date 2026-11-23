param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Preparar','Estado','Diagnostico')]
    [string]$Paso,
    [ValidatePattern('^(?:\d{1,3}\.){3}\d{1,3}$')]
    [string]$Servidor='3.139.210.116',
    [string]$ClaveSSH=(Join-Path $env:USERPROFILE 'Downloads\Lab-nose.ppk')
)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$puttyDirectory=Join-Path $env:ProgramFiles 'PuTTY'
$plink=Join-Path $puttyDirectory 'plink.exe'
$pscp=Join-Path $puttyDirectory 'pscp.exe'
$remoteTarget="ubuntu@$Servidor"
foreach ($requiredPath in @($plink,$pscp,$ClaveSSH)) {
    if (-not (Test-Path -LiteralPath $requiredPath -PathType Leaf)) { throw "Falta archivo requerido: $requiredPath" }
}
function Invoke-CiCommand([string]$CommandText) {
    & $plink -batch -i $ClaveSSH $remoteTarget $CommandText
    if ($LASTEXITCODE -ne 0) { throw "El paso CI termino con codigo $LASTEXITCODE. Conserva el diagnostico filtrado." }
}
$remoteHelper='/opt/dispensalud-ci/manage.py'
switch ($Paso) {
    'Preparar' {
        $privateSecret=Join-Path $projectRoot 'data\aws-quality-private\agent.secret'
        if (-not (Test-Path -LiteralPath $privateSecret -PathType Leaf)) { throw 'Primero ejecuta scripts/Store-JenkinsAgentSecret.ps1.' }
        $packageDirectory=Join-Path $projectRoot 'build\ci\agent-package'
        $metadata=Get-Content -LiteralPath (Join-Path $packageDirectory 'agent-upload.json') -Raw | ConvertFrom-Json
        if ($metadata.file -ne 'dispensalud-ci-agent.tar.gz' -or $metadata.sha256 -notmatch '^[a-f0-9]{64}$') { throw 'Metadatos CI invalidos.' }
        $artifact=Join-Path $packageDirectory $metadata.file
        if ((Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLowerInvariant() -ne $metadata.sha256) { throw 'El kit CI cambio.' }
        & $pscp -batch -i $ClaveSSH $artifact ($artifact+'.sha256') ($remoteTarget+':/home/ubuntu/')
        if ($LASTEXITCODE -ne 0) { throw 'Transferencia CI incompleta.' }
        Invoke-CiCommand 'cd /home/ubuntu && sha256sum -c dispensalud-ci-agent.tar.gz.sha256 && mkdir -p dispensalud-ci-agent && tar -xzf dispensalud-ci-agent.tar.gz -C dispensalud-ci-agent'
        # Only the public kit is uploaded. The secret travels through encrypted SSH stdin.
        Get-Content -LiteralPath $privateSecret -Raw | & $plink -batch -i $ClaveSSH $remoteTarget 'sudo -n python3 /home/ubuntu/dispensalud-ci-agent/deploy/ci-agent/manage.py preparar --secret-stdin'
        if ($LASTEXITCODE -ne 0) { throw 'No se completo la preparacion/conexion CI; conservar el diagnostico filtrado.' }
        Invoke-CiCommand "sudo -n python3 $remoteHelper estado"
        Invoke-CiCommand 'systemctl is-active nginx dispensalud-web dispensalud-portal dispensalud-supervision && curl -fsS --max-time 15 https://www.dispensalud.site/salud/'
    }
    'Estado' { Invoke-CiCommand "sudo -n python3 $remoteHelper estado" }
    'Diagnostico' { Invoke-CiCommand "sudo -n python3 $remoteHelper diagnostico" }
}
