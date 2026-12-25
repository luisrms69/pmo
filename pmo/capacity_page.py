# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""Endpoints server-side para la Page 'Capacity Planning' (ADR-0003 vistas / ADR-0002 P4).

Solo metadata de recursos (Employee). NO devuelve Project/Task ni introduce una segunda política de
permisos: reutiliza EXACTAMENTE el mismo alcance de observador que los reportes (`_scope_employees`).
Los datos de carga/capacidad los obtiene la Page llamando a los Script Reports P4-safe existentes
(`frappe.desk.query_report.run`), no aquí.

Elegibilidad de recursos (ADR-0020): además de la metadata, cada recurso trae un flag `eligible` según su
**categoría profesional** (`Employee Grade`) y el origen configurado en `PMO Settings` de **su Company**
(Local o ERPNext Proposals). Es un **subconjunto dentro** del alcance P4 (no amplía visibilidad) y
**fail-open por Company**: si la Company no tiene configuración resoluble (o Proposals no está instalado),
sus empleados cuentan como elegibles y se marca `eligibility_resolved=False` para que la Page avise.
"""

import frappe
from frappe.utils import getdate

from pmo.pmo.report.pmo_capacity_planning.pmo_capacity_planning import _scope_employees


def _proposals_commercial_grades(company: str):
	"""Set de Employee Grades comercializables de Proposals para la Company, o None si no es resoluble.

	Integración OPCIONAL: Proposals no es `required_app`. Si no está instalado (o su API no responde),
	devuelve None (fail-open). Solo lectura; no modifica Proposals."""
	if "erpnext_proposals" not in frappe.get_installed_apps():
		return None
	try:
		from erpnext_proposals.erpnext_proposals.utils.configurator import get_commercial_grades
	except Exception:
		return None
	grades = {g for g in (get_commercial_grades(company) or []) if g}
	return grades or None


def _eligible_grades(company: str, cache: dict):
	"""Set de Employee Grades elegibles para la Company, o None si no hay configuración resoluble.

	`None` = fail-open (sin filtro para esa Company). Resultado cacheado por Company durante la request.
	Fuente según `PMO Settings.resource_eligibility_source` de la Company: Local (tabla) o ERPNext Proposals.
	Un conjunto vacío (origen declarado pero sin categorías) se trata como no resoluble → None (fail-open)."""
	if company in cache:
		return cache[company]

	result = None
	if company and frappe.db.exists("PMO Settings", {"company": company}):
		name = frappe.db.get_value("PMO Settings", {"company": company}, "name")
		source = frappe.db.get_value("PMO Settings", name, "resource_eligibility_source")
		if source == "Local":
			grades = {
				g
				for g in frappe.get_all(
					"PMO Eligible Grade",
					filters={"parent": name, "parenttype": "PMO Settings"},
					pluck="grade",
				)
				if g
			}
			result = grades or None
		elif source == "ERPNext Proposals":
			result = _proposals_commercial_grades(company)
		# source vacío/None → sin filtro (None)

	cache[company] = result
	return result


@frappe.whitelist()
def get_resources(from_date: str, to_date: str) -> list[dict]:
	"""Resource Center: Employees en el alcance del observador (mismo scope que los reportes).

	Devuelve identidad organizacional segura del recurso (nombre, email, departamento, cargo, sucursal,
	compañía) más los flags de elegibilidad (`eligible`, `eligibility_resolved`). El `company` habilita el
	filtro por empresa de la Page. Interna al Page; NO expone Project/Task.
	Normal -> solo su Employee; Manager/Executive -> todos (cuantitativo). `branch` es el campo nativo real
	de Employee (sucursal); se devuelve tal cual y la Page solo lo muestra si tiene valor.
	"""
	observer = frappe.session.user
	filters = frappe._dict({"from_date": from_date, "to_date": to_date})
	employees = _scope_employees(observer, filters, getdate(from_date), getdate(to_date))

	has_grade = frappe.get_meta("Employee").has_field("grade")
	fields = ["employee_name", "user_id", "department", "designation", "branch", "company"]
	if has_grade:
		fields.append("grade")

	grade_cache: dict = {}
	resources = []
	for emp in employees:
		meta = frappe.db.get_value("Employee", emp, fields, as_dict=True) or {}
		company = meta.get("company")
		emp_grade = meta.get("grade") if has_grade else None

		eligible_set = _eligible_grades(company, grade_cache)
		if eligible_set is None:
			eligible, resolved = True, False  # fail-open: sin config resoluble para esta Company
		else:
			eligible, resolved = (bool(emp_grade) and emp_grade in eligible_set), True

		resources.append(
			{
				"employee": emp,
				"employee_name": meta.get("employee_name"),
				"email": meta.get("user_id"),
				"department": meta.get("department"),
				"designation": meta.get("designation"),
				"branch": meta.get("branch"),
				"company": company,  # filtro por Company en la Page (ADR-0020); metadata org. segura
				"eligible": eligible,
				"eligibility_resolved": resolved,
			}
		)
	return resources
