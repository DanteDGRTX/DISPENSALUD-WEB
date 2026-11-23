# Publicación revisada y mensajes del equipo

Comprobado el 23/11/2026. Estos son comandos para que el propietario y cada
integrante los ejecuten desde sus propias cuentas. No se ejecutó commit, push,
creación de PR, invitación, cambio de permisos ni despliegue desde esta guía.

## Estado comprobado

- Localhost: `http://localhost:8000`, Django, gestión Spring 8091 y supervisión
  8092 responden HTTP 200. El navegador quedó abierto en la portada.
- Se inició el modo Firebase real existente; las operaciones que el usuario haga
  tras ingresar se guardan en su cuenta real. El arranque no genera usuarios demo.
- Última validación completa: 165 pruebas aprobadas y Quality Gate aprobado.
  Gemini respondió en una llamada real con imagen ficticia y Antigravity verificó
  el recorrido Android en `b6a7f6d`, también contra AWS HTTPS con el APK actualizado.
  La aplicación está desplegada y el agente dispensalud-ci conectado en AWS.
  El pipeline, análisis Sonar remoto y webhook siguen pendientes; las pruebas
  del agente no sustituyen esa ejecución. Ver build/ci/aws-ci-connected.json.
- Web personal privada: `DanteDGRTX/DISPENSALUD-WEB`; remoto **personal** en esta PC.
  `origin` en esta PC es el repositorio de otro integrante: no usarlo para este push.
- La web personal tiene `feature/firebase-web` como rama predeterminada y todavía
  no tiene `main`. La base publicada es `bb6a8ac`; la copia local agrega los dos
  commits de integración web/empresarial y los cambios CPS sin commit.
- Android privado: `DanteDGRTX/DISPENSALUD-ANDROID`, predeterminada **master**.
  La última consulta de `master` (`49e7234`) contenía `5da2cbe`; el cierre nuevo
  de Antigravity está en `feature/android-ai-draft`, `b6a7f6d`, y debe publicarse e
  integrarse conservando historia antes del trabajo de Luis. Coordinar con
  Antigravity; no volver a partir del resumen antiguo `c5556e3`.

## 1. Ronal: publicar la rama sin perder historia

Ejecutar una vez desde PowerShell, revisando las salidas y deteniéndose ante
cualquier error. Verificar que nombre y correo sean los tuyos y que el correo
esté asociado a tu cuenta GitHub antes de hacer commit. No usar identidades ajenas.

```powershell
Set-Location D:\dispensalud-web
git status --short
git remote -v
git config --get user.name
git config --get user.email
git fetch personal

# Solo crea main si sigue sin existir; parte de la versión Firebase ya publicada.
$taskMainRef = git ls-remote --heads personal refs/heads/main
if ($LASTEXITCODE -ne 0) { throw 'No se pudo comprobar la rama remota.' }
if (-not $taskMainRef) {
    git push personal refs/remotes/personal/feature/firebase-web:refs/heads/main
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear main; no continuar.' }
}

# Parte del checkout actual: conserva las integraciones anteriores y sus autores.
git checkout -b feat/cps-ci-sonar-docs
if ($LASTEXITCODE -ne 0) { throw 'No cambió la rama; revisar antes de continuar.' }
web/.venv/Scripts/python.exe scripts/repository_audit.py
if ($LASTEXITCODE -ne 0) { throw 'Revisar los hallazgos antes de publicar.' }
git add -A
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw 'Revisar el diff antes del commit.' }
git diff --cached --stat
git diff --cached --name-only
```

Revisar lo preparado. No deben aparecer `.env` con secretos, bases, fotografías
privadas, APK, venv, node_modules ni archivos de `build/`. Se conservan los
estáticos compilados que el proyecto web ya versionaba para su runtime.
No asumir un número fijo de archivos a partir del texto de Gemini.

Después de esa revisión:

```powershell
git commit -m "ci(cps): integra Jenkins, SonarQube, cobertura y documentación"
if ($LASTEXITCODE -ne 0) { throw 'No se creó el commit; no hacer push.' }
git push -u personal feat/cps-ci-sonar-docs
```

