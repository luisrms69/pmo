# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""ADR-0003 Incremento 3 — Availability derivada. Datos ficticios.

Cubre: Availability = Capacity en día laborable; 0 en festivo (Holiday List real); None cuando no hay
capacidad (incluso en festivo); rango por día; y la clasificación de Leave (unit, sin depender de HRMS,
que no está instalado en el site de tests).
"""

import frappe
from frappe.tests import IntegrationTestCase

from pmo.availability import _classify_leave, get_availability, get_availability_range

HL = "PMO-HL-TEST"


def _holiday_list():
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


def _assign_hl(emp):
	"""HRMS 16.x: la Holiday List se asigna por `Holiday List Assignment` (submitted), no por el campo
	`Employee.holiday_list`. `get_holiday_list_for_employee` (hook de HRMS) la resuelve desde ahí.
	`from_date` debe caer dentro del rango de la Holiday List (validación nativa de HRMS). Idempotente."""
	hl = _holiday_list()
	if frappe.get_all("Holiday List Assignment", filters={"assigned_to": emp, "docstatus": 1}, limit=1):
		return
	doc = frappe.get_doc(
		{
			"doctype": "Holiday List Assignment",
			"applicable_for": "Employee",
			"assigned_to": emp,
			"holiday_list": hl,
			"from_date": frappe.db.get_value("Holiday List", hl, "from_date"),
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()


def _employee():
	existing = frappe.db.exists("Employee", {"employee_name": "PMO Avail Emp"})
	if existing:
		_assign_hl(existing)
		return existing
	emp = (
		frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": "PMO Avail Emp",
				"status": "Active",
				"date_of_birth": "1990-01-01",
				"date_of_joining": "2020-01-01",
			}
		)
		.insert(ignore_permissions=True, ignore_mandatory=True)
		.name
	)
	_assign_hl(emp)
	return emp


def _global_capacity(hours, from_date="2026-01-01"):
	# Capacity Paso 4 (site sin HRMS): la capacidad base viene del default de PMO Settings, no de PMO Capacity.
	frappe.db.set_single_value("PMO Settings", "default_capacity_hours_per_day", hours)


class TestAvailability(IntegrationTestCase):
	def setUp(self):
		frappe.db.delete("PMO Capacity")  # aislamiento
		# Sin default global de Settings: estos tests validan la ruta "sin capacidad configurada".
		frappe.db.set_single_value("PMO Settings", "default_capacity_hours_per_day", 0)
		_holiday_list()
		self.emp = _employee()

	# --- clasificación de Leave (unit, sin HRMS) ---------------------------

	def test_classify_leave_full_day(self):
		leaves = [{"half_day": 0, "half_day_date": None}]
		self.assertEqual(_classify_leave(leaves, "2026-01-05"), "full")

	def test_classify_leave_half_day_on_date(self):
		leaves = [{"half_day": 1, "half_day_date": "2026-01-05"}]
		self.assertEqual(_classify_leave(leaves, "2026-01-05"), "half")

	def test_classify_leave_half_day_other_date_is_full(self):
		# el medio día aplica a otra fecha → ese día es baja completa
		leaves = [{"half_day": 1, "half_day_date": "2026-01-07"}]
		self.assertEqual(_classify_leave(leaves, "2026-01-05"), "full")

	def test_classify_leave_none(self):
		self.assertIsNone(_classify_leave([], "2026-01-05"))

	# --- get_availability ---------------------------------------------------

	def test_availability_equals_capacity_on_working_day(self):
		_global_capacity(8.0)
		self.assertEqual(get_availability(self.emp, "2026-01-05"), 8.0)

	def test_availability_zero_on_holiday(self):
		_global_capacity(8.0)
		self.assertEqual(get_availability(self.emp, "2026-01-06"), 0.0)  # festivo

	def test_none_when_no_capacity_configured(self):
		# sin capacidad → None, aunque sea día laborable
		self.assertIsNone(get_availability(self.emp, "2026-01-05"))

	def test_none_on_holiday_when_no_capacity(self):
		# decisión 2: sin capacidad, ni siquiera el festivo la convierte en 0 → None
		self.assertIsNone(get_availability(self.emp, "2026-01-06"))

	# --- get_availability_range --------------------------------------------

	def test_range_marks_holiday_zero_and_workdays_capacity(self):
		_global_capacity(8.0)
		result = get_availability_range(self.emp, "2026-01-05", "2026-01-07")
		self.assertEqual(result[frappe.utils.getdate("2026-01-05")], 8.0)
		self.assertEqual(result[frappe.utils.getdate("2026-01-06")], 0.0)  # festivo
		self.assertEqual(result[frappe.utils.getdate("2026-01-07")], 8.0)

	def test_range_invalid_raises(self):
		with self.assertRaises(frappe.ValidationError):
			get_availability_range(self.emp, "2026-01-07", "2026-01-05")


class TestAvailabilityOptAEquivalence(IntegrationTestCase):
	"""Opt-A: reutilizar la capacidad ya resuelta debe dar EXACTAMENTE lo mismo que `get_availability`.

	Invariante probada en todos los casos (día laborable, festivo, sin capacidad, ausencia completa/parcial,
	capacidad variable tipo cambio de turno):
	    `_availability_from_capacity(emp, getdate(d), get_capacity(emp, d)) == get_availability(emp, d)`
	"""

	def setUp(self):
		frappe.db.delete("PMO Capacity")
		frappe.db.set_single_value("PMO Settings", "default_capacity_hours_per_day", 0)
		_holiday_list()
		self.emp = _employee()

	def _assert_equiv(self, d):
		import pmo.availability as av

		on = frappe.utils.getdate(d)
		reused = av._availability_from_capacity(self.emp, on, av.get_capacity(self.emp, on))
		self.assertEqual(reused, av.get_availability(self.emp, d), f"divergencia en {d}")

	def test_equiv_working_day(self):
		_global_capacity(8.0)
		self._assert_equiv("2026-01-05")

	def test_equiv_holiday(self):
		_global_capacity(8.0)
		self._assert_equiv("2026-01-06")  # festivo → 0.0 en ambos caminos

	def test_equiv_no_capacity_none(self):
		# default 0 → capacidad None → disponibilidad None en ambos caminos (día laborable y festivo)
		self._assert_equiv("2026-01-05")
		self._assert_equiv("2026-01-06")

	def test_equiv_full_leave(self):
		from unittest.mock import patch

		_global_capacity(8.0)
		with patch(
			"pmo.availability._approved_leaves", return_value=[{"half_day": 0, "half_day_date": None}]
		):
			self._assert_equiv("2026-01-05")  # baja completa → 0.0

	def test_equiv_half_leave(self):
		from unittest.mock import patch

		_global_capacity(8.0)
		with patch(
			"pmo.availability._approved_leaves",
			return_value=[{"half_day": 1, "half_day_date": frappe.utils.getdate("2026-01-05")}],
		):
			self._assert_equiv("2026-01-05")  # medio día → 4.0

	def test_equiv_varying_capacity_shift_change(self):
		# Simula una capacidad distinta del default (como produciría un cambio de turno): ambos caminos usan
		# el MISMO get_capacity, así que el valor reutilizado coincide sea cual sea la fuente de la jornada.
		from unittest.mock import patch

		for hours in (6.0, 7.5, 4.0):
			with patch("pmo.availability.get_capacity", return_value=hours):
				self._assert_equiv("2026-01-05")
