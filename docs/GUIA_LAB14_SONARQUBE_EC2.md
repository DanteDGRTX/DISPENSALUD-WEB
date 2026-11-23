# Lab 14 — SonarQube y SonarQube for IDE

## Análisis local real

Requisitos: Docker operativo, puertos locales 8080/9000 libres y memoria para
SonarQube más PostgreSQL/Jenkins. Se fijan las imágenes por digest en Compose.
Antes de iniciar otra instalación comprobar los límites Elasticsearch del host.

```powershell
web/.venv/Scripts/python.exe scripts/ci.py all
web/.venv/Scripts/python.exe scripts/quality_local.py start
web/.venv/Scripts/python.exe scripts/quality_local.py wait
web/.venv/Scripts/python.exe scripts/quality_local.py lint
web/.venv/Scripts/python.exe scripts/quality_local.py scan
web/.venv/Scripts/python.exe scripts/quality_local.py report
```

La primera inicialización cambia la contraseña Sonar por una aleatoria y crea un
token de análisis de proyecto. Los secretos quedan exclusivamente en
`build/quality/local.env` y `access.json`, ignorados; no copiarlos a evidencias.
El escáner recibe una copia del código actual, clases compiladas, LCOV, XML Python
y JaCoCo en `build/quality/scan-source`; los hashes de cada archivo quedan en
`scan-source-manifest.json`. No copia venv, node_modules ni datos de cuentas.
El análisis espera el Quality Gate y falla si este no aprueba. La copia de trabajo se analiza
con SCM desactivado: no representa una revisión de PR ni una publicación.

Resultados: `build/quality/sonar-report.json` y dashboard `http://localhost:9000`.
El reporte contiene métricas y hasta 100 hallazgos; el total informa si se requiere
paginación. Revisar Bugs, Vulnerabilities, Hotspots y deuda global además del gate.
Si es el primer análisis, no atribuir al gate una validación histórica de código
nuevo. La cobertura unitaria baja de una pantalla no queda compensada por tener
un recorrido de navegador aprobado sin instrumentación de cobertura.

Detener únicamente estos servicios con `scripts/quality_local.py stop`.
Los volúmenes se conservan; no se eliminan bases de otros proyectos.

## SonarQube for IDE (antes SonarLint)

La recomendación VS Code está en `.vscode/extensions.json`. Cada integrante debe
instalar la extensión oficial, ejecutar análisis en su IDE y, si usa modo
conectado, introducir su token desde la interfaz del IDE. Para Android usar la
extensión de Android Studio y el proyecto móvil independiente. La recomendación
del repositorio no prueba que la extensión esté instalada en los cuatro equipos.

## EC2 compartida: preparación pendiente · 23/11/2026

La aplicación y su backend IA ya fueron publicados por el propietario; este
despliegue no instaló SonarQube ni Jenkins. El presupuesto vigente usa una sola
EC2 m7i-flex.large/8 GiB, gp3/50 GiB, conservando otros servicios. Consultar
capacidad, Docker y puertos antes de preparar el instalador de calidad. No copiar
la contraseña ni los tokens de la instalación local.

El propietario ya instaló Docker/Compose y arrancó las herramientas de calidad,
verificando también salud de la aplicación. Sonar 26.11.0.134175 alcanzó UP y el
instalador informó CALIDAD LISTA/phase ready. Evidencia ignorada:
build/ci/aws-quality-ready.json.
Continuar con [el kit EC2 compartido](../deploy/quality-ec2/README.md). Este usa
PostgreSQL persistente, contraseña nueva, Sonar con límite de 4 GiB y acceso
inicial por túnel SSH. Todavía no hay un análisis ni webhook remotos acreditados.

Sonar documenta 4 GB de RAM para iniciar y recomienda 8 GB en producción; sumar
memoria si comparte host con otras herramientas. Usar PostgreSQL persistente.
Desde Community Build 26.10 aumentaron los heaps predeterminados de web y Compute
Engine; fijar una imagen/digest y dimensionar esa versión, sin asumir los valores
antiguos. El escaneo y los builds deben medirse junto con la aplicación antes de
declarar que todos pueden ejecutarse simultáneamente en 8 GiB.
Instalaciones ZIP requieren Java 21/25; la imagen oficial ya incluye su runtime.
Para Linux revisar, como mínimo:

```bash
sysctl vm.max_map_count fs.file-max
ulimit -n
ulimit -u
```

Los requisitos oficiales actuales son `vm.max_map_count >= 524288`,
`fs.file-max >= 131072`, nofile >= 131072 y nproc >= 8192. Configurarlos en el host
de calidad autorizado antes de arrancar; no modificar parámetros de otro servidor
como parte de ejecutar las pruebas locales. Ver [requisitos Linux](https://docs.sonarsource.com/sonarqube-community-build/server-installation/pre-installation/linux)
y [requisitos del servidor](https://docs.sonarsource.com/sonarqube-community-build/server-installation/server-host-requirements).

Proteger el acceso externo con HTTPS/Nginx, mantener la base sin puerto público y
guardar tokens en credenciales Jenkins. En un agente con SonarScanner instalado:

```bash
python3 scripts/ci.py test
# SONAR_HOST_URL y SONAR_TOKEN provienen del entorno/credenciales del agente.
python3 scripts/sonar_scan.py
```

No usar tokens globales si basta un token de proyecto. No excluir código real ni
desactivar reglas para conseguir una captura verde; documentar falsos positivos
y decisiones de revisión. No se publica AWS ni se conecta GitHub desde este flujo.
