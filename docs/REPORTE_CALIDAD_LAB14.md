# Calidad verificada del producto

Cierre técnico del 29/11/2026 (Lima). Este documento actualiza el estado del
software de Desarrollo de Aplicaciones Empresariales y Desarrollo de
Aplicaciones Web. No sustituye el informe académico ni acredita una nota,
ceremonias Scrum, revisiones de compañeros o pruebas físicas.

## Versiones y repositorio de entrega

- Repositorio público: https://github.com/DanteDGRTX/DISPENSALUD-WEB.
- Rama principal y predeterminada: `main`; PR #3 integrado conservando commits.
- Código ejecutable evaluado y desplegado: `de4a218f6f5e54e2d40c288aa75027037c030ef8`.
- Release AWS: `cps-ai-44067e793aa6`; 101 archivos de runtime, cero diferencias de hash.
- Los cambios de documentación posteriores no modifican el ejecutable evaluado.
- La web pública es https://www.dispensalud.site/; funciona sin emuladores ni PC local.

## Base de CI y calidad del código ejecutable

| Evidencia | Resultado verificado |
|---|---|
| Jenkins `DispenSalud-integrado` #17 | SUCCESS, iniciado por un push GitHub real de DanteDGRTX |
| Commit de Jenkins y Sonar | `de4a218f6f5e54e2d40c288aa75027037c030ef8` |
| JUnit agregado de Jenkins | 309 aprobadas, 0 fallidas, 0 omitidas |
| GitHub Actions push | [46275312184](https://github.com/DanteDGRTX/DISPENSALUD-WEB/actions/runs/46275312184), success |
| GitHub Actions PR | [46275316776](https://github.com/DanteDGRTX/DISPENSALUD-WEB/actions/runs/46275316776), success |
| SonarQube Quality Gate | OK |
| Cobertura de código nuevo | 88,0 % |
| Cobertura global | 60,2 % |
| Bugs, vulnerabilidades, code smells, hotspots abiertos | 0 en cada métrica del análisis |
| Duplicación | 0,0 % |

El total proviene del reporte JUnit del pipeline; no se suman repetidamente
los XML agregados, las aceptaciones o Android. El alcance Sonar está declarado
en `sonar-project.properties` e incluye Python, frontend JavaScript y Java.
Android no forma parte de estos porcentajes. El gate configurado compara
cobertura nueva con su umbral; 88 % nuevo y 60,2 % global son métricas distintas.

Jenkins tiene Checkout, Install, Static checks, Build, Test and coverage,
Integration regressions, SonarQube Quality Gate y Package. Un fallo detiene el
pipeline. Las ejecuciones #15 (ruta heredada) y #16 (hallazgo de claridad
JavaScript) fallaron antes del #17 aprobado; no se suprimieron reglas para aprobar.
La definición del job fue actualizada a `*/main` para futuras entregas.

## Aceptación pública del 29/11/2026

Prueba automatizada con navegador real y dos cuentas productivas ficticias,
autorizadas y aisladas. Resultado: siete comprobaciones aprobadas:

1. Las API privadas rechazan accesos anónimos.
2. Login real con Firebase en la web HTTPS.
3. Crear, consultar, recargar y editar un producto mediante React → DRF → ORM.
4. La otra cuenta recibe 404; eliminación del único producto creado por la prueba.
5. Guardado de paciente Spring persiste y recupera controles al navegar durante una respuesta demorada.
6. Supervisión Spring consumida desde Pacientes; 23 filas de trazabilidad de agentes visibles.
7. API compartida del equipo y ruta pública de Mi pastillero disponibles.

En una comprobación complementaria se verificaron imagen y cuatro controles,
órdenes pendientes frente a estado informado, estimación por entrada de mano,
reintentos sin duplicar saldo/alerta, confirmación manual separada y fotos privadas
con denegación entre cuentas. El participante ESP32 fue un **cliente de prueba
de API**; no fue un ensayo del montaje físico.

El inventario ORM conservó un marcador aislado a través del reinicio del
despliegue. Los tres servicios están activos, habilitados y con reinicio ante
fallos; el respaldo de SQLite fue comprobado con `integrity_check=ok`.

## Django Admin productivo

El 29/11/2026 se creó el acceso administrativo autorizado con respaldo previo.
Se comprobó por HTTPS el login real, los cuatro modelos de inventario, búsqueda,
filtros, columna de saldo y cookie de sesión Secure/HttpOnly/SameSite=Lax.
No se modificaron registros de negocio durante esa comprobación. La contraseña
se generó fuera del proyecto y se conserva cifrada en el equipo del propietario;
no está en Git, en la documentación ni en los recibos de prueba.

El administrador de productos, proveedores y movimientos es de consulta para
preservar el ledger. El CRUD de negocio se demuestra desde Inventario React y su
API validada; una sesión Django Admin no sustituye un token Firebase en las API.

## Carga local con criterios definidos

Ejecución repetida sobre `de4a218`, árbol limpio. Escenario HTTP autenticado de
lectura de Inventario contra Django/DRF/ORM y Auth Emulator, con base aislada.

| Parámetro o resultado | Valor |
|---|---:|
| Usuarios concurrentes / duración | 10 / 30 segundos |
| Criterios previos | mínimo 200 solicitudes, 0 errores, p95 ≤ 2.000 ms, p99 ≤ 5.000 ms, 0 cruces de cuentas |
| Solicitudes / errores | 6.408 / 0 |
| Rendimiento observado | 213,28 solicitudes/s |
| p50 / p95 / p99 | 19,43 / 33,49 / 44,03 ms |
| Aislamiento y saldos conservados | Aprobado |

Comando: `cd web; npm run test:load`. El resultado identifica commit, hashes,
criterios y mediciones. Es una prueba local acotada; no mide la capacidad de AWS.

## Historia y límites

Los valores 268 pruebas, 85,5 % nuevo y 50,1 % global pertenecen a la revisión
histórica del 26/11 sobre `de599a6`; no son las métricas de este cierre.
La ejecución de Sonar en el IDE es distinta de SonarQube del pipeline y no se
acredita aquí por tener instalada una extensión.

Informe, PPT, diagramas, Gantt, APA, Drive y tres videos siguen para la fase
académica indicada por el propietario. Las evidencias reales de sprints,
participación y aceptación humana se recopilarán sin inventar reuniones ni revisiones.
El control remoto del buzzer y el montaje físico son pendientes separados de la
consigna técnica web; Android continúa bajo responsabilidad de Antigravity.
