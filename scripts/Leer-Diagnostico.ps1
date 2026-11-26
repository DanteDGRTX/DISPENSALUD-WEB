param(
    [Parameter(Mandatory=$true)][ValidatePattern('^COM[1-9][0-9]*$')][string]$Puerto,
    [ValidateRange(10,300)][int]$DuracionSegundos=90,
    [string]$Salida
)
$ErrorActionPreference='Stop'
$kitRoot=Split-Path $PSScriptRoot -Parent
if(-not $Salida){$Salida=Join-Path $kitRoot ('resultados\diagnostico-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.txt')}
$destination=[IO.Path]::GetFullPath($Salida)
New-Item -ItemType Directory -Path (Split-Path $destination -Parent) -Force | Out-Null
$serial=New-Object System.IO.Ports.SerialPort($Puerto,115200,'None',8,'One')
$serial.ReadTimeout=250
$serial.WriteTimeout=1000
$serial.DtrEnable=$false
$serial.RtsEnable=$false
$writer=New-Object IO.StreamWriter($destination,$false,(New-Object Text.UTF8Encoding($false)))
$diagnosticSeen=$false
try {
    $serial.Open()
    $serial.Write('?')
    Write-Host 'Lector de diagnostico. Cierra antes el monitor serie del IDE.'
    Write-Host 'Teclas: c referencia sin manos; 1..4 LED; b buzzer; p LCD; i I2C; 0 apagar.'
    Write-Host 'Los comandos se habilitan solo al detectar el firmware de diagnostico.'
    $watch=[Diagnostics.Stopwatch]::StartNew()
    while($watch.Elapsed.TotalSeconds -lt $DuracionSegundos) {
        try {
            $line=$serial.ReadLine().TrimEnd()
            if($line -match 'DIAGNOSTICO MONTAJE V2'){$diagnosticSeen=$true}
            $writer.WriteLine($line);$writer.Flush();Write-Host $line
        } catch [TimeoutException] {}
        if(-not $diagnosticSeen -and $watch.Elapsed.TotalSeconds -gt 8){throw 'No se detecto el diagnostico V2. Comprueba puerto, carga ese programa y vuelve a intentarlo.'}
        $keyAvailable=$false
        try{if(-not [Console]::IsInputRedirected){$keyAvailable=[Console]::KeyAvailable}}catch{}
        if($diagnosticSeen -and $keyAvailable){
            $key=[Console]::ReadKey($true).KeyChar
            if([string]$key -cmatch '^[cCiIpPbB01234?]$'){$serial.Write([string]$key)}
        }
    }
    Write-Host ('LECTURA FINALIZADA. Registro: '+$destination)
} finally {
    if($serial.IsOpen){if($diagnosticSeen){try{$serial.Write('0')}catch{}};$serial.Close()}
    $serial.Dispose();$writer.Dispose()
}
