# CONTINUITY.md — pmo

**Fecha:** 2026-12-09
**Rama activa:** `feat/portfolio-collapsible-sections` (base `version-16` @ v0.25.1 → objetivo PR **v0.26.0**, MINOR)
**Tarea actual:** ciclo `/ship pr` de dos mejoras visuales aprobadas — secciones colapsables del Portafolio + footer de Gobernanza centrado.

---

## Recuperación rápida

Estoy trabajando en:
El cierre `/ship` de la rama `feat/portfolio-collapsible-sections` hacia `version-16` (objetivo **v0.26.0**, MINOR).
Dos mejoras exclusivamente de presentación, ya validadas en GUI por el usuario en `proposals-acti.dev` (8410).

Plan que estoy siguiendo:
`/ship pr` (bump 0.25.1→0.26.0 + CONTINUITY + doc-review + tests) → gate `pr-ready` → push + PR hacia
`version-16` → CI verde → `/ship comentario-pr` → `/ship merge` (**merge manual del usuario** en GitHub) →
`/ship release` v0.26.0 (tag + GitHub Release) → `/sync-check` → eliminación de la rama (con verificación de integración).

Objetivo inmediato:
Presentar el gate `pr-ready` y, tras autorización, push + creación del PR único contra `version-16`.

Criterio de avance:
PR OPEN con los commits de la rama y CI verde; tras el merge, 4 fuentes de verdad alineadas (v0.26.0 ·
mergeCommit · tag v0.26.0 · GitHub Release v0.26.0).

---

## Estado actual

### Ya cerrado
- Implementación + bump commiteados (`ded3b13`): `pmo_portfolio.js`, `fixtures/custom_html_block.json`, `__init__.py`.
- Validación visual del usuario en 8410: **ambas mejoras aprobadas**.
- Fixture materializado en `proposals-acti.dev` vía `bench migrate` (autorizado).

### En progreso
- `/ship pr`: CONTINUITY (este commit) → `/doc-review` → `/test-guard` → gate `pr-ready`.

### Pendiente inmediato
1. `/doc-review` alcance=push y `/test-guard`.
2. Gate `pr-ready` → autorización del usuario para push + creación del PR.
3. Tras merge: `/ship release` v0.26.0 + `/sync-check` + borrado de rama.

### No repetir
- No re-investigar la expiración de sesiones (cerrada por decisión del usuario; ajena a esta rama).
- No proponer mecanismos alternativos a `bench migrate` para fixtures (único autorizado).
- No tocar `working_docs/revision-workflow-iso-ipa.md` (untracked pre-existente, fuera de alcance).

---

## Decisiones vigentes
- Alcance funcional congelado: SOLO las dos mejoras visuales. Versionado/CONTINUITY/doc/tests son artefactos del procedimiento, autorizados por el usuario.
- SemVer **MINOR** (0.25.1 → **0.26.0**): secciones colapsables = funcionalidad visible nueva al usuario; footer = fix. Gana MINOR.
- Footer de Gobernanza: las reglas CSS viven en el `style` del propio Custom HTML Block porque el shadow DOM no recibe `pmo_ui.css`.
- Estado de colapso **en memoria** (sin persistencia), por diseño.
- **Merge = acción manual del usuario** en GitHub (Squash & Merge); Claude prepara gates + anexo y se detiene.
- Instrucción de actualización en el release: `bench migrate` (sincroniza el fixture del Custom HTML Block de Gobernanza). Sin `export-fixtures`.

---

## Archivos relevantes ahora

### Leer primero
- `pmo/pmo/page/pmo_portfolio/pmo_portfolio.js` — secciones colapsables.
- `pmo/fixtures/custom_html_block.json` — bloque "PMO Governance" (footer).

### Probablemente editar
- `CONTINUITY.md` (este commit).

### No tocar
- `working_docs/revision-workflow-iso-ipa.md` (ajeno a la rama).

---

## Riesgos / cuidados
- CI: no introducir correcciones de código operativo para poner CI en verde sin autorización (regla de remediación de CI).
- El Custom HTML Block se cachea en navegador; validar footer con hard refresh.

---

## Información faltante
- Ninguna conocida para cerrar el PR.
