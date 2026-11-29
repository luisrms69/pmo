# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""Reporte PMO Capacity Planning (ADR-0003 D6 / ADR-0002 P4).

Fila primaria = Employee x periodo. Deriva Capacity/Availability/PlannedLoad/Actual y aplica el
enmascarado P4 SERVER-SIDE por observador antes de devolver datos:

- Executive -> todas las personas + identidades permitidas completas.
- PMO Manager -> todas las personas cuantitativamente + P4.
- Employee normal -> únicamente su propio Employee + P4.

P4: las horas de Projects que el observador NO puede ver (boundary P0) se agregan en un único bucket
"Comprometido (confidencial)" = total - Sigma(visibles); nunca se enumeran ni se envían al cliente los
Projects/Tasks confidenciales. Planned y Actual nunca se suman; dos utilizaciones separadas.
"""

import frappe
from frappe.utils import add_days, flt, formatdate, get_first_day, getdate

from pmo.actual import get_actual_by_project
from pmo.availability import _approved_leaves_range, _availability_from_capacity
from pmo.capacity import get_capacity
from pmo.permissions import _is_global_reader, is_project_visible
from pmo.planned_load import get_planned_load_by_project

MANAGER_ROLE = "PMO Manager"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	from_date, to_date = getdate(filters.from_date), getdate(filters.to_date)
	if to_date < from_date:
		frappe.throw(frappe._("To Date cannot be earlier than From Date."))
	granularity = filters.get("granularity") or "Day"
	observer = frappe.session.user

	data = []
	for emp in _scope_employees(observer, filters, from_date, to_date):
		data.extend(_employee_rows(emp, observer, from_date, to_date, granularity))

	# chart y report_summary derivan EXCLUSIVAMENTE de `data` ya enmascarado (P4): nunca etiquetan
	# Project/Task ni exponen conteo de proyectos confidenciales; el Confidencial ya está sumado en
	# Planned total, así que los KPIs no se subestiman (Total = Visible + Confidencial).
	return _columns(), data, None, _build_chart(data, filters), _build_summary(data)


# --- alcance de filas (por observador) -----------------------------------------


def _tier(observer):
	if observer == "Administrator" or _is_global_reader(observer):
		return "executive"
	if MANAGER_ROLE in frappe.get_roles(observer):
		return "manager"
	return "normal"


def _scope_employees(observer, filters, from_date, to_date):
	if _tier(observer) == "normal":
		own = frappe.db.get_value("Employee", {"user_id": observer, "status": "Active"}, "name")
		return [own] if own else []

	if filters.get("employee"):
		candidates = [filters.employee]
	else:
		candidates = frappe.get_all("Employee", filters={"status": "Active"}, pluck="name")

	scoped = []
	for emp in candidates:
		if get_capacity(emp, to_date) is not None or _has_activity(emp, from_date, to_date):
			scoped.append(emp)
	return scoped


def _has_activity(emp, from_date, to_date):
	planned = get_planned_load_by_project(emp, from_date, to_date)
	if planned["days_by_project"] or planned["unscheduled"] or planned["issues"]:
		return True
	return bool(get_actual_by_project(emp, from_date, to_date))


# --- filas por Employee ---------------------------------------------------------


def _bucket_key(date, granularity):
	if granularity == "Total":
		return "Total"  # un único bucket por Employee para todo el rango
	if granularity == "Week":
		return add_days(date, -date.weekday())  # lunes de la semana
	if granularity == "Month":
		return get_first_day(date)
	return date


def _period_label(key, granularity):
	if granularity == "Total":
		return frappe._("Total")
	if granularity == "Week":
		return frappe._("Week of {0}").format(formatdate(key))
	if granularity == "Month":
		return key.strftime("%Y-%m")
	return formatdate(key)


def _employee_rows(emp, observer, from_date, to_date, granularity):
	planned = get_planned_load_by_project(emp, from_date, to_date)
	actual = get_actual_by_project(emp, from_date, to_date)
	planned_days = planned["days_by_project"]
	# Opt-C: una sola consulta de ausencias por empleado para todo el rango; se filtra por día en memoria
	# dentro de _availability_from_capacity (sin caché; la lista vive solo en esta llamada).
	emp_leaves = _approved_leaves_range(emp, from_date, to_date)

	buckets = {}
	day = from_date
	while day <= to_date:
		pv = pc = av = ac = 0.0
		for project, days in planned_days.items():
			hours = days.get(day, 0)
			if hours:
				if is_project_visible(project, observer):
					pv += hours
				else:
					pc += hours
		for project, days in actual.items():
			hours = days.get(day, 0)
			if hours:
				if is_project_visible(project, observer):
					av += hours
				else:
					ac += hours

		cap = get_capacity(emp, day)
		# Opt-A: reutiliza la capacidad ya resuelta (`day` ya es fecha) en vez de re-consultarla dentro de
		# get_availability. Opt-C: pasa las ausencias precargadas del empleado (filtro por día en memoria).
		# Mismas reglas (fuente única `_availability_from_capacity`); sin caché ni estado.
		avail = _availability_from_capacity(emp, day, cap, preloaded_leaves=emp_leaves)
		bucket = buckets.setdefault(
			_bucket_key(day, granularity),
			{"cap": 0.0, "avail": 0.0, "pv": 0.0, "pc": 0.0, "av": 0.0, "ac": 0.0, "has_cap": False},
		)
		# ADR-0010 D1: marca si ALGÚN día del periodo tiene capacidad resoluble; si ninguno, las métricas
		# derivadas quedan None (no 0) para no reportar sobreasignación falsa por capacidad sin configurar.
		bucket["has_cap"] = bucket["has_cap"] or (cap is not None)
		bucket["cap"] += flt(cap) if cap is not None else 0
		bucket["avail"] += flt(avail) if avail is not None else 0
		bucket["pv"] += pv
		bucket["pc"] += pc
		bucket["av"] += av
		bucket["ac"] += ac
		day = add_days(day, 1)

	status = _status(emp, to_date, planned)
	# Trabajo asignado SIN fechas (ADR-0003 D2): el motor ya lo separa en `unscheduled`. Es per-Employee
	# (no ubicable en ningún periodo) → se expone UNA sola vez por empleado para NO duplicarlo al cambiar
	# granularidad, agregar o exportar. NUNCA entra en planned_total/free/series temporales. P4-safe: solo
	# la SUMA de horas (sin identidad de Task/Project, igual que el bucket confidencial de planned_total).
	unscheduled_hours = flt(sum(u["hours"] for u in planned["unscheduled"]), 2)
	# Identidad organizacional del Employee (no es identidad de Project → fuera de P4); el tier de
	# observador ya limita QUÉ Employees aparecen.
	designation, department = frappe.db.get_value("Employee", emp, ["designation", "department"]) or (
		None,
		None,
	)
	rows = []
	for key in sorted(buckets, key=str):
		b = buckets[key]
		planned_total = flt(b["pv"] + b["pc"], 2)
		actual_total = flt(b["av"] + b["ac"], 2)
		# ADR-0010 D1: sin capacidad configurada en el periodo → availability/free/overallocation/util = None
		# (no derivables). No es 0 ni sobreasignación; el recurso queda marcado como "capacidad faltante".
		has_cap = b["has_cap"]
		avail = flt(b["avail"], 2) if has_cap else None
		rows.append(
			{
				"employee": emp,
				"designation": designation,
				"department": department,
				"period": _period_label(key, granularity),
				"capacity": flt(b["cap"], 2) if has_cap else None,
				"availability": avail,
				"planned_visible": flt(b["pv"], 2),
				"confidential": flt(b["pc"], 2),
				"planned_total": planned_total,
				"actual_visible": flt(b["av"], 2),
				"actual_confidential": flt(b["ac"], 2),
				"actual_total": actual_total,
				"free": flt(avail - planned_total, 2) if has_cap else None,
				"overallocation": flt(max(0.0, planned_total - avail), 2) if has_cap else None,
				"util_planned": flt(planned_total / avail * 100, 1) if (has_cap and avail > 0) else None,
				"util_actual": flt(actual_total / avail * 100, 1) if (has_cap and avail > 0) else None,
				"unscheduled_hours": 0.0,  # se rellena solo en la 1ª fila del empleado (ver abajo)
				"status": status,
			}
		)
	# `unscheduled_hours` vive una sola vez por empleado (1ª fila): sumar la columna sobre todas las filas
	# da el total del empleado SIN multiplicarlo por el nº de periodos (Day/Week/Month/Total) ni por fila.
	if rows:
		rows[0]["unscheduled_hours"] = unscheduled_hours
	return rows


def _status(emp, to_date, planned):
	"""Flags de integridad SIN identidad (P4-safe): solo presencia de categorías, no nombres ni conteos."""
	flags = []
	if get_capacity(emp, to_date) is None:
		flags.append(frappe._("missing capacity"))
	if planned["issues"]:
		flags.append(frappe._("inconsistencies"))
	if planned["unscheduled"]:
		flags.append(frappe._("no dates"))
	if planned["unmapped"]:
		flags.append(frappe._("mapping"))
	return " · ".join(flags)


# --- columnas -------------------------------------------------------------------


def _columns():
	def col(field, label, ftype="Float", width=110, options=None):
		c = {"fieldname": field, "label": frappe._(label), "fieldtype": ftype, "width": width}
		if options:
			c["options"] = options
		return c

	return [
		col("employee", frappe.N_("Employee"), "Link", 140, "Employee"),
		col("designation", frappe.N_("Designation"), "Link", 130, "Designation"),
		col("department", frappe.N_("Department"), "Link", 130, "Department"),
		col("period", frappe.N_("Period"), "Data", 130),
		col("capacity", frappe.N_("Capacity")),
		col("availability", frappe.N_("Availability")),
		col("planned_visible", frappe.N_("Planned visible")),
		col("confidential", frappe.N_("Committed (confidential)"), "Float", 180),
		col("planned_total", frappe.N_("Planned total")),
		col("actual_visible", frappe.N_("Actual visible")),
		col("actual_confidential", frappe.N_("Actual confidential"), "Float", 150),
		col("actual_total", frappe.N_("Actual total")),
		col("free", frappe.N_("Free capacity")),
		col("unscheduled_hours", frappe.N_("Unscheduled"), "Float", 130),
		col("overallocation", frappe.N_("Overallocation"), "Float", 130),
		col("util_planned", frappe.N_("Planned util. %"), "Float", 140),
		col("util_actual", frappe.N_("Actual util. %"), "Float", 120),
		col("status", frappe.N_("Status"), "Data", 200),
	]


# --- chart y report_summary (derivados solo de `data` ya enmascarado; P4-safe) --------


def _build_chart(data, filters):
	"""Barras Availability vs Planned total. Con filtro employee → labels por periodo; sin filtro →
	agregado server-side por Employee (labels = Employees). Nunca etiqueta Project/Task."""
	if not data:
		return None

	if filters.get("employee"):
		labels = [row["period"] for row in data]
		availability = [flt(row["availability"]) for row in data]  # ADR-0010: None -> 0 solo para el gráfico
		planned = [row["planned_total"] for row in data]
	else:
		# agregar todo el rango por Employee (una barra por persona → vista Centro de recursos)
		agg, order = {}, []
		for row in data:
			emp = row["employee"]
			if emp not in agg:
				agg[emp] = [0.0, 0.0]
				order.append(emp)
			agg[emp][0] += flt(row["availability"])
			agg[emp][1] += flt(row["planned_total"])
		labels = order
		availability = [flt(agg[emp][0], 2) for emp in order]
		planned = [flt(agg[emp][1], 2) for emp in order]

	return {
		"data": {
			"labels": labels,
			"datasets": [
				{"name": frappe._("Availability"), "values": availability},
				{"name": frappe._("Planned total"), "values": planned},
			],
		},
		"type": "bar",
		"fieldtype": "Float",
	}


def _build_summary(data):
	"""KPIs agregados sobre `data` (personas/horas), sin identidad de proyecto ni conteo confidencial.
	Confidencial ya está sumado en Planned total → utilización no subestimada (Total = Visible + Conf.)."""
	if not data:
		return []

	employees = {row["employee"] for row in data}
	# ADR-0010 D1: solo cuenta sobreasignación REAL (con capacidad presente); None no es sobreasignación.
	overallocated = {
		row["employee"] for row in data if row["overallocation"] is not None and row["overallocation"] > 0
	}
	# ADR-0010 D2: recursos con actividad pero SIN capacidad vigente en el periodo (availability None en
	# todas sus filas). Reutiliza el scope/permisos ya aplicados a `data` (no crea modelo nuevo).
	emp_has_capacity = {}
	for row in data:
		emp_has_capacity[row["employee"]] = emp_has_capacity.get(row["employee"], False) or (
			row["availability"] is not None
		)
	without_capacity = {emp for emp, has in emp_has_capacity.items() if not has}
	total_availability = sum(flt(row["availability"]) for row in data)
	total_planned = sum(flt(row["planned_total"]) for row in data)
	utilization = flt(total_planned / total_availability * 100, 1) if total_availability > 0 else 0.0

	return [
		{"value": len(employees), "label": frappe._("Resources"), "datatype": "Int"},
		{
			"value": len(overallocated),
			"label": frappe._("Overallocated"),
			"datatype": "Int",
			"indicator": "Red" if overallocated else "Green",
		},
		{
			"value": len(without_capacity),
			"label": frappe._("Resources without current capacity"),
			"datatype": "Int",
			"indicator": "Orange" if without_capacity else "Green",
		},
		{"value": utilization, "label": frappe._("Average planned utilization"), "datatype": "Percent"},
	]
