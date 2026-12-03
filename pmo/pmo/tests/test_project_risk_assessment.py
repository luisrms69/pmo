# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""ADR-0016 R1 (modelo definitivo, Modelo B) — PMO Project Risk Assessment: cuestionario EXCLUSIVO de
identificación. Marcar `Applies = Yes` y guardar genera un `PMO Project Risk` en estado **Identified** (en
blanco, con el enunciado como referencia); la descripción, evaluación (probabilidad/impacto), gestión,
reevaluación, materialización y cierre ocurren en el registro `PMO Project Risk`.

Cubre: precarga+snapshot, identificación SIN exigir descripción/prob/impacto, generación de Risk Identified,
ESTADO DERIVADO de la completitud (Identified/Open/Managing automáticos; degradación al borrar información),
transiciones EXPLÍCITAS con confirmación+motivo (cerrar/materializar/reabrir; reabrir re-deriva), reevaluación
con motivo, idempotencia, uno por Project, y P4."""

import frappe
from frappe.tests import IntegrationTestCase

from pmo.permissions import has_permission_risk_assessment
from pmo.pmo.doctype.pmo_project_risk_assessment.pmo_project_risk_assessment import (
	derive_exposure,
	get_active_catalog_questions,
)
from pmo.setup.risk_catalog import seed_risk_questions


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


def _identify(a, idx=0, **extra):
	"""Identificación: marca la pregunta como aplicable (sin descripción/prob/impacto) y guarda."""
	row = a.questions[idx]
	row.applies = "Yes"
	for k, v in extra.items():
		setattr(row, k, v)
	a.save()
	a.reload()
	return a.questions[idx]


def _evaluate(
	risk_name,
	description="Riesgo",
	probability="High likelihood",
	impact="High",
	risk_owner=None,
	response=None,
	note=None,
):
	"""Evaluación/gestión en el Risk: completa datos; el `status` lo DERIVA el servidor (no se teclea)."""
	r = frappe.get_doc("PMO Project Risk", risk_name)
	r.description = description
	r.probability = probability
	r.impact = impact
	if risk_owner is not None:
		r.risk_owner = risk_owner
	if response is not None:
		r.response = response
	if note is not None:
		r.update_note = note
	r.save(ignore_permissions=True)
	return r


class TestProjectRiskAssessment(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		seed_risk_questions()

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_exposure_matrix(self):
		self.assertEqual(derive_exposure("High likelihood", "High"), "High exposure")
		self.assertEqual(derive_exposure("Low likelihood", "High"), "Medium exposure")
		self.assertIsNone(derive_exposure("High likelihood", None))

	def test_questionnaire_preloaded_from_catalog(self):
		a = _assessment(_project("RA Preload"))
		catalog = get_active_catalog_questions()
		self.assertEqual(len(a.questions), len(catalog))
		self.assertTrue(all(q.question and q.section for q in a.questions))
		self.assertTrue(all(q.applies == "No" for q in a.questions))

	def test_snapshot_immutable_to_catalog_edits(self):
		a = _assessment(_project("RA Snapshot"))
		row = next(q for q in a.questions if q.question_code == "EXT-01")
		original = row.question
		q = frappe.get_doc("PMO Risk Question", "EXT-01")
		q.question = "TEXTO CAMBIADO"
		q.save(ignore_permissions=True)
		a.reload()
		row2 = next(q for q in a.questions if q.question_code == "EXT-01")
		self.assertEqual(row2.question, original)

	# --- identificación: NO exige descripción/probabilidad/impacto ---

	def test_identification_requires_only_applies(self):
		a = _assessment(_project("RA Identify"))
		a.questions[0].applies = "Yes"
		a.save()  # no debe lanzar: identificar no exige nada más
		a.reload()
		self.assertTrue(a.questions[0].risk)

	def test_identify_generates_identified_blank_with_reference(self):
		p = _project("RA Gen")
		a = _assessment(p)
		row = _identify(a, idx=0)
		self.assertTrue(row.risk)
		self.assertEqual(frappe.db.count("PMO Project Risk", {"project": p}), 1)
		risk = frappe.get_doc("PMO Project Risk", row.risk)
		self.assertEqual(risk.status, "Identified")
		self.assertFalse((risk.description or "").strip())  # sin descripción aún
		self.assertFalse(risk.probability)
		self.assertFalse(risk.impact)
		self.assertIsNone(risk.exposure)  # None, NUNCA "Low exposure"
		self.assertEqual(risk.source_question, row.question)  # enunciado como referencia
		self.assertEqual(int(risk.is_manual or 0), 0)

	def test_cleared_when_not_applies(self):
		a = _assessment(_project("RA Clear"))
		row = a.questions[0]
		row.applies = "Yes"
		row.description = "temp"
		row.applies = "No"  # se revierte antes de guardar
		a.save()
		a.reload()
		cleared = a.questions[0]
		self.assertIsNone(cleared.description)
		self.assertFalse(cleared.risk)

	def test_project_is_immutable(self):
		p1 = _project("RA Imm1")
		p2 = _project("RA Imm2")
		a = _assessment(p1)
		a.project = p2
		with self.assertRaises(frappe.exceptions.ValidationError):
			a.save()

	# --- ESTADO DERIVADO de la completitud (sin Workflow; status read-only) ---

	def test_status_derived_open_when_evaluation_complete(self):
		p = _project("RA DerivOpen")
		a = _assessment(p)
		row = _identify(a, idx=0)
		# Completar descripción+prob+impacto deriva Open automáticamente (aunque nazca Identified).
		r = _evaluate(
			row.risk, description="Dependencia externa", probability="High likelihood", impact="High"
		)
		self.assertEqual(r.status, "Open")
		self.assertEqual(r.exposure, "High exposure")

	def test_status_derived_managing_with_owner_and_response(self):
		p = _project("RA DerivMng")
		a = _assessment(p)
		row = _identify(a, idx=0)
		r = _evaluate(row.risk, risk_owner="Administrator", response="Plan de respuesta")
		self.assertEqual(r.status, "Managing")

	def test_status_stays_identified_when_incomplete(self):
		p = _project("RA DerivId")
		a = _assessment(p)
		row = _identify(a, idx=0)
		# Solo descripción (sin prob/impacto): sigue Identified; el servidor NO fuerza Open ni lanza error.
		r = frappe.get_doc("PMO Project Risk", row.risk)
		r.description = "algo"
		r.status = "Open"  # intento manual: el servidor lo re-deriva, no lanza
		r.save(ignore_permissions=True)
		self.assertEqual(r.status, "Identified")

	def test_status_downgrades_when_information_removed(self):
		p = _project("RA Downgrade")
		a = _assessment(p)
		row = _identify(a, idx=0)
		r = _evaluate(row.risk, risk_owner="Administrator", response="Plan")
		self.assertEqual(r.status, "Managing")
		# Quitar el plan de respuesta → baja a Open automáticamente (cambio material exige motivo).
		r.response = ""
		r.update_note = "se retira el plan temporalmente"
		r.save(ignore_permissions=True)
		self.assertEqual(r.status, "Open")
		# Quitar el impacto → baja a Identified.
		r.impact = ""
		r.update_note = "revaluación: impacto en revisión"
		r.save(ignore_permissions=True)
		self.assertEqual(r.status, "Identified")

	def test_first_evaluation_does_not_require_update_note(self):
		p = _project("RA EvalNote")
		a = _assessment(p)
		row = _identify(a, idx=0)
		# Primera evaluación (completar campos vacíos) NO exige motivo.
		r = _evaluate(row.risk)
		self.assertEqual(r.status, "Open")
		# Reevaluación de un valor YA establecido SÍ exige motivo.
		r.probability = "Low likelihood"
		with self.assertRaises(frappe.exceptions.ValidationError):
			r.save(ignore_permissions=True)

	def test_automatic_status_change_does_not_require_note(self):
		p = _project("RA AutoNote")
		a = _assessment(p)
		row = _identify(a, idx=0)
		r = _evaluate(row.risk)  # Identified → Open derivado, sin motivo
		# Añadir responsable+respuesta (primer llenado) → Managing derivado, SIN exigir motivo.
		r.risk_owner = "Administrator"
		r.response = "Plan A"
		r.save(ignore_permissions=True)  # no debe lanzar
		self.assertEqual(r.status, "Managing")

	# --- transiciones EXPLÍCITAS (cerrar / materializar / reabrir): confirmación + motivo obligatorio ---

	def test_close_requires_reason(self):
		p = _project("RA CloseNote")
		a = _assessment(p)
		row = _identify(a, idx=0)
		r = frappe.get_doc("PMO Project Risk", row.risk)
		r.status = "Closed"  # sin motivo → bloquea
		with self.assertRaises(frappe.exceptions.ValidationError):
			r.save(ignore_permissions=True)

	def test_identified_can_be_discarded_with_reason(self):
		p = _project("RA Discard")
		a = _assessment(p)
		row = _identify(a, idx=0)
		# Descartar un identificado: permitido SIN evaluar, pero con motivo (confirmación).
		r = frappe.get_doc("PMO Project Risk", row.risk)
		r.status = "Closed"
		r.update_note = "no aplica al alcance final"
		r.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("PMO Project Risk", row.risk, "status"), "Closed")

	def test_identified_can_materialize_with_reason(self):
		p = _project("RA Mat")
		a = _assessment(p)
		row = _identify(a, idx=0)
		r = frappe.get_doc("PMO Project Risk", row.risk)
		r.status = "Materialized"
		r.update_note = "el riesgo ocurrió"
		r.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("PMO Project Risk", row.risk, "status"), "Materialized")

	def test_reopen_rederives_and_requires_reason(self):
		p = _project("RA Reopen")
		a = _assessment(p)
		row = _identify(a, idx=0)
		r = _evaluate(row.risk, risk_owner="Administrator", response="Plan")  # Managing
		r.status = "Closed"
		r.update_note = "cierre"
		r.save(ignore_permissions=True)
		self.assertEqual(r.status, "Closed")
		# Reabrir sin motivo → bloquea.
		r.status = "Identified"
		with self.assertRaises(frappe.exceptions.ValidationError):
			r.save(ignore_permissions=True)
		# Reabrir con motivo → el servidor RE-DERIVA desde los campos (sigue gestionado → Managing).
		r.reload()
		r.status = "Identified"
		r.update_note = "reabrir: el supuesto sigue vigente"
		r.save(ignore_permissions=True)
		self.assertEqual(r.status, "Managing")

	# --- generación por Save ---

	def test_applies_no_generates_no_risk(self):
		p = _project("RA No")
		_assessment(p)  # todas No
		self.assertEqual(frappe.db.count("PMO Project Risk", {"project": p}), 0)

	def test_second_save_idempotent_and_risk_untouched(self):
		p = _project("RA Idem")
		a = _assessment(p)
		row = _identify(a, idx=0)
		# El Risk evoluciona aparte (db.set_value no re-dispara validación).
		frappe.db.set_value("PMO Project Risk", row.risk, "status", "Managing")
		a.save()  # segundo save del Assessment
		a.save()  # tercero
		self.assertEqual(frappe.db.count("PMO Project Risk", {"project": p}), 1)  # sin duplicar
		self.assertEqual(frappe.db.get_value("PMO Project Risk", row.risk, "status"), "Managing")

	def test_manual_row_generates_manual_risk(self):
		p = _project("RA Manual")
		a = _assessment(p)
		a.append("questions", {"applies": "Yes", "question": "Riesgo no anticipado"})
		a.save()
		a.reload()
		manual_item = next(q for q in a.questions if int(q.is_manual or 0) == 1)
		self.assertTrue(manual_item.risk)
		risk = frappe.get_doc("PMO Project Risk", manual_item.risk)
		self.assertEqual(risk.status, "Identified")
		self.assertEqual(int(risk.is_manual or 0), 1)
		self.assertFalse(risk.source_question_code)
		self.assertEqual(risk.source_question, "Riesgo no anticipado")

	def test_reevaluation_generates_only_new_risk(self):
		p = _project("RA Reeval")
		a = _assessment(p)
		row0 = _identify(a, idx=0)
		self.assertEqual(frappe.db.count("PMO Project Risk", {"project": p}), 1)
		# Otra pregunta pasa a aplicable → solo genera ESE nuevo risk.
		_identify(a, idx=1)
		self.assertEqual(frappe.db.count("PMO Project Risk", {"project": p}), 2)
		self.assertTrue(row0.risk)

	def test_assessment_row_frozen_after_generation(self):
		p = _project("RA Frozen")
		a = _assessment(p)
		row = _identify(a, idx=0)
		risk_name = row.risk
		# El Risk evoluciona (evaluación → Open derivado) sin que el Assessment lo re-genere ni cambie el vínculo.
		_evaluate(risk_name)
		a.reload()
		self.assertEqual(a.questions[0].risk, risk_name)
		self.assertEqual(frappe.db.count("PMO Project Risk", {"project": p}), 1)

	def test_one_per_project_unique(self):
		p = _project("RA Unique")
		_assessment(p)
		with self.assertRaises(frappe.exceptions.ValidationError):
			_assessment(p)

	def test_p4_read_and_write(self):
		owner = _user("ra_owner@example.com")
		stranger = _user("ra_stranger@example.com")
		p = _project("RA P4", owner=owner)
		doc = _assessment(p)
		self.assertTrue(has_permission_risk_assessment(doc, "read", owner))
		self.assertFalse(has_permission_risk_assessment(doc, "read", stranger))
		self.assertTrue(has_permission_risk_assessment(doc, "write", owner))
		self.assertFalse(has_permission_risk_assessment(doc, "share", owner))
