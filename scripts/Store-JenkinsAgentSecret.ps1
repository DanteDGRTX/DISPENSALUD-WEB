$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$privateDirectory=Join-Path $projectRoot 'data\aws-quality-private'
[void](New-Item -ItemType Directory -Path $privateDirectory -Force)
$accountName=[Security.Principal.WindowsIdentity]::GetCurrent().Name
& icacls.exe $privateDirectory /inheritance:r /grant:r ($accountName+':(OI)(CI)F') 'SYSTEM:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'No se pudo proteger la carpeta privada.' }
$privateFile=Join-Path $privateDirectory 'agent.secret'
if (-not (Test-Path -LiteralPath $privateFile)) { [void](New-Item -ItemType File -Path $privateFile) }
& icacls.exe $privateFile /inheritance:r /grant:r ($accountName+':F') 'SYSTEM:F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'No se pudo proteger el archivo privado.' }
$protectedValue=Read-Host 'Pega SOLO el secreto del nodo dispensalud-ci (entrada oculta)' -AsSecureString
$privatePointer=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($protectedValue)
try {
    $privateValue=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($privatePointer).Trim()
    if ($privateValue -notmatch '^[a-fA-F0-9]{64}$') { throw 'Se requiere solo el secreto hexadecimal de 64 caracteres, sin el comando Java.' }
    [IO.File]::WriteAllText($privateFile,$privateValue,(New-Object Text.UTF8Encoding($false)))
    Write-Output 'Secreto del agente guardado localmente con ACL privada. Valor no mostrado y sin conexiones AWS.'
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($privatePointer)
    Remove-Variable privateValue -ErrorAction SilentlyContinue
    $protectedValue.Dispose()
}
