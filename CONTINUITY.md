# CONTINUITY.md — pmo

**Fecha:** 2026-12-27
**Rama activa:** `fix/control-avisos-clasificacion` (base `version-16` @ v0.30.1 → objetivo PR **v0.30.2**, PATCH)
**Tarea actual:** clasificación/severidad/ruido de avisos en Project Control + corrección del falso positivo
del cap de riesgo del PHID. En `/ship pr` hacia `version-16`. Sin merge (lo hace el usuario).

---

## Recuperación rápida

Cerrando por `/ship pr` la rama `fix/control-avisos-clasificacion` hacia `version-16` (objetivo **v0.30.2**,
PATCH). Reduce ruido y corrige clasificación de avisos de Control de Proyecto, **sin** nuevos
DocTypes/campos/parámetros/rediseños ni recalibración del PHI (mismos pesos/bandas/caps). Cambios:

- **Ruta crítica = información** (`scheduling._sev_critical_count` → siempre `ok`): tener holgura 0 es normal.
- **Divergencia hábil/natural y divergencia de fechas de fin FUERA del listado de incidencias**
  (`estado.html`): notas informativas muted; conservan conteo, no suman al `total`.
- **Dedup de incoherencias** (`scheduling.analyze_schedule_integrity`): `incoherencias` = nº de tareas
  distintas (`incoherent ∪ multi_predecessor`).
- **Dos cálculos de fecha comprometida conservados y diferenciados** (plan vigente vs forecast CPM) — sin merge.
- **Planeación** (`project_control._planning_section`): `schedule_incomplete` excluye Completed/Cancelled y,
  en hitos, no exige esfuerzo.
- **Falso positivo PHI de riesgo** (`risk_signals` + `health`): señal por-riesgo `high_exposure_unmanaged`;
  el cap la usa en vez del cruce de conteos. `pending_evaluation` se mantiene como pendiente accionable.

Plan: `/ship pr` (bump 0.30.1→0.30.2 + CHANGELOG + arquitectura + CONTINUITY + doc-review + tests) → push +
PR → CI → **DETENER antes del merge**. Después: `/sync-check` + (tras CHECKPOINT PRE-RELEASE) `/ship release`.

---

## Estado actual

### Ya cerrado
- Implementación + 5 tests de regresión; 5 tests existentes ajustados a la nueva intención (sin debilitar).
- `/test-guard` **849 tests OK**; ruff OK; sin fixtures/schema/patches; sin tocar Frappe/ERPNext/HRMS.
- Validación visual del usuario en el sitio dev local: HTML/avisos/colores/severidades correctos.

### En progreso
- `/ship pr`: bump 0.30.1 → 0.30.2, docs, push + PR hacia `version-16`, reporte de CI. **Detener antes del merge.**

---

## Decisiones vigentes
- Alcance acotado a clasificación/presentación + correcciones; **sin recalibración del PHI**.
- Merge = acción del usuario (`/ship merge`); release posterior por `/ship release` (tag+Release sobre el mergeCommit).
- **Homologación a staging y producción: PENDIENTE** (sin despliegues en este ciclo).

### Fuera de alcance
- Despliegue a staging/producción.
- Borrado de ramas (requiere autorización expresa posterior).

### Pendiente de validación
- Instalación desde cero (heredado).

---

## No tocar
- El patch histórico `init_default_capacity_hours` (compatibilidad; regla no-patches).
- Motores de cálculo (slips, CPM, PHI math): esta tarea solo cambia *clasificación/presentación* de avisos
  y corrige un falso positivo, no *qué* se calcula.
- Datos `PERF …` y scripts de `one_offs/` en el sitio dev local (git-ignored).
