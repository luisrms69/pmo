# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""Tests de REFERENCIA / EQUIVALENCIA del calendario laboral y el CPM (ADR-0017) — pre-optimización P1.

P1 sustituirá las consultas por-día de `is_holiday` (una por fecha) por una CARGA ÚNICA del calendario en
un `set` en memoria, consultado en Python. Estos tests CONGELAN el comportamiento observable de las
primitivas de calendario (`working_days`, `add_working_days`) y de los motores (`analyze_schedule_*`)
ANTES de ese cambio, de modo que cualquier divergencia introducida por la optimización falle aquí.

Cubre (de la matriz de cobertura):
- T1: golden de `working_days`/`add_working_days` CON calendario (fines de semana + festivo intermedio).
- T2: span largo multi-mes contra un oráculo independiente (el caso real de producción).
- T3 (alta): festivo de medio día (`is_half_day=1`) NO cuenta como no-laborable (preserva el filtro).
- T4: golden completo (ES/EF/LS/LF/holgura/ruta) de una red fija — ancla de los tres `analyze_*`.
- Aislamiento del calendario entre LISTAS, entre COMPAÑÍAS y entre PETICIONES (sin contaminación).
- Vigencia: una modificación del calendario se refleja en el siguiente cálculo (dentro de la misma request).

NO modifica código operativo; NO exporta fixtures; reutiliza los helpers de `test_scheduling`.
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate

# Reutiliza el calendario de test existente (HL de enero 2026: fines de semana + festivo 2026-01-06;
# cubre 2026-01-01..2026-02-28). `_holiday_list` ya es idempotente (guard por exists).
from pmo.pmo.tests.test_scheduling import HL, _holiday_list
from pmo.scheduling import (
	SEV_BAD,
	SEV_OK,
	add_working_days,
	analyze_critical_path,
	analyze_schedule_integrity,
	analyze_schedule_slack,
	resolve_holiday_list,
	working_days,
)


# Constructores IDEMPOTENTES locales (get-or-create): a diferencia de los de test_scheduling, no colisionan
# al reutilizar nombres entre métodos ni al re-ejecutar el módulo (fixtures deterministas y re-runnables).
def _project(name, holiday_list=HL, expected_end_date=None):
	pid = frappe.db.exists("Project", {"project_name": name})
	if pid:
		return pid
	return (
		frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": name,
				"holiday_list": holiday_list,
				"expected_start_date": "2026-01-01",
				"expected_end_date": expected_end_date,
			}
		)
		.insert(ignore_permissions=True, ignore_mandatory=True)
		.name
	)


def _task(
	project,
	subject,
	start=None,
	end=None,
	deps=None,
	is_group=0,
	is_milestone=0,
	status="Open",
	deadline=None,
):
	tid = frappe.db.exists("Task", {"subject": subject, "project": project})
	if tid:
		return tid
	return (
		frappe.get_doc(
			{
				"doctype": "Task",
				"subject": subject,
				"project": project,
				"status": status,
				"is_group": is_group,
				"is_milestone": is_milestone,
				"exp_start_date": start,
				"exp_end_date": end,
				"pmo_deadline": deadline,
				"depends_on": [{"task": d} for d in (deps or [])],
			}
		)
		.insert(ignore_permissions=True, ignore_mandatory=True)
		.name
	)


# Festivos del HL base (enero 2026), como set de referencia para las aserciones golden.
_JAN_HOLIDAYS = {
	getdate(d)
	for d in (
		"2026-01-03",
		"2026-01-04",
		"2026-01-06",  # festivo intermedio (martes)
		"2026-01-10",
		"2026-01-11",
		"2026-01-17",
		"2026-01-18",
		"2026-01-24",
		"2026-01-25",
		"2026-01-31",
		"2026-02-01",
	)
}


def _oracle_working_days(start, end, holidays: set) -> int:
	"""Conteo INDEPENDIENTE de días hábiles inclusivos (oráculo para equivalencia: no usa is_holiday)."""
	s, e = getdate(start), getdate(end)
	if e < s:
		return 0
	n, d = 0, s
	while d <= e:
		if d not in holidays:
			n += 1
		d = add_days(d, 1)
	return n


