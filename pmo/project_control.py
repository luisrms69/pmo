# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""Project Control — compositor canónico del contexto integral de un Project (ADR-0011 D1).

`build_project_control()` COMPONE motores de dominio; no reimplementa lógica (ADR-0011 D2):
- estado/cronograma/forecast/horas-a-corte → `build_status_report()` (ADR-0006/0009; **impone P4**);
- salud → `pmo.health` (fuente única, ADR-0011 D2);
- horas planificadas → nativo (Σ `Task.expected_time` de hojas, ADR-0008);
- Change Requests → `PMO Change Request` (ADR-0005; su pqc impone P4 en el listado).

Secciones soportadas HOY (v1 del Reporte Ejecutivo): `project`, `executive`, `schedule`, `scope_changes`.
El resto del contrato (resources, hours, costs, freshness, updates…) se añadirá cuando su vista lo
necesite (ADR-0011 D7: sin abstracciones sin consumidor real). Project Updates queda **diferido**.

P4: la impone `build_status_report` (chokepoint). No hay `get_all` sobre datos P4 ni `ignore_permissions`.
`audience` controla exposición/composición, NUNCA permisos (ADR-0011 D3): `portal` oculta información
interna, pero primero se aplica P4.
"""

import frappe
from frappe import N_, _
from frappe.utils import cint, flt, getdate, today

from pmo.actual import get_actual_hours_by_task_asof
from pmo.baseline import get_effective_baseline
from pmo.compare import compare_snapshots
from pmo.governance import build_expediente, count_open_change_requests, governance_flags
from pmo.governance_inbox import (
	CONTROL_DESCRIPTIONS,
	CONTROL_ICONS,
	CONTROL_LABELS,
	CONTROL_ORDER,
	STATE_NO_APLICA,
	STATE_PENDIENTE,
	_evaluate,
	_facts,
)
from pmo.governance_project import is_governance_exempt
from pmo.health import HEALTH_LABELS, _health
from pmo.project_economics import (
	can_see_project_economics,
	get_authorized_economics,
	get_native_real_cost,
)
from pmo.status_date import _build_status_report, build_status_report

SECTION_PROJECT = "project"
SECTION_EXECUTIVE = "executive"
SECTION_SCHEDULE = "schedule"
SECTION_PLANNING = "planning"
SECTION_SCOPE_CHANGES = "scope_changes"
# Económica: NO forma parte de DEFAULT_SECTIONS. Solo la solicita la Page (get_executive_html), nunca el
# Print Format/PDF (Q2: la economía no viaja en un documento potencialmente compartible). Además el gate
# económico se aplica antes de componerla.
SECTION_COSTS = "costs"
# Gobierno (ADR-0014 D8): índice de expediente + estado de ciclo de vida derivado. Opt-in (NO en
# DEFAULT_SECTIONS): solo lo solicita la Page de Project Control; no viaja en el Print Format por defecto.
SECTION_GOVERNANCE = "governance"
# Riesgos (ADR-0016): señales DERIVADAS del Project (fuente única: pmo.risk_signals). Opt-in (solo la Page).
SECTION_RISK = "risk"
DEFAULT_SECTIONS = (
	SECTION_PROJECT,
	SECTION_EXECUTIVE,
	SECTION_SCHEDULE,
	SECTION_PLANNING,
	SECTION_SCOPE_CHANGES,
)

_ACTIVE_STATUSES = ("Open", "Working", "Pending Review", "Overdue")
# "Sin responsable" se evalúa sobre tareas activas: hoja y no terminadas/canceladas (una Completed sin
# asignación NO es un problema de asignación actual). Responsable vigente = ToDo abierto (Frappe: Open =
# asignación vigente; Closed = completada; Cancelled = desasignada). Ver _assigned_task_names.
_INACTIVE_STATUSES = ("Completed", "Cancelled")

# Strings visibles del template `executive.html`. El flujo gettext puede no extraer de todos los
# templates de app; se marcan aquí con N_() (no-op) para garantizar su entrada al POT. La plantilla
# los traduce en render con {{ _("...") }}.
_TEMPLATE_STRINGS = (
	N_("Cutoff date (Status Date):"),
	N_("Executive summary"),
	N_("Progress"),
	N_("Baseline"),
	N_("no baseline"),
	N_("Slip vs Baseline:"),
	N_("Current forecast (plan)"),
	N_("Project planned end (ERPNext)"),
	N_("Committed date"),
	N_("Slip vs commitment:"),
	N_("Overdue tasks at cutoff"),
	N_("Forecast exceeds commitment"),
	N_("Tasks expected complete by cutoff"),
	N_("Task compliance"),
	N_("Effort (hours)"),
	N_("% consumed:"),
	N_("Tasks:"),
	N_("completed"),
	N_("active"),
	N_("overdue at cutoff"),
	N_("Schedule (Gantt)"),
	N_("Milestones"),
	N_("Milestone"),
	N_("End (Baseline)"),
	N_("End (Forecast)"),
	N_("Slip"),
	N_("Overdue at cutoff"),
	N_("Yes"),
	N_("Tasks to evaluate (with deviation)"),
	N_("Task"),
	N_("Commitment"),
	N_("Overdue"),
	N_("No tasks with relevant deviation at the cutoff date."),
	N_("{0} task(s) with baseline but without relevant deviation are not listed (of {1} with baseline)."),
	N_("Planning quality"),
	N_("Planning Maturity"),
	N_("With owner"),
	N_("With start date"),
	N_("With end date"),
	N_("With estimate"),
	N_("In current baseline"),
	N_("Unassigned active tasks"),
	N_("Not evaluable (no baseline in effect)"),
	N_("{0} active task(s) without owner"),
	N_("Change Requests"),
	N_("No Change Requests for this Project."),
	N_("Request"),
	N_("Date"),
	N_("State"),
	N_("Impact"),
	N_("Baselines"),
	N_("Hours"),
	N_("Days"),
	N_("Amount"),
	# Bloque económico (BLOQUE 3). El mensaje de inconsistencia se traduce en runtime en project_economics.
	N_("Project economics (current)"),
	N_("No authorized reference (project without linked proposal)."),
	N_("Revenue — authorized"),
	N_("Revenue — ordered"),
	N_("Revenue — billed"),
	N_("Cost — authorized"),
	N_("Cost — registered"),
	N_("material"),
	N_("gross margin basis"),
	N_("Margin — authorized"),
	N_("Gross margin — registered"),
	N_("Changes:"),
	N_("applied"),
	N_("pending"),
	N_("Authorized economics unavailable: the linked proposal data is inconsistent."),
	N_("Authorized reference unavailable."),
	# Vista financiera de detalle (BLOQUE 4).
	N_("Financial"),
	N_("You do not have economic access to this project."),
	N_("Economic state:"),
	N_("current"),
	N_("Contract"),
	N_("Original"),
	N_("Applied changes"),
	N_("Authorized (current)"),
	N_("Contract revenue"),  # pmo-propio: evita heredar "Revenue"→"Ganancia" (utilidad) de erpnext
	N_("Cost"),
	N_("Labor"),
	N_("External"),
	N_("Margin"),
	N_("Margin %"),
	N_("Revenues"),
	N_("Authorized"),
	N_("Ordered (Sales Orders)"),  # pmo-propio: evita "Ordered"→"Ordenado/a"
	N_("Billed"),
	N_("Costs"),
	N_("Authorized (total)"),
	N_("Authorized labor"),
	N_("Authorized external"),
	N_("Timesheets (registered labor)"),
	N_("Purchases (registered external)"),
	N_("Registered comparable cost"),
	N_("Material"),
	N_("part of ERPNext gross margin basis; not part of the comparable contractual cost."),
	N_("Margins"),
	N_("Authorized margin"),
	N_("Authorized margin %"),
	N_("Registered gross margin"),
	N_("Registered gross margin %"),
	N_("Changes"),
	N_("Revenue impact (applied)"),
	N_("Cost impact (applied)"),
	N_("Margin impact (applied)"),
	N_("Applied addenda"),
	N_("Pending changes"),
	N_("Proposal group"),  # pmo-propio: evita "Group"→"Agrupar"
	# Sección Riesgos (ADR-0016).
	N_("Risks"),
	N_("Risk assessment"),
	N_("Not assessed yet"),
	N_("Assessed"),
	N_("Open / managing"),
	N_("High-exposure risks"),
	N_("Without owner"),
	N_("Without treatment"),
	N_("Perform risk assessment"),
	N_("View risk assessment"),
	N_("Manage risks"),
	N_("No risks require attention."),
)


def build_project_control(
	project: str, cutoff=None, sections=None, audience: str = "internal", sr=None
) -> dict:
	"""Contexto canónico de Project Control (ADR-0011). Compone; no recalcula.

	- `cutoff=None` → `Project.pmo_status_date` o hoy (ADR-0006).
	- `sections=None` → contexto completo soportado; lista explícita → subconjunto (performance).
	- `audience` ∈ {internal, portal}: exposición/composición, no permisos (P4 la impone el motor).
	- `sr` opcional: `build_status_report` ya calculado por el caller en la MISMA petición (P3); se reutiliza
	  en vez de recomputarlo. Si es None se construye aquí. P4 queda impuesta igual (el caller que inyecta
	  `sr` ya pasó por `build_status_report`, que es el chokepoint).
	"""
	wanted = set(sections) if sections else set(DEFAULT_SECTIONS)
	# `build_status_report` exige `status_date: str | None` (la validación de tipos del whitelist lo impone en
	# contexto HTTP). `Project.pmo_status_date` nativo es `datetime.date`: se normaliza a `str` SIEMPRE (no solo
	# en la rama `cutoff`) para no propagar un `date` que dispara 417 al abrir Resumen o imprimir.
	sd = str(cutoff) if cutoff else str(frappe.db.get_value("Project", project, "pmo_status_date") or today())
	# build_status_report es el chokepoint P4 (has_permission read, throw). Se llama una vez por petición
	# (reutilizado si el caller lo inyecta vía `sr`).
	if sr is None:
		sr = build_status_report(project, sd)
	ind = sr.get("indicators") or {}

	ctx = {"audience": audience, "cutoff": sr.get("status_date"), "note": sr.get("note")}
	if SECTION_PROJECT in wanted:
		ctx[SECTION_PROJECT] = _project_section(project, sr)
	if SECTION_EXECUTIVE in wanted:
		ctx[SECTION_EXECUTIVE] = _executive_section(project, sr, ind)
	if SECTION_SCHEDULE in wanted:
		ctx[SECTION_SCHEDULE] = _schedule_section(project, ind)
	if SECTION_PLANNING in wanted:
		ctx[SECTION_PLANNING] = _planning_section(project, sr)
	if SECTION_SCOPE_CHANGES in wanted:
		ctx[SECTION_SCOPE_CHANGES] = _scope_changes_section(project, audience)
	# Económica: SOLO audience interno + gate económico único (rol + READ). Si no pasa, `costs` NO se
	# compone ni aparece en el payload (nunca llega a template/JS/PDF). El gate va ANTES de componer.
	if SECTION_COSTS in wanted and audience == "internal" and can_see_project_economics(project):
		ctx[SECTION_COSTS] = _costs_section(project)
	# Gobierno (ADR-0014 D8): índice de expediente + estado de ciclo de vida derivado. Solo referencias/
	# existencia/fechas (no duplica contenido). Opt-in; P4 ya impuesta por build_status_report arriba.
	if SECTION_GOVERNANCE in wanted:
		ctx[SECTION_GOVERNANCE] = build_expediente(project)
	# Riesgos (ADR-0016): mismas señales derivadas que consume el form de Project (fuente única de cálculo).
	# P4 ya impuesta por build_status_report arriba (chokepoint).
	if SECTION_RISK in wanted:
		from pmo.risk_signals import compute_risk_signals

		ctx[SECTION_RISK] = compute_risk_signals(project)
	# Devolver frappe._dict en profundidad: garantiza acceso por atributo en cualquier entorno Jinja
	# (el template canónico se renderiza tanto por render_template como por el Print Format/printview).
	return _deep_dict(ctx)


def _deep_dict(obj):
	"""Convierte dicts anidados a frappe._dict (dot-access) recursivamente; preserva listas y escalares."""
	if isinstance(obj, dict):
		return frappe._dict({k: _deep_dict(v) for k, v in obj.items()})
	if isinstance(obj, list):
		return [_deep_dict(v) for v in obj]
	return obj


def _project_section(project: str, sr: dict) -> dict:
	"""Identidad y fechas del proyecto (encabezado). Sin cálculo de negocio."""
	meta = (
		frappe.db.get_value(
			"Project",
			project,
			["project_name", "status", "company", "customer", "expected_start_date"],
			as_dict=True,
		)
		or frappe._dict()
	)
	customer_name = None
	if meta.get("customer"):
		customer_name = frappe.db.get_value("Customer", meta.customer, "customer_name") or meta.customer
	ind = sr.get("indicators") or {}
	return {
		"name": project,
		"project_name": meta.get("project_name"),
		"status": meta.get("status"),
		"company": meta.get("company"),
		"customer": meta.get("customer"),
		"customer_name": customer_name,
		"start_date": meta.get("expected_start_date"),  # Fecha de inicio planeada (nativo ERPNext)
		"cutoff": sr.get("status_date"),
		"has_baseline": sr.get("baseline") is not None,
		# Extremos derivados del cronograma (tareas hoja) — ya no del campo nativo expected_end_date.
		"forecast_end": ind.get("forecast_end"),
		"baseline_end": ind.get("baseline_end"),
		"committed_end": sr.get("committed_end_date"),
		"actual_end": ind.get("actual_end"),
		"effective_end": ind.get("effective_end"),
		"end_basis": ind.get("end_basis"),
	}


def _executive_section(project: str, sr: dict, ind: dict) -> dict:
	"""Encabezado ejecutivo (KPIs). Absorbe la semántica validada del B1 `get_header` (ADR-0011 D1),
	con dos correcciones de esta consolidación: (1) horas reales = `actual_hours_to_date` (gobernado por
	fecha de corte, no acumulado actual); (2) el KPI de tareas previstas al corte NO se llama "avance"."""
	has_bl = sr.get("baseline") is not None
	tvb = ind.get("tasks_vs_baseline") or []
	counts = ind.get("counts") or {}
	due = counts.get("baseline_due_by_cutoff")
	done = counts.get("completed_by_cutoff")
	overdue = (ind.get("tasks_overdue_at_cutoff") or {}).get("count")
	exceeds = (ind.get("forecast_exceeds_commitment") or {}).get("count") or 0
	slip_bl = ind.get("final_date_slip_days")
	slip_cm = ind.get("slip_vs_committed_days")

	pc = frappe.db.get_value("Project", project, "percent_complete")

	# Horas planificadas: Σ Task.expected_time de hojas (ADR-0008). get_list respeta la pqc de Task.
	planned = 0.0
	for t in frappe.get_list(
		"Task", filters={"project": project, "is_group": 0}, fields=["expected_time"], limit=0
	):
		planned += flt(t.get("expected_time"))
	# Horas reales: Timesheet ≤ fecha de corte (fuente canónica del reporte gobernado por corte, ADR-0011 D1).
	actual = flt(ind.get("actual_hours_to_date"))

	health_key = _health(slip_bl, slip_cm, overdue, exceeds)
	return {
		"kpis": {
			"health": health_key,
			"health_label": HEALTH_LABELS[health_key],  # etiqueta fuente (inglés); el template la traduce
			"percent_complete": round(flt(pc)),
			# % de tareas del baseline PREVISTAS (debían estar terminadas) al corte. Cuenta tareas; NO es
			# "avance esperado" ni comparable directamente con percent_complete. Reservado: overdue = incumplidas.
			"tasks_due_by_cutoff_pct": round(due / len(tvb) * 100)
			if (has_bl and tvb and due is not None)
			else None,
			"slip_baseline_days": slip_bl,
			"slip_committed_days": slip_cm,
			"compliance_pct": round(done / due * 100) if (has_bl and due) else None,
			"overdue_tasks": overdue if has_bl else None,
			# Tasks (no grupo) cuyo forecast excede su pmo_deadline (ADR-0009). No es "vencida".
			"forecast_exceeds": exceeds,
			"planned_hours": flt(planned, 1),
			"actual_hours": flt(actual, 1),
			"hours_consumed_pct": round(actual / planned * 100) if planned else None,
		},
	}


def _schedule_section(project: str, ind: dict) -> dict:
	"""Cronograma para el reporte: tabla de tareas relevantes + milestones + counts + Gantt estático.
	Reutiliza `tasks_vs_baseline` de build_status_report (no recalcula slips)."""
	rows = _annotate(project, ind.get("tasks_vs_baseline") or [])
	relevant = _relevant(rows)
	relevant.sort(key=lambda r: (r["slip_days"] is None, -(r["slip_days"] or 0)))
	milestones = [r for r in rows if r["is_milestone"]]

	counts = _status_counts(project)
	counts["overdue_at_cutoff"] = (ind.get("tasks_overdue_at_cutoff") or {}).get("count")
	return {
		"counts": counts,
		"milestones": milestones,
		"relevant_tasks": relevant,
		"omitted_tasks": len(rows) - len(relevant),
		"total_baseline_tasks": len(rows),
		"gantt": _gantt(project),
	}


def _scope_changes_section(project: str, audience: str) -> dict:
	"""Change Requests del proyecto (ADR-0005). P4: `get_list` respeta la pqc del Change Request.
	`audience="portal"` oculta borradores (Draft); `internal` los incluye. Orden: reciente primero."""
	crs = frappe.get_list(
		"PMO Change Request",
		filters={"project": project},
		fields=[
			"name",
			"title",
			"workflow_state",
			"request_date",
			"priority",
			"impact_summary",
			"baseline_before",
			"baseline_after",
			"impact_hours",
			"impact_days",
			"impact_amount",
			"currency",
		],
		order_by="request_date desc, creation desc",
		limit=0,
	)
	if audience == "portal":
		crs = [c for c in crs if (c.get("workflow_state") or "") != "Draft"]
	return {"change_requests": crs}


_NATIVE_COST_FIELDS = (
	"company",
	"total_sales_amount",
	"total_billed_amount",
	"total_costing_amount",
	"total_purchase_cost",
	"total_consumed_material_cost",
	"gross_margin",
	"per_gross_margin",
)


def _costs_section(project: str) -> dict:
	"""Economía (estado ACTUAL, separado del cutoff). Compone, NO calcula: autorizado desde el contrato
	canónico de erpnext_proposals (frontera `get_authorized_economics`), reales desde campos nativos de
	Project (`update_costing`). Sin propuesta → `authorized=None/—` (nunca 0; sin usar estimated_costing).

	`real_cost_native` = EXACTAMENTE la base del `gross_margin` nativo (costing + purchase + material), como
	presentación derivada de campos nativos (no una autoridad nueva). El gate económico ya se aplicó en el
	caller; esta función asume acceso concedido."""
	econ = get_authorized_economics(project)  # {available, reason, data, message}
	data = econ.get("data") or {}
	# Conteos derivados de las listas del contrato (presentación; no reimplementa economía).
	applied_count = len([q for q in (data.get("quotations") or []) if q.get("role") == "applied_change"])
	pending_count = len(data.get("pending_changes") or [])
	nat = frappe.db.get_value("Project", project, _NATIVE_COST_FIELDS, as_dict=True) or frappe._dict()
	real_cost = get_native_real_cost(project)  # fuente canónica única (costing/purchase/material/comparable)
	base_currency = (
		frappe.db.get_value("Company", nat.get("company"), "default_currency") if nat.get("company") else None
	)
	return {
		"as_of": "current",  # NO gobernado por cutoff: los totales nativos no tienen snapshot histórico
		"authorized_available": econ["available"],
		"authorized_reason": econ["reason"],  # None | app_absent | no_proposal | inconsistent
		"authorized_message": econ.get("message"),  # estable/traducible (solo si inconsistent)
		"authorized": econ["data"],  # contrato canónico completo, o None (nunca 0) si no disponible
		"commercial": {
			"total_sales_amount": flt(nat.get("total_sales_amount")),
			"total_billed_amount": flt(nat.get("total_billed_amount")),
		},
		"real_cost": real_cost,  # {costing, purchase, material, comparable_cost, gross_margin_cost_basis}
		"native_margin": {
			"gross_margin": flt(nat.get("gross_margin")),
			"per_gross_margin": flt(nat.get("per_gross_margin")),
		},
		"changes": {
			"applied_count": applied_count,
			"pending_count": pending_count,
		},  # compacto (sin listar Quotations)
		"currency": (econ["data"] or {}).get("currency"),  # autorizado; == base cuando hay contrato
		"base_currency": base_currency,  # moneda de los reales nativos
	}


def _assigned_task_names(names: list) -> set:
	"""Conjunto de Tasks (de `names`) CON responsable **vigente** = ToDo **abierto** (`status == "Open"`).

	Semántica nativa de asignación de Frappe: al asignar se crea un ToDo Open; al completar la asignación
	pasa a Closed; al desasignar, a Cancelled. Para "¿quién es responsable AHORA?" solo cuenta la asignación
	**abierta**. (Deliberadamente **más estricto** que el canónico de *visibilidad* `_has_active_todo`
	—`status != Cancelled`, que incluye Closed para conservar el acceso de lectura—: aquí no es acceso, es
	responsabilidad vigente.) No se inventa campo `responsible`. Una sola consulta para todo el proyecto."""
	if not names:
		return set()
	todos = frappe.get_all(
		"ToDo",
		filters={"reference_type": "Task", "reference_name": ("in", names), "status": "Open"},
		fields=["reference_name"],
		limit=0,
	)
	return {t.reference_name for t in todos}


def _planning_section(project: str, sr: dict) -> dict:
	"""Calidad de Planeación (ADR-0011 v1): Planning Maturity (5 componentes) + tareas activas sin
	responsable. Todo sobre tareas HOJA (is_group=0). Ausencia de dato → None (no cero engañoso).

	Denominadores (explícitos):
	- Componentes 1-4 (responsable / inicio / fin / estimacion): TODAS las tareas hoja (incluye Completed;
	  miden completitud del plan completo). None si no hay tareas hoja.
	- Componente 5 (en baseline): tareas hoja actuales; numerador = las presentes en la baseline vigente al
	  corte. **None si no hay baseline vigente.** Las tareas creadas DESPUÉS de la baseline no están en su
	  snapshot → cuentan en el denominador pero no en el numerador (bajan la cobertura: señal de drift).
	Planning Maturity = promedio simple de los componentes **evaluables** (no None); None si ninguno lo es.
	Alerta "sin responsable" (desviación ACCIONABLE): tareas hoja **exigibles al corte** (inicio previsto ≤
	Status Date; sin `exp_start_date` no cuenta), **activas** (status ∉ {Completed, Cancelled}) y sin ToDo
	abierto. Las futuras no penalizan. Independiente de `with_responsible_pct` (completitud global del plan)."""
	leaves = frappe.get_list(
		"Task",
		filters={"project": project, "is_group": 0},
		fields=[
			"name",
			"subject",
			"status",
			"is_milestone",
			"exp_start_date",
			"exp_end_date",
			"expected_time",
		],
		limit=0,
	)
	total = len(leaves)
	empty_components = {
		"with_responsible_pct": None,
		"with_start_pct": None,
		"with_end_pct": None,
		"with_estimate_pct": None,
		"in_baseline_pct": None,
	}
	if not total:
		return {
			"maturity_pct": None,
			"components": empty_components,
			"unassigned": {"count": 0, "tasks": []},
			# Aditivo (Orientación PMO): completitud absoluta de planeación. Sin hojas → 0.
			"total": 0,
			"schedule_incomplete": 0,
		}

	assigned = _assigned_task_names([t.name for t in leaves])

	def pct(n):
		return round(n / total * 100)

	# Componente 5: cobertura de baseline vigente al corte (None si no hay baseline).
	in_baseline_pct = None
	if sr.get("baseline"):
		snap = frappe.parse_json(
			frappe.db.get_value("PMO Project Baseline", sr["baseline"]["name"], "snapshot") or "{}"
		)
		bl_names = {t.get("name") for t in (snap.get("tasks") or [])}
		in_baseline_pct = pct(sum(1 for t in leaves if t.name in bl_names))

	components = {
		"with_responsible_pct": pct(sum(1 for t in leaves if t.name in assigned)),
		"with_start_pct": pct(sum(1 for t in leaves if t.exp_start_date)),
		"with_end_pct": pct(sum(1 for t in leaves if t.exp_end_date)),
		"with_estimate_pct": pct(sum(1 for t in leaves if flt(t.expected_time) > 0)),
		"in_baseline_pct": in_baseline_pct,
	}
	evaluable = [v for v in components.values() if v is not None]
	maturity = round(sum(evaluable) / len(evaluable)) if evaluable else None

	# Desviación ACCIONABLE de "sin responsable": solo tareas hoja EXIGIBLES al corte (inicio previsto ≤ Status
	# Date), activas (∉ Completed/Cancelled) y sin ToDo abierto. Una tarea futura (inicio > corte) NO es
	# desviación accionable; una tarea sin `exp_start_date` tampoco entra aquí (esa carencia la mide Planning
	# Maturity, no esta alerta). NO se mezcla con `with_responsible_pct` (completitud global del plan).
	cutoff = getdate(sr.get("status_date"))
	unassigned = [
		{"name": t.name, "subject": t.subject}
		for t in leaves
		if t.status not in _INACTIVE_STATUSES
		and t.name not in assigned
		and t.exp_start_date
		and getdate(t.exp_start_date) <= cutoff
	]

	# Aditivo (Orientación PMO): nº de tareas hoja con programación incompleta (pendientes de planeación).
	# EXCLUYE las terminadas/canceladas (ya no son pendientes de planear) y, para HITOS, NO exige esfuerzo
	# (un hito legítimamente tiene `expected_time=0`): al hito solo se le exige inicio y fin. Resto de hojas:
	# inicio + fin + estimación positiva. Una tarea cuenta UNA sola vez. NO toca componentes/pct/unassigned.
	def _plan_incomplete(t):
		if t.status in _INACTIVE_STATUSES:  # Completed/Cancelled: no es pendiente de planeación
			return False
		has_dates = bool(t.exp_start_date and t.exp_end_date)
		if int(t.is_milestone or 0):  # hito: esfuerzo 0 es legítimo; solo exige fechas
			return not has_dates
		return not (has_dates and flt(t.expected_time) > 0)

	schedule_incomplete = sum(1 for t in leaves if _plan_incomplete(t))
	return {
		"maturity_pct": maturity,
		"components": components,
		"unassigned": {"count": len(unassigned), "tasks": unassigned},
		"total": total,
		"schedule_incomplete": schedule_incomplete,
	}


# ---------------------------------------------------------------------------
# Composición de cronograma (movida desde print_status: la lógica vive con el builder canónico).
# ---------------------------------------------------------------------------
def _annotate(project: str, rows: list) -> list:
	"""Agrega `is_milestone` y `exceeds_deadline` (forecast > pmo_deadline) a cada fila ADR-0009."""
	names = [r["name"] for r in rows]
	milestone = {}
	if names:
		milestone = {
			t.name: int(t.is_milestone or 0)
			for t in frappe.get_all("Task", filters={"name": ("in", names)}, fields=["name", "is_milestone"])
		}
	for r in rows:
		r["is_milestone"] = milestone.get(r["name"], 0)
		fc, dl = r.get("current_exp_end_date"), r.get("pmo_deadline")
		r["exceeds_deadline"] = bool(fc and dl and getdate(fc) > getdate(dl))
	return rows


def _relevant(rows: list) -> list:
	"""Relevantes para evaluación: vencida al corte, slip != 0, forecast excede deadline, o hito."""
	out = []
	for r in rows:
		slip = r.get("slip_days")
		if (
			r.get("overdue_at_status_date")
			or (slip is not None and slip != 0)
			or r.get("exceeds_deadline")
			or r.get("is_milestone")
		):
			out.append(r)
	return out


def _status_counts(project: str) -> dict:
	"""Conteos compactos de Tasks hoja por macro-estado (para la línea de resumen)."""
	tasks = frappe.get_all("Task", filters={"project": project, "is_group": 0}, fields=["status"])
	total = len(tasks)
	completed = sum(1 for t in tasks if t.status == "Completed")
	active = sum(1 for t in tasks if t.status in _ACTIVE_STATUSES)
	return {"total": total, "completed": completed, "active": active}


def _gantt(project: str) -> dict:
	"""Cronograma estático (barras CSS, orden WBS por `lft`) para el reporte. Sin motor nuevo ni JS.
	P4: el READ del Project ya lo impuso `build_status_report`; `get_list` respeta la pqc de Task."""
	tasks = frappe.get_list(
		"Task",
		filters={"project": project},
		fields=[
			"name",
			"subject",
			"exp_start_date",
			"exp_end_date",
			"progress",
			"is_group",
			"is_milestone",
			"lft",
			"parent_task",
		],
		order_by="lft asc",
		limit=0,
	)
	parent = {t.name: t.parent_task for t in tasks}

	def depth(name, _guard=0):
		p = parent.get(name)
		return 0 if not p or _guard > 50 else 1 + depth(p, _guard + 1)

	starts = [getdate(t.exp_start_date) for t in tasks if t.exp_start_date]
	ends = [getdate(t.exp_end_date) for t in tasks if t.exp_end_date]
	if not starts or not ends:
		return {"tasks": [], "min_start": None, "max_end": None}
	min_start, max_end = min(starts), max(ends)
	span = max((max_end - min_start).days, 1)

	out = []
	for t in tasks:
		row = {
			"name": t.name,
			"subject": t.subject or t.name,
			"depth": depth(t.name),
			"is_group": int(t.is_group or 0),
			"is_milestone": int(t.is_milestone or 0),
			"progress": int(flt(t.progress)),
			"start": str(t.exp_start_date)[:10] if t.exp_start_date else None,
			"end": str(t.exp_end_date)[:10] if t.exp_end_date else None,
			"offset_pct": None,
			"width_pct": None,
		}
		if t.exp_start_date and t.exp_end_date:
			s, e = getdate(t.exp_start_date), getdate(t.exp_end_date)
			row["offset_pct"] = round((s - min_start).days / span * 100, 2)
			row["width_pct"] = round(max(((e - s).days + 1) / span * 100, 1.5), 2)
		out.append(row)
	return {"tasks": out, "min_start": str(min_start), "max_end": str(max_end)}


@frappe.whitelist()
def get_executive_html(project: str, cutoff: str | None = None, audience: str = "internal") -> str:
	"""Endpoint delgado para la Page `PMO Control de Proyecto` (pestaña Reporte Ejecutivo).

	Valida P4 (vía el builder → build_status_report), compone el contexto v1 y renderiza el template
	canónico server-side. La Page solo inyecta el HTML: no recalcula KPIs (ADR-0011 D4).

	Solicita además la sección económica (`costs`): el builder la compone solo si audience=interno y el
	usuario pasa el gate económico (rol + READ). El Print Format NO la solicita (Q2)."""
	ctx = build_project_control(
		project,
		cutoff=cutoff,
		audience=audience,
		sections=[*DEFAULT_SECTIONS, SECTION_COSTS, SECTION_RISK],
	)
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-ssti -- ruta de plantilla literal propia (no input de usuario)
	return frappe.render_template("pmo/templates/project_control/executive.html", {"pc": ctx})


@frappe.whitelist()
def get_summary_html(project: str, cutoff: str | None = None) -> str:
	"""Endpoint de la pestaña **Resumen** de Project Control. Compacta: identidad+estado, avance (síntesis),
	excepciones (cronograma/riesgos/cambios) y gobernanza. **Reusa** los mismos motores (build_status_report,
	risk_signals, build_expediente/governance_flags); NO recalcula ni introduce métricas/persistencia.

	Composición (superficie de consulta): NO incluye economía (pestaña Financiera), ni Gantt, ni tablas
	completas de tareas/riesgos/CR (esas viven en sus pestañas). `executive.html`/`get_executive_html`
	quedan intactos para el Print Format; esta pestaña usa su propio template `resumen.html`."""
	# Normaliza el cutoff a `str` (patrón canónico): `Project.pmo_status_date` nativo es `datetime.date` y
	# `get_phi_view` → `build_status_report` exige `str | None` (la validación de tipos del whitelist lo impone
	# en HTTP). Resolverlo aquí y pasarlo a AMBOS consumidores evita el 417 al abrir Resumen sin tocar PHI.
	cutoff = cutoff or str(frappe.db.get_value("Project", project, "pmo_status_date") or today())
	# build_status_report (chokepoint P4) se calcula UNA vez y se reutiliza en el builder y en PHI (P3):
	# evita reconstruir el status report + su snapshot dentro de get_phi_view.
	sr = build_status_report(project, cutoff)
	ctx = build_project_control(
		project,
		cutoff=cutoff,
		audience="internal",
		sr=sr,
		sections=[
			SECTION_PROJECT,
			SECTION_EXECUTIVE,
			SECTION_SCHEDULE,
			SECTION_PLANNING,
			SECTION_RISK,
			SECTION_GOVERNANCE,
		],
	)
	# Derivación de PRESENTACIÓN (sin semántica nueva): hitos con desviación = milestones con slip > 0
	# (reusa el `slip_days` ya calculado por el motor de cronograma).
	ms = (ctx.get("schedule") or {}).get("milestones") or []
	ctx["milestones_with_deviation"] = sum(1 for m in ms if (m.get("slip_days") or 0) > 0)
	ctx["milestones_total"] = len(ms)
	# Señales de gobierno (fuente única) para etiquetar Cierre/Revisión como Pendiente/No requerido.
	ctx["governance_flags"] = governance_flags(project)
	# Integridad del programa (ADR-0017, I.1): solo el resumen compacto para la tarjeta del Resumen; el
	# detalle vive en Estado/Cronograma. Read-only y degrada seguro ({} si falla).
	ctx["schedule_integrity"] = _schedule_integrity(project, cutoff).get("summary") or {}
	# Holgura de red (ADR-0017, I.2): solo el resumen compacto; el detalle (tabla ES/EF/LS/LF) vive en Estado.
	# Se calcula el CPM UNA vez y se reutiliza en la ruta crítica (P2): evita recomputar forward+backward.
	_slack_full = _schedule_slack(project, cutoff)
	ctx["schedule_slack"] = _slack_full.get("summary") or {}
	# Ruta crítica (ADR-0017, I.3): resumen compacto (ventana + duración + nº ramas); detalle en Estado.
	ctx["critical_path"] = _schedule_critical(project, cutoff, slack=_slack_full or None).get("summary") or {}
	# Calendario del cronograma (Schedule Readiness): estado/label/sev ya resueltos en el dominio.
	ctx["schedule_calendar"] = _schedule_readiness(project)
	# PHI (ADR-0013): bloque de salud integral. Compone (no recalcula); decorado con etiquetas de usuario.
	from pmo.phi import get_phi_view

	ctx["phi"] = get_phi_view(project, cutoff, sr=sr)
	# Financial Health (ADR-0013b): indicador financiero SEPARADO del PHI. Solo con acceso económico
	# (muestra costo consumido); sin acceso → no se compone (no aparece en el payload).
	if can_see_project_economics(project):
		from pmo.financial_health import get_financial_view

		ctx["financial"] = get_financial_view(project)
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-ssti -- ruta de plantilla literal propia (no input de usuario)
	return frappe.render_template("pmo/templates/project_control/resumen.html", {"pc": ctx})


# ---------------------------------------------------------------------------
# Vista Estado / Cronograma (control de cronograma; SOLO lectura; sin motor nuevo).
# Reutiliza build_status_report (indicadores), get_effective_baseline + build_snapshot (snapshots),
# compare_snapshots (diff baseline↔actual) y _annotate/_relevant (excepciones). No recalcula slips.
# ---------------------------------------------------------------------------
_INPROGRESS_STATUSES = ("Working", "Pending Review")


def _gbar(start, end, min_start, span):
	"""Geometría de una barra (offset/width en %) sobre el eje común. Misma matemática que `_gantt`."""
	if not start or not end:
		return None
	s, e = getdate(start), getdate(end)
	return {
		"offset": round((s - min_start).days / span * 100, 2),
		"width": round(max(((e - s).days + 1) / span * 100, 0.6), 2),
	}


def _comparative_gantt(project: str, baseline_snap, current_snap, sd, tvb_map: dict) -> dict:
	"""Gantt de control: por Task, barra Línea base (snapshot baseline) vs barra Plan vigente (Task viva),
	sobre un eje temporal común, con progreso, hitos, vencidas y marcas añadida/retirada. Solo presentación
	(offset/width); NO recalcula fechas ni slips (los toma de los snapshots / tasks_vs_baseline)."""
	live = frappe.get_list(
		"Task",
		filters={"project": project},
		fields=[
			"name",
			"subject",
			"status",
			"exp_start_date",
			"exp_end_date",
			"progress",
			"is_group",
			"is_milestone",
			"lft",
			"parent_task",
		],
		order_by="lft asc",
		limit=0,
	)
	b_index = {t["name"]: t for t in (baseline_snap.get("tasks") or [])} if baseline_snap else {}
	live_names = {t.name for t in live}
	has_bl = baseline_snap is not None

	dates = []
	for t in live:
		for dt in (t.exp_start_date, t.exp_end_date):
			if dt:
				dates.append(getdate(dt))
	for bt in b_index.values():
		for dt in (bt.get("exp_start_date"), bt.get("exp_end_date")):
			if dt:
				dates.append(getdate(dt))
	if sd:
		dates.append(getdate(sd))
	if not dates:
		return {"has_baseline": has_bl, "tasks": [], "min_start": None, "max_end": None, "cutoff_pct": None}
	min_start, max_end = min(dates), max(dates)
	span = max((max_end - min_start).days, 1)

	parentmap = {t.name: t.parent_task for t in live}

	def depth(name, guard=0):
		p = parentmap.get(name)
		return 0 if not p or guard > 50 else 1 + depth(p, guard + 1)

	rows = []
	for t in live:
		bt = b_index.get(t.name)
		tv = tvb_map.get(t.name) or {}
		rows.append(
			{
				"name": t.name,
				"subject": t.subject or t.name,
				"depth": depth(t.name),
				"is_group": int(t.is_group or 0),
				"is_milestone": int(t.is_milestone or 0),
				"progress": int(flt(t.progress)),
				"start": str(t.exp_start_date)[:10] if t.exp_start_date else None,
				"end": str(t.exp_end_date)[:10] if t.exp_end_date else None,
				"baseline_bar": _gbar(bt.get("exp_start_date"), bt.get("exp_end_date"), min_start, span)
				if bt
				else None,
				"current_bar": _gbar(t.exp_start_date, t.exp_end_date, min_start, span),
				"overdue": bool(tv.get("overdue_at_status_date")),
				"completed": t.status == "Completed",
				"added": has_bl and (t.name not in b_index),
				"removed": False,
				"slip_days": tv.get("slip_days"),
			}
		)
	# Retiradas: en baseline pero no en el plan vigente → solo barra baseline.
	if has_bl:
		for name in sorted(set(b_index) - live_names):
			bt = b_index[name]
			rows.append(
				{
					"name": name,
					"subject": bt.get("subject") or name,
					"depth": 0,
					"is_group": int(bt.get("is_group") or 0),
					"is_milestone": int(bt.get("is_milestone") or 0),
					"progress": 0,
					"start": bt.get("exp_start_date"),
					"end": bt.get("exp_end_date"),
					"baseline_bar": _gbar(bt.get("exp_start_date"), bt.get("exp_end_date"), min_start, span),
					"current_bar": None,
					"overdue": False,
					"completed": False,
					"added": False,
					"removed": True,
					"slip_days": None,
				}
			)
	cutoff_pct = round((getdate(sd) - min_start).days / span * 100, 2) if sd else None
	return {
		"has_baseline": has_bl,
		"tasks": rows,
		"min_start": str(min_start),
		"max_end": str(max_end),
		"cutoff_pct": cutoff_pct,
	}


def _execution_state(project: str, tvb_map: dict, has_baseline: bool) -> dict:
	"""Estado de ejecución por TAREA (no esfuerzo): Completadas / En curso / Pendientes / Vencidas,
	mutuamente excluyentes (prioridad: Completada > Vencida > En curso > Pendiente). "Vencida" =
	`overdue_at_status_date` (baseline+corte) cuando la tarea está en la baseline; si no (tarea añadida
	o sin baseline vigente) → fallback al estado nativo `Overdue`."""
	leaves = frappe.get_all("Task", filters={"project": project, "is_group": 0}, fields=["name", "status"])
	completadas = en_curso = pendientes = vencidas = 0
	for t in leaves:
		st = t.status
		if st in ("Cancelled", "Template"):
			continue
		if st == "Completed":
			completadas += 1
			continue
		tv = tvb_map.get(t.name)
		is_overdue = bool(tv.get("overdue_at_status_date")) if tv else (st == "Overdue")
		if is_overdue:
			vencidas += 1
		elif st in _INPROGRESS_STATUSES or st == "Overdue":
			en_curso += 1
		else:  # Open (y cualquier no-terminal restante)
			pendientes += 1
	return {
		"completadas": completadas,
		"en_curso": en_curso,
		"pendientes": pendientes,
		"vencidas": vencidas,
		"total": completadas + en_curso + pendientes + vencidas,
		"overdue_source": "overdue_at_status_date" if has_baseline else "estado nativo (Overdue)",
	}


def _current_owners(names: list) -> dict:
	"""{task: responsable vigente} = primer `ToDo` Open (`allocated_to`) por Task. Sin asignación → None."""
	if not names:
		return {}
	todos = frappe.get_all(
		"ToDo",
		filters={"reference_type": "Task", "reference_name": ("in", list(names)), "status": "Open"},
		fields=["reference_name", "allocated_to"],
		order_by="creation asc",
	)
	out = {}
	for td in todos:
		out.setdefault(td.reference_name, td.allocated_to)
	return out


def _exc_type(r: dict) -> str:
	"""Tipo de DESVIACIÓN temporal (es-MX), derivado de señales ya calculadas; sin nueva semántica. Prioriza
	la razón real de la desviación: vencida > desplazada/hito desviado > adelantada > excede compromiso.
	NO es un clasificador de composición: «Fuera de línea base» / «Retirada del plan» son cambios de
	composición del plan (se ven en el Gantt), no desviaciones, y no llegan aquí salvo que además tengan
	una desviación temporal real (en cuyo caso se etiquetan por ESA razón, p. ej. «Excede compromiso»)."""
	# Claves de clasificación ESTABLES en inglés (canónicas); la presentación las traduce vía _(). NO es texto
	# visible crudo: el template compara estas claves y muestra _(type)/_(dev_ref). "—" es neutro (sin desviación).
	if r.get("overdue_at_status_date"):
		return N_("Overdue")
	slip = r.get("slip_days")
	if slip is not None and slip > 0:
		return N_("Deviated milestone") if r.get("is_milestone") else N_("Shifted")
	if slip is not None and slip < 0:
		return N_("Ahead")
	if r.get("exceeds_deadline"):
		return N_("Exceeds commitment")
	return "—"


def _exc_deviation(rtype: str, r: dict) -> tuple:
	"""Desviación CON su referencia inequívoca (2.1). «Excede compromiso» se mide contra la fecha
	comprometida (`current_exp_end - pmo_deadline`); el resto contra la línea base (`slip_days`). Compone
	fechas canónicas; no crea métricas."""
	if rtype == N_("Exceeds commitment"):
		cur, dl = r.get("current_exp_end_date"), r.get("pmo_deadline")
		if cur and dl:
			return (getdate(cur) - getdate(dl)).days, N_("commitment")
		return None, None
	slip = r.get("slip_days")
	return (slip, N_("baseline")) if slip is not None else (None, None)


def _schedule_deviations(project: str, ind: dict, baseline_snap, current_snap) -> list:
	"""«¿Dónde está desviado el cronograma?» — SOLO desviaciones temporales REALES. Incluye una tarea únicamente
	si: está vencida al corte, excede la fecha comprometida, o tiene diferencia material de fechas vs la línea
	base (`slip_days≠0`). NO entran por su sola clasificación: un hito sin desviación, una tarea «fuera de línea
	base» solo por ser nueva, ni una «retirada del plan» solo por retirarse — esos cambios de composición se ven
	en el Gantt. Una añadida sí aparece si excede el compromiso (única desviación temporal medible sin baseline),
	y entonces se etiqueta por ESA razón. NO usa `_relevant` (que incluye hitos): filtra desviación-only aquí."""

	def _is_deviation(r: dict) -> bool:
		slip = r.get("slip_days")
		return bool(
			r.get("overdue_at_status_date") or (slip is not None and slip != 0) or r.get("exceeds_deadline")
		)

	rows = _annotate(project, ind.get("tasks_vs_baseline") or [])
	deviated = [r for r in rows if _is_deviation(r)]
	live_status = {}
	if baseline_snap is not None:
		# Añadidas: existen en el plan vigente, no en la baseline (identidad por Task ID, nunca por subject).
		# Solo entran a DESVIACIONES si exceden el compromiso; el resto vive únicamente en el Gantt.
		added_names = [
			t["name"] for t in compare_snapshots(baseline_snap, current_snap).get("tasks_added", [])
		]
		if added_names:
			for t in frappe.get_all(
				"Task",
				filters={"name": ("in", added_names), "is_group": 0},
				fields=["name", "subject", "status", "exp_end_date", "pmo_deadline", "is_milestone"],
			):
				live_status[t.name] = t.status
				if t.exp_end_date and t.pmo_deadline and getdate(t.exp_end_date) > getdate(t.pmo_deadline):
					deviated.append(
						{
							"name": t.name,
							"subject": t.subject,
							"is_milestone": int(t.is_milestone or 0),
							"baseline_exp_end_date": None,
							"current_exp_end_date": str(t.exp_end_date),
							"pmo_deadline": str(t.pmo_deadline),
							"slip_days": None,
							"exceeds_deadline": True,
						}
					)

	owners = _current_owners([r["name"] for r in deviated])
	need_status = [r["name"] for r in deviated if r["name"] not in live_status]
	if need_status:
		for t in frappe.get_all("Task", filters={"name": ("in", need_status)}, fields=["name", "status"]):
			live_status[t.name] = t.status

	out = []
	for r in deviated:
		rtype = _exc_type(r)
		dev_days, dev_ref = _exc_deviation(rtype, r)
		out.append(
			{
				"type": rtype,
				"name": r["name"],
				"subject": r.get("subject") or r["name"],
				"is_milestone": int(r.get("is_milestone") or 0),
				"owner": owners.get(r["name"]),
				"baseline_exp_end_date": r.get("baseline_exp_end_date"),
				"current_exp_end_date": r.get("current_exp_end_date"),
				"dev_days": dev_days,  # magnitud de la desviación (o None)
				"dev_ref": dev_ref,  # referencia inequívoca: "línea base" | "compromiso" | None
				"status": live_status.get(r["name"]),
			}
		)
	# Orden: mayor desviación primero; sin magnitud comparable al final.
	out.sort(key=lambda r: (r["dev_days"] is None, -(r["dev_days"] or 0)))
	return out


def _effort_by_task(project: str, cutoff) -> list:
	"""Consumo de esfuerzo por tarea hoja (sección 5, rescatado de Planned vs Actual, ADR-0008): estimado
	TOTAL (`Task.expected_time`) vs real ACUMULADO al corte (`get_actual_hours_by_task_asof`, Timesheet
	submitted ≤ corte). `% consumido = real / estimado_total`. NO es plan-al-corte: `expected_time` es el
	presupuesto total, no esfuerzo esperado a la fecha. Funciona **con o sin baseline** (no depende de ella)."""
	leaves = frappe.get_all(
		"Task",
		filters={"project": project, "is_group": 0},
		fields=["name", "subject", "expected_time"],
		order_by="lft asc",
		limit=0,
	)
	actual_map = get_actual_hours_by_task_asof(project, cutoff) if cutoff else {}
	rows = []
	for t in leaves:
		est = flt(t.get("expected_time"))
		real = flt(actual_map.get(t.name, 0))
		rows.append(
			{
				"name": t.name,
				"subject": t.subject or t.name,
				"estimated": flt(est, 1),
				"actual": flt(real, 2),
				"pct": round(real / est * 100) if est else None,
			}
		)
	return rows


def _effort_reconciliation(project: str, cutoff) -> dict | None:
	"""Conciliación SOLO de presentación de las horas reales del proyecto al corte: cuánto está atribuido a
	tareas y cuánto se registró directamente contra el proyecto SIN tarea. Reutiliza las fuentes existentes
	(``_actual_hours_to_date`` por proyecto y ``get_actual_hours_by_task_asof`` por tarea), con el MISMO
	criterio de corte y Timesheet confirmado. NO crea tareas, NO modifica registros, NO recalcula costos.
	``no_task = total_proyecto - atribuidas_a_tareas`` (clamp a 0 por salvaguarda)."""
	if not cutoff:
		return None
	from pmo.status_date import _actual_hours_to_date

	total = flt(_actual_hours_to_date(project, cutoff))
	task_hours = flt(sum(flt(v) for v in get_actual_hours_by_task_asof(project, cutoff).values()))
	no_task = total - task_hours
	if no_task < 0:
		no_task = 0.0  # salvaguarda: no debería ocurrir (ambas fuentes usan el mismo criterio)
	return {"total": flt(total, 2), "task_hours": flt(task_hours, 2), "no_task": flt(no_task, 2)}


def _plazos_bar(start, current_end, committed, slip_committed):
	"""Composición SOLO de presentación de la barra de plazos (inicio previsto · fin previsto · fecha
	comprometida) de la banda de Estado del cronograma.

	NO calcula fechas ni slips: posiciona en una escala horizontal los valores que el motor YA entregó y
	clasifica margen/desviación a partir del `slip_committed` (días naturales) ya calculado por el motor.
	Degrada seguro y nunca inventa valores:
	- sin fin previsto o sin inicio → no hay barra (programación insuficiente);
	- sin fecha comprometida → barra sin marcador ni color (estado neutro).
	"""
	s = getdate(start) if start else None
	f = getdate(current_end) if current_end else None
	c = getdate(committed) if committed else None

	# Clasificación margen/desviación: SOLO desde el slip ya calculado (positivo = desviación, negativo =
	# margen, 0 = coinciden, None = no evaluable). El template no decide signo ni umbrales.
	if slip_committed is None:
		state = "na"
	elif slip_committed > 0:
		state = "deviation"
	elif slip_committed < 0:
		state = "margin"
	else:
		state = "ontime"
	days = abs(slip_committed) if slip_committed is not None else None

	out = {
		"has_bar": False,
		"state": state,
		"days": days,
		"start": start,
		"current_end": current_end,
		"committed": committed,
	}
	# La barra requiere al menos inicio y fin previsto para trazar el tramo planeado.
	if not (s and f):
		return out

	points = [s, f] + ([c] if c else [])
	lo, hi = min(points), max(points)
	span = (hi - lo).days or 1  # evita división por cero cuando todas las fechas coinciden

	def pct(x):
		return round((x - lo).days / span * 100, 2)

	out.update(
		{
			"has_bar": True,
			"start_pct": pct(s),
			"end_pct": pct(f),
			"committed_pct": pct(c) if c else None,
		}
	)
	return out


def _schedule_view(project: str, cutoff=None) -> dict:
	"""Contexto de la pestaña Estado / Cronograma. Compone motores existentes; sin recálculo."""
	# Corte por defecto = `Project.pmo_status_date` o hoy (misma resolución que build_project_control).
	cutoff = (
		str(cutoff) if cutoff else (frappe.db.get_value("Project", project, "pmo_status_date") or today())
	)
	# _build_status_report impone P4 y construye el snapshot del plan vigente UNA vez (tras el permiso); lo
	# devuelve para reutilizarlo aquí (P3: evita un segundo build_snapshot por petición, sin leer datos sin P4).
	sr, current_snap = _build_status_report(project, cutoff, _return_snapshot=True)
	ind = sr.get("indicators") or {}
	sd = sr.get("status_date")
	baseline_name = get_effective_baseline(project, as_of=sd)  # baseline EFECTIVA al corte (no "la última")
	baseline_snap = None
	baseline_rev = None
	if baseline_name:
		snap = frappe.db.get_value("PMO Project Baseline", baseline_name, "snapshot")
		baseline_snap = frappe.parse_json(snap) if snap else None
		baseline_rev = frappe.db.get_value("PMO Project Baseline", baseline_name, "revision") or baseline_name
	meta = (
		frappe.db.get_value(
			"Project", project, ["project_name", "status", "customer", "expected_start_date"], as_dict=True
		)
		or frappe._dict()
	)
	cust_name = (
		frappe.db.get_value("Customer", meta.customer, "customer_name") or meta.customer
		if meta.get("customer")
		else None
	)
	tvb_map = {t["name"]: t for t in (ind.get("tasks_vs_baseline") or [])}
	# CPM calculado UNA vez y reutilizado por la ruta crítica (P2): evita recomputar forward+backward.
	_slack = _schedule_slack(project, sd)
	return {
		"header": {
			"name": project,
			"project_name": meta.get("project_name"),
			"status": meta.get("status"),
			"customer_name": cust_name,
			"start_date": meta.get("expected_start_date"),
			"cutoff": sd,
			# Flag SOLO de presentación: ¿el corte efectivo es HOY (consulta actual) o una fecha anterior?
			# Permite a la vista distinguir "consulta actual" de "consulta con corte anterior". No recalcula.
			"cutoff_is_today": str(sd) == str(today()),
			"has_baseline": baseline_snap is not None,
			"baseline_ref": baseline_rev,
			"baseline_name": baseline_name,
			"baseline_end": ind.get("baseline_end"),
			"current_end": ind.get("forecast_end"),
			"committed_end": sr.get("committed_end_date"),
			"slip_baseline": ind.get("final_date_slip_days"),
			"slip_committed": ind.get("slip_vs_committed_days"),
			"note": sr.get("note"),
		},
		# Barra de plazos (SOLO presentación): posiciona inicio/fin previsto/fecha comprometida ya calculados
		# y clasifica margen/desviación desde `slip_vs_committed_days` (días naturales) del motor. No recalcula.
		"plazos": _plazos_bar(
			meta.get("expected_start_date"),
			ind.get("forecast_end"),
			sr.get("committed_end_date"),
			ind.get("slip_vs_committed_days"),
		),
		"gantt": _comparative_gantt(project, baseline_snap, current_snap, sd, tvb_map),
		"execution": _execution_state(project, tvb_map, baseline_snap is not None),
		"deviations": _schedule_deviations(project, ind, baseline_snap, current_snap),
		# Sección 5 (aditiva): consumo de esfuerzo por tarea hoja (real acumulado ≤ corte vs estimado total).
		"effort": _effort_by_task(project, sd),
		# Conciliación de horas reales: atribuidas a tareas vs registradas sin tarea (presentación).
		"effort_recon": _effort_reconciliation(project, sd),
		# Sección 6 (ADR-0017, I.1): diagnóstico de integridad del programa (read-only, degrada seguro).
		"integrity": _schedule_integrity(project, sd),
		# Sección 7 (ADR-0017, I.2): holgura / slack de la red (read-only, degrada seguro).
		"slack": _slack,
		# Sección 8 (ADR-0017, I.3): ruta crítica (interpretación del CPM; read-only, degrada seguro).
		"critical": _schedule_critical(project, sd, slack=_slack or None),
		# Calendario del cronograma (ADR-0017, Schedule Readiness): ¿cálculo confiable en días hábiles?
		"calendar": _schedule_readiness(project),
	}


def _schedule_integrity(project: str, cutoff=None) -> dict:
	"""Envoltura read-only de la capa de dominio `pmo.scheduling`. Nunca escribe; nunca lanza: si el
	análisis falla por datos inesperados, degrada a un payload vacío y lo registra (no rompe Estado)."""
	from pmo.scheduling import analyze_schedule_integrity

	try:
		return analyze_schedule_integrity(project, status_date=cutoff)
	except Exception:
		frappe.logger("pmo").warning(f"schedule_integrity failed for {project}", exc_info=True)
		return {}


def _schedule_slack(project: str, cutoff=None) -> dict:
	"""Envoltura read-only de `pmo.scheduling.analyze_schedule_slack` (I.2). Misma política que I.1: nunca
	escribe, nunca lanza; si falla, degrada a {} y lo registra (no rompe Estado)."""
	from pmo.scheduling import analyze_schedule_slack

	try:
		return analyze_schedule_slack(project, status_date=cutoff)
	except Exception:
		frappe.logger("pmo").warning(f"schedule_slack failed for {project}", exc_info=True)
		return {}


def _schedule_critical(project: str, cutoff=None, slack=None) -> dict:
	"""Envoltura read-only de `pmo.scheduling.analyze_critical_path` (I.3). Misma política: nunca escribe,
	nunca lanza; si falla, degrada a {} y lo registra (no rompe Estado). `slack` (opcional) reutiliza el CPM
	ya calculado en la misma petición (P2); None → `analyze_critical_path` lo computa."""
	from pmo.scheduling import analyze_critical_path

	try:
		return analyze_critical_path(project, status_date=cutoff, slack=slack)
	except Exception:
		frappe.logger("pmo").warning(f"critical_path failed for {project}", exc_info=True)
		return {}


def _schedule_readiness(project: str) -> dict:
	"""Envoltura read-only de `pmo.scheduling.schedule_readiness` (Calendario del cronograma). Nunca escribe,
	nunca lanza; si falla, degrada a {} y lo registra (no rompe Estado)."""
	from pmo.scheduling import schedule_readiness

	try:
		return schedule_readiness(project)
	except Exception:
		frappe.logger("pmo").warning(f"schedule_readiness failed for {project}", exc_info=True)
		return {}


@frappe.whitelist()
def get_schedule_html(project: str, cutoff: str | None = None) -> str:
	"""Pestaña **Estado / Cronograma** de Project Control (solo lectura). ¿Cumplimos el cronograma y dónde
	se separa el plan vigente de la línea base? Gantt comparativo (Línea base vs Plan vigente) + estado de
	ejecución + excepciones. Reutiliza los motores existentes; NO crea un segundo motor de cronograma; NO
	muestra horas/economía/riesgos/CR/gobernanza. P4 vía build_status_report."""
	sv = _deep_dict(_schedule_view(project, cutoff))
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-ssti -- ruta de plantilla literal propia (no input de usuario)
	return frappe.render_template("pmo/templates/project_control/estado.html", {"sv": sv})


@frappe.whitelist()
def get_financial_html(project: str, cutoff: str | None = None) -> str:
	"""Endpoint específico de la Page (pestaña Financiera). Reutiliza `build_project_control` (P4 vía
	build_status_report + gate económico único) y `pc.costs`; NO consulta economía ni llama a
	erpnext_proposals fuera de la frontera. Solo `project` + `costs` (no necesita el resto del reporte).
	Si el usuario no pasa el gate económico, `costs` no se compone y el template muestra "sin acceso".
	No es un endpoint JSON genérico: devuelve HTML server-side de ESTA vista, gobernado por el mismo gate."""
	ctx = build_project_control(
		project, cutoff=cutoff, audience="internal", sections=[SECTION_PROJECT, SECTION_COSTS]
	)
	# nosemgrep: frappe-semgrep-rules.rules.security.frappe-ssti -- ruta de plantilla literal propia (no input de usuario)
	return frappe.render_template("pmo/templates/project_control/financial.html", {"pc": ctx})


# ---------------------------------------------------------------------------
# Panel PMO del Project — CONTRATO CONTEXTUAL (backend natural de la Page pmo_project_control).
# Estado PMO de UN Project: reutiliza el MISMO motor transversal (`_evaluate`/`_facts` de
# pmo.governance_inbox); NO duplica reglas de gobernanza ni amplía el dashboard de portafolio.
# ---------------------------------------------------------------------------

# Microcopy instructivo (es-MX): «por qué todavía no corresponde» cuando el control está not_applicable.
# Solo orientación de presentación; la clasificación real la produce el motor (_evaluate).
CONTROL_NA_REASON = {
	"acta": N_("Applies while the project is in execution (Open/On hold)."),
	"baseline": N_("Applies while the project is in execution (Open/On hold)."),
	"risk": N_("Enabled when the first baseline is set."),
	"change": N_("No change requests recorded yet."),
	"closure": N_("Enabled when the project finishes (Completed/Cancelled)."),
	"review": N_("Enabled after the closure is issued."),
}
_CONTROL_CREATE_DT = {
	"acta": "PMO Project Handoff",
	"baseline": "PMO Project Baseline",
	"risk": "PMO Project Risk Assessment",
	"change": "PMO Change Request",
	"closure": "PMO Project Closure",
	"review": "PMO Post-Project Review",
}


def _can_create(doctype: str, project: str) -> bool:
	"""¿El usuario puede CREAR este artefacto de gobierno para el Project? Usa los gates reales
	(has_permission_* por DocType); la UI solo refleja, el backend sigue siendo la autoridad."""
	try:
		doc = frappe.get_doc({"doctype": doctype, "project": project})
		return bool(frappe.has_permission(doctype, "create", doc=doc))
	except Exception:
		return False


@frappe.whitelist()
def project_governance_state(project: str) -> dict:
	"""CONTRATO CONTEXTUAL de UN Project para el Panel PMO (P4: READ del Project). Reutiliza el MISMO motor
	que el dashboard transversal: `_evaluate(project)` clasifica cada control; aquí se enriquece con lo mínimo
	que la UI necesita para PRESENTAR y OPERAR el ciclo (documento existente, conteos de Riesgos/Cambios,
	acción disponible y capacidad real de actuar). NO duplica reglas de gobernanza ni toca governance_board."""
	from pmo.pmo.doctype.pmo_project_baseline.pmo_project_baseline import get_baseline_state

	frappe.has_permission("Project", ptype="read", doc=project, throw=True)
	f = _facts(project)
	exempt = is_governance_exempt(project)
	controls = _evaluate(f)
	risk = f["risk"]
	crs = f["crs"]
	open_crs = count_open_change_requests(project)
	in_review = sum(
		1 for c in crs if (c.get("workflow_state") or "") == "In Review" and cint(c.get("docstatus")) != 2
	)
	bl = get_baseline_state(project)

	# Documento existente «para abrir» por control (si aplica).
	existing = {
		"acta": (f["handoff"] or {}).get("name")
		and {"doctype": "PMO Project Handoff", "name": f["handoff"]["name"]},
		"baseline": f["baseline"] and {"doctype": "PMO Project Baseline", "name": f["baseline"]},
		"risk": risk.get("assessment")
		and {"doctype": "PMO Project Risk Assessment", "name": risk.get("assessment")},
		"change": None,
		"closure": (f["closure"] or {}).get("name")
		and {"doctype": "PMO Project Closure", "name": f["closure"]["name"]},
		"review": (f["review"] or {}).get("name")
		and {"doctype": "PMO Post-Project Review", "name": f["review"]["name"]},
	}
	counts = {
		"risk": {
			"assessment_exists": bool(risk.get("assessment_exists")),
			"open": cint(risk.get("open")),
			"pending_evaluation": cint(risk.get("pending_evaluation")),
			"needs_attention": cint(risk.get("no_owner"))
			+ cint(risk.get("no_response"))
			+ cint(risk.get("pending_evaluation")),
		},
		"change": {"open": open_crs, "in_review": in_review, "total": len(crs)},
	}

	out = []
	for key in CONTROL_ORDER:
		c = controls.get(key, {})
		state = c.get("state", STATE_NO_APLICA)
		out.append(
			{
				"control": key,
				"label": _(CONTROL_LABELS[key]),
				"description": _(CONTROL_DESCRIPTIONS[key]),
				"icon": CONTROL_ICONS[key],
				"state": state,
				"situation": c.get("situation"),
				"action_owner": c.get("action_owner"),
				"na_reason": _(CONTROL_NA_REASON[key]) if state == STATE_NO_APLICA else None,
				"existing": existing.get(key) or None,
				"counts": counts.get(key),
				"can_create": _can_create(_CONTROL_CREATE_DT[key], project),
			}
		)

	return {
		"project": project,
		"project_name": f["project_name"],
		"project_manager": f["project_manager"],
		"status": f["status"],
		"started": f["started"],
		"exempt": exempt,
		"exempt_reason": frappe.db.get_value("Project", project, "pmo_exempt_reason") if exempt else None,
		"pending_count": 0 if exempt else sum(1 for r in out if r["state"] == STATE_PENDIENTE),
		"controls": out,
		# Datos para operar la etapa Línea base con el flujo REAL existente (establecer/nueva/historial).
		"baseline": {
			"has_baseline": bool(bl.get("has_baseline")),
			"revision": bl.get("revision"),
			"effective_date": bl.get("effective_date"),
			"baseline_count": bl.get("baseline_count"),
			"eligible_crs": bl.get("eligible_crs"),
			"can_replan": bl.get("can_replan"),
		},
	}
