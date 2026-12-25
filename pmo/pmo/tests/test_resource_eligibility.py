# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""ADR-0020 — Elegibilidad de recursos por Company en Capacity Planning. Datos ficticios.

Prueba la resolución server-side de `pmo.capacity_page.get_resources`: el flag `eligible` por Employee
según su `grade` (Employee Grade) y el origen configurado en `PMO Settings` DE SU COMPANY (Local /
ERPNext Proposals), con **fail-open por Company** (sin config resoluble → eligible=True,
eligibility_resolved=False). La elegibilidad es un subconjunto DENTRO del alcance P4 (no amplía
visibilidad). El toggle de UI, la selección efectiva y las 5 vistas son client-side (validación visual).
"""

import frappe
from frappe.tests import IntegrationTestCase

from pmo.capacity_page import get_resources

FROM, TO = "2026-06-15", "2026-06-19"

CO_LOCAL = "_PMO Elig Co Local"  # company con origen Local
CO_NONE = "_PMO Elig Co None"  # company sin PMO Settings (fail-open)
CO_PROP = "_PMO Elig Co Proposals"  # company con origen Proposals sin grados (fail-open)
GRADE_OK = "_PMO Grade OK"
GRADE_NO = "_PMO Grade NO"


def _settings(company, source, grades=(), capacity=8):
	"""Upsert de PMO Settings para una company centinela (ignore_links: site de tests limpio sin Company
	ni Employee Grade reales). Pesos válidos para pasar validate; capacidad > 0 para que el empleado
	aparezca en el alcance del reporte."""
	if frappe.db.exists("PMO Settings", {"company": company}):
		frappe.delete_doc("PMO Settings", company, force=True, ignore_permissions=True)
	doc = frappe.get_doc(
		{
			"doctype": "PMO Settings",
			"company": company,
			"execution_weight": 50,
			"schedule_weight": 35,
			"default_capacity_hours_per_day": capacity,
			"resource_eligibility_source": source,
			"eligible_grades": [{"grade": g} for g in grades],
		}
	)
	doc.flags.ignore_links = True
	doc.insert(ignore_permissions=True)
	return doc.name


def _employee(display, company, grade=None):
	"""Employee ficticio con company (y grade) fijados por set_value (sin validación de Link)."""
	name = frappe.db.exists("Employee", {"employee_name": display})
	if not name:
		name = (
			frappe.get_doc({"doctype": "Employee", "first_name": display, "status": "Active"})
			.insert(ignore_permissions=True, ignore_mandatory=True)
			.name
		)
	frappe.db.set_value("Employee", name, "company", company, update_modified=False)
	frappe.db.set_value("Employee", name, "grade", grade, update_modified=False)
	return name


class TestResourceEligibility(IntegrationTestCase):
	def _row(self, display):
		emp = frappe.db.exists("Employee", {"employee_name": display})
		res = get_resources(FROM, TO)
		return next((r for r in res if r["employee"] == emp), None)

	# --- origen Local -------------------------------------------------------

	def test_local_grade_in_list_is_eligible(self):
		_settings(CO_LOCAL, "Local", grades=[GRADE_OK])
		_employee("Elig Local OK", CO_LOCAL, grade=GRADE_OK)
		row = self._row("Elig Local OK")
		self.assertIsNotNone(row)
		self.assertTrue(row["eligible"])
		self.assertTrue(row["eligibility_resolved"])

	def test_local_grade_not_in_list_is_not_eligible(self):
		_settings(CO_LOCAL, "Local", grades=[GRADE_OK])
		_employee("Elig Local NO", CO_LOCAL, grade=GRADE_NO)
		row = self._row("Elig Local NO")
		self.assertIsNotNone(row)
		self.assertFalse(row["eligible"])
		self.assertTrue(row["eligibility_resolved"])

	def test_local_employee_without_grade_is_not_eligible(self):
		_settings(CO_LOCAL, "Local", grades=[GRADE_OK])
		_employee("Elig Local NoGrade", CO_LOCAL, grade=None)
		row = self._row("Elig Local NoGrade")
		self.assertIsNotNone(row)
		self.assertFalse(row["eligible"])
		self.assertTrue(row["eligibility_resolved"])

	# --- fail-open ----------------------------------------------------------

	def test_company_without_settings_is_fail_open(self):
		# CO_NONE no tiene PMO Settings → sin config resoluble → eligible=True, resolved=False.
		_employee("Elig NoSettings", CO_NONE, grade=GRADE_NO)
		row = self._row("Elig NoSettings")
		self.assertIsNotNone(row)
		self.assertTrue(row["eligible"])
		self.assertFalse(row["eligibility_resolved"])

	def test_local_empty_list_is_fail_open(self):
		# Origen Local declarado pero sin categorías → no resoluble → fail-open.
		_settings(CO_LOCAL, "Local", grades=[])
		_employee("Elig Local Empty", CO_LOCAL, grade=GRADE_OK)
		row = self._row("Elig Local Empty")
		self.assertIsNotNone(row)
		self.assertTrue(row["eligible"])
		self.assertFalse(row["eligibility_resolved"])

	def test_proposals_without_grades_is_fail_open(self):
		# Origen Proposals sin grados comercializables (o Proposals no instalado) → fail-open.
		_settings(CO_PROP, "ERPNext Proposals")
		_employee("Elig Proposals", CO_PROP, grade=GRADE_OK)
		row = self._row("Elig Proposals")
		self.assertIsNotNone(row)
		self.assertTrue(row["eligible"])
		self.assertFalse(row["eligibility_resolved"])

	# --- multi-Company (resolución por la Company de cada empleado) ----------

	def test_per_company_resolution_mixed(self):
		_settings(CO_LOCAL, "Local", grades=[GRADE_OK])
		_employee("Elig Mix A", CO_LOCAL, grade=GRADE_OK)  # resuelto, elegible
		_employee("Elig Mix B", CO_NONE, grade=GRADE_NO)  # fail-open
		a = self._row("Elig Mix A")
		b = self._row("Elig Mix B")
		self.assertTrue(a["eligible"] and a["eligibility_resolved"])
		self.assertTrue(b["eligible"] and not b["eligibility_resolved"])

	# --- payload: company presente para el filtro por empresa de la Page (ADR-0020) -------

	def test_payload_includes_company(self):
		_settings(CO_LOCAL, "Local", grades=[GRADE_OK])
		_employee("Elig Company Key", CO_LOCAL, grade=GRADE_OK)
		row = self._row("Elig Company Key")
		self.assertIsNotNone(row)
		self.assertEqual(row["company"], CO_LOCAL)
