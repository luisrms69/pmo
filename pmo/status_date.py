# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""Control a fecha de corte / Status Date (ADR-0006).

La Status Date (Data Date, PMI) es la fecha de corte del control del Project. Vive en el Custom Field
`Project.pmo_status_date` (D1) y en v0.7.0 solo puede ser **hoy o pasada** (D2): no se admite fecha futura
porque el Actual (Timesheet) solo existe hasta hoy y una fecha futura mezclaría planos.

Bloque 1: validación del campo (`validate_project_status_date`).
Bloque 2 (este módulo, motor): composición de los tres planos a la fecha de corte + indicadores D5.
Bloque 3 (reporte P4-safe): presentación.

Motor (`build_status_report`, whitelisted, P4):
- **Baseline** = snapshot de `get_effective_baseline(project, as_of=status_date)` (ADR-0004; D3). Si no hay
  baseline efectiva a la fecha, el plano se omite (`note`).
- **Current** = `build_snapshot(project)` (plan vigente HOY, evaluado contra la fecha; NO reconstruye el
  plan histórico).
- **Actual** = horas de Timesheet fechadas hasta la fecha (semántica ADR-0003, docstatus=1) +
  `Task.completed_on <= status_date` (proxy de completadas). Sin % histórico.
- **Indicadores D5**: (1) deslizamiento de fecha final Baseline vs Current (días); (2) tareas que debían
  estar terminadas a la fecha y no lo estaban; (3) Actual hours acumuladas; (4) conteos simples fiables.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate, today

from pmo.baseline import build_snapshot, get_effective_baseline


def validate_project_status_date(doc, method=None):
	"""ADR-0006 D2: `Project.pmo_status_date` no puede ser futura en v0.7.0. Vacío es válido (sin corte)."""
	status_date = doc.get("pmo_status_date")
	if not status_date:
		return
	if getdate(status_date) > getdate(today()):
		frappe.throw(
			_(
				"The Status Date ({0}) cannot be a future date: cutoff-date control only allows today or a past date."
			).format(frappe.format(getdate(status_date), {"fieldtype": "Date"})),
			title=_("Invalid Status Date"),
		)


# --- motor (Bloque 2) -------------------------------------------------------------


def _resolve_status_date(project: str, status_date=None):
	"""Resuelve la fecha de corte: parámetro o `Project.pmo_status_date`. Valida `<= today` (D2)."""
	if not status_date:
		status_date = frappe.db.get_value("Project", project, "pmo_status_date")
	if not status_date:
		frappe.throw(
			_("Provide a Status Date (or set `PMO Status Date` on the Project) for cutoff-date control.")
		)
	sd = getdate(status_date)
	if sd > getdate(today()):
		frappe.throw(_("The Status Date cannot be a future date (only today or past)."))
	return sd


def _actual_hours_to_date(project: str, status_date) -> float:
	"""Σ `Timesheet Detail.hours` del Project hasta `status_date` (semántica ADR-0003: docstatus=1, `hours`).

	SQL estática y parametrizada (sin f-string; semgrep frappe-sql-format-injection). Corte por `from_time`
	dentro del día de la fecha (inclusive)."""
	rows = frappe.db.sql(
		"""select coalesce(sum(td.hours), 0)
			from `tabTimesheet Detail` td
			inner join `tabTimesheet` ts on td.parent = ts.name
			where ts.docstatus = 1
				and td.project = %(project)s
				and td.from_time <= timestamp(%(status_date)s, '24:00:00')""",
		{"project": project, "status_date": status_date},
	)
	return flt(rows[0][0], 2)


def _completed_on_map(task_names: list) -> dict:
	"""{task: completed_on} para las Tasks vivas indicadas (proxy de completitud a la fecha, D4)."""
	if not task_names:
		return {}
	rows = frappe.get_all(
		"Task",
		filters={"name": ("in", list(task_names))},
		fields=["name", "completed_on"],
	)
	return {r.name: r.completed_on for r in rows}


def _current_task_map(project: str) -> dict:
	"""{task: {exp_end_date, pmo_deadline, is_group}} del plan VIGENTE (forecast) por Task (ADR-0009).

	`exp_end_date` es el forecast nativo de ERPNext; `pmo_deadline` la fecha comprometida (ADR-0007)."""
	rows = frappe.get_all(
		"Task",
		filters={"project": project},
		fields=["name", "exp_end_date", "pmo_deadline", "is_group", "status", "completed_on"],
	)
	return {
		r.name: {
			"exp_end_date": r.exp_end_date,
			"pmo_deadline": r.pmo_deadline,
			"is_group": int(r.is_group or 0),
			"status": r.status,
			"completed_on": r.completed_on,
		}
		for r in rows
	}


