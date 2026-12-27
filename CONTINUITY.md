# CONTINUITY.md — pmo

**Fecha:** 2026-12-26
**Rama activa:** `feat/perf-project-control` (base `version-16` @ v0.30.0 → objetivo PR **v0.30.1**, PATCH)
**Tarea actual:** optimización de rendimiento de **Project Control** (pestañas Resumen y Estado del
cronograma), sin cambio funcional. En `/ship pr` hacia `version-16`. Sin merge (lo hace el usuario).

---

## Recuperación rápida

Cerrando por `/ship pr` la rama `feat/perf-project-control` hacia `version-16` (objetivo **v0.30.1**, PATCH).
Diagnóstico: Resumen (`get_summary_html`) y Estado (`get_schedule_html`) eran lentos por `is_holiday` de
erpnext (una `db.exists` por día, sin deduplicación con filtros dict) y por recomputar motores dentro de la
misma petición. Tres optimizaciones **behavior-preserving**:

- **P1 — calendario por petición** (`pmo/scheduling.py`): `_holiday_set` carga los festivos (`is_half_day=0`)
  a un `set` en `frappe.local` **una vez por petición** (sin persistencia entre peticiones); `_is_holiday`
  consulta el set. Semántica idéntica.
- **P2 — reuso del CPM** (`pmo/scheduling.py` + `pmo/project_control.py`): `analyze_critical_path(..., slack=)`
  reutiliza el slack ya calculado; `_schedule_view`/`get_summary_html` calculan el CPM una sola vez.
- **P3 — reuso de `sr`/snapshot** (`pmo/project_control.py` + `pmo/status_date.py`): `get_summary_html`
  calcula `build_status_report` una vez y lo inyecta en el compositor y en PHI; `_build_status_report`
  (cuerpo interno; envoltura whitelisted intacta) impone **P4 antes** de construir el snapshot y lo devuelve
  para reutilizarlo en `_schedule_view` (un solo `build_snapshot`).

Rendimiento (local, 50/100/150 tareas, calendario multi-mes): 150 tareas ~4.5 s → ~0.25 s (~18×), consultas
`holiday` → 0, `build_snapshot`/`analyze_schedule_slack` 2× → 1×. HTML renderizado idéntico.

Plan: `/ship pr` (bump + CHANGELOG + arquitectura + CONTINUITY + doc-review + tests) → push + PR → CI →
**DETENER antes del merge**. Después: `/sync-check` + (tras CHECKPOINT PRE-RELEASE) `/ship release`.

---

## Estado actual

### Ya cerrado
- Implementación P1/P2/P3 + 41 tests nuevos/adaptados; **sin fixtures/custom fields/schema/patches**; sin
  tocar Frappe/ERPNext/HRMS. Firmas públicas intactas (solo params internos opcionales retrocompatibles).
- `/test-guard` **844 tests OK** (803 base + 41). ruff OK.
- Validación funcional real del contenido renderizado (indicadores/PHI/Estado/Gantt/ruta crítica/holguras/
  corte/Financiera/Gobernanza) + validación manual del usuario en el sitio dev local (código de la rama).

### En progreso
- `/ship pr`: bump 0.30.0 → 0.30.1, CHANGELOG + arquitectura + CONTINUITY, push + PR hacia `version-16`,
  reporte de CI. **Detener antes del merge.**

---

## Decisiones vigentes
- Optimizaciones **sin cambio funcional**: indicadores, PHI, líneas base, snapshots, P4, contratos whitelisted
  y HTML idénticos antes/después (equivalencia verificada por tests y por validación funcional).
- **Caché de calendario limitada a la petición** (`frappe.local`), sin persistencia entre peticiones (un
  cambio de calendario se refleja en la siguiente petición).
- **Merge = acción manual del usuario** en GitHub (Squash & Merge); este `/ship pr` se detiene antes del merge.
- Bump **PATCH** (perf sin API pública nueva ni breaking).

### Fuera de alcance
- Despliegue a staging/producción.
- Batching del N+1 de `build_snapshot` (ToDo/Employee) — mejora adicional no incluida (P4 del diagnóstico).
- Borrado de ramas (requiere autorización expresa; no se hace en este ciclo).

### Pendiente de validación
- Instalación desde cero (heredado; ver inventario privado).

---

## No tocar
- El patch histórico `init_default_capacity_hours` (compatibilidad; regla no-patches).
- Motores de planeación, capacidad, costos y gobernanza (esta tarea solo optimiza *cómo* se componen,
  no *qué* calculan).
- Los datos de rendimiento `PERF …` y su Holiday List en el sitio dev local (se conservan para pruebas de
  rendimiento futuras); los scripts de profiling viven en `one_offs/` (git-ignored, no entran al repo).