def _oracle_add_working(start, k: int, holidays: set):
	"""N-ésimo día hábil hacia adelante (oráculo independiente para `add_working_days`, k>=0)."""
	d = getdate(start)
	if k == 0:
		return d
	rem = k
	while rem > 0:
		d = add_days(d, 1)
		if d not in holidays:
			rem -= 1
	return d


# ----------------------------------------------------------------------------------------------------
# T1 — primitivas de calendario CON días hábiles (golden hecho a mano sobre el HL base).
# ----------------------------------------------------------------------------------------------------
class TestWorkingDaysCalendarGolden(IntegrationTestCase):
	def setUp(self):
		_holiday_list()

	def test_working_days_skips_midweek_holiday(self):
		# 05(lun) 06(festivo) 07 08 09 → 4 hábiles (01-06 excluido).
		self.assertEqual(working_days("2026-01-05", "2026-01-09", HL), 4)

	def test_working_days_skips_weekend_and_holiday(self):
		# 02(vie) [03,04 fin de semana] 05 [06 festivo] 07 08 09 → 02,05,07,08,09 = 5.
		self.assertEqual(working_days("2026-01-02", "2026-01-09", HL), 5)

	def test_working_days_single_working_day(self):
		self.assertEqual(working_days("2026-01-05", "2026-01-05", HL), 1)

	def test_working_days_all_holiday_span_is_zero(self):
		# 03(sáb) 04(dom): ambos festivos → 0 hábiles.
		self.assertEqual(working_days("2026-01-03", "2026-01-04", HL), 0)

	def test_add_working_days_forward_skips_holiday(self):
		# +3 hábiles desde 05(lun): 05→07(1)→08(2)→09(3) (salta 06).
		self.assertEqual(str(add_working_days("2026-01-05", 3, HL)), "2026-01-09")

	def test_add_working_days_forward_skips_weekend(self):
		# +2 hábiles desde 08(jue): 08→09(1)→12(2) (salta 10,11 fin de semana).
		self.assertEqual(str(add_working_days("2026-01-08", 2, HL)), "2026-01-12")

	def test_add_working_days_zero_is_same_day(self):
		self.assertEqual(str(add_working_days("2026-01-08", 0, HL)), "2026-01-08")

	def test_add_working_days_backward(self):
		# -3 hábiles desde 09(vie): 09→08(1)→07(2)→05(3) (salta 06).
		self.assertEqual(str(add_working_days("2026-01-09", -3, HL)), "2026-01-05")

	def test_primitives_match_oracle_over_january(self):
		# Equivalencia contra oráculo independiente para todo enero (ancla directa de lo que P1 reescribe).
		self.assertEqual(
			working_days("2026-01-01", "2026-01-31", HL),
			_oracle_working_days("2026-01-01", "2026-01-31", _JAN_HOLIDAYS),
		)
		self.assertEqual(
			str(add_working_days("2026-01-01", 10, HL)),
			str(_oracle_add_working("2026-01-01", 10, _JAN_HOLIDAYS)),
		)


# ----------------------------------------------------------------------------------------------------
# T2 — span largo multi-mes contra oráculo independiente (el caso real de producción donde muerde P1).
# ----------------------------------------------------------------------------------------------------
_WIDE_HL = "PMO-SCHED-HL-WIDE"
_WIDE_NAMED = ("2026-01-06", "2026-03-20", "2026-05-01")


def _wide_holiday_list():
	"""Calendario amplio ene-jun 2026: fines de semana + algunos festivos nombrados. Devuelve (nombre, set)."""
	holidays: set = set()
	d, end = getdate("2026-01-01"), getdate("2026-06-30")
	while d <= end:
		if d.weekday() >= 5:  # sábado/domingo
			holidays.add(d)
		d = add_days(d, 1)
	for nd in _WIDE_NAMED:
		holidays.add(getdate(nd))
	if not frappe.db.exists("Holiday List", _WIDE_HL):
		frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": _WIDE_HL,
				"from_date": "2026-01-01",
				"to_date": "2026-06-30",
				"holidays": [{"holiday_date": str(h), "description": "f"} for h in sorted(holidays)],
			}
		).insert(ignore_permissions=True)
	return _WIDE_HL, holidays


