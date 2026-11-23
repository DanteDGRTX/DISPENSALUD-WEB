param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Preparar','ConfigurarIA','Activar','Estado','Revertir','Diagnostico')]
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
foreach ($requiredPath in @($plink,$pscp,$ClaveSSH)) {
    if (-not (Test-Path -LiteralPath $requiredPath -PathType Leaf)) { throw "Falta archivo requerido: $requiredPath" }
}
$packageDirectory=Join-Path $projectRoot 'build\ci\package'
$manifestPath=Join-Path $packageDirectory 'aws-upload.json'
if (-not (Test-Path -LiteralPath $manifestPath)) { throw 'Primero genera el instalador con scripts/build_aws_installer.py.' }
$metadata=Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if ($metadata.runtime.file -ne 'dispensalud-local.tar.gz' -or $metadata.installer.file -ne 'dispensalud-instalador.tar.gz') { throw 'Nombres de paquete inesperados.' }
foreach ($item in @($metadata.runtime,$metadata.installer)) {
    if ($item.sha256 -notmatch '^[a-f0-9]{64}$') { throw 'SHA-256 no valido.' }
    $localArtifact=Join-Path $packageDirectory $item.file
    if ((Get-FileHash -LiteralPath $localArtifact -Algorithm SHA256).Hash.ToLowerInvariant() -ne $item.sha256) { throw "El paquete cambio: $($item.file)" }
}
$remoteTarget="ubuntu@$Servidor"
$remoteHelper='/home/ubuntu/dispensalud-instalador/deploy/integrated/install.py'
function Invoke-AwsCommand([string]$CommandText) {
    & $plink -batch -i $ClaveSSH $remoteTarget $CommandText
    if ($LASTEXITCODE -ne 0) { throw "El paso remoto termino con codigo $LASTEXITCODE. Conserva la salida para revisar." }
}
switch ($Paso) {
    'Preparar' {
        $runtimePath=Join-Path $packageDirectory $metadata.runtime.file
        $kitPath=Join-Path $packageDirectory $metadata.installer.file
        & $pscp -batch -i $ClaveSSH $runtimePath ($runtimePath+'.sha256') $kitPath ($kitPath+'.sha256') ($remoteTarget+':/home/ubuntu/')
        if ($LASTEXITCODE -ne 0) { throw 'No se completo la transferencia.' }
        $extractCommand='cd /home/ubuntu && sha256sum -c dispensalud-local.tar.gz.sha256 && sha256sum -c dispensalud-instalador.tar.gz.sha256 && mkdir -p dispensalud-instalador && tar -xzf dispensalud-instalador.tar.gz -C dispensalud-instalador'
        Invoke-AwsCommand $extractCommand
        Invoke-AwsCommand "sudo -n python3 $remoteHelper preparar --sha256 $($metadata.runtime.sha256)"
    }
    'ConfigurarIA' {
        $privateAiConfig=Join-Path $projectRoot 'data\ai.local.json'
        if (-not (Test-Path -LiteralPath $privateAiConfig -PathType Leaf)) { throw 'Falta la configuracion local privada de Gemini.' }
        # The credential goes only through encrypted SSH stdin; never as arguments or console output.
        Get-Content -LiteralPath $privateAiConfig -Raw | & $plink -batch -i $ClaveSSH $remoteTarget "sudo -n python3 $remoteHelper configurar-ia --stdin"
        if ($LASTEXITCODE -ne 0) { throw 'No se completo la configuracion privada de IA.' }
    }
    'Activar' { Invoke-AwsCommand "sudo -n python3 $remoteHelper activar" }
    'Estado' { Invoke-AwsCommand "sudo -n python3 $remoteHelper estado" }
    'Diagnostico' { Invoke-AwsCommand "sudo -n python3 $remoteHelper diagnostico" }
    'Revertir' { Invoke-AwsCommand "sudo -n python3 $remoteHelper revertir" }
}
