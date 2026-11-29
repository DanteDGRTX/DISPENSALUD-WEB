# Arquitectura, datos y cronograma verificable

Material histórico del 22/11/2026. Sus diagramas conservan componentes que
entonces estaban pendientes y no representan el cierre actual de Android/IA
y la API del equipo. Se mantienen para referencia; no acreditan cuatro sprints
ni un cronograma académico ejecutado. La actualización de los diagramas y Gantt
permanece pospuesta por el usuario; el estado actual está en `CUMPLIMIENTO.md`.

22/11/2026. Diagramas de la integración local; no prueban un despliegue AWS nuevo.
Android es un proyecto independiente. ESP32 e IA Android continúan pendientes.

## Arquitectura

```mermaid
flowchart LR
  U[Usuario o cuidador web] --> W[Django y cliente JavaScript]
  W --> R[Inventario React]
  R --> D[API Django REST Framework]
  D --> DB[(SQLite: inventario y cuentas staff)]
  AD[Administración Django: consulta autorizada] --> DB
  W --> A[Firebase Authentication]
  W --> F[(Firestore por UID)]
  W --> P[API fotos privadas Django]
  P --> FS[(Archivos e índice privados)]
  W --> J[Spring MVC portal]
  J --> F
  J --> S[Servicio de supervisión]
  M[Android Kotlin y Compose] --> A
  M --> F
  M --> P
  M --> ROOM[(Room por cuenta)]
  M -. pendiente .-> AI[IA real: Antigravity]
  F -. integración pendiente .-> ESP[ESP32]
  CI[Jenkins y GitHub Actions] --> T[Build, pruebas, reportes y paquete]
  T --> SQ[SonarQube y Quality Gate]
```

## Despliegue previsto

```mermaid
flowchart TB
  B[Navegador y Android] --> N[Nginx HTTPS]
  subgraph APP[Servidor de aplicación: despliegue futuro]
    N --> G[Gunicorn y Django: loopback 8002]
    G --> JAVA[Spring portal: loopback 8091]
    JAVA --> SUP[Supervisión: loopback 8092]
    G --> V[(shared: SQLite y fotos privadas)]
  end
  G --> FB[Firebase existente]
  JAVA --> FB
  B --> FB
  subgraph QA[Entorno separado de calidad]
    JK[Jenkins controlador y agente] --> SC[SonarScanner]
    SC --> SQ[SonarQube]
    SQ --> PG[(PostgreSQL de calidad)]
  end
```

## Modelo relacional de inventario

```mermaid
erDiagram
  DJANGO_USER ||--o| INVENTORY_ACCOUNT : administracion_opcional
  INVENTORY_ACCOUNT ||--o{ SUPPLIER : owner
  INVENTORY_ACCOUNT ||--o{ SUPPLY_ITEM : owner
  INVENTORY_ACCOUNT ||--o{ STOCK_MOVEMENT : owner
  SUPPLIER }o--o{ SUPPLY_ITEM : proveedores
  SUPPLY_ITEM ||--o{ STOCK_MOVEMENT : movimientos
  INVENTORY_ACCOUNT {
    int id PK
    string uid UK
    int admin_user_id FK
  }
  SUPPLIER {
    uuid id PK
    int owner_id FK
    string name
    int version
  }
  SUPPLY_ITEM {
    uuid id PK
    int owner_id FK
    string name
    int balance
    int minimum_stock
    int version
  }
  STOCK_MOVEMENT {
    uuid id PK
    int owner_id FK
    uuid item_id FK
    uuid request_id
    string kind
    int quantity
    int resulting_balance
  }
```

Firestore es documental: `users/{uid}/patients`, `treatments`, `doseEvents`,
`alerts` y `preferences/presentation`. Conserva ownerUid, revisión, mutationId,
schemaVersion y tombstones del contrato Android. Tratamientos referencian pacientes;
dosis referencian paciente y tratamiento. No confundir esa estructura con tablas
SQL ni con los movimientos manuales de inventario.

## Flujo principal

```mermaid
sequenceDiagram
  actor Usuario
  participant Cliente as Web o Android
  participant Datos as Firestore por UID
  Usuario->>Cliente: Confirmar tratamiento y horarios
  Cliente->>Cliente: Validar y calcular agenda compatible
  Cliente->>Datos: Guardar revisión y dosis pendientes
  Datos-->>Cliente: Confirmar escritura o conflicto
  Cliente-->>Usuario: Mostrar agenda y estado real
  Usuario->>Cliente: Registrar toma u omisión manual
  Cliente->>Datos: Guardar evento con procedencia
  Datos-->>Cliente: Confirmación
  Cliente-->>Usuario: Historial actualizado
```

Este flujo no acredita dispensación física ni ingestión medida por hardware.

## Gantt de hitos comprobables

Fechas tomadas del historial Git y de esta integración. No se asignan fechas
inventadas a los cuatro sprints académicos.

```mermaid
gantt
  title Hitos técnicos DispenSalud
  dateFormat YYYY-MM-DD
  axisFormat %d/%m
  section Base compartida
  Firebase y fotos privadas - 3239f50 :milestone, fotos, 2026-11-16, 0d
  section Cursos web
  Spring MVC y supervisión - 0ea26b1 :milestone, java, 2026-11-19, 0d
  Inventario React y DRF - aa099e5 :milestone, inventario, 2026-11-19, 0d
  section Construcción y pruebas
  Integración local CI y calidad :active, cps, 2026-11-22, 1d
```

| Consolidación posterior | Evidencia requerida |
|---|---|
| Sprint 1 | Fechas, alcance y entregables originales del equipo |
| Sprint 2 | Fechas, alcance y entregables originales del equipo |
| Sprint 3 | Fechas, alcance y entregables originales del equipo |
| Sprint 4 / carpeta Drive `Spring4` | Integración, resultados, responsables y retrospectiva reales |

La monografía final incorporará esas fechas y responsables desde sus entregas,
sin reconstruir retrospectivas o burndowns ficticios. La salida a Internet queda
pendiente del cierre Android/IA y de la validación conjunta de los cuatro cursos.
