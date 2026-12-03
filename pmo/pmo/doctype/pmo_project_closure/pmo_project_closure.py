# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""PMO Project Closure (ADR-0014 D4/D11) — cierre formal del Project.

Submittable + track_changes. Al emitir se **congela** evidencia canonica con hash (patron Baseline):

- Evidencia NO economica (cronograma/esfuerzo/cambios) → se **compone desde `build_project_control`**
  (cutoff=closure_date), no se recalcula (ADR-0014 D4). Se guarda en `snapshot` (permlevel 0, legible con
  READ del Project).
- Evidencia economica → se congela por la **frontera canonica** `get_authorized_economics` + totales nativos.
  Se guarda en `economics_snapshot` con **permlevel 1**: solo la leen los roles economicos (PMO Manager/
  Executive Access/System Manager) que ya pasan el gate `can_see_project_economics`. Un `Projects User` con
  READ del Project NO puede leerla. No se debilita P4 ni se crea una segunda politica economica.

Semantica temporal (ADR-0014 D4): cronograma/esfuerzo son **al corte `closure_date`** (build_status_report);
la economia nativa NO tiene snapshot historico, por lo que se congela como **`current_at_issuance`** (estado
al momento de emitir), nunca etiquetada como historica a `closure_date`.

El Print Format se reconstruye SOLO desde estos snapshots congelados, nunca desde datos vivos. Autosuficiente
(sin Risk); no toca PHI.
"""

import frappe
from frappe.model.document import Document
from frappe.utils import flt, getdate, now_datetime, today

from pmo.baseline import canonical_json, snapshot_hash
from pmo.governance import count_open_change_requests, derive_lifecycle_state
from pmo.project_control import (
	SECTION_EXECUTIVE,
	SECTION_PROJECT,
	SECTION_SCOPE_CHANGES,
	build_project_control,
)
from pmo.project_economics import (
	can_see_project_economics,
	get_authorized_economics,
	get_native_real_cost,
)

CLOSURE_SNAPSHOT_SCHEMA_VERSION = 1
_TERMINAL_STATUSES = ("Completed", "Cancelled")

# Checklist de cierre (checks de confirmación; todos requeridos para emitir). Mapeo estable
# campo del DocType -> clave del snapshot congelado (la evidencia queda cubierta por snapshot_hash).
CLOSURE_CHECKLIST_SNAPSHOT_KEYS = (
	("chk_pending_items", "pending_items_resolved_or_transferred"),
	("chk_ops_handover", "operations_support_handover_completed"),
	("chk_contractual_legal", "contractual_legal_obligations_reviewed"),
	("chk_admin_financial", "administrative_financial_close_reviewed"),
	("chk_documentation", "project_documentation_completed"),
	("chk_communicated", "closure_communicated_to_stakeholders"),
	("chk_resources_released", "resources_released_reassigned"),
)
CLOSURE_CHECKLIST_FIELDS = tuple(field for field, _key in CLOSURE_CHECKLIST_SNAPSHOT_KEYS)

_NATIVE_COST_FIELDS = (
	"total_sales_amount",
	"total_billed_amount",
	"total_costing_amount",
	"total_purchase_cost",
	"gross_margin",
	"per_gross_margin",
)


def build_closure_snapshot(
	project: str, closing_date: str, checklist: dict | None = None, captured: dict | None = None
) -> dict:
	"""Evidencia NO economica al corte `closure_date`, **compuesta desde build_project_control** (D4).

	`checklist` = confirmaciones de cierre (7 booleanos con claves estables) tomadas del Closure al emitir.
	`captured` = evidencia humana capturada del propio documento (aceptación, resultado final, pendientes,
	observaciones y metadata de emisión). Ambas quedan **dentro del snapshot canonico** y por tanto cubiertas
	por `snapshot_hash` (evidencia congelada, ADR-0014 D4/D11). No es una segunda captura: son los mismos
	campos del documento tomados en `before_submit`. El Print Format se reconstruye SOLO desde aquí."""
	pc = build_project_control(
		project,
		cutoff=closing_date,
		audience="internal",
		sections=[SECTION_PROJECT, SECTION_EXECUTIVE, SECTION_SCOPE_CHANGES],
	)
	proj = pc.get("project") or {}
	kpis = (pc.get("executive") or {}).get("kpis") or {}
	crs = (pc.get("scope_changes") or {}).get("change_requests") or []
	return {
		"snapshot_schema_version": CLOSURE_SNAPSHOT_SCHEMA_VERSION,
		"closing_date": str(closing_date),
		"lifecycle_state_at_closure": derive_lifecycle_state(project),
		"captured": captured or {},
		"closure_checklist": checklist or {},
		"schedule": {
			"as_of": "closure_date",
			"baseline_end": proj.get("baseline_end"),
			"committed_end": proj.get("committed_end"),
			"forecast_end": proj.get("forecast_end"),
			"actual_end": proj.get("actual_end"),
			"end_basis": proj.get("end_basis"),
			"slip_vs_baseline_days": kpis.get("slip_baseline_days"),
			"slip_vs_committed_days": kpis.get("slip_committed_days"),
			"overdue_at_cutoff": kpis.get("overdue_tasks"),
		},
		"effort": {
			"as_of": "closure_date",
			"planned_hours": kpis.get("planned_hours"),
			"actual_hours": kpis.get("actual_hours"),
			"percent_complete": kpis.get("percent_complete"),
		},
		"changes": {"total": len(crs)},
	}


def build_closure_economics(project: str, user: str | None = None) -> dict:
	"""Evidencia economica congelada por la frontera canonica. Semantica `current_at_issuance` (los totales
	nativos no tienen snapshot historico; no se inventa historico a closure_date). Se persiste en un campo
	con permlevel 1 (gate economico).

	Respeta la frontera de `pmo/project_economics`: el gate `can_see_project_economics` se aplica ANTES de
	cargar cualquier dato economico (get_authorized_economics presupone al caller ya gateado). Si el emisor
	NO pasa el gate, NO se cargan cifras: se congela un marcador `captured=False` (sin segunda politica ni
	excepcion silenciosa). Para congelar evidencia economica completa, el Closure debe emitirlo un usuario con
	rol economico + READ del Project."""
	if not can_see_project_economics(project, user):
		return {
			"snapshot_schema_version": CLOSURE_SNAPSHOT_SCHEMA_VERSION,
			"as_of": "current_at_issuance",
			"captured": False,
			"reason": "economic_gate_not_passed",
		}
	econ = get_authorized_economics(project)
	edata = econ.get("data") or {}
	native = frappe.db.get_value("Project", project, _NATIVE_COST_FIELDS, as_dict=True) or frappe._dict()
	return {
		"snapshot_schema_version": CLOSURE_SNAPSHOT_SCHEMA_VERSION,
		"as_of": "current_at_issuance",
		"captured": True,
		"authorized_available": econ.get("available"),
		"authorized_reason": econ.get("reason"),
		"authorized_revenue": edata.get("authorized_revenue"),
		"authorized_cost": edata.get("authorized_cost"),
		"authorized_margin": edata.get("authorized_margin"),
		"currency": edata.get("currency"),
		"total_sales_amount": flt(native.get("total_sales_amount")),
		"total_billed_amount": flt(native.get("total_billed_amount")),
		"comparable_cost": get_native_real_cost(project)["comparable_cost"],
		"gross_margin": flt(native.get("gross_margin")),
		"per_gross_margin": flt(native.get("per_gross_margin")),
	}


class PMOProjectClosure(Document):
	def validate(self):
		# Un solo Closure emitido por Project (las enmiendas reemplazan; el anterior queda cancelado).
		if not self.amended_from:
			existing = frappe.db.exists(
				"PMO Project Closure",
				{"project": self.project, "docstatus": 1, "name": ["!=", self.name or ""]},
			)
			if existing:
				frappe.throw(frappe._("This Project already has an issued Closure ({0}).").format(existing))
		self._validate_dates()

	def _validate_dates(self):
		"""Integridad temporal: la fecha de cierre no puede ser futura; la aceptación no puede ser posterior
		a la fecha de cierre."""
		if self.closure_date and getdate(self.closure_date) > getdate(today()):
			frappe.throw(frappe._("Closure date cannot be in the future."))
		if self.accepted_on and self.closure_date and getdate(self.accepted_on) > getdate(self.closure_date):
			frappe.throw(frappe._("Accepted on cannot be later than the Closure date."))

	def before_submit(self):
		# Guard de cierre (ADR-0014 D4): solo se emite Closure para un Project terminal (Completed/Cancelled).
		status = frappe.db.get_value("Project", self.project, "status")
		if status not in _TERMINAL_STATUSES:
			frappe.throw(
				frappe._(
					"Closure can only be issued for a terminal Project (Completed or Cancelled). "
					"Current status: {0}."
				).format(status or "—")
			)

		# Aceptación formal: un Project Completed exige aceptación explícita antes de cerrar.
		if status == "Completed" and not (self.accepted_by and self.accepted_on):
			frappe.throw(
				frappe._(
					"A Completed Project requires the formal acceptance (Accepted by and Accepted on) before closing."
				)
			)

		# Closure Checklist: todas las confirmaciones de cierre deben estar marcadas.
		if any(not self.get(fn) for fn in CLOSURE_CHECKLIST_FIELDS):
			frappe.throw(frappe._("Confirm all Closure Checklist items before issuing the Closure."))

		# Guard automático de Change Requests abiertos (fuente única de Governance; excluye cancelados).
		open_crs = count_open_change_requests(self.project)
		if open_crs:
			frappe.throw(
				frappe._(
					"Cannot close: the Project has {0} open Change Request(s). Resolve or close them (Rejected/Closed) before closing the Project."
				).format(open_crs)
			)

		# Metadata de emisión ANTES de construir el snapshot, para que quede DENTRO de él (y del hash).
		self.issued_by = frappe.session.user
		self.issued_at = now_datetime()

		closing_date = str(self.closure_date) if self.closure_date else today()
		# Confirmaciones del checklist tomadas del documento → congeladas en el snapshot (cubiertas por el hash).
		checklist = {key: bool(self.get(field)) for field, key in CLOSURE_CHECKLIST_SNAPSHOT_KEYS}
		# Evidencia humana capturada del propio documento → congelada en el snapshot (cubierta por el hash).
		captured = {
			"accepted_by": self.accepted_by,
			"accepted_on": str(self.accepted_on) if self.accepted_on else None,
			"final_result": self.final_result,
			"pending_items_transferred": self.pending_items_transferred,
			"closure_observations": self.closure_observations,
			"issued_by": self.issued_by,
			"issued_at": str(self.issued_at),
		}
		# Evidencia NO economica (compuesta desde build_project_control), permlevel 0.
		snap = build_closure_snapshot(self.project, closing_date, checklist, captured)
		self.snapshot_schema_version = snap["snapshot_schema_version"]
		self.snapshot_hash = snapshot_hash(snap)
		self.snapshot = canonical_json(snap)
		# Evidencia economica congelada, permlevel 1 (aislada del READ no economico). El gate economico se
		# aplica ANTES de cargar economia: un emisor sin rol economico congela `captured=False` (sin cifras).
		eco = build_closure_economics(self.project, frappe.session.user)
		self.economics_snapshot = canonical_json(eco)
		self.economics_snapshot_hash = snapshot_hash(eco)


# --- Advertencias NO bloqueantes previas a emitir el Acta (patrón `get_baseline_preflight`, ADR-0014) -----
# Reutiliza señales ya existentes (tareas no terminales + `pmo.risk_signals`) para avisar —sin bloquear ni
# duplicar la validación nativa de ERPNext que ya impide completar un Project con tareas abiertas— antes de
# emitir el Closure. Misma forma de retorno que `get_baseline_preflight`: {"warnings": [{code, count}]}, nunca
# "blocking". El cliente (pmo_project_closure.js) compone las etiquetas traducibles y las muestra en el form.
_NONTERMINAL_TASK_STATUSES = ("Completed", "Cancelled", "Template")


@frappe.whitelist()
def get_closure_preflight(project: str) -> dict:
	"""Advertencias informativas (no bloqueantes) para la emisión del Acta de Cierre. P4: exige READ del
	Project. No introduce bloqueos ni recalcula nada nativo: solo compone conteos ya derivados."""
	frappe.has_permission("Project", ptype="read", doc=project, throw=True)
	from pmo.risk_signals import compute_risk_signals

	warnings = []
	nonterminal = frappe.db.count(
		"Task", {"project": project, "status": ["not in", _NONTERMINAL_TASK_STATUSES]}
	)
	if nonterminal:
		warnings.append({"code": "nonterminal_tasks", "count": nonterminal})
	rs = compute_risk_signals(project)
	if rs.get("pending_evaluation"):
		warnings.append({"code": "risks_pending_evaluation", "count": rs["pending_evaluation"]})
	if rs.get("no_owner"):
		warnings.append({"code": "risks_no_owner", "count": rs["no_owner"]})
	if rs.get("no_response"):
		warnings.append({"code": "risks_no_response", "count": rs["no_response"]})
	return {"warnings": warnings}
