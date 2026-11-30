# CONTINUITY.md — pmo

**Fecha:** 2026-11-29
**Rama activa:** `docs/regularizacion-estandar` (base `version-16` @ v0.24.0 → objetivo PR **v0.24.1**, PATCH)
**Tarea actual:** `/ship pr` → merge → release **v0.24.1** de la regularización documental, como ciclo
independiente, antes de iniciar desarrollo funcional.

---

## Recuperación rápida

Estoy trabajando en:
El **cierre `/ship`** de la rama `docs/regularizacion-estandar` hacia `version-16` (objetivo v0.24.1,
PATCH). La rama contiene **solo** la regularización documental (estructura MkDocs, índices, CHANGELOG
retro-poblado, baseline de CLAUDE.md, archivado histórico) + el bump. Sin cambios de código.

Plan que estoy siguiendo:
`/ship pr` (bump 0.24.0→0.24.1 + CHANGELOG + CONTINUITY ya commiteados) → gate pr-ready → push + PR hacia
`version-16` → CI verde → `/ship comentario-pr` → `/ship merge` (merge manual del usuario) → `/sync-check`
→ `/ship release` v0.24.1 → limpieza de la rama.

Objetivo inmediato:
PR OPEN único contra `version-16` con la regularización + bump, listo para revisión y CI.

Criterio de avance:
PR creado y CI verde; tras merge, las 4 fuentes de verdad alineadas (versión 0.24.1 · mergeCommit · tag
v0.24.1 · GitHub Release v0.24.1).

---

## Estado actual

### Ya cerrado (commits de la rama)
- `74e89c2` docs: regularización documental conforme al estándar del ecosistema.
- `246d5ce` chore(release): bump a v0.24.1 + CHANGELOG.

### En progreso
- `/ship pr`: preparación completada; detenido en el gate pr-ready esperando autorización de push + PR.

### Pendiente inmediato
1. Autorización del gate pr-ready → push + creación del PR hacia `version-16`.
2. CI verde del PR.
3. `/ship comentario-pr` → `/ship merge` (merge manual) → `/sync-check` → `/ship release` v0.24.1 → limpieza.

### No repetir / no ampliar
- **No** iniciar desarrollo funcional ni modificar BD en esta etapa.
- **No** apilar trabajo funcional sobre esta rama (regularización = ciclo independiente).
- **No** tocar los hostnames en ADRs (inmutables; fuera de este PR) ni los residuos de BD (mantenimiento aparte).

---

## Decisiones vigentes
- La regularización es **solo documentación/config**; sin cambios de código ni comportamiento. SemVer **PATCH**.
- Hostnames de entorno interno genericados a placeholders `<site-dev>`/`<site-test>` por el guard de datos
  de cliente del repo público (solo en `CLAUDE.md` e inventario archivado; ADRs no se tocan).
- Merge = acción **manual** del usuario en GitHub (Squash & Merge); Claude prepara y se detiene.
- **Siguiente etapa (tras merge):** revisión integral del workflow ISO 21502/21505 + IPA (solo diseño);
  su resultado fija las prioridades definitivas del backlog (#5, #33–#37, #10). Nada de implementación aún.

---

## Archivos relevantes ahora

### Leer primero
- `docs/tecnico/arquitectura.md` · `docs/adr/0014-project-governance-lifecycle.md` (ciclo de vida vigente).

### Probablemente editar
- Ninguno en esta etapa (solo cierre del PR documental).

### No tocar
- ADRs (append-only/inmutables) · código funcional · BD · otras apps.

---

## Riesgos / cuidados
- Dictamen de planificación con dos correcciones ya registradas: **#9 ya está CLOSED** (superado por
  ADR-0017 I.3) y el **PHI NO está bloqueado en código** (motor + Portfolio/Project Control ya surfaced;
  pendiente: validar con datos reales y decidir el reemplazo del semáforo). El texto "PHI bloqueado" de
  ADR-0014 D12 / ADR-0016 D6 está **STALE** → reconciliar en la revisión del workflow.
- CI del repo usa MariaDB con TLS; el workflow ya quedó en `mariadb:11.8` (v0.24.0).

---

## Información faltante
- Ninguna para continuar; tras el PR, el merge es manual del usuario en GitHub.
