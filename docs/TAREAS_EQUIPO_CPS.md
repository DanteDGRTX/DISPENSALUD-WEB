# Trabajo real del equipo después de la integración local

No enviar mensajes ni publicar ramas desde esta entrega. Cada persona trabaja
con su identidad y revisa desde su cuenta. No fabricar commits, fechas o aprobaciones.
Antes de crear ramas, publicar y revisar la base integrada que acuerde el equipo;
el comando siguiente parte de esa base, no supone que `main` ya la contiene.

## Leonel — frontend y accesibilidad

```bash
git status
git switch -c codex/web-accesibilidad-sonar
```

Prompt: revisa `web/frontend/inventory/App.jsx`, `components.jsx`,
`inventory.css`, `web/frontend/presentation.js` y las pantallas web reales.
Contrasta los tamaños con la unidad de la rúbrica (16px y 16pt no equivalen),
etiquetas, teclado, foco, contraste y estados. Conserva el diseño y el contrato
Firebase. El aviso no-diagnóstico no implica aprobación DIGEMID. Corrige solo
hallazgos demostrables y añade pruebas que verifiquen el comportamiento cambiado.
Consulta el SonarQube real y el análisis IDE; registra el antes/después.

Validación: `npm test`, `npm run build` dentro de `web` y las pruebas de navegador
afectadas con emuladores. No repetir cambios ya presentes solo para generar commits.

## Luis — Android con Antigravity

Usar el [encargo Android actualizado](ANTIGRAVITY_ANDROID_CIERRE.md) en el worktree
correcto. Primero comparar ramas y preservar el trabajo integrado; después crear
una rama propia desde esa base. No comenzar otra vez desde `c5556e3`.
Validar `gradlew.bat testDebugUnitTest lintDebug assembleDebug`, pruebas
instrumentadas, cobertura/Sonar y una inferencia IA real antes de declarar cierre.

## Paola — QA y evidencias

```bash
git status
git switch -c codex/qa-evidencias-cps
```

Prompt: ejecuta `scripts/ci.py all`, revisa los reportes generados en `build/ci`
y el análisis local de `scripts/quality_local.py`. Verifica que el paquete incluye
inventario/migraciones y ambos JAR, sin datos privados. Revisa regresión por cuenta,
concurrencia, red y persistencia. Documenta resultados y limitaciones en
`docs/REPORTE_CALIDAD_LAB14.md`, diferenciando Jenkins linter, ejecución de pipeline,
webhook y SonarQube; no atribuyas a uno la evidencia del otro. Instala SonarQube
for IDE y guarda hallazgos reales, sin secretos ni datos de pacientes.

Validación: `web/.venv/Scripts/python.exe scripts/ci.py all` en Windows,
equivalente `.venv/bin/python` en Linux. Revisar con otro integrante antes de merge.

## Informe y exposición posteriores

Consolidar entregas originales de Sprints 1–4, roles, fechas y Gantt verificables;
informe, PPT y carpeta Drive `Spring4`. Grabar perfil administración, usuario web
y móvil. Administración actualmente permite consulta autorizada de inventario;
no demostrar un CRUD o métricas que ese perfil no implementa. Para móvil incluir
IA real narrada 3–5 minutos. Publicación y AWS esperan el cierre de los cuatro cursos.