class TestLongSpanEquivalence(IntegrationTestCase):
	def test_working_days_long_span_matches_oracle(self):
		_, hs = _wide_holiday_list()
		# ~3 meses (producción real): ene 5 → abr 10.
		self.assertEqual(
			working_days("2026-01-05", "2026-04-10", _WIDE_HL),
			_oracle_working_days("2026-01-05", "2026-04-10", hs),
		)

	def test_add_working_days_long_range_matches_oracle(self):
		_, hs = _wide_holiday_list()
		for k in (20, 45, 60):
			self.assertEqual(
				str(add_working_days("2026-01-05", k, _WIDE_HL)),
				str(_oracle_add_working("2026-01-05", k, hs)),
			)

	def test_slack_long_chain_finish_matches_oracle(self):
		# Cadena larga con calendario amplio: el fin de red = EF de la última, coherente con el oráculo.
		_, hs = _wide_holiday_list()
		p = _project("Wide Chain", holiday_list=_WIDE_HL, expected_end_date="2026-06-30")
		a = _task(p, "A", "2026-01-05", "2026-02-05")
		b = _task(p, "B", "2026-02-10", "2026-03-10", deps=[a])
		_task(p, "C", "2026-03-12", "2026-04-10", deps=[b])
		res = analyze_schedule_slack(p)
		self.assertTrue(res["evaluable"])
		# project_finish es determinista y cae en día hábil (nunca fin de semana/festivo del oráculo).
		self.assertNotIn(getdate(res["project_finish"]), hs)
		# Toda la cadena lineal es crítica (holgura 0) con calendario amplio.
		self.assertEqual(res["summary"]["critical_count"], 3)
		self.assertEqual(res["summary"]["min_total_slack"], 0)


# ----------------------------------------------------------------------------------------------------
# T3 (ALTA) — festivo de medio día NO es no-laborable (preserva el filtro is_half_day=0).
# ----------------------------------------------------------------------------------------------------
_HALF_HL = "PMO-SCHED-HL-HALFDAY"


def _halfday_holiday_list():
	"""Calendario con 2026-01-07 marcado como MEDIO día (is_half_day=1) y 01-06 festivo completo."""
	if not frappe.db.exists("Holiday List", _HALF_HL):
		frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": _HALF_HL,
				"from_date": "2026-01-01",
				"to_date": "2026-01-31",
				"holidays": [
					{"holiday_date": "2026-01-06", "description": "Festivo completo", "is_half_day": 0},
					{"holiday_date": "2026-01-07", "description": "Medio día", "is_half_day": 1},
				],
			}
		).insert(ignore_permissions=True)
	return _HALF_HL


class TestHalfDayHoliday(IntegrationTestCase):
	def setUp(self):
		_halfday_holiday_list()

	def test_half_day_counts_as_working(self):
		# 05 06(festivo completo) 07(medio día = hábil) 08 → 05,07,08 = 3 hábiles (NO se descuenta 01-07).
		self.assertEqual(working_days("2026-01-05", "2026-01-08", _HALF_HL), 3)

	def test_half_day_not_flagged_non_working(self):
		# Un fin de tarea en 2026-01-07 (medio día) NO debe marcarse como día no laborable.
		p = _project("Half NWD", holiday_list=_HALF_HL)
		_task(p, "T", "2026-01-05", "2026-01-07")
		diag = analyze_schedule_integrity(p)["diagnostics"]
		ends = [r for r in diag["non_working_day"] if r["date"] and str(r["date"]) == "2026-01-07"]
		self.assertEqual(ends, [])

	def test_add_working_days_treats_half_day_as_working(self):
		# +1 hábil desde 06(festivo completo)→ 07 (medio día, hábil). Confirma el filtro is_half_day=0.
		self.assertEqual(str(add_working_days("2026-01-06", 1, _HALF_HL)), "2026-01-07")


