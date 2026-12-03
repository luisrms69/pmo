# CONTINUITY.md — pmo

**Fecha:** 2026-12-03
**Rama activa:** `fix/handoff-ux-acta-inicio` (base `version-16` @ v0.24.1 → objetivo PR **v0.25.0**, MINOR)
**Tarea actual:** ciclo `/ship` de release **v0.25.0** — cierre funcional de los cinco bloques del workflow PMO.

---

## Recuperación rápida

Estoy trabajando en:
El cierre `/ship` de la rama `fix/handoff-ux-acta-inicio` hacia `version-16` (objetivo **v0.25.0**, MINOR).
La rama consolida **12 commits funcionales aprobados** (Acta de Inicio, Capacity, Riesgos Modelo B, Línea
base, Reportes, i18n, PHI, Cierre, indicadores de cronograma) + el bump + CONTINUITY.

Plan que estoy siguiendo:
`/ship pr` (bump 0.24.1→0.25.0 + CONTINUITY ya commiteados) → gate pr-ready → push + PR hacia `version-16`
→ CI verde → `/ship comentario-pr` → `/ship merge` (**merge manual del usuario** en GitHub) → `/ship release`
v0.25.0 (tag + GitHub Release) → `/sync-check`.

Objetivo inmediato:
PR OPEN único contra `version-16` con los 12 commits funcionales + bump, listo para revisión y CI.

Criterio de avance:
PR creado y CI verde; tras el merge, las 4 fuentes de verdad alineadas (versión 0.25.0 · mergeCommit · tag
v0.25.0 · GitHub Release v0.25.0).

---

## Estado actual

### Alcance consolidado (12 commits funcionales, base ccce8d6)
- **Ciclo de gobernanza end-to-end** (bloques 1–5): Acta de Inicio, Línea base, Control de cambios
  (addenda-céntrico), Cierre y Revisión posterior.
- **Riesgos Modelo B** (estados derivados + catálogo) — **2 patches idempotentes** (`rederive_risk_status`,
  `expand_risk_catalog_23`).
- **Advertencias no bloqueantes** antes de emitir Línea base y Acta de Cierre.
- **Indicadores de cronograma** a nivel proyecto derivados de tareas hoja (fin baseline/previsto/real) +
  consumidores (Project Control, PHI, Acta, reportes). Fórmulas/ponderaciones del PHI sin cambios.
- **Capacity Planning** (trabajo sin programar), **Reportes** (footer + cierre visual), **i18n** (inglés
  canónico + `es.po`), **PHI** (etiqueta de riesgo alineada al modelo de exposición).

### Pendiente inmediato
1. Gate pr-ready → push + creación del PR hacia `version-16`.
2. CI verde del PR.
3. `/ship comentario-pr` → `/ship merge` (**merge manual**) → `/ship release` v0.25.0 → `/sync-check`.

### No repetir / no ampliar
- **No** incorporar mejoras adicionales ni repetir las pruebas funcionales ya aprobadas.
- **No** incluir `working_docs/revision-workflow-iso-ipa.md` (excluido).

---

## Decisiones vigentes
- SemVer **MINOR** (0.24.1 → **0.25.0**): funcionalidad nueva compatible, sin breaking changes.
- **Merge = acción manual del usuario** en GitHub (Squash & Merge); Claude prepara gates + anexo y se detiene.
- **Actas y líneas base emitidas son inmutables**: la corrección de cronograma rige para cálculos nuevos;
  los snapshots congelados no se recomputan.
- **Instrucciones de actualización (en el release):** `bench migrate` obligatorio (schema de riesgos + 2
  patches idempotentes), `bench compile-po-to-mo` para traducciones, `bench build` para assets; sin cambios
  de `required_apps` (erpnext, hrms).

---

## Riesgos / cuidados
- **Pendiente de `erpnext_proposals` (NO bloquea el release de PMO):** aplicar una addenda arrastra el
  paquete de coordinación PMO (required_item_rule por Item Group) y genera tareas aunque el delta sea $0.
  La solución (marcador administrativo / idempotencia de coordinación) vive en `erpnext_proposals`.
- Deuda menor: ~70 msgids legacy en español huérfanos en `es.po` (se muestran en español; limpieza futura).

---

## Información faltante
- Ninguna para continuar; tras el PR y CI verde, el merge es manual del usuario en GitHub.