def _max_leaf_end(tasks):
	"""Fin de cronograma a nivel proyecto = máx `exp_end_date` de las tareas HOJA (`is_group=0`), **solo si
	TODAS las hojas tienen fecha** (programación completa). Devuelve None si no hay hojas o alguna hoja carece
	de fecha: no basta con que una sola tarea tenga fecha (preserva la no evaluabilidad ante programación
	incompleta). `tasks` es un iterable de dicts con `is_group`/`exp_end_date`."""
	ends = []
	for t in tasks:
		if t.get("is_group"):
			continue
		e = t.get("exp_end_date")
		if not e:
			return None
		ends.append(getdate(e))
	return max(ends) if ends else None


def _actual_project_end(project_status, current_task_map, status_date):
	"""Fin REAL = máx `completed_on` (<= corte) de las tareas HOJA, **solo** para un Project `Completed` con
	evidencia completa (toda hoja no cancelada terminó con fecha <= corte). `Cancelled` → None (la última
	tarea completada no representa la fecha de cancelación). Evidencia insuficiente → None (nunca se sustituye
	por el fin previsto). Respeta la fecha de corte: ignora completaciones posteriores a `status_date`."""
	if project_status != "Completed":
		return None
	sd = getdate(status_date)
	ends = []
	for cur in current_task_map.values():
		if cur.get("is_group"):
			continue
		if cur.get("status") == "Cancelled":
			continue  # cancelada: no aporta evidencia de término real
		done = cur.get("completed_on")
		if not done or getdate(done) > sd:
			return None  # hoja no cancelada sin término efectivo <= corte → evidencia insuficiente
		ends.append(getdate(done))
	return max(ends) if ends else None


def compute_status(
	baseline_snapshot,
	current_snapshot,
	actual_hours,
	completed_on_map,
	status_date,
	committed_end_date=None,
	current_task_map=None,
	project_status=None,
) -> dict:
	"""Composición pura de los indicadores (sin acceso a BD; testeable en aislamiento).

	`baseline_snapshot` puede ser None (sin baseline vigente a la fecha). ADR-0009 agrega, de forma opcional
	y retrocompatible:
	- `committed_end_date`: `Project.pmo_committed_end_date` (fecha o None) para la desviación vs compromiso;
	- `current_task_map`: {task_name: {"exp_end_date", "pmo_deadline", "is_group"}} con el plan vigente por
	  Task (forecast) + su fecha comprometida.
	"""
	sd = getdate(status_date)
	current_task_map = current_task_map or {}

	# Extremos de cronograma a nivel proyecto DERIVADOS del cronograma (tareas hoja), no del campo nativo
	# `Project.expected_end_date`. Cada extremo es None si no es evaluable (programación incompleta).
	baseline_end = _max_leaf_end(baseline_snapshot.get("tasks", [])) if baseline_snapshot else None
	forecast_end = _max_leaf_end(current_task_map.values())  # fin previsto (plan vigente)
	actual_end = _actual_project_end(project_status, current_task_map, sd)  # fin real (evidencia)

	# Extremo EFECTIVO: fin real si el proyecto terminó con evidencia; si está en ejecución, el previsto.
	# Completed sin evidencia suficiente → None (no se usa el previsto como sustituto); Cancelled → None.
	if project_status == "Completed":
		effective_end = actual_end
		end_basis = "actual" if actual_end else None
	elif project_status == "Cancelled":
		effective_end = None
		end_basis = None
	else:
		effective_end = forecast_end
		end_basis = "forecast" if forecast_end else None

	# D5.1 — deslizamiento de fin vs línea base (días; positivo = tarde). None si falta cualquier extremo.
	final_date_slip_days = (effective_end - baseline_end).days if (effective_end and baseline_end) else None

	# ADR-0009 D2 — desviación del fin efectivo vs fecha comprometida (positivo = excede). None si falta.
	slip_vs_committed_days = (
		(effective_end - getdate(committed_end_date)).days if (effective_end and committed_end_date) else None
	)

	# ADR-0009 D2 — conteo de Tasks (no grupo) cuyo forecast (exp_end_date) excede su pmo_deadline.
	# NO es "vencida": puede ser fecha futura con incumplimiento ya proyectado.
	forecast_exceeds_commitment = 0
	for cur in current_task_map.values():
		if cur.get("is_group"):
			continue
		fc, dl = cur.get("exp_end_date"), cur.get("pmo_deadline")
		if fc and dl and getdate(fc) > getdate(dl):
			forecast_exceeds_commitment += 1

	# D5.2 / D5.4 — tareas que debían estar terminadas a la fecha (baseline) y su completitud real.
	# ADR-0009 D2 — además, una sola tabla ampliada por Task (con baseline): forecast/slip/deadline/vencida.
	due_by_cutoff = 0
	completed_by_cutoff = 0
	overdue = []
	tasks_vs_baseline = []
	if baseline_snapshot:
		for t in baseline_snapshot.get("tasks", []):
			if t.get("is_group"):
				continue  # las summary no son trabajo entregable
			b_end = t.get("exp_end_date")
			if not b_end:
				continue  # sin fecha baseline no hay slip que medir
			cur = current_task_map.get(t["name"], {})
			cur_end = cur.get("exp_end_date")
			done_on = completed_on_map.get(t["name"])
			completed_at_sd = bool(done_on and getdate(done_on) <= sd)
			overdue_at_sd = getdate(b_end) <= sd and not completed_at_sd

			if getdate(b_end) <= sd:
				due_by_cutoff += 1
				if completed_at_sd:
					completed_by_cutoff += 1
				else:
					overdue.append(
						{"name": t["name"], "subject": t.get("subject"), "baseline_exp_end_date": b_end}
					)

			tasks_vs_baseline.append(
				{
					"name": t["name"],
					"subject": t.get("subject"),
					"baseline_exp_end_date": b_end,
					"current_exp_end_date": str(getdate(cur_end)) if cur_end else None,
					"slip_days": (getdate(cur_end) - getdate(b_end)).days if cur_end else None,
					"pmo_deadline": str(getdate(cur.get("pmo_deadline")))
					if cur.get("pmo_deadline")
					else None,
					"overdue_at_status_date": overdue_at_sd,
					"completed_at_status_date": completed_at_sd,
				}
			)

	return {
		"baseline_end": str(baseline_end) if baseline_end else None,
		"forecast_end": str(forecast_end) if forecast_end else None,
		"actual_end": str(actual_end) if actual_end else None,
		"effective_end": str(effective_end) if effective_end else None,
		"end_basis": end_basis,
		"final_date_slip_days": final_date_slip_days,
		"slip_vs_committed_days": slip_vs_committed_days,
		"forecast_exceeds_commitment": {"count": forecast_exceeds_commitment},
		"tasks_overdue_at_cutoff": {"count": len(overdue), "tasks": overdue},
		"tasks_vs_baseline": tasks_vs_baseline,
		"actual_hours_to_date": flt(actual_hours, 2),
		"counts": {
			"baseline_due_by_cutoff": due_by_cutoff,
			"completed_by_cutoff": completed_by_cutoff,
		},
	}


