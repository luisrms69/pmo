# CONTINUITY.md — pmo

**Fecha:** 2026-12-25
**Rama activa:** `feat/pmo-settings-por-company` (base `version-16` @ v0.28.0 → objetivo PR **v0.29.0**, MINOR)
**Tarea actual:** `PMO Settings` de **Single → DocType por Company** (ADR-0019). En `/ship pr` hacia
`version-16`. Sin merge (lo hace el usuario).

---

## Recuperación rápida

Cerrando por `/ship pr` la rama `feat/pmo-settings-por-company` hacia `version-16` (objetivo **v0.29.0**,
MINOR). Corrige la arquitectura de `PMO Settings`: pasa de **Single global** a **un registro por Company**
(`autoname: field:company`, `company` reqd+unique, validación de unicidad), para que cada empresa calibre su
PHI y su jornada predeterminada de forma independiente, sin contaminación entre empresas.

Contenido del PR (commit `3cf2256`):
- **DocType** `PMO Settings`: quita `issingle`, añade `company` (reqd+unique) y `autoname: field:company`.
- **Resolución estricta por Company, sin fallback a otra empresa:** PHI por `Project.company`
  (`get_phi_weights(company)` en `phi.py`); jornada default por `Employee.company`
  (`_global_default_hours(company)` en `capacity.py`; firma pública `get_employee_daily_capacity` **intacta**).
- **Empresa sin registro → predeterminados versionados:** PHI `PHI_WEIGHTS` (50/35/15); capacidad
  `DEFAULT_CAPACITY_HOURS_PER_DAY = 8`. Semántica preservada: registro con `0`/vacío → `None`; ausencia de
  registro → predeterminado.
- **Portafolio:** nota discreta a nivel de reporte cuando se mezclan ponderaciones PHI por Company.
- **ADR-0019** + addenda en ADR-0013a/0003 + arquitectura.md + índice. CHANGELOG + bump 0.28.0 → 0.29.0.
- **Tests de capacity autocontenidos por Company** (helper `capacity_helpers.py`); patch histórico **sin tocar**.

Plan: `/ship pr` (bump + CONTINUITY + doc-review + tests) → push + PR → CI → **DETENER antes del merge**.

---

## Estado actual

### Ya cerrado
- Implementación + docs + bump commiteados (`3cf2256`): 17 archivos.
- **Sin patches** (conversión de esquema nativa por `migrate`); core/fixtures/hooks/`availability.py` sin tocar.
- Validado en sitios de desarrollo existentes (uno de ellos multi-Company): `migrate` limpio (Single→normal,
  `tabPMO Settings` creada, 0 registros, `tabSingles` conservado); **regresión completa 795 tests OK**;
  equivalencia funcional antes/después confirmada (PHI 50/35/15 por Company; capacidad sin turno = 8).
- ruff check + format OK.

### En progreso
- `/ship pr`: push + PR hacia `version-16`, reporte de CI. **Detener antes del merge.**

---

## Decisiones vigentes
- **Sin patches**: regla de desarrollo del ecosistema; la migración de datos es un **no-op** (los valores del
  Single ya igualaban los predeterminados → no se crea ningún registro). Crear un registro por Company es una
  acción de UI posterior, solo si se desea un valor distinto del default.
- Resolución **estricta por Company**, nunca fallback a otra empresa.
- **Merge = acción manual del usuario** en GitHub (Squash & Merge); este `/ship pr` se detiene antes del merge.

### Fuera de alcance
- Filtrado de recursos por categorías profesionales (se abordará después).
- Despliegue a staging/producción.
- Aislamiento de edición por Company (se apoya en User Permission nativo si se configura; no se implementa aquí).

### Pendiente de validación
- **Instalación desde cero** (`bench install-app` corriendo todo el historial de patches): aún no validada.
  El procedimiento reproducible (respaldo → migrate → verificación → rollback) vive en el inventario privado.

---

## No tocar
- El patch histórico `init_default_capacity_hours` (compatibilidad verificada; **no modificar** — regla no-patches).
- Motores de planeación, capacidad, costos laborales/CTC y gobernanza.
