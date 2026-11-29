param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Preparar','Estado','Accesos','Tunel','Diagnostico')]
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
$remoteTarget="ubuntu@$Servidor"
$remoteHelper='/opt/dispensalud-quality/manage.py'
function Invoke-QualityCommand([string]$CommandText) {
    & $plink -batch -i $ClaveSSH $remoteTarget $CommandText
    if ($LASTEXITCODE -ne 0) { throw "El paso de calidad termino con codigo $LASTEXITCODE. Conserva la salida." }
}
switch ($Paso) {
    'Preparar' {
        Invoke-QualityCommand 'sudo -n test ! -f /etc/dispensalud-ci/state.json || { echo "CI ya registrado: usar Aws-CI.ps1 para conservar aislamiento y limites."; exit 1; }'
        $packageDirectory=Join-Path $projectRoot 'build\ci\quality-package'
        $metadata=Get-Content -LiteralPath (Join-Path $packageDirectory 'quality-upload.json') -Raw | ConvertFrom-Json
        if ($metadata.file -ne 'dispensalud-calidad.tar.gz' -or $metadata.sha256 -notmatch '^[a-f0-9]{64}$') { throw 'Metadatos de calidad invalidos.' }
        $artifact=Join-Path $packageDirectory $metadata.file
        if ((Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLowerInvariant() -ne $metadata.sha256) { throw 'El kit de calidad cambio.' }
        & $pscp -batch -i $ClaveSSH $artifact ($artifact+'.sha256') ($remoteTarget+':/home/ubuntu/')
        if ($LASTEXITCODE -ne 0) { throw 'No se completo la transferencia de calidad.' }
        $extract='cd /home/ubuntu && sha256sum -c dispensalud-calidad.tar.gz.sha256 && mkdir -p dispensalud-calidad && tar -xzf dispensalud-calidad.tar.gz -C dispensalud-calidad'
        Invoke-QualityCommand $extract
        Invoke-QualityCommand 'sudo -n python3 /home/ubuntu/dispensalud-calidad/deploy/quality-ec2/manage.py preparar'
        Invoke-QualityCommand "sudo -n python3 $remoteHelper estado"
        Invoke-QualityCommand 'systemctl is-active nginx dispensalud-supervision dispensalud-portal dispensalud-web && curl -fsS --max-time 15 https://www.dispensalud.site/salud/'
    }
    'Estado' { Invoke-QualityCommand "sudo -n python3 $remoteHelper estado" }
    'Diagnostico' { Invoke-QualityCommand "sudo -n python3 $remoteHelper diagnostico" }
    'Accesos' {
        # Capture secrets directly into a private local file, never print their values.
        $privateText=& $plink -batch -i $ClaveSSH $remoteTarget "sudo -n python3 $remoteHelper accesos"
        if ($LASTEXITCODE -ne 0) { throw 'No se pudieron recuperar los accesos privados.' }
        $privateJson=$privateText -join [Environment]::NewLine
        $parsedAccess=$privateJson | ConvertFrom-Json
        if (-not $parsedAccess.sonarAdminPassword) { throw 'Formato de accesos no valido.' }
        $privateDirectory=Join-Path $projectRoot 'data\aws-quality-private'
        [void](New-Item -ItemType Directory -Path $privateDirectory -Force)
        $accountName=[Security.Principal.WindowsIdentity]::GetCurrent().Name
        & icacls.exe $privateDirectory /inheritance:r /grant:r ($accountName+':(OI)(CI)F') 'SYSTEM:(OI)(CI)F' | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo proteger la carpeta privada.' }
        $privateFile=Join-Path $privateDirectory 'access.json'
        if (-not (Test-Path -LiteralPath $privateFile)) { [void](New-Item -ItemType File -Path $privateFile) }
        & icacls.exe $privateFile /inheritance:r /grant:r ($accountName+':F') 'SYSTEM:F' | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo proteger el archivo privado.' }
        [IO.File]::WriteAllText($privateFile,$privateJson,(New-Object Text.UTF8Encoding($false)))
        Write-Output "Accesos guardados en $privateFile. Abrir localmente; no copiar su contenido al chat."
    }
    'Tunel' {
        Write-Output 'Mantener esta terminal abierta. Jenkins: http://127.0.0.1:18080 | SonarQube: http://127.0.0.1:19000'
        & $plink -batch -N -i $ClaveSSH -L '127.0.0.1:18080:127.0.0.1:8080' -L '127.0.0.1:19000:127.0.0.1:9000' $remoteTarget
        if ($LASTEXITCODE -ne 0) { throw 'El tunel SSH termino con error.' }
    }
}
