# Matriz vigente del cierre técnico web

29/11/2026 (Lima). Alcance de este cierre: **Desarrollo de Aplicaciones
Empresariales** y **Desarrollo de Aplicaciones Web**, conforme a las consignas
proporcionadas. El cierre es del software y su acceso productivo; la entrega
académica y la nota no se declaran completadas.

Repositorio oficial público: https://github.com/DanteDGRTX/DISPENSALUD-WEB,
rama principal `main`. Código ejecutable evaluado y publicado: `de4a218`;
los cambios posteriores de esta matriz son documentación. El PR #3 integra la
entrega preservando los commits. No se atribuye una revisión humana a esa integración.

## Desarrollo de Aplicaciones Empresariales: requisitos técnicos

| Requisito de la consigna | Implementación y verificación actual |
|---|---|
| Django y modelos de negocio | `web/inventory`: InventoryAccount, Supplier, SupplyItem y StockMovement; tablas comprobadas en AWS |
| Relaciones ORM | ForeignKey de propiedad y movimientos, ManyToMany de proveedores y OneToOne de asociación administrativa |
| Migraciones limpias | `0001_initial` aplicada en producción; pruebas de migración en bases aisladas |
| Consultas optimizadas | `select_related`, `prefetch_related`, agregados, búsqueda y paginación; pruebas de número acotado de consultas |
| ModelSerializer | Serializadores tipados de proveedor, producto y movimiento, con validación de campos/relaciones |
| Vistas DRF y CRUD | ViewSets de `/api/inventory/v1/`; GET, POST, PUT/PATCH y DELETE para recursos mutables |
| HTTP semántico | 200/201/204, validación 400, no autorizado 401, ajeno/ausente 404 y conflicto 409; 500 seguro probado sin exponer detalles |
| Validación y permisos | Propietario resuelto del token Firebase, no del cliente; versiones e idempotencia; aislamiento verificado entre dos cuentas |
| Django Admin personalizado | Cuatro modelos registrados; columnas, filtros y búsqueda. Acceso productivo creado y login HTTPS comprobado el 29/11 |
| CORS y configuración segura | `django-cors-headers`, orígenes explícitos y Bearer; secretos externos, HTTPS y separación de sesión Admin/API |
| SPA React modular | `web/frontend/inventory/`, montada en el menú habitual Inventario; componentes reutilizables |
| Hooks y ciclo de vida | `useState`, `useEffect`, cancelación de solicitudes y limpieza por sesión |
| Props, callbacks y lifting state up | Estado compartido en InventoryApp y acciones de sus componentes hijos |
| Consumo HTTP y feedback | fetch hacia DRF; carga, éxito, vacío, error, conflicto y reintento visibles |
| Diseño y navegación | Paleta compartida, formularios, controles y pruebas de escritorio/móvil |
| Recorrido integrado | CRUD React → DRF → ORM persistido tras recarga, más aislamiento entre cuentas, comprobado en la web pública |

Inventario es el contexto de negocio que demuestra React/DRF/ORM. Pacientes,
tratamientos y eventos mantienen los contratos Firestore/Spring compatibles con
Android; no se afirma que todos los datos del producto sean tablas Django ni
que toda pantalla esté escrita en React.

### Rúbrica DAE de 20 puntos proporcionada

| Criterio y peso | Estado de preparación |
|---|---|
| Funcionamiento — 2 | Evidencia de ejecución pública y recorridos aprobados; valoración final del docente |
| Código — 6 | Implementación organizada por responsabilidades, comentarios en decisiones y uso de los temas exigidos; valoración final del docente |
| Diseño de aplicación — 2 | Interfaz coherente y responsive comprobada; evaluación estética/usabilidad del docente |
| Documentación — 4 | Fase académica posterior: informe, referencias APA y evidencias explicadas |
| Resolución de preguntas — 3 | Preparación y defensa individual posteriores |
| Presentación visual — 3 | PPT y sustentación posteriores |

Los tres criterios de software suman 10 puntos de la rúbrica, pero no se asigna
una nota automática. Los otros 10 requieren los entregables y la actuación humana.

## Desarrollo de Aplicaciones Web: consigna S14