# ----------------------------------------------------------------------------------------------------
# T4 — golden COMPLETO de una red fija (diamante): ES/EF/LS/LF/holgura/ruta crítica + integridad.
# Valores verificados a mano sobre el HL base (días hábiles, salta 03/04/06).
# ----------------------------------------------------------------------------------------------------
class TestFixedNetworkGolden(IntegrationTestCase):
	def setUp(self):
		_holiday_list()

	def _build(self, name):
		# Diamante A→{B,C}→D (idéntico a los fixtures de test_scheduling, pero congelando TODA la geometría).
		# Nombre único por método (el helper `_project` no es idempotente): evita colisión de project_name.
		p = _project(name)
		a = _task(p, "A", "2026-01-01", "2026-01-01")
		b = _task(p, "B", "2026-01-02", "2026-01-08", deps=[a])
		c = _task(p, "C", "2026-01-02", "2026-01-02", deps=[a])
		d = _task(p, "D", "2026-01-09", "2026-01-09", deps=[b, c])
		return p, {a: "A", b: "B", c: "C", d: "D"}

	def test_slack_full_geometry_golden(self):
		p, names = self._build("Golden Diamond Slack")
		res = analyze_schedule_slack(p)
		self.assertTrue(res["evaluable"])
		self.assertEqual(res["project_finish"], "2026-01-09")
		by = {names[n["task"]]: n for n in res["nodes"]}
		# Geometría CPM congelada (días hábiles) — ancla exacta para P1.
		expected = {
			"A": ("2026-01-01", "2026-01-01", "2026-01-01", "2026-01-01", 0, 0, True),
			"B": ("2026-01-02", "2026-01-08", "2026-01-02", "2026-01-08", 0, 0, True),
			"C": ("2026-01-02", "2026-01-02", "2026-01-08", "2026-01-08", 3, 3, False),
			"D": ("2026-01-09", "2026-01-09", "2026-01-09", "2026-01-09", 0, 0, True),
		}
		for k, (es, ef, ls, lf, ts, fs, crit) in expected.items():
			self.assertEqual(by[k]["es"], es, f"{k}.es")
			self.assertEqual(by[k]["ef"], ef, f"{k}.ef")
			self.assertEqual(by[k]["ls"], ls, f"{k}.ls")
			self.assertEqual(by[k]["lf"], lf, f"{k}.lf")
			self.assertEqual(by[k]["total_slack"], ts, f"{k}.total_slack")
			self.assertEqual(by[k]["free_slack"], fs, f"{k}.free_slack")
			self.assertEqual(by[k]["is_critical"], crit, f"{k}.is_critical")
		self.assertEqual(res["summary"]["critical_count"], 3)
		self.assertEqual(res["summary"]["min_total_slack"], 0)

	def test_critical_path_golden(self):
		p, names = self._build("Golden Diamond CP")
		res = analyze_critical_path(p)
		self.assertTrue(res["evaluable"])
		self.assertEqual(res["summary"]["branch_count"], 1)
		self.assertFalse(res["summary"]["multi_branch"])
		self.assertEqual(res["summary"]["start"], "2026-01-01")
		self.assertEqual(res["summary"]["end"], "2026-01-09")
		self.assertEqual(res["summary"]["duration_working_days"], 6)  # 01,02,05,07,08,09
		seq = [names[s["task"]] for s in res["branches"][0]["sequence"]]
		self.assertEqual(seq, ["A", "B", "D"])  # C (no crítica) excluida

	def test_integrity_summary_golden(self):
		# Red coherente → todas las severidades ok y sin problemas (ancla del diagnóstico de integridad).
		p, _ = self._build("Golden Diamond Integ")
		summ = analyze_schedule_integrity(p)["summary"]
		self.assertEqual(summ["total"], 0)
		self.assertEqual(set(summ["sev"].values()), {SEV_OK})
		self.assertFalse(summ["sin_calendario"])


# ----------------------------------------------------------------------------------------------------
# T5 / T6 (P2) — `analyze_critical_path` reutiliza el `slack` ya calculado: resultado IDÉNTICO y SIN
# recomputar el CPM. (Bloque de la optimización P2.)
# ----------------------------------------------------------------------------------------------------
class TestCriticalPathSlackReuse(IntegrationTestCase):
	def setUp(self):
		_holiday_list()

	def _build(self, name):
		p = _project(name)
		a = _task(p, "A", "2026-01-01", "2026-01-01")
		b = _task(p, "B", "2026-01-02", "2026-01-08", deps=[a])
		c = _task(p, "C", "2026-01-02", "2026-01-02", deps=[a])
		_task(p, "D", "2026-01-09", "2026-01-09", deps=[b, c])
		return p

	def test_injected_slack_equals_recomputed(self):  # T5
		p = self._build("CP Reuse Eq")
		slack = analyze_schedule_slack(p)
		self.assertEqual(analyze_critical_path(p, slack=slack), analyze_critical_path(p))

	def test_injected_slack_skips_recompute(self):  # T6
		p = self._build("CP Reuse NoRecompute")
		slack = analyze_schedule_slack(p)
		with patch("pmo.scheduling.analyze_schedule_slack") as m:
			analyze_critical_path(p, slack=slack)
			m.assert_not_called()  # con slack inyectado NO se recalcula el CPM
		with patch("pmo.scheduling.analyze_schedule_slack", return_value=slack) as m2:
			analyze_critical_path(p)  # sin slack → sí lo calcula una vez
			m2.assert_called_once()


