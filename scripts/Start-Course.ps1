param([ValidateRange(1024,65535)][int]$Port=8000,[switch]$Emulators,[switch]$SkipBuild)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$webRoot=Join-Path $projectRoot 'web'
$previousJava=$env:JAVA_HOME
try {
    if (-not $env:JAVA_HOME) {
        $studioJava=Join-Path $env:ProgramFiles 'Android\Android Studio\jbr'
        if (Test-Path -LiteralPath (Join-Path $studioJava 'bin\javac.exe')) { $env:JAVA_HOME=$studioJava }
    }
    foreach ($tool in @('java','node','python')) {
        if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Falta $tool. Revisa JDK 17+, Node 22+ y Python." }
    }
    foreach ($servicePort in @(8091,8092,$Port)) {
        if (Get-NetTCPConnection -LocalPort $servicePort -State Listen -ErrorAction SilentlyContinue) { throw "Puerto $servicePort ocupado. No se modifica ese proceso; elige otro -Port si es Django." }
    }
    if (-not $SkipBuild) {
        $maven=Get-Command mvn -ErrorAction SilentlyContinue
        if ($maven) { $mavenPath=$maven.Source } else {
            $cache=Join-Path $env:USERPROFILE '.m2\wrapper\dists'
            $cached=Get-ChildItem -LiteralPath $cache -Filter mvn.cmd -Recurse -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
            if (-not $cached) { throw 'Falta Maven 3.6.3+. Instálalo o configura mvn en PATH; no se usa la API SQL antigua.' }
            $mavenPath=$cached.FullName
        }
        & $mavenPath -B -ntp -f (Join-Path $projectRoot 'spring\pom.xml') verify
        if ($LASTEXITCODE -ne 0) { throw 'Falló Maven verify; no se inicia la integración.' }
    }
    Push-Location $webRoot
    try {
        if (-not (Test-Path -LiteralPath 'node_modules\firebase\package.json') -or -not (Test-Path -LiteralPath 'node_modules\react\package.json')) { & npm ci --no-audit --no-fund; if ($LASTEXITCODE) { throw 'Falló npm ci.' } }
        & npm run build
        if ($LASTEXITCODE) { throw 'Falló el build frontend.' }
    } finally { Pop-Location }
    $pythonPath=Join-Path $webRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $pythonPath)) {
        & python -m venv (Join-Path $webRoot '.venv')
        if ($LASTEXITCODE) { throw 'Falló la preparación Python.' }
    }
    & $pythonPath -m pip install -r (Join-Path $webRoot 'requirements.txt')
    if ($LASTEXITCODE) { throw 'Falló la instalación de dependencias Python.' }
    $runtime=Join-Path $PSScriptRoot 'course-runtime.mjs'
    if ($Emulators) {
        foreach ($servicePort in @(8089,9098)) {
            if (Get-NetTCPConnection -LocalPort $servicePort -State Listen -ErrorAction SilentlyContinue) { throw "Puerto emulador $servicePort ocupado; no se reutiliza un proceso ajeno." }
        }
        $firebase=Join-Path $webRoot 'node_modules\firebase-tools\lib\bin\firebase.js'
        $demoData=Join-Path $webRoot 'build\course-emulators'
        $demoFlags=@('--export-on-exit',$demoData)
        if (Test-Path -LiteralPath (Join-Path $demoData 'firebase-export-metadata.json')) { $demoFlags+=@('--import',$demoData) }
        $command='node "{0}" --port {1} --emulators' -f $runtime,$Port
        Push-Location $webRoot
        try { & node $firebase emulators:exec --config firebase.test.json --project demo-dispensalud-web --only auth,firestore @demoFlags $command } finally { Pop-Location }
    } else { & node $runtime --port $Port }
    if ($LASTEXITCODE) { throw 'La integración terminó con un error. Consulta web/build/course-local/.' }
} finally { $env:JAVA_HOME=$previousJava }