| Criterio | Implementación consumida y verificada |
|---|---|
| Idea y problemática | Organización de tratamientos, acompañamiento familiar y supervisión de registros del pastillero |
| Spring Boot real | La pantalla habitual Pacientes consume el portal Spring a través del proxy autenticado de Django |
| MVC | WorkspaceController, modelos de formulario y fragmento Thymeleaf `workspace`; entrada, validación y respuesta en el flujo real |
| N-Capas | Controlador HTTP, PatientService y repositorio/adaptadores con responsabilidades separadas |
| Hexagonal | Dominio y casos de uso en `spring/core`, puertos CareRepository/SupervisionPort y adaptadores Firestore/HTTP en portal |
| Microservicios | Ejecutables Spring portal y supervision separados, contrato HTTP y autenticación interna; ambos activos en AWS |
| Programación orientada a agentes | PendingAgent, DuplicateAgent y coordinador; objetivos, percepción, estados y mensajes trazables |
| Decisiones y acciones verificables | Revisar registros muestra hallazgos y trazabilidad; la prueba pública observó 23 filas |
| Conocimiento del framework | Inyección por constructor, configuración, seguridad JWT, validación, manejo de errores y pruebas JUnit/Spring |
| Demostración real | Alta de paciente, persistencia y recuperación de navegación con respuesta demorada verificadas en producción |

Los agentes son reactivos deterministas, no modelos generativos. No cambian
tratamientos ni confirman ingestión. La defensa del framework corresponde a los
integrantes; el software permite demostrar los puntos de S14 anteriores.

## Evidencia común y Construcción y Pruebas

Base de cierre del ejecutable `de4a218`: Jenkins #17 SUCCESS, **309 aprobadas,
0 fallidas y 0 omitidas**; Actions [push](https://github.com/DanteDGRTX/DISPENSALUD-WEB/actions/runs/46275312184)
y [PR](https://github.com/DanteDGRTX/DISPENSALUD-WEB/actions/runs/46275316776) aprobados.
SonarQube gate OK, **88 % nuevo y 60,2 % global**, cero incidencias abiertas.
El job Jenkins fue configurado para seguir `main`.

Aceptación pública: siete comprobaciones aprobadas sobre login, denegación
anónima, CRUD persistido, aislamiento, Spring, agentes y API compartida. La
migración ORM y la persistencia tras reinicio se comprobaron en AWS.
Carga local repetida sobre el mismo código: 10 usuarios, 30 segundos, 6.408
solicitudes, cero errores, p95 33,49 ms; no equivale a capacidad productiva.
Detalles y límites: [reporte de calidad](REPORTE_CALIDAD_LAB14.md).

Construcción y Pruebas conserva su implementación de versiones, pruebas,
integración y calidad. Su cierre académico no se deduce de este cierre de dos
cursos: evidencia Scrum, participación real, revisiones de compañeros, aceptación
humana, entregables de sprints, Drive y videos se prepararán después. No se
aplican los pesos de un laboratorio como si fueran la rúbrica final del curso.

## Fase académica posterior y alcance físico

- Informe DAE: carátula, objetivo general y tres específicos, problema/solución,
  arquitectura y ER/modelos, endpoints, código explicado, ejecución, capturas
  con leyendas, cinco conclusiones y APA 7; no se ha generado en este cierre.
- PPT, Gantt, diagramas, evidencias reales de los sprints, organización de Drive,
  videos de administración/usuario/móvil y defensa individual: pendientes para
  la fase académica indicada por el propietario, no pantallas faltantes del producto.
- Android corresponde a Antigravity; no se modificó para cerrar estos dos cursos.
- ESP32: los intercambios automatizados son pruebas de API. Luis y el equipo
  deben verificar el montaje, pines, alimentación, sensores, botones, LCD y salidas.
- El control remoto del buzzer requiere ampliar API/firmware y después Android;
  no se presenta como función ya publicada ni como requisito de estas consignas.
- Cuatro compartimentos, retiro manual e inventario estimado son el alcance real.
  Se conserva la distinción entre entrada de mano y confirmación manual de toma;
  no se declaran seis casillas, snooze o bloqueo mecánico sin implementación.

## Referencia histórica

La [matriz de 244 requisitos del 26/11](https://github.com/DanteDGRTX/DISPENSALUD-WEB/blob/de4a218/docs/CUMPLIMIENTO.md)
se conserva en Git como auditoría histórica. Sus afirmaciones sobre Jenkins
aplazado, cobertura 85,5/50,1, ramas antiguas o accesos pendientes no representan
el estado vigente descrito arriba. Los informes y diagramas históricos existentes
se actualizarán en la fase académica; no sustituyen evidencia de procesos reales.
