# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""ADR-0003 D6 / ADR-0002 P4 — Reporte PMO Capacity Planning. Datos ficticios.

Verifica el enmascarado P4 server-side por observador (normal/manager/executive), el split
visible/confidencial (bucket = total - Sigma visibles, sin identidad), los KPIs (libre, sobreasignación,
utilizaciones), la separación estricta Planned!=Actual y la granularidad.
"""

import unittest

import frappe
from frappe.tests import IntegrationTestCase

from pmo.pmo.report.pmo_capacity_planning.pmo_capacity_planning import _build_summary, execute
from pmo.pmo.tests.capacity_helpers import assign_company, set_company_default_capacity

HL = "PMO-HL-TEST"


def _hl():
	if not frappe.db.exists("Holiday List", HL):
		frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": HL,
				"from_date": "2026-01-01",
				"to_date": "2026-12-31",
				"holidays": [{"holiday_date": "2026-01-06", "description": "Festivo"}],
			}
		).insert(ignore_permissions=True)
	return HL


def _user(email, roles=()):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"user_type": "System User",
			}
		).insert(ignore_permissions=True)
	if roles:
		frappe.get_doc("User", email).add_roles(*roles)
	return email


def _assign_hl(emp):
	"""HRMS 16.x: Holiday List por `Holiday List Assignment` (submitted), no por `Employee.holiday_list`.
	`from_date` dentro del rango de la lista (validación nativa). Idempotente."""
	hl = _hl()
	if frappe.get_all("Holiday List Assignment", filters={"assigned_to": emp, "docstatus": 1}, limit=1):
		return
	frappe.get_doc(
		{
			"doctype": "Holiday List Assignment",
			"applicable_for": "Employee",
			"assigned_to": emp,
			"holiday_list": hl,
			"from_date": frappe.db.get_value("Holiday List", hl, "from_date"),
		}
	).insert(ignore_permissions=True).submit()


def _employee(name, user_id):
	emp = frappe.db.exists("Employee", {"employee_name": name}) or (
		frappe.get_doc({"doctype": "Employee", "first_name": name, "status": "Active"})
		.insert(ignore_permissions=True, ignore_mandatory=True)
		.name
	)
	_assign_hl(emp)
	frappe.db.set_value("Employee", emp, "user_id", user_id)
	assign_company(emp)  # requisito de la resolución de capacidad por Company
	return emp


def _capacity_global(hours=8.0):
	# Capacity Paso 4: la capacidad global es el default del PMO Settings DE LA COMPANY (no una fila PMO Capacity).
	set_company_default_capacity(hours)


def _project(name, owner):
	p = frappe.db.exists("Project", {"project_name": name}) or (
		frappe.get_doc({"doctype": "Project", "project_name": name})
		.insert(ignore_permissions=True, ignore_mandatory=True)
		.name
	)
	frappe.db.set_value("Project", p, "owner", owner)
	return p


def _task(subject, project, expected, start, end):
	existing = frappe.db.exists("Task", {"subject": subject, "project": project})
	if existing:
		return existing
	return (
		frappe.get_doc(
			{
				"doctype": "Task",
				"subject": subject,
				"project": project,
				"expected_time": expected,
				"exp_start_date": start,
				"exp_end_date": end,
				"status": "Open",
			}
		)
		.insert(ignore_permissions=True, ignore_mandatory=True)
		.name
	)


def _assign(task, user):
	frappe.get_doc(
		{
			"doctype": "ToDo",
			"allocated_to": user,
			"reference_type": "Task",
			"reference_name": task,
			"status": "Open",
			"description": f"Asignación {task}",
		}
	).insert(ignore_permissions=True)


def _activity_type():
	if not frappe.db.exists("Activity Type", "PMO-ACT"):
		frappe.get_doc({"doctype": "Activity Type", "activity_type": "PMO-ACT"}).insert(
			ignore_permissions=True
		)
	return "PMO-ACT"


def _timesheet(employee, project, hours):
	ts = frappe.get_doc(
		{
			"doctype": "Timesheet",
			"employee": employee,
			"time_logs": [
				{
					"activity_type": _activity_type(),
					"from_time": "2026-01-05 09:00:00",
					"to_time": "2026-01-05 14:00:00",
					"hours": hours,
					"project": project,
				}
			],
		}
	)
	ts.insert(ignore_permissions=True, ignore_mandatory=True)
	frappe.db.set_value("Timesheet", ts.name, "docstatus", 1)  # Submitted a nivel BD (ver test_actual)


class TestCapacityReport(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_hl()
		_activity_type()
		_capacity_global(8.0)
		cls.exec_user = _user("cr-exec@example.com", ["PMO Executive Access"])
		cls.mgr_user = _user("cr-mgr@example.com", ["PMO Manager"])

	def setUp(self):
		frappe.db.delete("ToDo", {"reference_type": "Task"})
		frappe.db.delete("Timesheet Detail")
		frappe.db.delete("Timesheet")
		# Capacity Paso 4 (site sin HRMS): capacidad = default del PMO Settings de la Company. Base: todos con 8h.
		set_company_default_capacity(8)

	def _run(self, observer, **filters):
		return self._run_full(observer, **filters)[0]

	def _run_full(self, observer, **filters):
		"""Devuelve (data, chart, report_summary) con la sesión del observador."""
		frappe.set_user(observer)
		try:
			res = execute(filters)
		finally:
			frappe.set_user("Administrator")
		return res[1], res[3], res[4]

	def _p4_scenario(self):
		subj = _user("cr-subj@example.com")
		emp = _employee("CR Subject", subj)
		p_open = _project("CR-P-OPEN", owner=subj)  # visible al propio subj (owner)
		p_conf = _project("CR-P-CONF", owner="Administrator")  # confidencial para subj
		_assign(_task("CR-T-OPEN", p_open, 4, "2026-01-05", "2026-01-05"), subj)
		_assign(_task("CR-T-CONF", p_conf, 4, "2026-01-05", "2026-01-05"), subj)
		return subj, emp, p_open, p_conf

	def _row(self, data, emp):
		rows = [r for r in data if r["employee"] == emp]
		self.assertEqual(len(rows), 1, f"esperaba 1 fila para {emp}, hay {len(rows)}")
		return rows[0]

	# --- P4 por observador --------------------------------------------------

	def test_normal_sees_only_own_row_with_split(self):
		subj, emp, _po, _pc = self._p4_scenario()
		data = self._run(subj, from_date="2026-01-05", to_date="2026-01-05")
		row = self._row(data, emp)  # también verifica que solo hay su fila
		self.assertEqual(row["planned_visible"], 4.0)
		self.assertEqual(row["confidential"], 4.0)
		self.assertEqual(row["planned_total"], 8.0)
		self.assertEqual(row["availability"], 8.0)

	def test_executive_sees_full_breakdown(self):
		_subj, emp, _po, _pc = self._p4_scenario()
		data = self._run(self.exec_user, from_date="2026-01-05", to_date="2026-01-05", employee=emp)
		row = self._row(data, emp)
		self.assertEqual(row["planned_visible"], 8.0)  # executive ve ambos proyectos
		self.assertEqual(row["confidential"], 0.0)

	def test_manager_quantitative_with_confidential(self):
		_subj, emp, _po, _pc = self._p4_scenario()
		data = self._run(self.mgr_user, from_date="2026-01-05", to_date="2026-01-05", employee=emp)
		row = self._row(data, emp)
		self.assertEqual(row["planned_total"], 8.0)  # cuantitativo completo
		self.assertEqual(row["planned_visible"], 0.0)  # no es owner/member -> confidencial
		self.assertEqual(row["confidential"], 8.0)

	def test_no_project_identity_leaks(self):
		_subj, _emp, _po, p_conf = self._p4_scenario()
		data = self._run(self.mgr_user, from_date="2026-01-05", to_date="2026-01-05")
		blob = frappe.as_json(data)
		self.assertNotIn(p_conf, blob)  # el nombre real del proyecto confidencial no aparece

	def test_normal_does_not_see_other_employees(self):
		subj, emp, _po, _pc = self._p4_scenario()
		other_user = _user("cr-other@example.com")
		other_emp = _employee("CR Other", other_user)
		_assign(
			_task("CR-T-OTHER", _project("CR-P-OTHER", owner=other_user), 4, "2026-01-05", "2026-01-05"),
			other_user,
		)
		data = self._run(subj, from_date="2026-01-05", to_date="2026-01-05")
		self.assertTrue(all(r["employee"] == emp for r in data))
		self.assertFalse(any(r["employee"] == other_emp for r in data))

	# --- KPIs ---------------------------------------------------------------

	def test_overallocation_and_free(self):
		over_user = _user("cr-over@example.com")
		emp = _employee("CR Over", over_user)
		_assign(
			_task("CR-T-OVER", _project("CR-P-OVER", owner=over_user), 16, "2026-01-05", "2026-01-05"),
			over_user,
		)
		data = self._run(self.exec_user, from_date="2026-01-05", to_date="2026-01-05", employee=emp)
		row = self._row(data, emp)
		self.assertEqual(row["planned_total"], 16.0)
		self.assertEqual(row["availability"], 8.0)
		self.assertEqual(row["free"], -8.0)
		self.assertEqual(row["overallocation"], 8.0)
		self.assertEqual(row["util_planned"], 200.0)

	# --- ADR-0010: señal honesta de capacidad faltante ---------------------

	def test_missing_capacity_reports_none_not_overallocation(self):
		# Capacity Paso 4: sin turno y sin default → capacidad no resoluble. En el site sin HRMS se
		# simula poniendo el default del PMO Settings de la Company en 0 (nadie tiene capacidad).
		u = _user("cr-nocap@example.com")
		emp = _employee("CR NoCap", u)
		set_company_default_capacity(0)
		_assign(_task("CR-T-NOCAP", _project("CR-P-NOCAP", owner=u), 4, "2025-06-02", "2025-06-02"), u)
		data, _chart, summary = self._run_full(
			self.exec_user, from_date="2025-06-02", to_date="2025-06-02", employee=emp
		)
		row = self._row(data, emp)
		self.assertEqual(row["planned_total"], 4.0)  # la carga sí se conoce
		self.assertIsNone(row["availability"])  # pero sin capacidad → None, no 0
		self.assertIsNone(row["free"])
		self.assertIsNone(row["overallocation"])  # NO es sobreasignación
		self.assertIsNone(row["util_planned"])
		self.assertIn("missing capacity", row["status"])
		over = next(s for s in summary if s["label"] == "Overallocated")
		self.assertEqual(over["value"], 0)  # no cuenta como sobreasignado
		nocap = next(s for s in summary if s["label"] == "Resources without current capacity")
		self.assertEqual(nocap["value"], 1)

	def test_planned_and_actual_never_summed(self):
		_subj, emp, p_open, _pc = self._p4_scenario()
		_timesheet(emp, p_open, 5)  # 5h reales en proyecto visible
		data = self._run(self.exec_user, from_date="2026-01-05", to_date="2026-01-05", employee=emp)
		row = self._row(data, emp)
		self.assertEqual(row["planned_total"], 8.0)
		self.assertEqual(row["actual_total"], 5.0)  # separado, nunca 13
		self.assertEqual(row["util_planned"], 100.0)
		self.assertEqual(row["util_actual"], 62.5)

	# --- granularidad -------------------------------------------------------

	def test_week_granularity_aggregates_days(self):
		wk_user = _user("cr-week@example.com")
		emp = _employee("CR Week", wk_user)
		# 10h sobre 05..09 (06 festivo) -> 4 días laborables; misma semana ISO -> 1 bucket
		_assign(
			_task("CR-T-WEEK", _project("CR-P-WEEK", owner=wk_user), 10, "2026-01-05", "2026-01-09"), wk_user
		)
		data = self._run(
			self.exec_user, from_date="2026-01-05", to_date="2026-01-09", employee=emp, granularity="Week"
		)
		row = self._row(data, emp)
		self.assertEqual(row["planned_total"], 10.0)

	# --- Incremento 1: Total / designation-department / chart / report_summary ----

	def test_total_granularity_one_row_per_employee(self):
		_subj, emp, _po, _pc = self._p4_scenario()
		data = self._run(
			self.exec_user, from_date="2026-01-05", to_date="2026-01-09", employee=emp, granularity="Total"
		)
		row = self._row(data, emp)  # exactamente una fila
		self.assertEqual(row["period"], "Total")
		self.assertEqual(row["planned_total"], 8.0)  # agregado del rango

	def test_designation_department_columns_present(self):
		_subj, emp, _po, _pc = self._p4_scenario()
		row = self._row(
			self._run(self.exec_user, from_date="2026-01-05", to_date="2026-01-05", employee=emp), emp
		)
		self.assertIn("designation", row)  # presentes aunque el Employee no las tenga
		self.assertIn("department", row)

	def test_total_includes_confidential_in_kpis(self):
		# Observador normal (subj): ve 4h visibles + 4h confidenciales; el KPI NO debe subestimar.
		subj, emp, _po, _pc = self._p4_scenario()
		data, _chart, summary = self._run_full(
			subj, from_date="2026-01-05", to_date="2026-01-05", granularity="Total"
		)
		row = self._row(data, emp)
		self.assertEqual(row["planned_total"], 8.0)  # Total = visible(4) + confidencial(4)
		self.assertEqual(row["confidential"], 4.0)  # el confidencial NO se elimina
		util = next(s for s in summary if s["datatype"] == "Percent")
		self.assertEqual(util["value"], 100.0)  # 8/8 → utilización sobre Total, no 4/8=50

	def test_report_summary_and_chart_no_identity_leak(self):
		_subj, _emp, _po, p_conf = self._p4_scenario()
		_data, chart, summary = self._run_full(self.mgr_user, from_date="2026-01-05", to_date="2026-01-05")
		self.assertNotIn(p_conf, frappe.as_json(summary))  # KPIs sin identidad confidencial
		self.assertNotIn(p_conf, frappe.as_json(chart))  # labels/datasets sin identidad de proyecto

	def test_chart_aggregates_by_employee_without_filter(self):
		# Sin filtro employee → una barra por Employee (labels = employees), no por periodo repetido.
		subj, emp, _po, _pc = self._p4_scenario()
		_data, chart, _summary = self._run_full(subj, from_date="2026-01-05", to_date="2026-01-06")
		self.assertIn(emp, chart["data"]["labels"])
		self.assertEqual(len(chart["data"]["datasets"]), 2)  # Availability vs Planned total

	# --- trabajo asignado SIN programar (unscheduled_hours) ------------------

	def _unscheduled_scenario(self):
		u = _user("cr-uns@example.com")
		emp = _employee("CR Uns", u)
		p = _project("CR-P-UNS", owner=u)
		_assign(_task("CR-T-DATED", p, 4, "2026-01-05", "2026-01-05"), u)  # programado (con fechas)
		_assign(_task("CR-T-UND1", p, 3, None, None), u)  # sin programar
		_assign(_task("CR-T-UND2", p, 2, None, None), u)  # sin programar
		return u, emp

	def test_unscheduled_hours_once_per_employee(self):
		# Day: 05..09 → varias filas por empleado. El trabajo sin fechas NO es ubicable en ningún periodo
		# → debe aparecer UNA sola vez (no multiplicado por fila/granularidad).
		_u, emp = self._unscheduled_scenario()
		data = self._run(
			self.exec_user, from_date="2026-01-05", to_date="2026-01-09", employee=emp, granularity="Day"
		)
		rows = [r for r in data if r["employee"] == emp]
		nonzero = [r for r in rows if r["unscheduled_hours"]]
		self.assertEqual(len(nonzero), 1, "unscheduled_hours debe estar en una sola fila por empleado")
		self.assertEqual(nonzero[0]["unscheduled_hours"], 5.0)  # 3 + 2, una sola vez
		self.assertEqual(sum(r["unscheduled_hours"] for r in rows), 5.0)  # sumar la columna no duplica
		# No contamina programado ni libre: solo la Task con fechas (4h) cuenta como planificada.
		self.assertEqual(sum(r["planned_total"] for r in rows), 4.0)

	def test_unscheduled_total_granularity_once(self):
		_u, emp = self._unscheduled_scenario()
		data = self._run(
			self.exec_user, from_date="2026-01-05", to_date="2026-01-09", employee=emp, granularity="Total"
		)
		row = self._row(data, emp)  # una fila
		self.assertEqual(row["unscheduled_hours"], 5.0)
		self.assertEqual(row["planned_total"], 4.0)  # sin programar NO entra en planned_total
		self.assertEqual(row["free"], round(row["availability"] - 4.0, 2))  # ni en free

	def test_unscheduled_includes_confidential_without_identity(self):
		# Observador normal: una Task confidencial SIN fechas suma a unscheduled_hours (horas), pero su
		# identidad de proyecto nunca viaja (P4).
		subj = _user("cr-uns-subj@example.com")
		emp = _employee("CR Uns Subj", subj)
		p_conf = _project("CR-P-UNS-CONF", owner="Administrator")
		_assign(_task("CR-T-UNS-CONF", p_conf, 7, None, None), subj)
		data = self._run(subj, from_date="2026-01-05", to_date="2026-01-05", granularity="Total")
		row = self._row(data, emp)
		self.assertEqual(row["unscheduled_hours"], 7.0)
		self.assertNotIn(p_conf, frappe.as_json(data))


def _r(emp, availability, overallocation, planned_total=0.0):
	return {
		"employee": emp,
		"availability": availability,
		"overallocation": overallocation,
		"planned_total": planned_total,
	}


class TestCapacitySummaryReliability(unittest.TestCase):
	"""ADR-0010 — `_build_summary` puro: sobreasignación ignora None; cuenta recursos sin capacidad."""

	def test_missing_capacity_not_overallocated_and_counted(self):
		data = [
			_r("E1", None, None, planned_total=5.0),  # sin capacidad → no derivable
			_r("E2", 8.0, 4.0, planned_total=12.0),  # sobreasignado real
			_r("E3", 8.0, 0.0, planned_total=6.0),  # dentro de capacidad
		]
		cards = {c["label"]: c for c in _build_summary(data)}
		self.assertEqual(cards["Resources"]["value"], 3)
		self.assertEqual(cards["Overallocated"]["value"], 1)  # solo E2 (None no cuenta)
		self.assertEqual(cards["Overallocated"]["indicator"], "Red")
		self.assertEqual(cards["Resources without current capacity"]["value"], 1)  # E1
		self.assertEqual(cards["Resources without current capacity"]["indicator"], "Orange")

	def test_partial_capacity_same_employee_not_counted_as_missing(self):
		# Un Employee con una fila sin capacidad y otra con capacidad NO se cuenta como sin capacidad.
		data = [_r("E1", None, None, 5.0), _r("E1", 8.0, 0.0, 6.0)]
		cards = {c["label"]: c for c in _build_summary(data)}
		self.assertEqual(cards["Resources without current capacity"]["value"], 0)

	def test_no_missing_all_have_capacity(self):
		data = [_r("E1", 8.0, 0.0, 4.0), _r("E2", 8.0, 2.0, 10.0)]
		cards = {c["label"]: c for c in _build_summary(data)}
		self.assertEqual(cards["Resources without current capacity"]["value"], 0)
		self.assertEqual(cards["Resources without current capacity"]["indicator"], "Green")
		self.assertEqual(cards["Overallocated"]["value"], 1)
