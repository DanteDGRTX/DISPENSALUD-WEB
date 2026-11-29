param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Preparar','Compilar','Cargar','Diagnostico','Puertos')]
    [string]$Paso,
    [ValidatePattern('^COM[1-9][0-9]*$')]
    [string]$Puerto
)
$ErrorActionPreference='Stop'
if($Paso -eq 'Puertos') {
    [IO.Ports.SerialPort]::GetPortNames() | Sort-Object
    exit
}
$kitRoot=Split-Path $PSScriptRoot -Parent
$toolDirectory=if($env:DISPENSALUD_ARDUINO_TOOLS){$env:DISPENSALUD_ARDUINO_TOOLS}else{Join-Path $env:LOCALAPPDATA 'DispenSalud\arduino'}
$cli=Join-Path $toolDirectory 'arduino-cli.exe'
$config=Join-Path $toolDirectory 'arduino-cli.yaml'
$fqbn='esp32:esp32:esp32doit-devkit-v1'
function Invoke-Arduino([string[]]$CliArguments) {
    & $cli @CliArguments --config-file $config
    if($LASTEXITCODE -ne 0){throw 'Arduino CLI no completo el paso. Conserva el mensaje anterior para revisarlo.'}
}
if($Paso -eq 'Preparar') {
    New-Item -ItemType Directory -Path $toolDirectory -Force | Out-Null
    if(-not(Test-Path -LiteralPath $cli)) {
        $archive=Join-Path $toolDirectory 'arduino-cli.zip'
        Invoke-WebRequest -Uri 'https://downloads.arduino.cc/arduino-cli/arduino-cli_latest_Windows_64bit.zip' -OutFile $archive
        Expand-Archive -LiteralPath $archive -DestinationPath $toolDirectory -Force
    }
    $dataDirectory=(Join-Path $toolDirectory 'data').Replace('\','/')
    $downloadDirectory=(Join-Path $toolDirectory 'downloads').Replace('\','/')
    $userDirectory=(Join-Path $toolDirectory 'user').Replace('\','/')
    $settings=@{
        board_manager=@{additional_urls=@('https://espressif.github.io/arduino-esp32/package_esp32_index.json')}
        directories=@{data=$dataDirectory;downloads=$downloadDirectory;user=$userDirectory}
    } | ConvertTo-Json -Depth 5
    # JSON is also valid YAML; quoted paths handle spaces without shell evaluation.
    Set-Content -LiteralPath $config -Value $settings -Encoding utf8
    Invoke-Arduino @('core','update-index')
    Invoke-Arduino @('core','install','esp32:esp32@3.3.12')
    Invoke-Arduino @('lib','install','ArduinoJson@7.4.2','LiquidCrystal I2C@1.1.2')
    Write-Host 'HERRAMIENTAS LISTAS. No se cargo ningun programa al equipo.'
    exit
}
if(-not(Test-Path -LiteralPath $cli) -or -not(Test-Path -LiteralPath $config)) {
    throw 'Ejecuta primero .\scripts\Cargar-ESP32.ps1 -Paso Preparar, o utiliza Arduino IDE.'
}
if($Paso -in @('Cargar','Diagnostico') -and -not $Puerto){throw 'Indica el puerto del ESP32, por ejemplo -Puerto COM5.'}
$sketchName=if($Paso -eq 'Diagnostico'){'DiagnosticoSensores'}else{'DispenSaludConectado'}
$sketch=Join-Path $kitRoot ('firmware\'+$sketchName)
$outputDirectory=Join-Path $toolDirectory ('compilado\'+$sketchName)
Invoke-Arduino @('compile','--fqbn',$fqbn,'--output-dir',$outputDirectory,$sketch)
if($Paso -in @('Cargar','Diagnostico')) {
    Invoke-Arduino @('upload','--fqbn',$fqbn,'--port',$Puerto,'--input-dir',$outputDirectory,$sketch)
    Write-Host 'CARGA COMPLETADA. Revisa el LCD; el diagnostico informa por el puerto serie.'
} else {Write-Host 'COMPILACION COMPLETADA. No se cargo ningun programa al equipo.'}
