# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""PMO Project Baseline (ADR-0004). Baseline de cronograma/plan operacional: submittable, con lineage
lineal (configuration control), aprobacion fijada al Submit y snapshot canonico inmutable construido en
`before_submit`. NO es una PMI Scope Baseline completa (ver ADR-0004 D5/gaps).

Tipos (`baseline_type`, valores canonicos en ingles; el es.po da el display en espanol):
  - **Original**: primera referencia autorizada del Project (unica valida por Project).
  - **Approved Change**: nueva referencia derivada de un `PMO Change Request` aprobado e **implementado**;
    exige la Solicitud de Cambio (mismo Project, estado Implemented, no reutilizada) y fija `baseline_after`
    en ese CR (relacion consistente con el mecanismo existente, sin segunda semantica).
  - **Replan**: nueva referencia por decision de gestion (desviaciones acumuladas), sin Change Request.

`revision` se **autogenera** por Project (`BL-001`, `BL-002`, ...): consecutiva, unica, determinista y
read-only. `supersedes_baseline` de toda baseline posterior a Original se **autodetermina** con la vigente
(cadena lineal). La aprobacion es el Submit (`approved_by`/`approved_at` automaticos).
"""

import json

import frappe
from frappe.model.document import Document
from frappe.query_builder import Order
from frappe.utils import cint, getdate, now_datetime, today

from pmo.baseline import (
	build_snapshot,
	canonical_json,
	get_effective_baseline,
	run_preflight,
	snapshot_hash,
)

ORIGINAL = "Original"
APPROVED_CHANGE = "Approved Change"
REPLAN = "Replan"
# Estado del Workflow del Change Request en el que ya fue aprobado/aplicado y aun necesita su nueva baseline
# para poder cerrarse (valor canonico en ingles; coincide con workflow.json / PMOChangeRequest).
CR_IMPLEMENTED = "Implemented"
# Autoridad para una Replaneacion PMO (sustitucion formal SIN Change Request). Un PM normal (owner del
# Project) NO puede rebaselinar libremente durante la ejecucion: debe usar el mecanismo formal (Approved
# Change, respaldado por un CR Implemented) o poseer este rol PMO. Reutiliza roles existentes (no crea un
# sistema de permisos nuevo). Original y Approved Change siguen gobernados por el owner (P4 existente).
REPLAN_AUTHORITY_ROLES = ("PMO Manager", "System Manager")


class PMOProjectBaseline(Document):
	def before_insert(self):
		# Revision consecutiva autogenerada por Project (independiente de la fecha; read-only en UI).
		if not self.revision:
			self.revision = self._next_revision()

	def validate(self):
		self._autofill_supersedes()
		self._validate_effective_date()
		self._validate_reason()
		self._validate_change_request()
		self._validate_replan_authority()
		self._validate_lineage()

	# --- autoridad de Replaneacion (excepcion PMO sin Change Request) ---------------

	def _validate_replan_authority(self):
		"""Solo un rol PMO autorizado (o System Manager/Administrator) puede crear una baseline `Replan`
		(sustitucion formal SIN Change Request). El owner de un Project (PM normal) no puede rebaselinar
		libremente; ese caso debe ir por Approved Change (CR Implemented). Gobierno, no un permiso nuevo."""
		if self.baseline_type != REPLAN:
			return
		user = frappe.session.user
		if user == "Administrator":
			return
		if not (set(frappe.get_roles(user)) & set(REPLAN_AUTHORITY_ROLES)):
			frappe.throw(
				frappe._(
					"A Replan baseline (PMO exception without a Change Request) requires an authorized PMO role. "
					"A change during execution must go through an approved, implemented Change Request."
				),
				frappe.PermissionError,
			)

	def on_submit(self):
		self._link_change_request_baseline_after()

	# --- revision autogenerada (consecutiva por Project) ---------------------------

	def _next_revision(self) -> str:
		"""`BL-NNN` = max(NNN existente en el Project) + 1. Cuenta todas las baselines del Project para no
		reutilizar numeros; la unicidad la refuerza `_validate_lineage`."""
		revisions = frappe.get_all(
			"PMO Project Baseline", filters={"project": self.project}, pluck="revision"
		)
		maxn = 0
		for r in revisions:
			if r and r.startswith("BL-"):
				try:
					maxn = max(maxn, int(r[3:]))
				except ValueError:
					pass
		return f"BL-{maxn + 1:03d}"

	# --- linea base sustituida autodeterminada -------------------------------------

	def _autofill_supersedes(self):
		"""Toda baseline posterior a Original sustituye la cabeza vigente de la cadena. El sistema ya la
		conoce; no se obliga al usuario a buscarla. Original nunca sustituye."""
		if self.baseline_type == ORIGINAL:
			self.supersedes_baseline = None
		elif not self.supersedes_baseline:
			self.supersedes_baseline = get_effective_baseline(self.project)

	# --- motivo obligatorio para baselines posteriores a Original ------------------

	def _validate_reason(self):
		"""Motivo OBLIGATORIO para toda baseline, incluida la Original: la línea base es un compromiso formal
		y debe registrar evidencia de por qué se estableció. Autoritativo en el servidor; `mandatory_depends_on`
		solo guía la UI. (Cambio aprobado / Replaneación aprobada ya lo exigían; ahora también la Original,
		por consistencia.)"""
		if not (self.reason and self.reason.strip()):
			frappe.throw(frappe._("Provide a Reason (Motivo) for the baseline."))

	# --- vigencia (Opcion B: sin future-effective) ---------------------------------

	def _validate_effective_date(self):
		if self.effective_date and getdate(self.effective_date) > getdate(today()):
			frappe.throw(
				frappe._("Effective Date cannot be in the future (scheduled baselines are not supported).")
			)

	# --- Cambio aprobado: Solicitud de Cambio valida (mismo Project, Implemented, no reutilizada) ---

	def _validate_change_request(self):
		"""Solo Approved Change usa `change_request`. Debe ser del mismo Project, estar Implemented (aprobado
		y aplicado, a la espera de su nueva baseline para cerrar) y no tener ya otra baseline posterior. Para
		los demas tipos se limpia (no hay semantica de CR)."""
		if self.baseline_type != APPROVED_CHANGE:
			self.change_request = None
			return
		if not self.change_request:
			frappe.throw(
				frappe._("Select the approved Change Request that backs this baseline (Approved Change).")
			)
		cr = frappe.db.get_value(
			"PMO Change Request",
			self.change_request,
			["project", "workflow_state", "baseline_after"],
			as_dict=True,
		)
		if not cr:
			frappe.throw(frappe._("The selected Change Request does not exist."))
		if cr.project != self.project:
			frappe.throw(frappe._("The Change Request must belong to the same Project as the baseline."))
		if cr.workflow_state != CR_IMPLEMENTED:
			frappe.throw(
				frappe._(
					"Only an Implemented Change Request can back a new baseline (it must be approved and applied, awaiting its new baseline to close)."
				)
			)
		if cr.baseline_after and cr.baseline_after != self.name:
			frappe.throw(
				frappe._("That Change Request already has an associated later baseline ({0}).").format(
					cr.baseline_after
				)
			)

	# --- invariantes de configuration control (lineage lineal) ---------------------

	def _validate_lineage(self):
		# revision unica por Project
		if frappe.db.exists(
			"PMO Project Baseline",
			{"project": self.project, "revision": self.revision, "name": ["!=", self.name or ""]},
		):
			frappe.throw(
				frappe._("A baseline with revision {0} already exists in this Project.").format(
					frappe.bold(self.revision)
				)
			)

		if self.baseline_type == ORIGINAL:
			if self.supersedes_baseline:
				frappe.throw(frappe._("An Original baseline must not supersede another."))
			# maximo una Original valida (no cancelada) por Project
			if frappe.db.exists(
				"PMO Project Baseline",
				{
					"project": self.project,
					"baseline_type": ORIGINAL,
					"docstatus": ["<", 2],
					"name": ["!=", self.name or ""],
				},
			):
				frappe.throw(frappe._("An Original baseline already exists for this Project."))
			return

		# no-Original -> debe sustituir la cabeza vigente de la cadena (autodeterminada arriba)
		if not self.supersedes_baseline:
			frappe.throw(
				frappe._(
					"A non-Original baseline requires an effective baseline to supersede, but the Project has none. Create and approve an Original baseline first."
				)
			)
		if self.supersedes_baseline == self.name:
			frappe.throw(frappe._("A baseline cannot supersede itself."))

		sup = frappe.db.get_value(
			"PMO Project Baseline",
			self.supersedes_baseline,
			["project", "docstatus", "effective_date"],
			as_dict=True,
		)
		if not sup:
			frappe.throw(frappe._("The superseded baseline does not exist."))
		if sup.project != self.project:
			frappe.throw(frappe._("Only a baseline from the same Project can be superseded."))
		if sup.docstatus != 1:
			frappe.throw(frappe._("Only a Submitted, non-Cancelled baseline can be superseded."))

		# monotonia de vigencia en la cadena: la sucesora no puede ser efectiva ANTES que la sustituida
		# (igual fecha permitida). Asi "cabeza de la cadena" == "mayor effective_date" no se contradicen.
		if (
			self.effective_date
			and sup.effective_date
			and getdate(self.effective_date) < getdate(sup.effective_date)
		):
			frappe.throw(
				frappe._(
					"Effective Date cannot be earlier than that of the superseded baseline ({0})."
				).format(sup.effective_date)
			)

		# sin bifurcaciones: la baseline sustituida no puede tener ya otro sucesor no cancelado
		if frappe.db.exists(
			"PMO Project Baseline",
			{
				"supersedes_baseline": self.supersedes_baseline,
				"docstatus": ["<", 2],
				"name": ["!=", self.name or ""],
			},
		):
			frappe.throw(
				frappe._(
					"That baseline was already superseded; you must supersede the current head of the chain."
				)
			)

		self._guard_no_cycle()

	# --- cancelacion: solo la cabeza de la cadena (preserva el lineage) -------------

	def before_cancel(self):
		"""No se puede cancelar una baseline con un sucesor no-cancelado (dejaria la cadena rota o un
		draft apuntando a una baseline Cancelled). Cancelar la cabeza es valido y revierte la vigencia a la
		anterior. Nota: Frappe ya bloquea nativamente el caso de sucesor Submitted; esto lo hace explicito y
		cubre tambien el sucesor Draft.
		"""
		successor = frappe.db.exists(
			"PMO Project Baseline",
			{"supersedes_baseline": self.name, "docstatus": ["<", 2]},
		)
		if successor:
			frappe.throw(
				frappe._(
					"This baseline cannot be cancelled: it has a successor ({0}). Cancel the head of the chain first."
				).format(successor)
			)

	def _guard_no_cycle(self):
		seen, cur, depth = set(), self.supersedes_baseline, 0
		while cur and depth < 1000:
			if cur == self.name:
				frappe.throw(frappe._("Cycle detected in the supersession chain."))
			if cur in seen:
				break
			seen.add(cur)
			cur = frappe.db.get_value("PMO Project Baseline", cur, "supersedes_baseline")
			depth += 1

	# --- relacion consistente con Change Request (baseline_after) -------------------

	def _link_change_request_baseline_after(self):
		"""Al aprobar (Submit) una baseline de tipo Cambio aprobado, fija `PMO Change Request.baseline_after`
		= esta baseline (campo `allow_on_submit`), usando el mecanismo Frappe normal (`doc.save`, que re-valida
		la integridad de baselines del CR). No crea una segunda semantica ni eleva permisos: el submit de la
		baseline lo realiza el Project Owner, que tiene autoridad de escritura sobre el CR del mismo Project
		(P4). Reutiliza el vinculo existente `baseline_after` (read-only para el usuario, allow_on_submit)."""
		if self.baseline_type != APPROVED_CHANGE or not self.change_request:
			return
		cr = frappe.get_doc("PMO Change Request", self.change_request)
		if cr.baseline_after == self.name:
			return
		cr.baseline_after = self.name
		cr.save()

	# --- congelado autoritativo (ADR-0004 D5): solo en before_submit ---------------

	def before_submit(self):
		preflight = run_preflight(self.project)
		if preflight["blocking"]:
			frappe.throw(
				frappe._("Cannot freeze: {0}").format(json.dumps(preflight["blocking"], ensure_ascii=False))
			)

		snapshot = build_snapshot(self.project)
		self.snapshot_schema_version = snapshot["snapshot_schema_version"]
		self.snapshot_hash = snapshot_hash(snapshot)
		# se persiste la forma canonica (misma que hashea) para reproducibilidad
		self.snapshot = canonical_json(snapshot)
		self.preflight_result = json.dumps(preflight, ensure_ascii=False)

		self.snapshot_at = now_datetime()
		self.approved_by = frappe.session.user
		self.approved_at = now_datetime()
		if not self.effective_date:
			self.effective_date = today()
		if getdate(self.effective_date) > getdate(self.approved_at):
			frappe.throw(frappe._("Effective Date cannot be later than the approval date."))


# --- Operación de baseline desde Project (native-first): el PM no abre el DocType manualmente ---------
# Reutilizan el controlador (before_insert/validate/before_submit/on_submit) creando el doc + insert +
# submit con permisos normales (P4: READ del Project + create/submit del DocType). NO elevan permisos,
# NO crean un segundo motor, NO sobrescriben baselines (la submitted es inmutable; siempre se crea una
# nueva y se conserva la cadena). No amplían Change Control (reutilizan `Implemented` + `baseline_after`).


def _guard_project_has_tasks(project: str):
	if not frappe.db.exists("Task", {"project": project, "is_group": 0}):
		frappe.throw(frappe._("The Project has no tasks to freeze into a baseline."))


def _guard_preflight(project: str):
	pf = run_preflight(project)
	if pf["blocking"]:
		frappe.throw(
			frappe._("Cannot freeze the baseline (fix the plan first): {0}").format(
				json.dumps(pf["blocking"], ensure_ascii=False)
			)
		)


@frappe.whitelist()
def get_baseline_state(project: str) -> dict:
	"""Estado de línea base del Project para el form nativo (P4: READ del Project). Compacto: existencia +
	revisión/fecha de la baseline vigente + Change Requests elegibles (Implemented sin baseline posterior)
	para ofrecer «Cambio aprobado». No calcula nada nuevo: reutiliza `get_effective_baseline`."""
	frappe.has_permission("Project", ptype="read", doc=project, throw=True)
	eff = get_effective_baseline(project)
	rev = date = None
	if eff:
		d = frappe.db.get_value("PMO Project Baseline", eff, ["revision", "effective_date"], as_dict=True)
		rev = d.revision
		date = str(d.effective_date) if d.effective_date else None
	eligible = frappe.get_all(
		"PMO Change Request",
		filters={
			"project": project,
			"docstatus": 1,
			"workflow_state": CR_IMPLEMENTED,
			"baseline_after": ["in", (None, "")],
		},
		fields=["name", "title"],
	)
	user = frappe.session.user
	can_replan = user == "Administrator" or bool(set(frappe.get_roles(user)) & set(REPLAN_AUTHORITY_ROLES))
	# baseline_count = TODAS las líneas base del Project (cualquier docstatus). Gobierna la visibilidad del
	# «Historial de líneas base»: si es 0, no hay nada que mostrar y el botón no debe aparecer.
	baseline_count = frappe.db.count("PMO Project Baseline", {"project": project})
	return {
		"has_baseline": bool(eff),
		"baseline": eff,
		"revision": rev,
		"effective_date": date,
		"eligible_crs": eligible,
		"can_replan": can_replan,  # rol PMO autorizado para replaneación sin CR (excepción)
		"baseline_count": baseline_count,
	}


@frappe.whitelist()
def get_baseline_preflight(project: str) -> dict:
	"""Resumen READ-ONLY de observaciones previas a (re)emitir una línea base, para mostrarlas en el diálogo
	nativo ANTES de confirmar. NO bloquea nada (las validaciones bloqueantes siguen en establish/new_baseline).

	Compone dos mecanismos existentes SIN duplicar advertencias:
	  - `pmo.baseline.run_preflight`: `warnings` (no bloquean) y `blocking` (impiden congelar).
	  - `pmo.scheduling.analyze_schedule_integrity`: SOLO las **restricciones de cronograma incumplidas**
	    (FNLT/SNET). «Tareas sin fechas» proviene únicamente del preflight (`leaf_no_dates`); NO se incluye
	    `fechas_incompletas` del cronograma (es el mismo concepto → evita duplicado).
	Devuelve conteos por `code`; las etiquetas visibles las compone el cliente (traducibles)."""
	frappe.has_permission("Project", ptype="read", doc=project, throw=True)
	from collections import Counter

	from pmo.scheduling import analyze_schedule_integrity

	pf = run_preflight(project)
	wc = Counter(w["code"] for w in pf["warnings"])
	warnings = [{"code": code, "count": n} for code, n in wc.items()]
	summary = analyze_schedule_integrity(project)["summary"]
	if cint(summary.get("fnlt_violada")) > 0:
		warnings.append({"code": "fnlt_violation", "count": cint(summary["fnlt_violada"])})
	if cint(summary.get("snet_violada")) > 0:
		warnings.append({"code": "snet_violation", "count": cint(summary["snet_violada"])})
	blocking = [{"code": code, "count": n} for code, n in Counter(b["code"] for b in pf["blocking"]).items()]
	return {"warnings": warnings, "blocking": blocking}


@frappe.whitelist()
def establish_baseline(project: str, reason: str | None = None) -> dict:
	"""«Establecer línea base» (Original) desde Project. Solo si aún no hay baseline vigente. Congela el
	plan/Tasks actuales con el motor canónico (snapshot + submit). Inmutable tras el submit. El motivo es
	OBLIGATORIO: se rechaza server-side antes de crear el documento (además de `reqd` en el diálogo)."""
	frappe.has_permission("Project", ptype="read", doc=project, throw=True)
	if get_effective_baseline(project):
		frappe.throw(
			frappe._("This Project already has an effective baseline. Use «New baseline» to supersede it.")
		)
	if not (reason and reason.strip()):
		frappe.throw(frappe._("Provide a Reason (Motivo) for the baseline."))
	_guard_project_has_tasks(project)
	_guard_preflight(project)
	doc = frappe.get_doc(
		{
			"doctype": "PMO Project Baseline",
			"project": project,
			"baseline_type": ORIGINAL,
			"reason": reason.strip(),
		}
	)
	doc.insert()  # permisos normales (create); before_insert autogenera la revisión
	doc.submit()  # before_submit congela snapshot+hash; on_submit no aplica (Original)
	return {"name": doc.name, "revision": doc.revision, "effective_date": str(doc.effective_date)}


@frappe.whitelist()
def new_baseline(project: str, reason: str, change_request: str | None = None) -> dict:
	"""«Nueva línea base» (sustitución formal) desde Project. Requiere baseline vigente. Con `change_request`
	→ tipo Cambio aprobado (el CR debe estar Implemented y sin baseline posterior; el controlador lo valida
	y fija `baseline_after`). Sin CR → Replaneación (excepción PMO, motivo obligatorio). Conserva las
	baselines anteriores (cadena lineal); no borra desviaciones ni hace rebaseline parcial."""
	frappe.has_permission("Project", ptype="read", doc=project, throw=True)
	if not get_effective_baseline(project):
		frappe.throw(frappe._("This Project has no baseline yet. Use «Set baseline» first."))
	if not (reason and reason.strip()):
		frappe.throw(frappe._("Provide a reason (justification) for the new baseline."))
	_guard_project_has_tasks(project)
	_guard_preflight(project)
	doc = frappe.get_doc(
		{
			"doctype": "PMO Project Baseline",
			"project": project,
			"baseline_type": APPROVED_CHANGE if change_request else REPLAN,
			"reason": reason.strip(),
			"change_request": change_request or None,
		}
	)
	doc.insert()
	doc.submit()
	return {"name": doc.name, "revision": doc.revision, "effective_date": str(doc.effective_date)}


# --- UX de change_request: seleccion explicita, filtrada (mismo Project, Implemented, no reutilizada) ---


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def change_request_query(
	doctype: str,
	txt: str,
	searchfield: str,
	start: int,
	page_len: int,
	filters: dict | None = None,
):
	"""Link query para `change_request` (baseline Cambio aprobado): Change Requests Submitted del mismo
	Project, en estado `Implemented` y sin `baseline_after` (no reutilizados). Reduce friccion sin automatizar
	la relacion. Query Builder: sin SQL por f-string; los valores viajan como parametros."""
	filters = filters or {}
	like = f"%{txt or ''}%"
	cr = frappe.qb.DocType("PMO Change Request")
	query = (
		frappe.qb.from_(cr)
		.select(cr.name, cr.title)
		.where(cr.docstatus == 1)
		.where(cr.project == filters.get("project"))
		.where(cr.workflow_state == CR_IMPLEMENTED)
		.where(cr.baseline_after.isnull() | (cr.baseline_after == ""))
		.where(cr.name.like(like) | cr.title.like(like))
		.orderby(cr.modified, order=Order.desc)
		.limit(cint(page_len))
		.offset(cint(start))
	)
	return query.run()
