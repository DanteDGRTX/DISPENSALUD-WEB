# IA de recetas: backend compartido con Android

22/11/2026. Backend y clave configurados localmente. **Prueba real de Gemini
aprobada**: `gemini-3.5-flash-lite` extrajo medicamento, texto de dosis, horarios
08:00/20:00 y fecha de inicio de una imagen ficticia en 2,88 s. Evidencia original:
`build/ci/prescription-ai-live.json` (UTC 23/11 01:55:46, hora local 22/11).
La clave está en el archivo ignorado, con permisos NTFS para propietario y SYSTEM.
El recorrido Android contra el backend local fue verificado por Antigravity en
`b6a7f6d`; ver [evidencias y límites](VALIDACION_ANDROID_IA_LOCAL.md). AWS/HTTPS y
las evidencias académicas pendientes deben comprobarse antes de declarar
cerrado el cuarto curso. Las pruebas unitarias con proveedor simulado se reportan
por separado y no se presentan como inferencia real.

## Crear y configurar la API desde cero

1. El propietario entra en [Google AI Studio — claves](https://aistudio.google.com/apikey)
   con su cuenta. Acepta las condiciones si está de acuerdo, selecciona/crea su
   proyecto y genera una clave para Gemini API. No necesita una cuenta de servicio
   Firebase Admin ni modificar Firestore. No activar facturación automáticamente.
2. En una terminal PowerShell propia ejecuta:

   ```powershell
   D:\dispensalud-web\web\.venv\Scripts\python.exe D:\dispensalud-web\scripts\configure_prescription_ai.py
   ```

   Pega la clave en la entrada oculta; Enter acepta el modelo propuesto. No la
   pegues en el chat, comandos, capturas, README, `BuildConfig` ni Git. Se guarda
   solo en `data/ai.local.json`, ignorado por Git, y se usa únicamente con DEBUG,
   sin emuladores. El servidor de desarrollo debe cargar la nueva ruta del API.
3. El modelo configurable predeterminado es `gemini-3.5-flash-lite`, que admite
   imágenes y salida estructurada según la [documentación oficial](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite).
   Su disponibilidad y cuota en esta cuenta solo se acreditan con una llamada real.
4. Tras guardar la clave, ejecutar **una llamada real con una imagen ficticia**:

   ```powershell
   D:\dispensalud-web\web\.venv\Scripts\python.exe D:\dispensalud-web\scripts\check_prescription_ai_live.py --live
   ```

   La imagen se genera en memoria con texto demostrativo, sin persona ni datos
   clínicos reales. El resultado viene de Gemini y no está pregrabado. La evidencia
   en `build/ci/prescription-ai-live.json` distingue llamada intentada, resultado,
   modelo, tiempo y alcance. Esto verifica el proveedor; no sustituye el recorrido
   Android → Firebase → backend → Gemini → revisión → guardado.

Los [términos del servicio gratuito](https://aistudio.google.com/docs/terms#data-use-unpaid)
prohíben enviar información personal, confidencial o sensible y permiten usar
entradas/salidas para mejorar productos. Por eso las primeras pruebas usan una
receta ficticia. Antes de habilitar recetas personales en internet se debe definir
el servicio y tratamiento de datos apropiados. El sistema transcribe un borrador:
no diagnostica, recomienda dosis, prescribe ni ejecuta dispensación.

## Contrato implementado

`POST /api/ai/v1/prescriptions/extract/`, cuerpo JPEG de hasta 512 KiB y 1280 px por
lado, `Authorization: Bearer <Firebase ID token>`, `X-Dispensalud-Patient-Id` y
`X-Dispensalud-Request-Id` UUID. Coincide con `AI_PRESCRIPTION_CONTRACT.md` del
Android `feature/android-ai-draft`, commit `8c6cc03`.

El backend reutiliza la verificación RS256, sesión/correo y autorización del
paciente de fotos privadas. No acepta identidad por cookies o token en URL.
Comprueba Origin cuando existe. Quita EXIF, procesa en memoria y envía únicamente
la imagen y las instrucciones de transcripción a Gemini por HTTPS, sin seguir
redirecciones. No manda UID, ID del paciente ni token Firebase al proveedor.
La imagen puede contener texto personal: quitar EXIF no anonimiza ese texto.

Devuelve `schemaVersion: 1`, estado `complete`/`partial`, proveedor/modelo y un
borrador con medicamento, dosis, horarios explícitos y fechas opcionales.
No inventa horas a partir de frecuencias ni completa fechas ausentes. Valida
longitudes, HH:mm, unicidad, fechas y advertencias antes de responder. Una imagen
sin datos legibles devuelve 422. Las respuestas y errores llevan `no-store`.
No escribe tratamientos ni dosis en Firestore, Room o inventario. La persona debe
revisar y confirmar el borrador en Android antes del guardado normal.

Hay timeout de proveedor de 20 s y errores públicos seguros para 401/403/404,
405, 413, 415, 422, 429, 502 y 503. No se devuelven claves ni errores crudos de Google.
Los reintentos manuales requieren un nuevo UUID; reenviar uno consumido devuelve
409 y no vuelve a llamar al proveedor. Cancelar en Android no garantiza cancelar
una inferencia que el servidor ya envió.

El contador SQLite independiente de `DJANGO_DATA_DIR/private-ai/usage.sqlite3`
coordina procesos locales: 5 solicitudes por UID/día y 20 globales/día por defecto,
incluidos intentos fallidos después de validar imagen y permisos. Guarda hashes
del UID y contenido, UUID y día UTC, sin imagen ni texto. Retención: 7 días.
No es un límite monetario del proveedor. Configurar cuotas también en Google.

## Producción y pruebas

En AWS usar el EnvironmentFile privado del backend, nunca el JSON de desarrollo:

```dotenv
DISPENSALUD_AI_ENABLED=1
DISPENSALUD_AI_LOCAL_CONFIG=0
GEMINI_API_KEY=CONFIGURAR_FUERA_DEL_REPOSITORIO
DISPENSALUD_AI_MODEL=gemini-3.5-flash-lite
DISPENSALUD_AI_DAILY_PER_UID=5
DISPENSALUD_AI_DAILY_TOTAL=20
```

La clave es de servidor; no debe copiarse al APK. DEBUG=0 ignora el JSON local.
Si está deshabilitada, falta la clave o falla la cuota/proveedor, Android debe
ofrecer registro manual. La publicación requiere HTTPS y conservar el directorio
de datos/contadores entre releases. El timeout Gunicorn/Nginx debe admitir los
20 s de proveedor más la verificación Firebase. No exponer la API sin autenticación.

```powershell
web/.venv/Scripts/python.exe web/manage.py test portal.test_prescription_ai
web/.venv/Scripts/python.exe scripts/ci.py all
```

La suite automatizada no consume Gemini: CI deshabilita clave/configuración local
y el test reemplaza solo los límites externos. Comprueba autenticación con JWT
RSA firmados, aislamiento por paciente, contenido/tamaño, borrador parcial,
respuesta malformada, errores/timeout, duplicados, cuotas y ausencia de secretos.

Antigravity ejecutó el flujo real con el APK de `b6a7f6d`, usando el túnel ADB
y `http://127.0.0.1:8000`. Para repetirlo, usar el
puerto local real y la opción Gradle `photoApiBaseUrl` documentada por Android.
No incluir credenciales privadas Firebase/Google en esa configuración. Probar
carga, cancelación, reintento, sin red, borrador parcial, revisión y persistencia
del tratamiento, y después repetir contra el host HTTPS desplegado.
