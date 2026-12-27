# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""ADR-0016 R1 — Señales de riesgo DERIVADAS por Project (fuente única de cálculo).

Todo se deriva por query de los datos existentes (`PMO Project Risk Assessment` + `PMO Project Risk`): NO se
almacena ningún estado, indicador ni snapshot; no hay máquina de estados nueva. Reutilizado por el form de
Project (botón/indicadores) y por la sección Riesgos de `PMO Project Control` (build_project_control) para no
duplicar la lógica de conteo.

P4: `compute_risk_signals` es cálculo INTERNO (conteos por Project, acotados al Project pedido). El endpoint
whitelisted `get_risk_signals` impone P4 (visibilidad del Project) antes de calcular; en Project Control la P4
ya la impone el chokepoint `build_status_report`.
"""

import frappe

from pmo.permissions import is_project_visible

RISK_DT = "PMO Project Risk"
ASSESSMENT_DT = "PMO Project Risk Assessment"
_ACTIVE = ("Open", "Managing")  # riesgos evaluados "vivos" que requieren seguimiento (no Closed/Materialized)
_IDENTIFIED = "Identified"  # riesgo registrado desde el cuestionario, aún SIN evaluar (sin prob/impacto)
_HIGH_EXPOSURE = "High exposure"


def compute_risk_signals(project: str) -> dict:
	"""Señales derivadas del Project (sin permisos; el boundary impone P4). Solo conteos sobre datos vivos.

	`assessment_state` (derivado de datos reales, sin máquina de estados): "none" si no existe Assessment,
	"assessed" si existe. El workflow usa el Save nativo; no hay una acción de "revisado" que distinguir.
	"""
	assessment = frappe.db.get_value(ASSESSMENT_DT, {"project": project}, "name")
	assessment_state = "assessed" if assessment else "none"
	total = frappe.db.count(RISK_DT, {"project": project})
	active = {"project": project, "status": ("in", _ACTIVE)}
	open_count = frappe.db.count(RISK_DT, active)
	high_exposure = frappe.db.count(RISK_DT, {**active, "exposure": _HIGH_EXPOSURE})
	no_owner = frappe.db.count(RISK_DT, {**active, "risk_owner": ("in", (None, ""))})
	no_response = frappe.db.count(RISK_DT, {**active, "response": ("in", (None, ""))})
	# Riesgos que son ALTA exposición **y** están sin gestionar (sin dueño O sin respuesta), evaluado POR
	# RIESGO (no el cruce de conteos separados). Es la señal que capa el PHI: evita el falso positivo de un
	# riesgo alto bien gestionado + otro riesgo DISTINTO (p. ej. de baja exposición) sin dueño/respuesta.
	high_exposure_unmanaged = len(
		frappe.get_all(
			RISK_DT,
			filters={**active, "exposure": _HIGH_EXPOSURE},
			or_filters={"risk_owner": ("in", (None, "")), "response": ("in", (None, ""))},
			pluck="name",
		)
	)
	# Riesgos IDENTIFICADOS pendientes de evaluar (registrados, aún sin prob/impacto). NO se cuentan como
	# "open" (evaluados) ni como exposición (no tienen); se exponen como señal propia para que NUNCA queden
	# excluidos del seguimiento ni se interpreten como riesgo bajo.
	pending_evaluation = frappe.db.count(RISK_DT, {"project": project, "status": _IDENTIFIED})
	# "Requiere atención" = exposición alta, brechas de gestión (sin dueño/respuesta) o identificados sin evaluar.
	needs_attention = bool(high_exposure or no_owner or no_response or pending_evaluation)
	return {
		"assessment_exists": bool(assessment),
		"assessment": assessment,
		"assessment_state": assessment_state,
		"total": total,
		"open": open_count,
		"pending_evaluation": pending_evaluation,
		"high_exposure": high_exposure,
		"high_exposure_unmanaged": high_exposure_unmanaged,
		"no_owner": no_owner,
		"no_response": no_response,
		"needs_attention": needs_attention,
	}


@frappe.whitelist()
def get_risk_signals(project: str) -> dict:
	"""Endpoint P4-safe para el form de Project. Verifica visibilidad del Project y devuelve las señales.

	Seguimiento básico (decisión funcional): un proyecto EXENTO no muestra indicadores automáticos de
	riesgo en el form → devuelve `{exempt: True}`. Es un corte de PRESENTACIÓN del endpoint del form; el
	CÁLCULO (`compute_risk_signals`) permanece disponible para Project Control, PHI y Governance Inbox, y
	el usuario puede consultar los riesgos existentes por sus pantallas/listas."""
	if not project:
		return {}
	user = frappe.session.user
	if user != "Administrator" and not is_project_visible(project, user):
		frappe.throw(frappe._("Not permitted to read this project."), frappe.PermissionError)
	from pmo.governance_project import is_governance_exempt

	if is_governance_exempt(project):
		return {"exempt": True}
	return compute_risk_signals(project)
