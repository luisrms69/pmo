# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""ADR-0016 R1 — señales de riesgo derivadas (workflow accionable). Datos ficticios.

Cubre: Project sin/ con Assessment, sin riesgos, Open/Managing/Closed, exposición alta, sin responsable, sin
tratamiento, P4 del endpoint, y que Project Control reutiliza las MISMAS señales (fuente única de cálculo)."""

import frappe
from frappe.tests import IntegrationTestCase

from pmo.project_control import SECTION_RISK, build_project_control
from pmo.risk_signals import compute_risk_signals, get_risk_signals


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


def _project(name, owner="Administrator"):
	pid = frappe.db.exists("Project", {"project_name": name}) or (
		frappe.get_doc({"doctype": "Project", "project_name": name, "status": "Open"})
		.insert(ignore_permissions=True, ignore_mandatory=True)
		.name
	)
	frappe.db.set_value("Project", pid, "owner", owner, update_modified=False)
	return pid


def _assessment(project):
	return frappe.get_doc({"doctype": "PMO Project Risk Assessment", "project": project}).insert(
		ignore_permissions=True
	)


def _risk(project, status="Open", high=True, risk_owner=None, response=None):
	doc = {
		"doctype": "PMO Project Risk",
		"project": project,
		"description": "Riesgo de prueba",
		"probability": "High likelihood" if high else "Low likelihood",
		"impact": "High" if high else "Low",
		"status": status,
	}
	if risk_owner:
		doc["risk_owner"] = risk_owner
	if response:
		doc["response"] = response
	return frappe.get_doc(doc).insert(ignore_permissions=True)


class TestRiskSignals(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_no_assessment_no_risks(self):
		s = compute_risk_signals(_project("RS Empty"))
		self.assertFalse(s["assessment_exists"])
		self.assertEqual(s["assessment_state"], "none")
		self.assertEqual(s["total"], 0)
		self.assertEqual(s["open"], 0)
		self.assertFalse(s["needs_attention"])

	def test_assessment_state_assessed(self):
		p = _project("RS Assessed")
		_assessment(p)
		s = compute_risk_signals(p)
		self.assertTrue(s["assessment_exists"])
		self.assertEqual(s["assessment_state"], "assessed")

	def test_open_managing_closed_counts(self):
		p = _project("RS Counts")
		_risk(p, status="Open")
		_risk(p, status="Managing")
		_risk(p, status="Closed")
		s = compute_risk_signals(p)
		self.assertEqual(s["total"], 3)
		self.assertEqual(s["open"], 2)  # Open + Managing (no Closed)

	def test_high_exposure(self):
		p = _project("RS High")
		_risk(p, status="Open", high=True)  # High likelihood x High → High exposure
		_risk(p, status="Open", high=False)  # Low → no cuenta como alta
		s = compute_risk_signals(p)
		self.assertEqual(s["high_exposure"], 1)
		self.assertTrue(s["needs_attention"])

	def test_high_exposure_closed_excluded(self):
		p = _project("RS HighClosed")
		_risk(p, status="Closed", high=True)  # cerrada → no cuenta
		self.assertEqual(compute_risk_signals(p)["high_exposure"], 0)

	def test_no_owner(self):
		p = _project("RS Owner")
		_risk(p, status="Open", high=False)  # sin responsable
		_risk(p, status="Open", high=False, risk_owner="Administrator")  # con responsable
		self.assertEqual(compute_risk_signals(p)["no_owner"], 1)

	def test_no_response(self):
		p = _project("RS Resp")
		_risk(p, status="Open", high=False)  # sin tratamiento
		_risk(p, status="Open", high=False, response="Plan A")  # con tratamiento
		self.assertEqual(compute_risk_signals(p)["no_response"], 1)

	def test_high_exposure_unmanaged_counts_only_high_unmanaged(self):
		# Un riesgo ALTO sin dueño ni respuesta → es alto Y sin gestionar.
		p = _project("RS HiUnmanaged")
		_risk(p, status="Open", high=True)  # alto, sin dueño/respuesta
		s = compute_risk_signals(p)
		self.assertEqual(s["high_exposure"], 1)
		self.assertEqual(s["high_exposure_unmanaged"], 1)

	def test_high_exposure_unmanaged_false_positive_guard(self):
		# El riesgo ALTO está gestionado (dueño + respuesta); OTRO riesgo DISTINTO (baja exposición) está sin
		# dueño. Conteos separados: high_exposure=1 y no_owner=1, pero NINGÚN riesgo alto sin gestionar.
		p = _project("RS HiManaged")
		_risk(p, status="Open", high=True, risk_owner="Administrator", response="Plan")  # alto, gestionado
		_risk(p, status="Open", high=False)  # bajo, sin dueño
		s = compute_risk_signals(p)
		self.assertEqual(s["high_exposure"], 1)
		self.assertEqual(s["no_owner"], 1)
		self.assertEqual(s["high_exposure_unmanaged"], 0)  # no hay riesgo ALTO sin gestionar

	def test_identified_pending_evaluation(self):
		# Riesgo identificado SIN evaluar (en blanco): visible como pendiente, NUNCA como abierto ni como
		# exposición baja/alta, y exige atención (no queda excluido del seguimiento).
		p = _project("RS Identified")
		frappe.get_doc(
			{"doctype": "PMO Project Risk", "project": p, "status": "Identified", "source_question": "ref"}
		).insert(ignore_permissions=True)
		_risk(p, status="Open", high=False)  # un evaluado vivo (exposición baja)
		s = compute_risk_signals(p)
		self.assertEqual(s["pending_evaluation"], 1)
		self.assertEqual(s["total"], 2)
		self.assertEqual(s["open"], 1)  # Identified NO cuenta como abierto (evaluado)
		self.assertEqual(s["high_exposure"], 0)  # sin exposición → nunca alta
		self.assertTrue(s["needs_attention"])  # pendiente de evaluar requiere atención

	def test_p4_authorized(self):
		owner = _user("rs_owner@example.com", roles=("Projects User",))
		p = _project("RS P4ok", owner=owner)
		frappe.set_user(owner)
		try:
			self.assertIsInstance(get_risk_signals(p), dict)
		finally:
			frappe.set_user("Administrator")

	def test_p4_unauthorized(self):
		owner = _user("rs_owner2@example.com", roles=("Projects User",))
		stranger = _user("rs_stranger@example.com", roles=("Projects User",))
		p = _project("RS P4no", owner=owner)
		frappe.set_user(stranger)
		try:
			with self.assertRaises(frappe.PermissionError):
				get_risk_signals(p)
		finally:
			frappe.set_user("Administrator")

	def test_project_control_uses_same_signals(self):
		p = _project("RS PC")
		_assessment(p)
		_risk(p, status="Open", high=True)
		ctx = build_project_control(p, sections=[SECTION_RISK])
		self.assertIn(SECTION_RISK, ctx)
		self.assertEqual(dict(ctx[SECTION_RISK]), compute_risk_signals(p))

	def test_exempt_project_suppresses_form_signals_but_keeps_calc(self):
		# Seguimiento básico: el endpoint del form devuelve {exempt:True} (sin indicadores automáticos),
		# pero el CÁLCULO reutilizado por Project Control/PHI/Inbox permanece intacto.
		p = _project("RS Exempt")
		_assessment(p)
		_risk(p, status="Open", high=True)
		frappe.db.set_value("Project", p, "pmo_governance_exempt", 1)
		self.assertEqual(get_risk_signals(p), {"exempt": True})
		self.assertEqual(compute_risk_signals(p)["open"], 1)