# ----------------------------------------------------------------------------------------------------
# Aislamiento del calendario — entre LISTAS, COMPAÑÍAS y PETICIONES (guard de un futuro cache de P1).
# ----------------------------------------------------------------------------------------------------
_ISO_A = "PMO-SCHED-HL-ISO-A"
_ISO_B = "PMO-SCHED-HL-ISO-B"


def _iso_lists():
	# A marca 2026-01-07 como festivo; B no. Mismas demás fechas (sin fines de semana para aislar la señal).
	if not frappe.db.exists("Holiday List", _ISO_A):
		frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": _ISO_A,
				"from_date": "2026-01-01",
				"to_date": "2026-01-31",
				"holidays": [{"holiday_date": "2026-01-07", "description": "Festivo A"}],
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Holiday List", _ISO_B):
		frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": _ISO_B,
				"from_date": "2026-01-01",
				"to_date": "2026-01-31",
				"holidays": [],
			}
		).insert(ignore_permissions=True)
	return _ISO_A, _ISO_B


class TestCalendarIsolation(IntegrationTestCase):
	def setUp(self):
		_iso_lists()

	def test_isolation_between_lists(self):
		# La MISMA ventana da resultados distintos según la lista: A descuenta 01-07, B no (sin contaminación).
		self.assertEqual(working_days("2026-01-05", "2026-01-09", _ISO_A), 4)  # excluye 01-07
		self.assertEqual(working_days("2026-01-05", "2026-01-09", _ISO_B), 5)  # no excluye nada

	def test_isolation_between_lists_interleaved(self):
		# Intercalar llamadas A/B/A/B no mezcla estados (guard de un cache por-lista mal invalidado).
		seq = [
			working_days("2026-01-05", "2026-01-09", _ISO_A),
			working_days("2026-01-05", "2026-01-09", _ISO_B),
			working_days("2026-01-05", "2026-01-09", _ISO_A),
			working_days("2026-01-05", "2026-01-09", _ISO_B),
		]
		self.assertEqual(seq, [4, 5, 4, 5])

	def test_isolation_between_companies(self):
		# Dos proyectos de compañías distintas resuelven CADA UNO su propio calendario (precedencia explícita).
		orig = frappe.db.get_value

		def fake(doctype, name, fieldname=None, **kw):
			if doctype == "Company" and name == "CO-A":
				return _ISO_A
			if doctype == "Company" and name == "CO-B":
				return _ISO_B
			return orig(doctype, name, fieldname, **kw)

		with patch("pmo.scheduling.frappe.db.get_value", side_effect=fake):
			self.assertEqual(
				resolve_holiday_list("PA", meta={"holiday_list": None, "company": "CO-A"}), _ISO_A
			)
			self.assertEqual(
				resolve_holiday_list("PB", meta={"holiday_list": None, "company": "CO-B"}), _ISO_B
			)

	def test_isolation_between_requests_idempotent(self):
		# Reejecutar el análisis (petición repetida) produce EXACTAMENTE el mismo resultado (sin estado colgado).
		p = _project("Iso Req", holiday_list=_ISO_A)
		a = _task(p, "A", "2026-01-05", "2026-01-06")
		_task(p, "B", "2026-01-08", "2026-01-09", deps=[a])
		r1 = analyze_schedule_slack(p)
		r2 = analyze_schedule_slack(p)
		self.assertEqual(r1["nodes"], r2["nodes"])
		self.assertEqual(r1["project_finish"], r2["project_finish"])

	def test_isolation_across_projects_same_request(self):
		# Dos proyectos con listas distintas analizados en la MISMA request no se contaminan entre sí.
		pa = _project("Iso PA", holiday_list=_ISO_A)
		_task(pa, "TA", "2026-01-05", "2026-01-09")
		pb = _project("Iso PB", holiday_list=_ISO_B)
		_task(pb, "TB", "2026-01-05", "2026-01-09")
		# duración hábil de la tarea refleja su propia lista (A excluye 01-07; B no).
		na = analyze_schedule_slack(pa)["nodes"][0]
		nb = analyze_schedule_slack(pb)["nodes"][0]
		self.assertEqual(na["duration"], 4)
		self.assertEqual(nb["duration"], 5)


