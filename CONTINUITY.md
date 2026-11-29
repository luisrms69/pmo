# CONTINUITY.md — pmo

**Fecha:** 2026-11-28
**Rama activa:** `fix/capacity-prepared-report` (base `version-16` @ v0.23.3 → objetivo PR **v0.24.0**, MINOR)
**Tarea actual:** `/ship pr` → merge → release **v0.24.0** de un lote de 4 cambios de Planificación de
Capacidad + gobernanza (seguimiento básico), con equivalencia exacta del motor.

---

## Recuperación rápida

Estoy trabajando en:
El **cierre `/ship`** de la rama `fix/capacity-prepared-report` hacia `version-16` (objetivo v0.24.0,
MINOR). La rama agrupa 4 cambios ya aprobados funcionalmente por el usuario.

Plan que estoy siguiendo:
`/ship pr` (bump 0.23.3→0.24.0 + CHANGELOG + CONTINUITY ya commiteados) → gate pr-ready → push + PR hacia
`version-16` → CI verde → `/ship comentario-pr` → `/ship merge` (merge manual del usuario en GitHub) →
`/sync-check` → `/ship release` v0.24.0 → limpieza de la rama.

Objetivo inmediato:
PR OPEN único contra `version-16` con los 4 cambios + release prep, listo para revisión y CI.

Criterio de avance:
PR creado y CI verde; tras merge, las 4 fuentes de verdad alineadas (versión 0.24.0 · mergeCommit · tag
v0.24.0 · GitHub Release v0.24.0).

---

## Estado actual

### Ya cerrado (commits de la rama, aprobados)
- `b61c3dd` fix(capacity): Prepared Reports modo síncrono (recupera la pantalla).
- `95336c8` feat(governance): seguimiento básico para proyectos excluidos (ADR-0014 D14).
- `2209ed4` perf(capacity): opt-A (reutilizar capacidad).
- `c5bfa1e` perf(capacity): opt-C (ausencias por rango).
- `42e6c74` chore(release): bump 0.24.0 + CHANGELOG.

### Pendiente inmediato
1. Gate pr-ready → push + creación del PR hacia `version-16`.
2. CI verde del PR.
3. `/ship comentario-pr` → `/ship merge` (merge manual) → `/sync-check` → `/ship release` v0.24.0 → limpieza.

### No repetir / no ampliar
- **No** implementar B/D/E/F ni otras optimizaciones.
- **No** tocar la matemática del motor ni contratos públicos (`get_availability`, `get_availability_range`).
- **No** modificar otras apps ni Proposals; **no** desplegar en producción.

---

## Decisiones vigentes
- Equivalencia exacta exigida y demostrada (golden byte a byte) en los 4 cambios; 782 tests OK.
- SemVer MINOR (0.23.3 → 0.24.0) por el `feat` de seguimiento básico.
- Merge = acción **manual** del usuario en GitHub (Squash & Merge); Claude prepara y se detiene.

---

## Archivos relevantes ahora
- Reporte/motor: `pmo/pmo/report/pmo_capacity_planning/pmo_capacity_planning.py` · `pmo/availability.py`.
- Página: `pmo/pmo/page/capacity_planning/capacity_planning.js` · `pmo/public/js/project_pmo.js`.
- Gobernanza: `pmo/orientation.py` · `pmo/risk_signals.py` · `pmo/schedule_commit.py`.
- Docs: `docs/adr/0014-project-governance-lifecycle.md` (D14) · `docs/tecnico/arquitectura.md` · `docs/CHANGELOG.md`.

## Riesgos / cuidados
- `es.po`/i18n no cambió en este lote; sin `compile-po-to-mo` requerido.
- La línea punteada de la gráfica depende de `line-graph-path` (frappe-charts) — ya vigente desde v0.23.3.

## Información faltante
- Ninguna para continuar; tras el PR, el merge es manual del usuario en GitHub.
