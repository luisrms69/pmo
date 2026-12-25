# ADR-0020 — Filtrado de recursos elegibles en Capacity Planning (integración opcional con Proposals)

**Estado:** aceptado · **Fecha:** 2026-12-25 · **Relaciona:** ADR-0019 (PMO Settings por Company),
ADR-0003 (capacidad de recursos / Capacity Planning), ADR-0002 (P4). Precedente externo:
`erpnext_proposals` (categorías comercializables = `Employee Grade`).

## Contexto

Capacity Planning lista a todo el personal en el alcance P4 del observador. El cliente necesita poder
**filtrar por categorías profesionales elegibles** (p. ej. solo las categorías comercializables), sin
convertir Proposals en dependencia obligatoria ni alterar los cálculos, permisos o reportes existentes.

Hecho decisivo de arquitectura: **las cinco vistas de la Page derivan 100% de la selección de empleados**
(`_selected_resources()` / `_selected_rows()`). Por tanto, el filtrado se logra restringiendo la
**selección efectiva** — sin tocar renderers, reportes ni motores de cálculo.

## Decisión

> **Un selector en el panel lateral alterna entre "Todo el personal" (predeterminado) y "Recursos
> elegibles".** La elegibilidad se resuelve **server-side por la Company de cada empleado**
> (`Employee.company`), según el origen configurado en `PMO Settings` de esa Company. La categoría
> profesional es el **`Employee Grade`** (`Employee.grade`, Custom Field provisto por HRMS —
> dependencia requerida de pmo).

### Origen de categorías elegibles (PMO Settings por Company, DocType propio)

- Campo `resource_eligibility_source` (Select): `""` (sin filtro) · `Local` · `ERPNext Proposals`.
- `Local`: child table `eligible_grades` (`PMO Eligible Grade`, DocType propio) con Employee Grades.
- `ERPNext Proposals`: `get_commercial_grades(company)` (grados comercializables de `Proposal Settings`),
  vía **import guardado** (`"erpnext_proposals" in frappe.get_installed_apps()` + try/except). **No** se
  modifica `required_apps` ni Proposals.

### Resolución y fail-open por Company

`pmo.capacity_page.get_resources` añade por recurso `eligible` (bool) y `eligibility_resolved` (bool). Un
empleado es **elegible** si su `grade` está en el conjunto elegible de su Company. **Fail-open por
Company:** si la Company no tiene configuración resoluble (sin PMO Settings, origen vacío, lista local
vacía, o Proposals no disponible/sin grados), sus empleados cuentan como **elegibles** y se marca
`eligibility_resolved=False` (no se oculta a nadie; continuidad operativa). Empleado sin `grade` en una
Company con configuración resoluble → no elegible.

### UX (conserva el diseño actual)

- Toggle compacto en el panel lateral; default "Todo el personal" = comportamiento actual intacto.
- **Selección efectiva = seleccionados ∩ modo activo.** Alternar modos **preserva** `selected` (no lo
  muta); en "Recursos elegibles" los empleados no elegibles **no afectan** los resultados mostrados, y al
  volver a "Todo el personal" se restauran. Búsqueda, contador, "Seleccionar todos" y "Limpiar" operan
  sobre el universo del modo activo.
- Aviso discreto **solo** cuando el modo elegible está activo y hay Companies sin configuración resoluble:
  icono junto al contador con explicación accesible + notificación temporal (no modal, no repetitiva); si
  hay mezcla de Companies resueltas y no resueltas, se indica que el filtro es **parcial**. Sin filas ni
  paneles permanentes.
- Traducciones al español vía `es.po` (+ `compile-po-to-mo`).

## Alcance y límites (lo que NO cambia)

- **Motores de cálculo** (`capacity`, `availability`, `planned_load`, `actual`), **asignaciones**,
  **Timesheets**, **líneas base**, **reportes existentes** y su `execute()`: **sin cambios**. El filtro
  vive en la selección de la Page, no en los reportes.
- **P4 intacto:** `get_resources` sigue usando `_scope_employees`; la elegibilidad es un subconjunto
  **dentro** del alcance P4, resuelto server-side; nunca amplía visibilidad.
- **Sin patches**; sin modificar Frappe/ERPNext/HRMS/Proposals. Los DocTypes nuevos/modificados
  (`PMO Settings`, `PMO Eligible Grade`) son **propios** de pmo (metadata sincronizada por `migrate`).

## Addendum — Filtro por Company en la barra superior

Complemento del mismo frente (misma release v0.30.0): un **selector de empresa en la toolbar** (Todas las
empresas por defecto / una específica), coherente con la arquitectura multiempresa. Es **client-side**:
refina los recursos ya cargados en el alcance P4 (no recarga del servidor, no toca reportes ni scope).
`get_resources` añade `company` al payload (metadata org. segura). La **selección efectiva** pasa a
`seleccionados ∩ modo ∩ empresa` (helper `_in_scope`), aplicada a las 5 vistas y gráficas; alternar empresa
**preserva** la selección. El aviso de elegibilidad se computa **exclusivamente** sobre las empresas
incluidas en el filtro (`_company_resources()`): empresa configurada → sin aviso; empresa sin config →
aviso; "Todas" con mezcla → aviso parcial. Fail-open conservado. Las opciones del selector derivan de las
empresas **presentes en el alcance** (coherente con P4; no consulta empresas sin empleados visibles).

## Consecuencias / pendientes

- La utilidad del filtro depende de que los Employees tengan `grade` asignado (dato, no código).
- Las vistas/toggle/selección efectiva son client-side: se validan visualmente (no hay harness JS en el
  proyecto); el backend de elegibilidad sí tiene cobertura de tests.
- El runbook de configuración (origen por Company) vive en el inventario privado.
