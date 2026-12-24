# CLAUDE.md — pmo

> **Reglas de operación Claude Code** (commits, PRs, base de datos, flujo de trabajo, prohibiciones git):
> Ver `/home/erpnext/Developer/frappe-infrastructure/.claude/CLAUDE.md`

---

## Estado del proyecto

- **Bench activo:** `/home/erpnext/frappe-bench-v16`
- **Branch protegida:** `version-16` (nunca commitear directamente — estándar Frappe)
- **Versión:** 0.24.0
- **En producción:** No

---

## Sites de desarrollo y prueba

| Site | Bench | Propósito | Notas |
|---|---|---|---|
| `<site-dev>` | frappe-bench-v16 | Desarrollo activo | Features, migrate, export-fixtures — puerto 8412 |
| `<site-test>` | frappe-bench-v16 | Tests unitarios | Solo para `bench run-tests` — nunca modificar manualmente |

**Reglas de uso:**
- `bench migrate` → siempre con `--site`. Nunca sin site en bench compartido.
- `bench run-tests` → siempre `<site-test>` — nunca en el site de desarrollo.
- `bench export-fixtures` → `<site-dev>`

**Apps en <site-test>:** frappe, erpnext, hrms, pmo

## Entorno
Ver contexto global en `frappe-infrastructure/.claude/CLAUDE.md`.

**Comandos frecuentes (bench v16):**
```bash
bench --site <site-dev> migrate
bench --site <site-dev> export-fixtures --app pmo
bench --site <site-test> run-tests --app pmo
bench build --app pmo
```
**NUNCA:** `bench migrate` sin `--site` — afecta todos los sites del bench compartido

---

## Qué hace esta app

Project Management Office. App de gestión de proyectos sobre el DocType nativo `Project` de ERPNext.

> La descripción del **sistema implementado** vive en `docs/tecnico/arquitectura.md`; las **decisiones**,
> en `docs/adr/`; el **backlog de producto**, en GitHub Issues. Este `CLAUDE.md` solo lleva el baseline del
> app y el conocimiento operativo específico (reglas Git, sitios, comandos).

---

## Fixtures

Los fixtures viven en `pmo/fixtures/` (custom_field, role, custom_role, custom_docperm, workflow,
workflow_state, custom_html_block) y se declaran en `hooks.py`. Al cambiar Custom Fields, Roles o
Workspaces: `bench --site <site-dev> export-fixtures --app pmo`.

> `custom_docperm.json`: Custom DocPerm sobre `Project` que concede al rol transversal `PMO Project
> Viewer` **read+select de solo lectura** (ADR-0002, Addendum). La exención P4 de ese rol vive en
> `pmo/permissions.py` (`_is_project_reader`). Editar el archivo versionado a mano es la fuente de
> verdad; no regenerar desde BD.

---

## Dependencias

**Apps requeridas:** `required_apps = ["erpnext", "hrms"]` en hooks.py (HRMS requerido desde v0.22.0).
**Dependencias externas:** Ninguna

---

## Tests

```bash
bench --site <site-test> run-tests --app pmo
```

Suite ejecutada vía `/test-guard` (seed + `--lightmode`).
**Site de tests dedicado:** `<site-test>` — nunca correr tests en el site de desarrollo.

---

## REGLAS GIT — PMO

### Antes de cada commit

- Correr linters en archivos modificados:
  ```bash
  ruff format <archivos .py modificados>
  npx prettier@2.7.1 --write <archivos .js modificados>
  ```

### Antes de cada PR

- [ ] Linters pasados
- [ ] Fixtures exportados si hubo cambios de Custom Fields, Roles, Workspaces
- [ ] Patch creado si hay cambios de esquema — **requiere autorización explícita**
- [ ] `bench --site <site-dev> migrate` limpio
- [ ] Ver checklist global en `frappe-infrastructure/CONTRIBUTING.md`

### PROHIBICIÓN ABSOLUTA — NUNCA TRABAJAR EN version-16

**`version-16` es la rama protegida de pmo. Es el estándar Frappe upstream.**

- **Nunca implementar cambios estando en `version-16`.**
- **Nunca crear commits estando en `version-16`.**
- **Nunca hacer push directo a `version-16`.** Todo cambio entra por PR.
- Todo cambio (incluso documental) debe iniciar en una **rama de trabajo** creada desde `version-16`
  limpio y sincronizado. Convención de prefijos: `feat/ fix/ docs/ chore/ refactor/ hotfix/`
  (ver `CONTRIBUTING.md`).
- `/ship commit` y `/ship push` deben **rechazar** si la rama es `version-16`.
- `/ship pr` debe exigir rama distinta de `version-16` (PR hacia `version-16` como base).

**Única excepción de bootstrap:** el primer commit + primer push a `version-16` solo para crear el
repo remoto vacío. Esa excepción **termina en cuanto se crea y valida el ruleset**. Después de eso,
ni un cambio documental va directo a `version-16`.

### Reglas específicas del proyecto

- PRs siempre a `version-16`
- Site de desarrollo: `<site-dev>`
- Site de tests: `<site-test>`