Abrir el [comparador para crear el PR hacia main](https://github.com/DanteDGRTX/DISPENSALUD-WEB/compare/main...feat/cps-ci-sonar-docs?expand=1)
después del push. No requiere instalar GitHub CLI.

Título sugerido: **Integra CI, calidad y documentación de los tres cursos web**.
Descripción: incorpora la gestión Spring y el inventario React/DRF del checkout
actual, y añade Jenkins, CI, cobertura, SonarQube y documentación. Se verificaron
165 pruebas y Quality Gate local con 92,9 % en código nuevo. La aplicación ya
está desplegada en AWS y el recorrido Android/IA por HTTPS fue contrastado con
artefactos y capturas. El agente CI está conectado; el pipeline, análisis Sonar
remoto y webhook permanecen pendientes.
Ver `docs/REPORTE_CALIDAD_LAB14.md` para alcances, deuda y evidencias.

## 2. Base común del equipo

Invitar las cuentas GitHub reales de Leonel, Luis y Paola con permisos de escritura
en los repositorios que deban modificar; por ser privados, deben aceptar antes
de clonar. No se infieren usernames desde sus nombres completos.

Revisar el primer PR con un compañero y fusionarlo hacia `main` conservando los
commits/autores (Create a merge commit). Después establecer `main` como rama
predeterminada de la web y exigir PR, una aprobación y comprobaciones CI para
la rama de entrega. No bloquearla con un check inexistente: usar el nombre del
check que realmente haya emitido Actions. La disponibilidad de protección en
repositorios privados depende del plan GitHub contratado.

Los comandos de los mensajes siguientes se ejecutan **cuando la integración ya
esté fusionada en main**. Hasta entonces clonar main solo trae la base Firebase.
En una copia recién clonada del repo personal, `origin` sí apunta al repositorio
correcto; de ahí la diferencia con los comandos del propietario de esta PC.

Para contribuir: usar cuenta y correo propios, hacer cambios verificables,
probarlos, abrir PR y obtener revisión real de otra persona. No fabricar cantidad
de commits ni repartir cambios ya hechos atribuyéndolos a otros integrantes.
Los commits deben llegar a la rama predeterminada y usar un correo asociado para
aparecer en Contributors; ver [GitHub](https://docs.github.com/en/repositories/viewing-activity-and-data-for-your-repository/viewing-a-projects-contributors).

## Preparación común para Leonel y Paola

Python 3.13, Node 24, JDK 21/25 y Maven 3.9+ en PATH; en Windows el runner también
reconoce la caché Maven existente. Desde la raíz de su clon:

```powershell
python -m venv web/.venv
web/.venv/Scripts/python.exe -m pip install -r web/requirements-ci.txt
npm --prefix web ci
Push-Location web
npx playwright install chromium
Pop-Location
```

En Linux usar `.venv/bin/python` y `npx playwright install --with-deps chromium`.
No compartir el venv ni los archivos de build de esta PC; cada uno reproduce
su entorno. SonarQube for IDE se instala en el IDE propio, con evidencia propia.

## Mensaje para Leonel Arenas Arias

Leonel, cuando mi integración ya esté en main, clona con tu cuenta y crea tu rama:

```powershell
git clone --branch main https://github.com/DanteDGRTX/DISPENSALUD-WEB.git DISPENSALUD-WEB-LEONEL
cd DISPENSALUD-WEB-LEONEL
git checkout -b feat/web-calidad-ux
```

Prompt para tu Codex/IDE: «Resuelve los 11 smells reales de
`web/tests/visual-adjustments.capture.mjs`: pasa las aserciones a casos/hooks
`node:test`, conserva las comprobaciones/capturas y el cierre seguro del navegador.
Usa `browserOptions` de `scripts/test-platform.mjs`. Revisa teclado, foco y etiquetas
del inventario en `web/frontend/inventory/App.jsx`, `components.jsx` e
`inventory.css`; cambia solo defectos comprobados y agrega regresión pertinente.
Conserva diseño y contrato Firebase. Registra el análisis de tu IDE».

Tras preparar dependencias, verifica:

```powershell
npm --prefix web test
npm --prefix web run build
# En otra terminal: .\scripts\Start-Course.ps1 -Emulators
npm --prefix web run test:visual:final
```

Revisa tu diff y correo Git, guarda tus cambios reales y abre PR hacia main:

```powershell
git add -A
git diff --cached --stat
git commit -m "test(web): organiza controles visuales y valida accesibilidad"
git push -u origin feat/web-calidad-ux
```

## Mensaje para Luis Gustavo Quispe Salcedo

Luis, el repo Android usa master. Coordina primero la base y el trabajo pendiente
con Antigravity, y usa tu cuenta/correo para tus aportes. Antes de clonar para el
cierre debe incorporarse `b6a7f6d` (`feature/android-ai-draft`) en esa base;
no reemplaces ese trabajo ni repitas su implementación:

```powershell
git clone --branch master https://github.com/DanteDGRTX/DISPENSALUD-ANDROID.git DISPENSALUD-ANDROID-LUIS
cd DISPENSALUD-ANDROID-LUIS
git checkout -b feat/android-cierre-tests
```

Prompt para Antigravity/tu IDE: «Aplica `ANTIGRAVITY_ANDROID_CIERRE.md` del repo web
desde la base integrada actual. Audita la rúbrica, MVVM, errores de red y aislamiento
por cuenta; trabaja en `app/build.gradle.kts`, `app/src/test`, `app/src/androidTest`
y `README.md` para cobertura, calidad y evidencia móvil. El backend Django y Gemini
ya pasaron una llamada real con imagen ficticia: `docs/IA_RECETAS_BACKEND.md` en la
web documenta el contrato. Comprueba el recorrido móvil real, revisión y guardado
con cuenta Firebase verificada; primero usa una receta ficticia sin datos personales.
Si modificas el flujo de tratamientos, respeta `ui/screens/TreatmentsScreen.kt`,
ViewModel y Repository. No simules inferencias, no expongas claves ni edites la web
o AWS. Conserva los contratos Android ya integrados y reporta pendientes reales».

Con Android SDK/configuración local preparados, verifica:

```powershell
.\gradlew.bat testDebugUnitTest lintDebug assembleDebug
.\gradlew.bat connectedDebugAndroidTest
```

El segundo comando requiere dispositivo/emulador conectado. Guarda cambios reales,
reportes sin secretos y abre PR **hacia master**:

```powershell
git add -A
git diff --cached --stat
git commit -m "test(android): documenta y valida el cierre móvil"
git push -u origin feat/android-cierre-tests
```

## Mensaje para Paola Andrea Alejo Mendoza

Paola, cuando mi integración ya esté en main, clona con tu cuenta y crea tu rama:

```powershell
git clone --branch main https://github.com/DanteDGRTX/DISPENSALUD-WEB.git DISPENSALUD-WEB-PAOLA
cd DISPENSALUD-WEB-PAOLA
git checkout -b feat/qa-evidencias-lab14
```

Prompt para tu Codex/IDE: «Reproduce la validación y actualiza
`docs/REPORTE_CALIDAD_LAB14.md` con tus propios resultados. Evalúa los 16 avisos
moderados de desarrollo y la cobertura pendiente, sin bajar umbrales ni forzar
actualizaciones incompatibles. Comprueba `DEPLOY.md`, `docs/DIAGRAMAS_Y_GANTT.md`
y las guías Lab 13/14. Completa evidencia real de SonarQube for IDE/SonarQube;
separa linter, ejecución del pipeline y webhook. Usa fechas de sprints respaldadas
por entregas del equipo. No copies capturas/resultados que no hayas comprobado».

Tras preparar dependencias, verifica:

```powershell
web/.venv/Scripts/python.exe scripts/ci.py all
# Con Docker disponible:
web/.venv/Scripts/python.exe scripts/quality_local.py start
web/.venv/Scripts/python.exe scripts/quality_local.py wait
web/.venv/Scripts/python.exe scripts/quality_local.py lint
web/.venv/Scripts/python.exe scripts/quality_local.py scan
web/.venv/Scripts/python.exe scripts/quality_local.py report
```

Verifica el diff/correo y publica tus cambios reales con PR hacia main:

```powershell
git add -A
git diff --cached --stat
git commit -m "docs(qa): registra validación y evidencias reales de calidad"
git push -u origin feat/qa-evidencias-lab14
```

No subir `build/quality/local.env`, `access.json`, tokens, bases ni información
de pacientes. Guardar solo evidencia revisada y datos ficticios en la documentación.
Después de revisar/mergear los aportes, repetir la validación consolidada y
completar pipeline/Sonar/webhook reales. La aplicación ya funciona en AWS;
videos, informe Word y PPT se realizan en la fase posterior acordada.
