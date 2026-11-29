# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""Disponibilidad derivada por día (ADR-0003 Incremento 3).

Availability = Capacity (jornada neta) - no-laborables (Holiday List) - ausencias aprobadas (Leave).
Es DERIVADA: refleja el estado vigente de sus fuentes nativas; no se persiste ni se congela.

Reglas (decisiones fijadas):
    1. base = get_capacity(employee, date). Si es None → Availability None (config ausente NO se
       convierte silenciosamente en 0, aunque el día sea festivo o tenga Leave).
    2. si el día es Holiday en la Holiday List del employee (helper nativo) → 0.
    3. si hay Leave aprobada cubriendo el día: día completo → 0; medio día → base/2.
    4. si no → base.

No duplica la resolución de capacidad ni la de Holiday List: reutiliza `get_capacity` y los helpers
nativos. **HRMS es dependencia requerida** de pmo (Capacity Paso 4): el calendario laboral se resuelve con
`get_holiday_list_for_employee`, que bajo HRMS 16.x toma la lista desde **`Holiday List Assignment`**
(submitted; Employee → Company), NO desde el campo `Employee.holiday_list`. Leave vía `Leave Application`.
"""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import flt, getdate

from pmo.capacity import get_capacity


def _availability_from_capacity(
	employee: str, on_date, base: float | None, preloaded_leaves: list[dict] | None = None
) -> float | None:
	"""Disponibilidad a partir de una capacidad `base` YA resuelta (no re-consulta `get_capacity`).

	Contiene EXACTAMENTE las reglas de `get_availability` (festivo/ausencia); es la FUENTE ÚNICA de esa
	lógica. Permite a consumidores que ya resolvieron la capacidad del día (p. ej. el reporte Capacity
	Planning) evitar una segunda resolución idéntica, sin caché ni estado: solo paso de parámetro. `on_date`
	debe venir ya normalizado (`getdate`).

	Opt-C: `preloaded_leaves` opcional — lista de ausencias aprobadas del empleado precargadas por rango
	(`_approved_leaves_range`). Si se pasa, se filtra en memoria por el día (mismo predicado de fecha que la
	consulta diaria) en vez de re-consultar `_approved_leaves(employee, on_date)` por día. Si es `None`, cae
	al camino diario (contrato intacto para los demás consumidores). No es caché: la lista vive solo en el
	bucle del caller."""
	if base is None:
		return None  # sin capacidad → sin disponibilidad derivable (no 0)

	holiday_list = _holiday_list_for(employee)
	if holiday_list and _is_holiday(holiday_list, on_date):
		return 0.0

	if preloaded_leaves is None:
		leaves = _approved_leaves(employee, on_date)
	else:
		# Mismo predicado que la consulta diaria (`from_date <= día <= to_date`); mismos registros aprobados.
		leaves = [
			leave
			for leave in preloaded_leaves
			if getdate(leave["from_date"]) <= on_date <= getdate(leave["to_date"])
		]
	leave = _classify_leave(leaves, on_date)
	if leave == "full":
		return 0.0
	if leave == "half":
		return flt(base / 2, 2)
	return flt(base, 2)


def get_availability(employee: str, date=None) -> float | None:
	"""Horas disponibles del `employee` en `date`; None si no hay capacidad configurada.

	Contrato SIN cambios: resuelve la capacidad del día y aplica las reglas de festivo/ausencia (ahora en
	`_availability_from_capacity`, fuente única)."""
	on_date = getdate(date)
	return _availability_from_capacity(employee, on_date, get_capacity(employee, on_date))


def get_availability_range(employee: str, from_date, to_date) -> dict:
	"""{date: availability|None} por cada día de [from_date, to_date] (inclusive)."""
	start, end = getdate(from_date), getdate(to_date)
	if end < start:
		frappe.throw(_("To Date cannot be earlier than From Date."))

	result = {}
	day = start
	while day <= end:
		result[day] = get_availability(employee, day)
		day += timedelta(days=1)
	return result


# --- helpers (reutilizan nativo; HRMS requerido) --------------------------------


def _holiday_list_for(employee: str):
	"""Holiday List del employee vía helper nativo de ERPNext (Employee → Company → Global Defaults)."""
	from erpnext.setup.doctype.employee.employee import get_holiday_list_for_employee

	return get_holiday_list_for_employee(employee, raise_exception=False)


def _is_holiday(holiday_list, on_date) -> bool:
	from erpnext.setup.doctype.holiday_list.holiday_list import is_holiday

	return bool(is_holiday(holiday_list, on_date))


def _approved_leaves(employee: str, on_date) -> list[dict]:
	"""Leave Applications aprobadas del employee que cubren `on_date`.

	HRMS es dependencia requerida, por lo que `Leave Application` existe siempre; se conserva un guard
	defensivo (devuelve [] si faltara el doctype) para no romper en entornos atípicos."""
	if not frappe.db.exists("DocType", "Leave Application"):
		return []
	return frappe.get_all(
		"Leave Application",
		filters={
			"employee": employee,
			"status": "Approved",
			"docstatus": 1,
			"from_date": ["<=", on_date],
			"to_date": [">=", on_date],
		},
		fields=["half_day", "half_day_date"],
	)


def _approved_leaves_range(employee: str, from_date, to_date) -> list[dict]:
	"""Opt-C: ausencias aprobadas del `employee` cuyo periodo INTERSECTA `[from_date, to_date]`, en UNA
	consulta por empleado (en vez de una por día). Mismos filtros de aprobación que `_approved_leaves`
	(`status="Approved"`, `docstatus=1`); añade `from_date`/`to_date` para redistribuir cada registro a sus
	días en memoria (`_availability_from_capacity`). Mismo modelo de permisos (`get_all`, acotado por
	`employee`)."""
	if not frappe.db.exists("DocType", "Leave Application"):
		return []
	return frappe.get_all(
		"Leave Application",
		filters={
			"employee": employee,
			"status": "Approved",
			"docstatus": 1,
			"from_date": ["<=", getdate(to_date)],
			"to_date": [">=", getdate(from_date)],
		},
		fields=["from_date", "to_date", "half_day", "half_day_date"],
	)


def _classify_leave(leaves: list[dict], on_date) -> str | None:
	"""'full' si algún Leave cubre el día completo; 'half' si todos los que aplican son medio día ese
	día; None si no hay Leave. El medio día solo cuenta como tal si half_day_date == on_date."""
	if not leaves:
		return None
	for leave in leaves:
		is_half_on_date = leave.get("half_day") and getdate(leave.get("half_day_date")) == getdate(on_date)
		if not is_half_on_date:
			return "full"  # baja de día completo (o medio día que aplica a otra fecha)
	return "half"
