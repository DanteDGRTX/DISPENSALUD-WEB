# Reporte local de calidad — Labs 13 y 14

**Análisis local:** 22/11/2026. **Estado actualizado:** 23/11/2026.
**Base Git:** `aa099e5`, rama `codex/enterprise-inventory`.
Los cambios permanecen sin commit/push. El propietario ya desplegó el paquete
local de la aplicación en AWS, instaló Jenkins/Sonar y conectó el agente CI.
Las métricas de análisis de este reporte siguen correspondiendo a Sonar local;
no se ha ejecutado todavía el análisis del proyecto en Sonar remoto.
Este es un reporte técnico para reunir evidencias; no sustituye la monografía,
la revisión cruzada de compañeros ni las entregas originales de los sprints.

## Comprobación de los PR en GitHub · 23/11/2026

El propietario publicó web `5ea0763` y Android `b6a7f6d`, y abrió los PR
[web #2](https://github.com/DanteDGRTX/DISPENSALUD-WEB/pull/2) hacia `main` y
[Android #3](https://github.com/DanteDGRTX/DISPENSALUD-ANDROID/pull/3) hacia `master`.
Ambos estaban abiertos y sin conflictos al consultarlos; aún no tenían revisiones.

El [primer Actions del PR web](https://github.com/DanteDGRTX/DISPENSALUD-WEB/actions/runs/45195282103)
pasó instalación, comprobaciones estáticas, compilación y pruebas/cobertura.
La integración pasó 19 de 20 casos: falló el ancho móvil de `/historial/`.
Por ese fallo se omitió el empaquetado; no es una ejecución aprobada.

La reproducción con Chromium Linux midió 398 px de contenido en un viewport de
390 px. Se ajustaron las columnas de filtros a `minmax(0,1fr)`. Al continuar,
apareció otro desbordamiento de 405 px en el panel con A+; sus accesos rápidos
pasan a una columna con texto ampliado en móvil. Las cuatro pruebas de diseño
y navegación pasaron localmente con ambos ajustes y emuladores ficticios.
La prueba conserva sus aserciones de ancho y ahora informa medidas en el error.
Evidencia ignorada: `build/ci/responsive-linux/`. Falta publicar esta corrección
y confirmar el resultado del nuevo Actions antes de considerar aprobado el PR.
Esto no sustituye Jenkins/Sonar remotos, revisiones humanas ni actualización AWS.

## Resultado de pruebas

Última ejecución completa: `web/.venv/Scripts/python.exe scripts/ci.py all`.

| Suite | Aprobadas | Fallos | Omitidas |
|---|---:|---:|---:|
| Django portal, inventario y backend IA | 78 | 0 | 0 |
| JavaScript: contrato, clientes y DOM Spring | 21 | 0 | 0 |
| Spring core, portal y supervisión | 22 | 0 | 0 |
| Scripts, configuración IA y política del paquete | 18 | 0 | 0 |
| Utilidades de despliegue | 6 | 0 | 0 |
| Integración: emuladores, navegador, JVM y BD | 20 | 0 | 0 |
| **Total** | **165** | **0** | **0** |

Se comprobaron pacientes, tratamientos/dosis/historial, fotos privadas, aislamiento
por cuenta, concurrencia/reintento, inventario, API y servicio de supervisión
independiente. Se añadió regresión de identidad de horarios Android, acciones DOM
MVC, rechazo de cookies/tokens de formulario y errores asíncronos visibles.
Los usuarios e imágenes de integración son ficticios y solo usan emuladores.
La comprobación real del proveedor Gemini se ejecutó por separado: una imagen
ficticia sin datos personales, respuesta correcta en 2,88 s. Evidencia original
`build/ci/prescription-ai-live.json`. No acredita por sí sola el recorrido Android
con sesión Firebase real ni una instalación en AWS.

Reportes originales: `build/ci/summary.json`, `all-result.json`, `reports/`,
`coverage/` y logs. Los reportes se limpian dentro de su directorio acotado antes
de cada suite para evitar duplicar resultados de ejecuciones anteriores.

## Cobertura medida

| Fuente | Cobertura de líneas |
|---|---:|
| Python web | 81,72 % |
| Python web + scripts, denominador ampliado | 65,83 % |
| Backend IA de recetas | 97,26 % |
| JavaScript frontend completo | 17,54 % |
| Java core | 92,52 % |
| Java portal | 54,87 % |
| Java supervisión | 85,71 % |
| SonarQube global, con su propia agregación | 47,5 % |
| Código nuevo/cambiado según SonarQube | **92,9 %** |

Las herramientas tienen alcances y denominadores distintos; no sumar porcentajes.
Los recorridos de navegador no se convierten en cobertura instrumentada del
JavaScript del navegador. Se conserva la medición baja del frontend completo
como deuda real; no se excluyen pantallas para inflar la cifra.
La cobertura Python ahora instrumenta también scripts (29,32 % global de esos
scripts), además de la web. Por eso el agregado 65,83 % no se compara directamente
con el 78,81 % anterior que solo medía web. No se ocultan las utilidades sin cubrir.

## SonarQube real

Servidor local Community Build **26.11.0.134175**, PostgreSQL persistente,
SonarScanner CLI **8.4.0.16527**, imágenes fijadas por digest. El escáner analizó
una copia de las fuentes reales con hashes, bytecode y reportes reales de cobertura.
No se trata de un análisis de Android ni de un análisis desplegado en AWS.

| Métrica | Primer análisis | Último análisis |
|---|---:|---:|
| Bugs pendientes | 16 | **0** |
| Vulnerabilidades pendientes | 4 | **0** |
| Security Hotspots | 0 | **0** |
| Code Smells pendientes | 12 | **11** |
| Duplicación | 0,0 % | **0,0 %** |

**Quality Gate final: aprobado.** Se mantuvieron las condiciones originales:
80 % mínimo de cobertura de código nuevo (obtenido 92,9 %), duplicación nueva
<=3 % (obtenido 0,0 %) y cero hallazgos nuevos (obtenido 0).
La primera pasada verde era una línea base; tras modificar código, el gate falló
por 58,3 % de cobertura nueva. Se añadieron pruebas de comportamiento y se volvió
a medir hasta aprobar; no se rebajó el umbral ni se desactivaron reglas.
La ampliación IA hizo fallar inicialmente el gate con 73,5 % y tres avisos.
Se añadieron ocho pruebas de seguridad/configuración del CLI y se incorporó su
cobertura real al XML, además de revisar individualmente los avisos descritos abajo.

Evidencias: `build/quality/scanner-ai-final.log`, `sonar-report.json`,
`scan-source-manifest.json`, `sonar-before.json` y `reviewed-findings.json`.
Los 11 smells restantes pertenecen a aserciones del script manual de capturas
`web/tests/visual-adjustments.capture.mjs`; quedan como deuda de mantenibilidad,
sin atribuir al proyecto ausencia total de deuda.

## Correcciones y revisiones justificadas

- Ordenación explícita de cadenas HH:mm: conserva las identidades SHA-256
  compartidas con Android, comprobadas con vectores y reordenación de horarios.
- Promesas del cliente MVC y del editor de fotos: errores atendidos y visibles;
  respuestas o errores de una cuenta revocada no sustituyen su nueva pantalla.
- Formulario de acceso React: tipo submit explícito. Plantilla Thymeleaf: título
  y asociaciones HTML de respaldo, manteniendo los IDs dinámicos únicos.
- Terminación de procesos temporales Windows: ejecutable System32 absoluto y
  únicamente PID propiedad de la suite, sin búsqueda de taskkill por PATH.
- Spring declara explícitamente deshabilitados Basic, login de formulario y
  logout; mantiene identidad Bearer y sesiones stateless.

Se revisaron individualmente cuatro falsos positivos, con comentario y transición
registrados en SonarQube, sin excluir archivos ni suprimir reglas:

1. CSRF en Spring: API con JWT en Authorization y sin identidad por cookies.
   La prueba `cookiesAndFormTokensCannotAuthorizeMutations` verifica rechazo 401.
2. CSRF en fotos Django: Bearer y validación de Origin; cookies de sesión/CSRF
   no autorizan escrituras. Prueba de origen ajeno, token en URL y ausencia de Bearer.
3. CSRF en el proxy Django: no reenvía Cookie, exige Bearer y comprueba origen.
   La administración Django conserva su middleware CSRF normal.
4. tabindex de la tabla de trazabilidad: región nombrada con overflow horizontal,
   foco visible y acceso por teclado; retirarlo empeoraría accesibilidad. Ver
   [MDN: accesibilidad de overflow](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/overflow#accessibility).

Estas decisiones son revisión técnica local y no aprobaciones ficticias de un
compañero. Deben reexaminarse si cambia el mecanismo de autenticación.

En la ampliación IA se revisaron otros tres falsos positivos, sin suprimir reglas
ni excluir fuentes. Evidencia: `build/quality/reviewed-ai-findings.json`:

1. `python:S930`: el analizador desconoce `ImageFont.load_default(size=...)`.
   La versión fijada Pillow 13.0.0 sí expone ese parámetro: firma inspeccionada,
   fixture ejecutada por pruebas y llamada real al proveedor aprobadas.
2. `python:S4502`: endpoint IA con Bearer verificado, revocación, correo verificado,
   autorización por paciente y Origin; cookies/credenciales en URL no autentican.
   Las pruebas rechazan tokens inválidos, cuentas ajenas y origen externo.
3. `python:S3752`: el primer guard de `perform`, llamado inmediatamente por la
   vista, rechaza cualquier método diferente de POST antes de autenticar o llamar
   al proveedor. La prueba verifica 405/Allow POST. Se conserva el error JSON con
   `no-store`; un método seguro no ejecuta inferencias.

## Dependencias y secretos

La auditoría NPM detectó el gRPC transitivo de Firebase. Se fijó mediante override
`@grpc/grpc-js=1.14.7`, manteniendo Firebase 13.3.0 y su contrato. Referencias del
mantenedor: [autenticación de certificados](https://github.com/grpc/grpc-node/security/advisories/GHSA-m9gg-hp2v-232j)
y [filtración de errores](https://github.com/grpc/grpc-node/security/advisories/GHSA-f596-whhp-79r4).
La suite completa se repitió después del parche.

- Auditoría NPM de producción: **0 avisos**.
- Auditoría NPM completa: **0 altos/críticos y 16 moderados de desarrollo**,
  pendientes de evaluación específica. El CI falla ante avisos altos/críticos.
- Revisión de archivos versionables: sin hallazgos de sus patrones de secretos
  ni archivos privados/build prohibidos. No es una auditoría exhaustiva del historial.
- La configuración pública Firebase del cliente no es una llave Admin.
- Un diagnóstico local mostró un token temporal Sonar; se revocó y sustituyó.
  Los secretos activos quedan en `build/quality`, ignorado, y nunca en los reportes
  de pruebas/artefactos publicados por el pipeline.

## Jenkins, documentación y pendientes de cierre

El Jenkinsfile fue validado por el linter del Jenkins local; se fijaron las 69
versiones de plugins verificadas. El Dockerfile de esa imagen se compiló con el
archivo de versiones. YAML, XML Maven y cinco diagramas Mermaid fueron validados.
El paquete runtime incluye inventario/migraciones y ambos JAR, manifiesto y SHA-256;
no contiene datos de pacientes, claves, bases locales ni entornos de desarrollo.

No se ejecutó un pipeline mediante agente Jenkins ni un webhook GitHub real.
Esas evidencias y GitHub Actions remoto quedan pendientes de la publicación
autorizada. Windows/JDK 25 fue el entorno de build/pruebas; el escáner usó JRE 21.
Estas suites locales no acreditan por sí solas un despliegue. Después el
propietario completó preparación Linux, activación y comprobaciones AWS con salud
pública ok. Instaló y conectó el agente CI: disco limitado de 10 GiB, slice
MemoryMax=5905580032 y cuatro servicios active. Evidencias ignoradas:
build/ci/aws-active-state.json y build/ci/aws-ci-connected.json. Las medidas
de arranque/conexión no prueban capacidad bajo la carga completa del pipeline.
Cada integrante debe instalar y ejecutar SonarQube for IDE en su equipo.

Android no fue editado ni compilado en esta entrega. Antigravity entregó el
cliente en `8c6cc03`; se revisaron 158 pruebas aprobadas y 1 omitida en sus XML.
El backend de IA se implementó aquí y su proveedor real pasó la prueba ficticia.
Antigravity comprobó después el recorrido móvil local en `b6a7f6d`; se revisaron
hash del APK, XML y capturas. Antigravity completó después el recorrido contra
AWS HTTPS, contrastado con APK/configuración y cuatro capturas. Falta análisis Sonar Android;
ver [evidencias y alcance](VALIDACION_ANDROID_IA_LOCAL.md).
La aplicación ya está en Internet. El informe final, PPT, Drive Spring4 y videos
esperan completar las evidencias de los cuatro cursos. No se inventaron commits
ni revisiones de equipo.
