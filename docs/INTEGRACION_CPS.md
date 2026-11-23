# Construcción y Pruebas de Software — integración local

Fecha: 22/11/2026. Base: `aa099e5`, rama `codex/enterprise-inventory`.
Se conservan Desarrollo de Aplicaciones Web (Django/DRF + React/inventario) y
Desarrollo de Aplicaciones Empresariales (Spring MVC, núcleo y supervisión).
Firebase Authentication/Firestore y el contrato compartido con Android permanecen.
Los Labs 05–12 no se rehacen; se aprovechan las pruebas existentes para regresión.

## Ejecutar y reproducir

Requisitos: Python 3.13, Node 24 LTS, Maven 3.9+, JDK 21 o 25, Chromium/Brave.
Spring sigue compilando para Java 17. Las herramientas de calidad se instalan
en el entorno de pruebas, sin añadirlas a las dependencias de producción.

```powershell
web/.venv/Scripts/python.exe -m pip install -r web/requirements-ci.txt
cd web
npm ci
npx playwright install chromium
cd ..
web/.venv/Scripts/python.exe scripts/ci.py all
```

Linux: crear `python3 -m venv web/.venv`, sustituir el ejecutable Python por
`web/.venv/bin/python` y ejecutar `npx playwright install --with-deps chromium`.
El runner Windows encuentra Maven en PATH o en la caché existente del wrapper;
`DISPENSALUD_MAVEN` y `DISPENSALUD_JAVA_HOME` permiten rutas explícitas.

`check`, `build`, `test`, `integration` y `package` también son etapas separadas.
El código de salida es distinto de cero si una comprobación falla. El directorio
ignorado `build/ci` conserva logs, reportes, cobertura y un paquete con manifiesto
y SHA-256. El manifiesto declara si la copia tenía cambios sin commit.

## Cobertura real y sus límites

- Python: coverage.py, ramas y XML en `build/ci/coverage/python.xml`.
- JavaScript: c8, todas las fuentes del frontend, LCOV en
  `build/ci/coverage/js/lcov.info`. Incluye archivos todavía sin cobertura unitaria;
  no se excluyen pantallas para aumentar artificialmente el porcentaje.
- Spring: perfil Maven `quality`, JaCoCo por módulo y classpath para SonarScanner.
- Django y Node generan JUnit XML; Maven publica sus reportes Surefire.
- Los recorridos de navegador ejecutan la UI, pero no se contabilizan como
  cobertura instrumentada JavaScript del navegador. Reportar ambos resultados
  por separado, sin convertir un recorrido aprobado en un porcentaje inventado.

## Regresión entre cursos

La suite incluye Django `portal` **e `inventory`**, contrato JS compatible con
Android, clientes de inventario/Spring y pruebas Spring. La integración ejecuta
Auth/Firestore Emulator, reglas/aislamiento por UID, navegador real, pacientes MVC,
supervisión independiente, fotos privadas, persistencia y React con CORS.
Se usa exclusivamente `demo-dispensalud-web`; no se publican reglas ni se crean
cuentas reales. Los procesos temporales tienen puertos propios y no se reutilizan
ni terminan servidores ajenos. Los datos se escriben en directorios ignorados.

El paquete incluye migraciones de inventario y ambos JAR ejecutables. La receta
histórica `deploy/release/prepare_release.py` corresponde a la entrega anterior:
no utilizarla para esta arquitectura ampliada, porque su allowlist y dependencias
no incluyen todos los módulos nuevos. Ver [DEPLOY](../DEPLOY.md).

## Qué acredita cada evidencia

| Evidencia | Alcance |
|---|---|
| `build/ci/all-result.json` | Ejecución local de las etapas; no es una ejecución de Jenkins |
| Reportes JUnit/LCOV/XML/JaCoCo | Pruebas y cobertura medidas de esta copia |
| `build/quality/jenkins-linter.txt` | Validación de sintaxis declarativa por Jenkins |
| `build/quality/sonar-report.json` | Análisis y Quality Gate reales del SonarQube local |
| Pipeline Jenkins remoto y webhook | Pendientes hasta publicar y conectar GitHub con el entorno autorizado |
| SonarQube for IDE | Cada integrante instala y verifica la extensión en su propio IDE |

Un primer Quality Gate aprobado no equivale a ausencia de deuda histórica.
Registrar los problemas globales, la cobertura y los hotspots además del gate.

## Cuatro cursos y salida a Internet

La publicación queda retenida por instrucción del propietario hasta validar los
cuatro cursos. Android sigue a cargo de Antigravity; el propietario confirmó que
la IA requerida por su rúbrica aún no está implementada. Ver el
[encargo Android](ANTIGRAVITY_ANDROID_CIERRE.md).
No se inventan commits, revisiones, fechas de sprints, resultados ni videos.
Informe, PPT, Drive `Spring4` y videos se consolidan tras el cierre funcional.
