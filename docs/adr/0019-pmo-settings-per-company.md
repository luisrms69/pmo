# ADR-0019 — PMO Settings por Company (Single → DocType normal)

**Estado:** aceptado · **Fecha:** 2026-12-25 · **Relaciona:** ADR-0013a (calibración del PHI / pesos),
ADR-0003 (capacidad de recursos / default de jornada). Precedente externo: `erpnext_proposals`
(Proposal Settings por Company, `autoname: field:company`, resolución estricta por empresa).

## Contexto

`PMO Settings` nació como **DocType Single** (una sola configuración global por sitio). Expone cuatro
parámetros funcionales: `execution_weight`, `schedule_weight`, `governance_weight` (calculado) y
`default_capacity_hours_per_day`. En un sitio **multi-Company**, un único juego global de parámetros es
incorrecto: cada empresa debe poder calibrar su PHI y su jornada predeterminada de forma independiente, sin
contaminación entre empresas.

Auditoría de consumidores (solo lectura):
- **PHI (pesos):** `pmo.phi.get_project_phi` / `phi_for_row` → `get_phi_weights()`.
- **Capacity (jornada default):** `pmo.capacity._global_default_hours()` dentro de
  `get_employee_daily_capacity`.
- El resto de la calibración del PHI (thresholds, bandas, caps, gates) permanece **versionada en código**
  (`pmo/health.py`); este DocType **no** es un catálogo general de parámetros.

## Decisión

> **`PMO Settings` pasa de Single a DocType normal con UN registro por Company**
> (`autoname: field:company`, campo `company` **reqd + unique**, validación explícita de unicidad).
> La resolución es **estricta por Company y sin fallback a otra empresa**:
> - **PHI** se resuelve por `Project.company`.
> - **Capacity** se resuelve por `Employee.company` (firma pública `get_employee_daily_capacity(employee,
>   date)` **intacta**; la company se deriva internamente).

### Empresa sin configuración → valores predeterminados versionados (sin creación automática)

- **PHI:** sin registro para la Company → `PHI_WEIGHTS` (`50/35/15`), idéntico al comportamiento previo.
- **Capacity:** sin registro para la Company (o Employee sin company) → predeterminado versionado
  `pmo.capacity.DEFAULT_CAPACITY_HOURS_PER_DAY = 8`.

### Semántica preservada (vacía / cero / predeterminada)

| Caso | Capacity | Pesos PHI |
|---|---|---|
| Company **sin registro** | **8** (predeterminado) | `50/35/15` |
| Registro con valor `v>0` | `v` | pesos del registro (validados Σ=100) |
| Registro con **0 / vacío** | **None** (missing — "sin default") | pesos inválidos → `50/35/15` |

El `0` solo significa "sin jornada por defecto" **cuando existe un registro que lo declara**; la mera
ausencia de registro nunca es `0`, es el predeterminado.

### Comparabilidad del PHI entre empresas

Con pesos por Company, dos empresas con ponderaciones distintas producen PHI **no directamente
comparables**. El Portafolio muestra una **nota discreta** cuando los proyectos listados usan más de un
conjunto de pesos (a nivel de reporte, sin columnas nuevas).

### Permisos

Se conservan los permisos actuales (System Manager, PMO Manager) y se respetan los **permisos nativos por
Company** (User Permission sobre `Company`, si se configuran). No se implementa aislamiento adicional en
este frente.

## Migración de datos — SIN patches, por mecanismos nativos

Regla de desarrollo del ecosistema: **no se crean ni modifican patches**. La migración se apoya en:

1. **Conversión de esquema nativa:** al quitar `issingle` del JSON, `bench migrate` crea `tabPMO Settings`
   y deja de tratarlo como Single. No requiere patch. Las filas de `tabSingles` **se conservan** (habilita
   rollback) y son inertes (ningún resolver las lee).
2. **Migración de datos = no-op en el estado real:** los sitios almacenaban exactamente los predeterminados
   (`50/35/15`, `8`), de modo que **ningún registro necesita crearse**: el fallback a defaults reproduce el
   comportamiento previo (verificado en un sitio de desarrollo multi-Company). Crear un registro por Company pasa a
   ser una **acción normal de UI**, solo cuando se desee un valor distinto del predeterminado.
3. **Compatibilidad con patches históricos (sin tocarlos):** `init_default_capacity_hours` usa
   `get_single_value`/`set_single_value`, que operan sobre `tabSingles` sin mirar `issingle`; tras la
   conversión escriben una fila huérfana **inocua** que ningún resolver lee. No se modifica.
4. **Instalaciones nuevas:** el DocType nace normal; sin registros → predeterminados versionados.

El procedimiento reproducible (respaldo → migrate → verificación de equivalencia → rollback) vive en el
inventario privado (`frappe-infrastructure/checkpoints/`).

## Consecuencias

- Configuración independiente por Company, sin contaminación (resolución estricta `{company}`).
- Resultados de PHI y Capacity **idénticos** antes/después cuando los parámetros coinciden (el caso real).
- Rollback limpio: revertir el código (vuelve a Single) + `migrate`; `tabSingles` quedó intacto.
- Los tests de capacidad pasan a ser **autocontenidos por Company** (helper de test dedicado).

## Pendientes de validación

- **Instalación desde cero** (`bench install-app pmo` en un sitio limpio ejecutando todo el historial de
  patches): verificar que el DocType nace normal, que `init_default_capacity_hours` corre sin error dejando
  solo una fila huérfana inocua en `tabSingles`, y que sin registros las resoluciones usan los predeterminados
  versionados. Validado hasta ahora en sitios de desarrollo **existentes** (incluido uno multi-Company); la
  instalación desde cero queda **pendiente**.
