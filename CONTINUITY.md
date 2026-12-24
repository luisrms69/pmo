# CONTINUITY.md — pmo

**Fecha:** 2026-12-23
**Rama activa:** `feat/pmo-project-viewer` (base `version-16` @ v0.27.0 → objetivo PR **v0.28.0**, MINOR)
**Tarea actual:** rol transversal **`PMO Project Viewer`** (solo lectura de Project). En `/ship pr` hacia
`version-16`. Sin merge (lo hace el usuario).

---

## Recuperación rápida

Estoy cerrando por `/ship pr` la rama `feat/pmo-project-viewer` hacia `version-16` (objetivo **v0.28.0**,
MINOR). Crea un rol transversal para que **perfiles financieros/administrativos** puedan **consultar y
seleccionar** cualquier Project (solo lectura), **sin** gestión/modificación/eliminación y **sin**
compartición individual. Derivado del análisis de usuarios/perfiles de Actiglobal.

Contenido del PR (commit `3014dec`):
- **Role** `PMO Project Viewer` (`fixtures/role.json`) + **Custom DocPerm** sobre `Project`
  (`read=1`, `select=1`, resto `0`; `fixtures/custom_docperm.json`), declarados en `hooks.py`.
- **`permissions.py`:** `_is_project_reader()` exime al rol del filtro P4 **solo en lectura de Project**
  (`get_permission_query_conditions_project` + rama read de `has_permission_project`, **tras** las ramas
  de `share`/`write`). Excepción documentada a **ADR-0002** (Addendum). Write/create/delete/share siguen
  negados; Task/Baseline/Change Request/etc. sin cambios (el rol no tiene DocPerm sobre ellos).
- Addendum a `docs/adr/0002`, `docs/CHANGELOG.md`, `CLAUDE.md`. Bump MINOR 0.27.0 → 0.28.0.

Plan: `/ship pr` (bump + CONTINUITY + doc-review + tests) → push + PR → CI → **DETENER antes del merge**.

---

## Estado actual

### Ya cerrado
- Implementación + bump commiteados (`3014dec`): 8 archivos.
- Validado en `test-pmo.localhost` (site aislado, sin colateral): `bench migrate` limpio; rol creado;
  Custom DocPerm `read/select` sobre Project; `get_permission_query_conditions_project` del viewer = `''`
  (ve todos); `has_permission_project` read=True, write/create/delete/submit/share=False. Custom DocPerm
  de Project preexistentes intactos (26 → 27). Prueba con usuario efímero + `rollback`.
- ruff OK.

### En progreso
- `/ship pr`: tests por impacto (`test_privacy_read`, `test_privacy_write`), push + PR hacia `version-16`,
  reporte de CI. **Detener antes del merge.**

---

## Decisiones vigentes
- La exención P4 del rol es **solo lectura y solo Project**: vive en `_is_project_reader` y se aplica
  únicamente en las rutas de lectura. El rol no obtiene write/share por no ser owner ni tener DocShare
  (invariantes de ADR-0002 intactos).
- No se usa DocShare ni compartición individual (requisito explícito).
- **Merge = acción manual del usuario** en GitHub (Squash & Merge); este `/ship pr` se detiene antes del merge.

### Fuera de alcance
- Asignación del rol a perfiles/usuarios (decisión de negocio).

---

## No tocar
- `working_docs/revision-workflow-iso-ipa.md` (untracked pre-existente, ajeno a la rama).
- Motores de planeación, capacidad, costos laborales/CTC y gobernanza.
