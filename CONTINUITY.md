# CONTINUITY.md — pmo

**Fecha:** 2026-12-25
**Rama activa:** `feat/capacity-resource-eligibility` (base `version-16` @ v0.29.0 → objetivo PR **v0.30.0**, MINOR)
**Tarea actual:** filtrado de recursos **elegibles** + filtro por **Company** en Capacity Planning
(ADR-0020). En `/ship pr` hacia `version-16`. Sin merge (lo hace el usuario).

---

## Recuperación rápida

Cerrando por `/ship pr` la rama `feat/capacity-resource-eligibility` hacia `version-16` (objetivo **v0.30.0**,
MINOR). Añade a la Page Capacity Planning: (1) selector **"Todo el personal" / "Recursos elegibles"** en el
panel lateral; (2) selector de **empresa** en la barra superior. La elegibilidad se resuelve server-side por
`Employee.company` según `PMO Settings` (origen **Local** vía child `PMO Eligible Grade`, o **ERPNext
Proposals** con import guardado — opcional, sin tocar `required_apps`).

Contenido del PR (commit `b998712`):
- **`capacity_page.py`:** `get_resources` añade `eligible`, `eligibility_resolved` y `company` al payload;
  resolución por Company con **fail-open** (sin config resoluble → eligible=True, resolved=False).
- **`capacity_planning.js`:** toggle de elegibles + selector de empresa (client-side); **selección efectiva
  = seleccionados ∩ modo ∩ empresa** aplicada a las 5 vistas y gráficas; alternar modo/empresa **preserva**
  la selección; aviso discreto (icono + alerta temporal) acotado **solo** a las empresas del filtro.
- **PMO Settings** (DocType propio): `resource_eligibility_source` (Select) + `eligible_grades` (tabla) +
  nuevo child **`PMO Eligible Grade`**.
- Traducciones ES (`es.po` + `compile-po-to-mo`). ADR-0020 + addendum + índice + CHANGELOG. Bump 0.29.0 → 0.30.0.

Plan: `/ship pr` (CONTINUITY + doc-review + tests) → push + PR → CI → **DETENER antes del merge**.

---

## Estado actual

### Ya cerrado
- Implementación + docs + bump commiteados (`b998712`): 13 archivos.
- **Sin patches**; core/reportes/P4/motores/asignaciones/Timesheets/líneas base **sin tocar**; Proposals solo
  se lee (opcional).
- Regresión `/test-guard` **803 tests OK**; esquema migrado (nuevo child + campos en PMO Settings) y
  equivalencia/validación visual aprobada por el usuario en el sitio dev multi-Company.
- ruff + prettier OK.

### En progreso
- `/ship pr`: push + PR hacia `version-16`, reporte de CI. **Detener antes del merge.**

---

## Decisiones vigentes
- Filtro por empresa y toggle de elegibles son **client-side** (refinan el alcance P4 ya cargado; no recargan,
  no tocan reportes ni scope).
- **Fail-open por Company**: sin configuración resoluble → se muestra todo + aviso; nunca se oculta por falta
  de config. El aviso responde **solo** a las empresas incluidas en el filtro.
- Categoría = **Employee Grade**. Integración con Proposals **opcional** (import guardado).
- **Merge = acción manual del usuario** en GitHub (Squash & Merge); este `/ship pr` se detiene antes del merge.

### Fuera de alcance
- Despliegue a staging/producción.
- Borrado de ramas (requiere autorización expresa; no se hace en este ciclo).

### Pendiente de validación
- Instalación desde cero (heredado de v0.29.0; ver inventario privado).

---

## No tocar
- El patch histórico `init_default_capacity_hours` (compatibilidad; regla no-patches).
- Motores de planeación, capacidad, costos y gobernanza.
