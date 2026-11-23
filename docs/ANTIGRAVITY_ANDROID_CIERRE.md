# Encargo para Antigravity — cierre del cuarto curso

Encargo original del 22/11/2026, actualizado el 23/11/2026. El estado vigente
está en la sección siguiente; el encargo histórico se conserva como referencia.

## Actualización de cierre recibida

El cliente está implementado en `D:\dispensalud-antigravity`, rama
`feature/android-ai-draft`, commit `8c6cc03`, sobre `5da2cbe`, sin modificar el
otro worktree. Se revisaron los XML: 159 casos, 158 aprobados y 1 omitido;
JaCoCo global 79,84 %. El reporte de Antigravity declara build/lint y 6 pruebas
instrumentadas aprobadas; no se han reejecutado aquí en un dispositivo.

Su contrato exige un intermediario autenticado y credenciales de proveedor:
eso no estaba terminado por el cliente. El backend Django se añadió ahora en
`portal/prescription_ai`; ver [configuración y comprobaciones](IA_RECETAS_BACKEND.md).
La clave local ya está configurada y Gemini respondió correctamente a una imagen
ficticia (2,88 s, evidencia `build/ci/prescription-ai-live.json`). Antigravity
entregó después `b6a7f6d`, con el recorrido móvil contra backend local verificado
y una corrección de mensajes de error. Ver [evidencias](VALIDACION_ANDROID_IA_LOCAL.md).
El 23/11/2026 el propietario desplegó el backend en AWS y Antigravity actualizó
el APK para HTTPS público. Reportó extracción real, confirmación, guardado,
sincronización y persistencia tras reabrir. Se contrastaron BuildConfig, hash
del APK, Git limpio, ausencia de túneles adb reverse y cuatro capturas locales.
La lectura web está reportada sin captura de esa sesión. El análisis Sonar
Android y las evidencias académicas conservan sus pendientes.
El encargo histórico siguiente se conserva como referencia, no como estado final.

## Base que debes comprobar antes de editar

La referencia `c5556e3` de `feature/antigravity-ui` es anterior a la integración.
En `D:\dispensalud-codex`, `feature/codex-data`, se incorporó mediante `e8b0c7e`;
la cabecera consultada fue `5da2cbe`. Leer `INTEGRATED_VERSION.md`, `README.md`,
`FIRESTORE_SYNC.md`, `PRIVATE_PHOTOS.md` y el estado Git de ambos worktrees.
El otro worktree conocido es `D:\dispensalud-antigravity`; no sobrescribirlo ni
descartar cambios. Comparar ramas y acordar una base actual conservando historia.

Ya existen `PatientsViewModel.updatePatient`,
`AccountWorkspaceViewModel.syncState` y `DoseActionsViewModel.recordTaken/recordOmitted`.
No volver a implementarlos desde el resumen antiguo. La UI de tratamientos y el
README actuales indican que IA/OCR todavía no está integrada.

## Prompt de trabajo

Actúa sobre el proyecto Android real, respetando su diseño personalizado, Material 3,
MVVM, Firebase, Room, datos por UID, fotografías privadas y contratos compartidos
con la web. Primero registra rama, commit, estado Git y resultados iniciales.
No modifiques `D:\dispensalud-web` ni el servidor AWS desde este encargo.

1. Audita la rúbrica completa contra el código, separando implementado, probado y
   pendiente. Revisa `app/src/main/java/com/dante/dispensalud/viewmodel`,
   `data`, `domain`, `ui/screens/TreatmentsScreen.kt` y los tests correspondientes.
2. Cierra la IA como parte del flujo principal de registro de tratamiento. La
   opción propuesta es extraer datos de una receta aportada por el usuario y
   preparar un borrador revisable. Confirma proveedor/credenciales disponibles
   antes de depender de un servicio externo. Sin inferencia real no declares esta
   parte terminada. Nunca sustituyas el servicio por respuestas fijas de demo.
3. La persona debe revisar y confirmar medicamento, dosis y horarios antes de
   guardar. La extracción no diagnostica, prescribe, modifica ni dispensa por sí
   sola. Muestra carga, cancelación, extracción incompleta, error, reintento y
   alternativa de registro manual conservando el borrador.
4. Conserva Composables como presentación. ViewModel expone StateFlow y acciones;
   el repositorio realiza datos/red y usa coroutines con viewModelScope. No añadas
   llamadas de red o decisiones de negocio dentro de Composables.
5. No incluyas secretos del proveedor IA en el APK, BuildConfig, código o Git.
   Usa un intermediario autenticado para las credenciales privadas; documenta el
   contrato requerido para coordinarlo después con el backend. La configuración
   local y `google-services.json` quedan ignorados. Firebase de cliente no equivale
   a una cuenta de servicio administradora.
6. Comprueba Room, aislamiento entre cuentas, sincronización, fotografías privadas,
   edición de paciente/tratamiento, registro manual, historial y navegación con
   datos vacíos, sin red, error de API, reintento y restauración de la app.
7. Añade cobertura compatible con Gradle/Android y configuración Sonar apropiada;
   no fuerces JUnit 5 si rompe las suites JUnit 4/Robolectric/Compose existentes.
   Ejecuta `gradlew.bat testDebugUnitTest lintDebug assembleDebug` y pruebas
   instrumentadas con un emulador/dispositivo disponible. Guarda reportes reales.
8. Audita `git log`, `.gitignore` y archivos rastreados. El requisito de más de 20
   commits se demuestra con desarrollo real; no fabriques commits para completarlo.
   No subas APK, AAB, build, claves ni local.properties. Conserva autores e historia.
9. Devuelve rama/commit, archivos, comandos, resultados, cobertura, hallazgos y
   pendientes. Si faltan proveedor, credenciales, backend IA o prueba real en vivo,
   déjalos expresamente pendientes; no afirmes que los cuatro cursos están cerrados.

## Evidencia para reunir después

README actualizado, resultado de build/tests/lint, métricas Sonar/cobertura,
recorrido de usuario → acción → resultado y demostración de IA real con errores
visibles. Video YouTube narrado de 3–5 minutos y presentación del equipo son una
fase posterior. Coordinar si ese video móvil también cumple el video por perfil
de Construcción y Pruebas, respetando ambas rúbricas.
