# Validación Android con IA: backend local y AWS HTTPS

Fecha de revisión: 22/11/2026. Resultado: **recorrido Android → backend local →
Gemini → revisión humana → guardado verificado según informe y evidencias de
Antigravity**. La aplicación web fue publicada por el propietario el 23/11/2026;
Antigravity también completó el recorrido Android contra AWS/HTTPS el 23/11/2026.
Se contrastaron el APK, BuildConfig, estado Git, túneles y cuatro capturas locales.

## Versión y comprobaciones independientes

- Proyecto: `D:\dispensalud-antigravity`, rama `feature/android-ai-draft`.
- Commit revisado: `b6a7f6d`, sobre `8c6cc03`; estado Git limpio, sin push.
- Corrección: `StateViews.kt` conserva los mensajes específicos de errores remotos
  y de acceso; prueba añadida en `UiScreensAndSyncStatesTest.kt`.
- XML JUnit revisado: 159 casos, 158 aprobados, 0 fallos/errores y 1 omitido.
- JaCoCo XML revisado: 3672/4599 líneas, 79,84 % global; paquete `data.ai`
  235/283 (83,04 %), paquete `viewmodel` 329/408 (80,64 %).
- APK cuyo hash coincide con el informe:
  `app/build/outputs/apk/debug/app-debug.apk`.
- SHA-256: `783ef654420f023c83743c87bbdccc7223e8b8ad36a71644243300fd6068d1b6`.
- Antigravity reporta build/lint correctos y 0 errores de lint. No se reejecutó
  Gradle desde la revisión web ni se modificó el código Android.

## Recorrido documentado

Pixel `Pixel_10_Pro_XL`, serial `emulator-5554`, con `adb reverse tcp:8000
tcp:8000` y APK debug compilado mediante
`-PphotoApiBaseUrl=http://127.0.0.1:8000`. El APK release conserva el origen HTTPS.
Cuenta existente del propietario con Firebase real y correo verificado; paciente
ficticio creado por el flujo normal y sincronizado antes de extraer la imagen.

La receta ficticia produjo `MUESTRA DEMO A`, `TEXTO DEMOSTRATIVO`, horarios
08:00/20:00 y fecha 2026-11-22. Se conservó el compartimento 2 introducido antes.
El guardado quedó bloqueado hasta confirmar la revisión; después se guardó el
tratamiento en Room y se sincronizó con Firestore. Tras actualizar con `install -r`
y reabrir, la sesión, paciente, tratamiento y próxima dosis persistieron.

Se inspeccionaron las capturas de extracción, guardado y reapertura. La captura 5
está tomada durante `Sincronizando`; la 7 sí muestra `Sincronizado`, paciente y
tratamiento persistidos. No interpretar la primera como acuse final de Firestore.
Antigravity reporta además pérdida/reconexión del túnel conservando el borrador y
protección al descartar cambios; las capturas parciales no muestran todos los
mensajes de error del recorrido. La pérdida del túnel comprueba indisponibilidad
del backend; no acredita por sí sola todos los casos de pérdida de internet.

Las ocho capturas originales permanecen en el directorio ignorado
`D:\dispensalud-antigravity\build`, nombres `evidence-1-...png` a
`evidence-8-...png`; no contienen secretos de proveedor. El reporte original
se conserva en los archivos privados de evidencias, sin incorporarlo como código.

La sincronización hacia Firestore se observa en Android. El informe indica datos
compartidos con la web; no adjunta una captura de la web abierta con esa cuenta.
Comprobar también la lectura visual desde la web en la validación del despliegue.

## Validación contra AWS HTTPS · 23/11/2026

Actualización 23/11/2026: el propietario terminó Preparar, ConfigurarIA y Activar
en la EC2 existente ampliada. Se verificaron 9 rutas HTTPS públicas, incluida
salud 200, GET de extracción 405 y límites sin sesión 401. Evidencia ignorada:
build/ci/aws-public-validation.json. El flujo autenticado de Android se documenta
a continuación; las rutas públicas no acreditan por sí solas todos los módulos.

Antigravity reportó compilación correcta en 40 s con:

    .\gradlew.bat :app:assembleDebug -PphotoApiBaseUrl=https://www.dispensalud.site

Se comprobó independientemente la rama feature/android-ai-draft, commit b6a7f6d,
Git limpio y PHOTO_API_BASE_URL=https://www.dispensalud.site en BuildConfig.java.
El APK actualizado tiene SHA-256
a49d3b63d26851fce0590134eaf8be8c0998335ace4f2247a916725fc0d48e59.
La consulta adb reverse --list del emulador-5554 no devolvió túneles.
Antigravity reportó instalación mediante install -r conservando sesión y Room;
no se reinstaló ni se repitió una inferencia desde la revisión web.

Recorrido reportado: cuenta Firebase verificada, paciente ficticio, extracción
real en AWS/Gemini, revisión humana, guardado, sincronización y reapertura.
El formulario conservó el compartimento 3 y extrajo MUESTRA DEMO A,
TEXTO DEMOSTRATIVO, horarios 08:00/20:00 y fecha 2026-11-22, presentes en la
receta ficticia. La revisión de las cuatro capturas locales confirma:

- aws-evidence-1-ai-draft-extracted.png: borrador aplicado y confirmación vacía.
- aws-evidence-2-review-confirmed.png: confirmación humana marcada.
- aws-evidence-3-saved-and-synced.png: tratamiento guardado en compartimento 3
  junto al anterior del compartimento 2; el recorte no muestra la cabecera.
- aws-evidence-4-reopened-persisted.png: ambos tratamientos y Sincronizado en
  la cabecera después de la reapertura reportada.

Las imágenes permanecen ignoradas en D:\dispensalud-antigravity\build.
Evidencia de esta revisión: build/ci/android-aws-validation.json, ignorado.
Antigravity afirma lectura compartida desde la web; no entregó una captura de
esa sesión web. Registrar esa evidencia al preparar la demostración por perfil.

Este recorrido principal quedó verificado según el informe de ejecución y las
evidencias locales revisadas. No se observaron errores en ese recorrido. Quedan
separados el resultado de Estado en AWS, la validación autenticada de otros
módulos, pipeline/webhook y SonarQube remotos, análisis Sonar Android, PR reales
del equipo e informe/PPT/videos. No se declara cerrada toda la rúbrica a partir
de una sola demostración funcional.
