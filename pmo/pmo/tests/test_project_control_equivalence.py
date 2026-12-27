# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""Tests de REFERENCIA / EQUIVALENCIA de Project Control (Resumen / Estado) — pre-optimización P3.

P3 reutilizará, dentro de UNA petición, el `build_status_report` (`sr`) y el `build_snapshot` ya
calculados, en lugar de recomputarlos (hoy `get_summary_html` los recalcula vía `get_phi_view`, y
`_schedule_view` construye el snapshot dos veces). Estos tests CONGELAN el comportamiento observable
ANTES del cambio:

- T7: `gather_phi_signals`/`get_phi_view` con `sr` INYECTADO ≡ con `sr` reconstruido internamente
  (la equivalencia exacta de la que depende P3; con y sin línea base).
- T8: P4 — `get_summary_html`/`get_schedule_html` propagan la denegación del chokepoint
  (`build_status_report`), tanto por patch del chokepoint como por denegación real a un usuario ajeno.
- T9: resultados de referencia (indicadores, PHI, cronograma, snapshots) sobre un proyecto canónico fijo.

NO modifica código operativo; NO exporta fixtures; reutiliza motores y patrones de test existentes.
"""

import importlib
from collections import Counter
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import today

from pmo.baseline import build_snapshot, get_effective_baseline, snapshot_hash
from pmo.phi import gather_phi_signals, get_phi_view
from pmo.pmo.doctype.pmo_project_baseline.pmo_project_baseline import establish_baseline

# Reutiliza el calendario de test (fines de semana + festivo 2026-01-06; cubre 2026-01-01..2026-02-28).
from pmo.pmo.tests.test_scheduling import HL, _holiday_list
from pmo.project_control import _schedule_view, get_schedule_html, get_summary_html
from pmo.status_date import build_status_report


# ----------------------------------------------------------------------------------------------------
# Fixture canónico: proyecto real con línea base vigente (effective=hoy) y plan == línea base (sin slip).
# Todas las fechas de tarea son de enero 2026 (muy anteriores a hoy) → al corte=hoy, TODO está "vencido
# al corte" salvo lo Completado. Esto hace los indicadores deterministas sin depender del día exacto.
# ----------------------------------------------------------------------------------------------------
def _proj(name):
	pid = frappe.db.exists("Project", {"project_name": name})
	if pid:
		return pid
	return (
		frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": name,
				"holiday_list": HL,
				"status": "Open",
				"expected_start_date": "2026-01-01",
				"expected_end_date": "2026-01-30",
			}
		)
		.insert(ignore_permissions=True, ignore_mandatory=True)
		.name
	)


def _task(project, subject, start, end, expected_time=10, status="Open", completed_on=None):
	tid = frappe.db.exists("Task", {"subject": subject, "project": project})
	if tid:
		return tid
	doc = frappe.get_doc(
		{
			"doctype": "Task",
			"subject": subject,
			"project": project,
			"status": status,
			"is_group": 0,
			"expected_time": expected_time,
			"exp_start_date": start,
			"exp_end_date": end,
		}
	).insert(ignore_permissions=True, ignore_mandatory=True)
	if completed_on:
		frappe.db.set_value("Task", doc.name, "completed_on", completed_on)
	return doc.name


def _canonical(name="Ref Canonical PC", with_baseline=True, committed="2026-01-30"):
	"""Proyecto canónico determinista. Devuelve (project, cutoff). cutoff = hoy (línea base vigente)."""
	frappe.set_user("Administrator")
	p = _proj(name)
	if committed:
		frappe.db.set_value("Project", p, "pmo_committed_end_date", committed)
	# 4 hojas: una Completada (con fecha) + tres pendientes; sin pmo_deadline (sin "excede compromiso").
	_task(p, f"{name}-T1", "2026-01-05", "2026-01-07", status="Completed", completed_on="2026-01-07")
	_task(p, f"{name}-T2", "2026-01-08", "2026-01-12")
	_task(p, f"{name}-T3", "2026-01-13", "2026-01-16")
	_task(p, f"{name}-T4", "2026-01-22", "2026-01-26")
	if with_baseline and not get_effective_baseline(p, as_of=today()):
		establish_baseline(p, reason="Referencia pre-optimización")
	return p, today()


# ----------------------------------------------------------------------------------------------------
# T7 — equivalencia de PHI con `sr` inyectado vs reconstruido (la base de P3). CON y SIN línea base.
# ----------------------------------------------------------------------------------------------------
class TestPhiSrReuseEquivalence(IntegrationTestCase):
	def setUp(self):
		_holiday_list()

	def test_gather_signals_equivalent_with_injected_sr(self):
		p, cutoff = _canonical("Ref PHI BL", with_baseline=True)
		sr = build_status_report(p, cutoff)
		injected = gather_phi_signals(p, cutoff, sr=sr)
		internal = gather_phi_signals(p, cutoff)  # reconstruye sr internamente
		self.assertEqual(injected, internal)

	def test_gather_signals_equivalent_without_baseline(self):
		p, cutoff = _canonical("Ref PHI NoBL", with_baseline=False)
		sr = build_status_report(p, cutoff)
		self.assertEqual(gather_phi_signals(p, cutoff, sr=sr), gather_phi_signals(p, cutoff))

	def test_phi_view_stable_and_scored(self):
		# get_phi_view determinista (mismo resultado dos veces) y con estado de presentación válido.
		p, cutoff = _canonical("Ref PHI View", with_baseline=True)
		r1 = get_phi_view(p, cutoff)
		r2 = get_phi_view(p, cutoff)
		self.assertEqual(r1, r2)
		self.assertIn(r1["display_state"], {"scored", "unavailable", "exempt"})
		# Con datos evaluables (línea base + tareas) el PHI debe quedar puntuado.
		self.assertEqual(r1["display_state"], "scored")
		self.assertIsNotNone(r1["phi"])
		self.assertIn(r1["band"], {"on_track", "at_risk", "deviated"})


# ----------------------------------------------------------------------------------------------------
# T8 — P4 en los endpoints de Resumen y Estado (el chokepoint es build_status_report).
# ----------------------------------------------------------------------------------------------------
class TestEndpointsP4(IntegrationTestCase):
	def setUp(self):
		_holiday_list()

	def test_summary_propagates_permission_error(self):
		# Patch del chokepoint a PermissionError → el endpoint de Resumen la propaga (no la traga).
		with patch("pmo.project_control.build_status_report", side_effect=frappe.PermissionError):
			with self.assertRaises(frappe.PermissionError):
				get_summary_html("PROJ-INEXISTENTE")

	def test_schedule_propagates_permission_error(self):
		# El chokepoint P4 del carril Estado es `_build_status_report` (P3 reutiliza el snapshot vía esa ruta).
		with patch("pmo.project_control._build_status_report", side_effect=frappe.PermissionError):
			with self.assertRaises(frappe.PermissionError):
				get_schedule_html("PROJ-INEXISTENTE")

	def test_real_denial_for_outsider(self):
		# Denegación REAL: un usuario ajeno (no owner/miembro/asignado) no puede leer el Resumen/Estado.
		p, cutoff = _canonical("Ref P4", with_baseline=False)
		email = "pmo_outsider_pc@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Outsider",
					"send_welcome_email": 0,
					"user_type": "System User",
				}
			).insert(ignore_permissions=True)
		try:
			frappe.set_user(email)
			with self.assertRaises(frappe.PermissionError):
				get_summary_html(p, cutoff)
			with self.assertRaises(frappe.PermissionError):
				get_schedule_html(p, cutoff)
		finally:
			frappe.set_user("Administrator")


# ----------------------------------------------------------------------------------------------------
# T9 — resultados de REFERENCIA (indicadores, PHI, cronograma, snapshots) sobre el proyecto canónico.
# ----------------------------------------------------------------------------------------------------
class TestPreOptimizationReference(IntegrationTestCase):
	def setUp(self):
		_holiday_list()

	# --- indicadores (build_status_report) ---
	def test_indicators_reference(self):
		p, cutoff = _canonical("Ref Indicators")
		ind = build_status_report(p, cutoff)["indicators"]
		counts = ind["counts"]
		self.assertEqual(counts["baseline_due_by_cutoff"], 4)  # todas (fin ene ≤ hoy)
		self.assertEqual(counts["completed_by_cutoff"], 1)  # T1
		self.assertEqual(ind["tasks_overdue_at_cutoff"]["count"], 3)  # T2,T3,T4
		self.assertEqual(ind["baseline_end"], "2026-01-26")
		self.assertEqual(ind["forecast_end"], "2026-01-26")
		self.assertEqual(ind["final_date_slip_days"], 0)  # plan == línea base
		self.assertEqual(ind["slip_vs_committed_days"], -4)  # 01-26 → 01-30 (días naturales)
		self.assertEqual(ind["forecast_exceeds_commitment"]["count"], 0)  # sin pmo_deadline
		self.assertEqual(ind["actual_hours_to_date"], 0.0)  # sin Timesheets

	# --- cronograma (_schedule_view) ---
	def test_schedule_view_reference(self):
		p, cutoff = _canonical("Ref Schedule")
		sv = _schedule_view(p, cutoff)
		self.assertTrue(sv["header"]["has_baseline"])
		self.assertEqual(sv["header"]["current_end"], "2026-01-26")
		self.assertEqual(sv["header"]["baseline_end"], "2026-01-26")
		self.assertEqual(sv["header"]["slip_baseline"], 0)
		self.assertEqual(sv["header"]["slip_committed"], -4)
		ex = sv["execution"]
		self.assertEqual(ex["completadas"], 1)
		self.assertEqual(ex["vencidas"], 3)
		self.assertEqual(ex["en_curso"], 0)
		self.assertEqual(ex["pendientes"], 0)
		self.assertEqual(ex["total"], 4)
		self.assertEqual(len(sv["deviations"]), 3)  # T2,T3,T4 vencidas al corte
		self.assertEqual(len(sv["gantt"]["tasks"]), 4)  # sin grupos/añadidas/retiradas

	# --- PHI (get_phi_view) — referencia de banda/estado + equivalencia de reuso de sr ---
	def test_phi_reference(self):
		p, cutoff = _canonical("Ref PHI")
		r = get_phi_view(p, cutoff)
		self.assertEqual(r["display_state"], "scored")
		self.assertIn(r["band"], {"on_track", "at_risk", "deviated"})
		self.assertIsNotNone(r["coverage_level"])
		# Equivalencia a nivel de vista con sr inyectado (ancla directa de P3).
		from pmo.health import compute_phi
		from pmo.phi import decorate_phi
		from pmo.pmo.doctype.pmo_settings.pmo_settings import get_phi_weights

		company = frappe.db.get_value("Project", p, "company")
		sr = build_status_report(p, cutoff)
		recomputed = decorate_phi(
			compute_phi(gather_phi_signals(p, cutoff, sr=sr), weights=get_phi_weights(company))
		)
		self.assertEqual(r, recomputed)

	# --- snapshots (build_snapshot) — determinismo y estructura; hash estable ---
	def test_snapshot_reference(self):
		p, _ = _canonical("Ref Snapshot")
		s1 = build_snapshot(p)
		s2 = build_snapshot(p)
		self.assertEqual(len(s1["tasks"]), 4)
		self.assertEqual(snapshot_hash(s1), snapshot_hash(s2))  # determinista
		self.assertEqual(s1, s2)  # reusar un snapshot ≡ construirlo dos veces (lo que hará P3)

	# --- endpoints renderizan (smoke) con los valores de referencia presentes ---
	def test_endpoints_render_smoke(self):
		p, cutoff = _canonical("Ref Render")
		html_sum = get_summary_html(p, cutoff)
		html_sch = get_schedule_html(p, cutoff)
		self.assertTrue(html_sum and "Ref Render" in html_sum)
		self.assertTrue(html_sch and "Ref Render" in html_sch)


def _count_calls(fn, targets):
	"""Cuenta invocaciones de cada (módulo, nombre) envolviéndolas (llama al original). Devuelve Counter."""
	c = Counter()
	saved = []
	for mod, name in targets:
		m = importlib.import_module(mod)
		orig = getattr(m, name)
		saved.append((m, name, orig))

		def mk(orig, key):
			def w(*a, **k):
				c[key] += 1
				return orig(*a, **k)

			return w

		setattr(m, name, mk(orig, f"{mod}.{name}"))
	try:
		fn()
	finally:
		for m, name, orig in saved:
			setattr(m, name, orig)
	return c


# ----------------------------------------------------------------------------------------------------
# T10 (P3) — dedup por PETICIÓN: build_status_report / build_snapshot se invocan una sola vez.
# (Bloque de la optimización P3.)
# ----------------------------------------------------------------------------------------------------
class TestRequestLevelDedup(IntegrationTestCase):
	def setUp(self):
		_holiday_list()

	def test_summary_builds_status_report_and_snapshot_once(self):
		p, cutoff = _canonical("Ref Dedup Sum")
		c = _count_calls(
			lambda: get_summary_html(p, cutoff),
			[
				("pmo.project_control", "build_status_report"),
				("pmo.status_date", "build_snapshot"),
			],
		)
		# build_status_report una sola vez (reutilizado por el builder y por PHI vía sr).
		self.assertEqual(c["pmo.project_control.build_status_report"], 1)
		# build_snapshot una sola vez en toda la petición de Resumen (dentro de ese build_status_report).
		self.assertEqual(c["pmo.status_date.build_snapshot"], 1)

	def test_schedule_builds_snapshot_once(self):
		p, cutoff = _canonical("Ref Dedup Sch")
		c = _count_calls(
			lambda: get_schedule_html(p, cutoff),
			[("pmo.status_date", "build_snapshot")],
		)
		# build_snapshot una sola vez en Estado (construido tras P4 y reutilizado por el status report).
		self.assertEqual(c["pmo.status_date.build_snapshot"], 1)
