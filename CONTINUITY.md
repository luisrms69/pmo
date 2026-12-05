# CONTINUITY.md — pmo

**Fecha:** 2026-12-05
**Rama activa:** `feat/pmo-visual-uplift` (base `version-16` @ v0.25.0 → objetivo PR **v0.25.1**, PATCH)
**Tarea actual:** ciclo `/ship` de release **v0.25.1** — uplift visual de Project Control + optimización de carga del Workspace PMO (P1+P2).

---

## Recuperación rápida

Estoy trabajando en:
El cierre `/ship` de la rama `feat/pmo-visual-uplift` hacia `version-16` (objetivo **v0.25.1**, PATCH).
La rama consolida 3 commits: uplift visual (`0daf54d`), optimización `dashboard_bundle` P1+P2 (`bca8bf2`) y
el paquete de release (bump + CHANGELOG + docs).

Plan que estoy siguiendo:
`/ship pr` (bump 0.25.0→0.25.1 + CHANGELOG + docs + CONTINUITY) → gate pr-ready → push + PR hacia
`version-16` → CI verde → `/ship comentario-pr` → `/ship merge` (**merge manual del usuario** en GitHub) →
`/ship release` v0.25.1 (tag + GitHub Release) → `/sync-check` → eliminación de la rama de trabajo
(local + remota, con verificación de integración).

Objetivo inmediato:
PR OPEN único contra `version-16` con los 3 commits, listo para revisión y CI verde.

Criterio de avance:
PR creado y CI verde; tras el merge, las 4 fuentes de verdad alineadas (versión 0.25.1 · mergeCommit · tag
v0.25.1 · GitHub Release v0.25.1).

---

## Estado actual

### Alcance consolidado
- **Uplift visual** de Project Control (6 pestañas como unidad), footer institucional único, mejora
  moderada del Portafolio, sistema de estilos centralizado `pmo_ui.css` (tokens + primitivos `.pmo-ui`).
- **Optimización P1+P2** del Workspace PMO: `dashboard_bundle()` (1 `_data()` por carga) + *single-flight*
  en los 4 bloques → 6 peticiones concurrentes a 1; elimina el *cache stampede* del primer acceso.
- **Benchmark (Playwright, objetivo):** primer acceso frío ~19.1 s → ~3.2 s (−83 %), 7→1 peticiones,
  3→0 errores de carga; caliente marginal (~13 %).

### Pendiente inmediato
1. Gate pr-ready → push + creación del PR hacia `version-16`.
2. CI verde del PR.
3. `/ship comentario-pr` → `/ship merge` (**merge manual**) → `/ship release` v0.25.1 → `/sync-check` →
   borrar la rama de trabajo (local + remota) tras verificar integración.

### No repetir / no ampliar
- **No** más cambios visuales, funcionales ni de rendimiento.
- Mantener **fuera del repositorio** (`one_offs/` gitignored + untracked): respaldos del diseño original,
  entregables de evaluación externa, resultados del benchmark, capturas/scripts de demo y
  `working_docs/revision-workflow-iso-ipa.md`.

---

## Decisiones vigentes
- SemVer **PATCH** (0.25.0 → **0.25.1**): solo presentación y transporte de datos; sin motores, fórmulas,
  indicadores, permisos ni reglas de negocio.
- **Merge = acción manual del usuario** en GitHub (Squash & Merge); Claude prepara gates + anexo y se detiene.
- **Instrucciones de actualización (en el release):** `bench migrate` (sincroniza el fixture de los Custom
  HTML Blocks del Workspace PMO) y `bench build` (assets: `pmo_ui.css`). Sin `export-fixtures`.

---

## Riesgos / cuidados
- La mejora de rendimiento es decisiva en **frío** (primer acceso); en **caliente** (<60 s) es marginal.
  No se optimizó el motor de cálculo (fuera de alcance).
- El footer institucional quedó **pequeño y con consistencia mejorable** (decisión de alcance: sin
  refinamiento adicional).

---

## Información faltante
- Ninguna para continuar; tras el PR y CI verde, el merge es manual del usuario en GitHub.
