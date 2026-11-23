# Portal Dispensalud con Firebase

## Integración ampliada local · 22/11/2026

Para ver los cursos Web y Empresariales juntos, usar desde la raíz
`scripts/Start-Course.ps1 -Emulators` en Windows o
`bash scripts/start-course.sh --emulators` en Linux. Ejecutan Django/React,
gestión Spring, supervisión y emuladores con datos ficticios claramente indicados.
`Start-Web.ps1` conserva el arranque Firebase sin los servicios Java opcionales.

Construcción y Pruebas agrega `Jenkinsfile`, CI, cobertura y SonarQube.
Validación completa: `web/.venv/Scripts/python.exe scripts/ci.py all` desde la raíz.
Consultar [integración y evidencias](../docs/INTEGRACION_CPS.md),
[despliegue ampliado](../DEPLOY.md) y [calidad](../docs/REPORTE_CALIDAD_LAB14.md).
No se publica esta ampliación hasta validar también Android/IA con Antigravity.
Las notas Firebase siguientes conservan el detalle de la entrega del 16/11.

Sitio público: https://www.dispensalud.site. Fuente personal privada:
[DISPENSALUD-WEB](https://github.com/DanteDGRTX/DISPENSALUD-WEB), rama principal
`feature/firebase-web`. [Estado y operación de la entrega](../docs/PUBLICACION_PRIVADA.md).

Django sirve la portada, las pantallas y los estáticos. El SDK modular Firebase
comparte Authentication y Firestore con Android. Los datos privados se autorizan
por UID y correo verificado; no existe una sesión de negocio Django ni endpoints
privilegiados de negocio. La API de fotos privada sí valida ID tokens Firebase y
propiedad del paciente en Django, sin permisos Admin. Spring Boot y Supabase no
son necesarios para estas pantallas.

Desde la raíz en PowerShell:

```powershell
.\scripts\Start-Web.ps1
```

Abre http://localhost:8000/ingresar/. Requiere Python 3.13 y Node 22+.
El script prepara el entorno, instala dependencias y compila el cliente.
Después de cambiar dependencias, ejecuta `npm ci` dentro de `web`.
Para cambios JS usa `npm run build` y recarga. Reinicia Django tras cambios Python.

```powershell
cd web
.\.venv\Scripts\python.exe manage.py test portal
npm test
npm run test:emulator
npm run build
npm run test:browser
```

La suite de emulador requiere Java 21+ y puertos 8089/9098 libres. Usa únicamente
el proyecto local `demo-dispensalud-web`. No crea cuentas ni envía correos reales.
Las reglas copiadas en `tests` son una referencia local, no una configuración de
publicación. No ejecutar `firebase deploy` para esta entrega.

El diseño recuperado utiliza las plantillas originales con cabecera/pie compartidos.
`frontend/presentation.js` contiene la presentación; `main.js` conserva Firebase y
los eventos de los controles. El build genera `app.js` y `panel-web.css`: esta
última limita Bootstrap y los estilos originales del panel a `.web-workspace`,
sin alterar la portada ni el formulario de acceso. `app.css` adapta los controles
Firebase. La eliminación de `landing.css` es intencional; no debe volver a enlazarse.

Las pruebas de navegador usan Brave en Windows por defecto; para otro ejecutable
Chromium, configura `$env:DISPENSALUD_BROWSER = 'C:\ruta\chrome.exe'`.
`npm run test:browser` inicia/cierra su Django temporal en 8002 y los emuladores;
no modifica el servidor 8000 ni necesita cuentas reales. Requiere el entorno
`.venv` preparado y esos puertos libres.

Comparación opcional: `npm run test:visual`, con la web actual en 8000 y la
referencia ya servida en 8001. `DISPENSALUD_ORIGINAL` permite indicar la carpeta
de referencia; solo se leen sus plantillas. No arrancar servicios ni instalar
dependencias dentro de esa carpeta. Las capturas/informes van a
`previews/design-correction/` y `web/build/`, excluidos de Git.

Para revisar los ajustes finales del dispensador, las dos tarjetas de beneficios
y los iconos: `npm run test:visual:final`. Usa la web ya servida en 8000, sin
referencia original ni cuentas reales; verifica 320, 390, 768 y 1440 px. Guarda
capturas reales del acceso, beneficios y portada completa en
`previews/visual-final/`, excluido de Git. Detalles en
[AJUSTES_VISUALES_WEB.md](../docs/AJUSTES_VISUALES_WEB.md).

[Contrato, funciones y límites](../docs/FIREBASE_WEB.md) ·
[Resultados de pruebas](../docs/PRUEBAS_FIREBASE_WEB.md) ·
[Recuperación del diseño](../docs/RECUPERACION_DISENO_WEB.md) ·
[Preparar AWS sin desplegar](../docs/DESPLEGAR_AWS_FIREBASE.md).

El código de la demo antigua permanece para consulta y pruebas bajo un URLconf
histórico, fuera de las rutas activas. No se importan sus cuentas ni registros.

Fotos privadas: usa «Foto» en una tarjeta de paciente o «Cambiar foto de perfil».
Seleccionar solo previsualiza; «Subir foto» confirma el envío. Los errores permiten
reintentar sin perder la selección. La imagen se obtiene con token Firebase y se
guarda fuera de los estáticos. No se cambian `foto:null` ni las reglas Firestore.
Contrato y límites en [FOTOS_PRIVADAS_CONTRATO.md](../docs/FOTOS_PRIVADAS_CONTRATO.md);
prueba local reproducible: `npm run test:photos` (solo emuladores).

El usuario confirmó el 16/11/2026 la instalación AWS y una prueba manual correcta
de fotos Android ↔ web. No se repite ese recorrido durante la publicación GitHub.
Para instalación nueva, actualización o reversión del servicio existente consultar
la [guía específica](../docs/PUBLICACION_PRIVADA.md#instalación-actualización-y-reversión).