@frappe.whitelist()
def build_status_report(project: str, status_date: str | None = None) -> dict:
	"""Reporte de control a fecha de corte (ADR-0006). P4: exige READ sobre el Project.

	Compone Baseline (vigente a la fecha) + Current (plan de hoy) + Actual (Timesheet a la fecha) e indicadores
	D5. Si no hay baseline efectiva a la fecha, `baseline` es None con `note`.

	Endpoint whitelisted (contrato público intacto): delega en `_build_status_report`. NO expone el parámetro
	interno `current_snapshot` a HTTP."""
	return _build_status_report(project, status_date)


def _build_status_report(project: str, status_date=None, _return_snapshot: bool = False):
	"""Cuerpo del reporte. P4 y existencia se imponen ANTES de leer cualquier dato (nunca se construye el
	snapshot sin permiso). `_return_snapshot=True` (SOLO callers server-side) devuelve `(sr, current_snapshot)`
	para reutilizar en la misma petición el snapshot ya construido (P3: evita un segundo `build_snapshot`);
	por defecto devuelve solo `sr` (contrato del endpoint whitelisted intacto)."""
	if not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} does not exist.").format(project))
	frappe.has_permission("Project", ptype="read", doc=project, throw=True)  # P4 — antes de todo acceso

	sd = _resolve_status_date(project, status_date)

	baseline_name = get_effective_baseline(project, as_of=sd)
	baseline_snapshot = None
	baseline_meta = None
	note = None
	if baseline_name:
		snap = frappe.db.get_value("PMO Project Baseline", baseline_name, "snapshot")
		baseline_snapshot = frappe.parse_json(snap) if snap else None
		baseline_meta = {
			"name": baseline_name,
			"expected_end_date": (baseline_snapshot.get("project") or {}).get("expected_end_date")
			if baseline_snapshot
			else None,
		}
	else:
		note = _("No baseline in effect at the cutoff date: showing Current and Actual.")

	current_snapshot = build_snapshot(project)  # tras P4: seguro leer el plan vigente
	actual_hours = _actual_hours_to_date(project, sd)

	completed_map = {}
	if baseline_snapshot:
		names = [t["name"] for t in baseline_snapshot.get("tasks", []) if not t.get("is_group")]
		completed_map = _completed_on_map(names)

	# ADR-0009: fecha comprometida del Project (ADR-0007) + plan vigente por Task (forecast + deadline).
	committed_end_date = frappe.db.get_value("Project", project, "pmo_committed_end_date")
	current_task_map = _current_task_map(project)
	project_status = frappe.db.get_value("Project", project, "status")

	indicators = compute_status(
		baseline_snapshot,
		current_snapshot,
		actual_hours,
		completed_map,
		sd,
		committed_end_date=committed_end_date,
		current_task_map=current_task_map,
		project_status=project_status,
	)

	sr = {
		"project": project,
		"status_date": str(sd),
		"baseline": baseline_meta,
		"current": {"expected_end_date": (current_snapshot.get("project") or {}).get("expected_end_date")},
		"committed_end_date": str(getdate(committed_end_date)) if committed_end_date else None,
		"note": note,
		"indicators": indicators,
	}
	return (sr, current_snapshot) if _return_snapshot else sr
