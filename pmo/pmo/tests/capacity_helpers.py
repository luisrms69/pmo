# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""Helpers de test para capacidad tras la migración de PMO Settings a configuración **por Company**.

El sitio de tests es **limpio** (sin Setup Wizard → sin Company). Estos helpers hacen los tests de
capacidad autocontenidos: resuelven una Company (una real si existe; si no, una **centinela** por nombre),
upsertan el PMO Settings de esa Company (insertado con `ignore_links`, porque la centinela puede no ser una
Company real) y fijan la company del Employee por `set_value` (sin validación de Link). Es código **solo de
test**, no lógica de aplicación."""

import frappe

TEST_COMPANY = "_PMO Test Co"


def test_company():
	"""Company del entorno de tests: una real si existe; si no, la centinela por nombre."""
	return frappe.db.get_value("Company", {}, "name") or TEST_COMPANY


def ensure_company_settings(company=None):
	"""PMO Settings de la Company (lo crea con pesos válidos si falta). Devuelve su name (== company).

	Se inserta con `ignore_links` porque en el sitio de tests limpio la company puede ser la centinela
	(sin registro Company real); la resolución por Company lee el valor almacenado, no requiere el Link."""
	company = company or test_company()
	name = frappe.db.get_value("PMO Settings", {"company": company}, "name")
	if name:
		return name
	doc = frappe.get_doc(
		{
			"doctype": "PMO Settings",
			"company": company,
			"execution_weight": 50,
			"schedule_weight": 35,
			"default_capacity_hours_per_day": 8,
		}
	)
	doc.flags.ignore_links = True
	doc.insert(ignore_permissions=True)
	return doc.name


def set_company_default_capacity(hours, company=None):
	"""Upsert del `default_capacity_hours_per_day` del PMO Settings de la Company. Devuelve la company."""
	company = company or test_company()
	name = ensure_company_settings(company)
	frappe.db.set_value("PMO Settings", name, "default_capacity_hours_per_day", hours)
	return company


def assign_company(employee, company=None):
	"""Asigna company al Employee por `set_value` (sin validación de Link, admite la centinela). Devuelve company."""
	company = company or test_company()
	if employee and frappe.db.exists("Employee", employee):
		frappe.db.set_value("Employee", employee, "company", company, update_modified=False)
	return company