# ----------------------------------------------------------------------------------------------------
# Vigencia + ALCANCE de la caché del calendario (P1): la caché es POR PETICIÓN (estable dentro de la
# misma petición) y NO persiste entre peticiones (una nueva petición recarga el calendario y refleja los
# cambios). `_reset_holiday_cache` simula el reinicio de `frappe.local` que hace el framework por petición.
# ----------------------------------------------------------------------------------------------------
_MUT_HL = "PMO-SCHED-HL-MUTABLE"


def _reset_holiday_cache():
	# Simula una PETICIÓN nueva: el framework reinicia frappe.local entre peticiones (la caché no persiste).
	frappe.local._pmo_holiday_cache = {}


class TestCalendarCacheScopeAndValidity(IntegrationTestCase):
	def setUp(self):
		_holiday_list()  # garantiza el HL base (usado en el test de no-fuga entre listas)

	def _fresh_list(self):
		# Lista mutable SIN festivos al inicio (el test añade uno a mitad de camino). Reinicia la caché para
		# no heredar un set de otra prueba (frappe.local persiste entre tests dentro del runner).
		_reset_holiday_cache()
		if frappe.db.exists("Holiday List", _MUT_HL):
			frappe.delete_doc("Holiday List", _MUT_HL, force=True, ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": _MUT_HL,
				"from_date": "2026-01-01",
				"to_date": "2026-01-31",
				"holidays": [],
			}
		).insert(ignore_permissions=True)

	def test_cache_is_per_request_and_refreshes_next_request(self):
		self._fresh_list()
		# 05..09 sin festivos → 5 hábiles.
		self.assertEqual(working_days("2026-01-05", "2026-01-09", _MUT_HL), 5)
		# Modificación del calendario: 01-07 pasa a ser festivo.
		hl = frappe.get_doc("Holiday List", _MUT_HL)
		hl.append("holidays", {"holiday_date": "2026-01-07", "description": "Nuevo festivo"})
		hl.save(ignore_permissions=True)
		# MISMA petición: la caché por-petición sigue sirviendo el calendario previo (comportamiento esperado;
		# el calendario no cambia bajo los pies dentro de una misma petición).
		self.assertEqual(working_days("2026-01-05", "2026-01-09", _MUT_HL), 5)
		# NUEVA petición (frappe.local reiniciado): recarga el calendario y refleja el cambio → 4 hábiles.
		_reset_holiday_cache()
		self.assertEqual(working_days("2026-01-05", "2026-01-09", _MUT_HL), 4)

	def test_analyzer_reflects_calendar_change_in_new_request(self):
		self._fresh_list()
		p = _project("Mut Analyzer", holiday_list=_MUT_HL)
		_task(p, "T", "2026-01-05", "2026-01-09")
		self.assertEqual(analyze_schedule_slack(p)["nodes"][0]["duration"], 5)
		hl = frappe.get_doc("Holiday List", _MUT_HL)
		hl.append("holidays", {"holiday_date": "2026-01-07", "description": "Nuevo festivo"})
		hl.save(ignore_permissions=True)
		_reset_holiday_cache()  # nueva petición
		self.assertEqual(analyze_schedule_slack(p)["nodes"][0]["duration"], 4)

	def test_cache_does_not_leak_between_lists(self):
		# Dos calendarios distintos cacheados a la vez no se mezclan (keyed por holiday_list).
		_reset_holiday_cache()
		self._fresh_list()  # _MUT_HL vacío
		self.assertEqual(working_days("2026-01-05", "2026-01-09", _MUT_HL), 5)
		self.assertEqual(working_days("2026-01-05", "2026-01-09", HL), 4)  # HL base descuenta 01-06
		# Reconsultar _MUT_HL no se contamina con el set de HL.
		self.assertEqual(working_days("2026-01-05", "2026-01-09", _MUT_HL), 5)
