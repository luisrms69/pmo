# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""PMO Settings — calibración mínima del PHI capturable por PMO Manager, **por Company** (ADR-0013a).

Un registro por Company (`autoname: field:company`, unicidad estricta). Solo expone los **pesos de
dimensión** del PHI. Governance se **calcula** (`100 - Execution - Schedule`), no se captura. Thresholds,
bandas, caps y demás calibración permanecen versionados en código (`pmo/health.py`); este DocType NO es un
catálogo general de parámetros. Resolución estricta por Company: sin registro → pesos versionados por
defecto; sin fallback a la configuración de otra empresa."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

_EXECUTION_DEFAULT = 50
_SCHEDULE_DEFAULT = 35


class PMOSettings(Document):
	def validate(self):
		self._assert_unique_per_company()
		exe = cint(self.execution_weight)
		sch = cint(self.schedule_weight)
		if exe <= 0 or sch <= 0:
			frappe.throw(_("Execution and Schedule weights must be greater than 0."))
		if exe + sch >= 100:
			frappe.throw(_("Execution + Schedule must be less than 100 so Governance stays greater than 0."))
		# Governance es calculado, nunca capturado.
		self.governance_weight = 100 - exe - sch

	def _assert_unique_per_company(self):
		"""Como máximo un PMO Settings por Company. Además del autoname `field:company` (unicidad a nivel
		de nombre/DB), validación explícita para dar un mensaje claro en sitios multi-company."""
		if not self.company:
			return
		filters = {"company": self.company}
		if not self.is_new():
			filters["name"] = ["!=", self.name]
		if frappe.db.exists("PMO Settings", filters):
			frappe.throw(
				_("A PMO Settings configuration already exists for company {0}.").format(self.company),
				title=_("Duplicate configuration"),
			)


def get_phi_weights(company: str | None = None) -> dict:
	"""Pesos del PHI desde el PMO Settings **de la Company** dada, con fallback a los defaults versionados
	si esa Company no tiene registro o no es válido. Devuelve {execution, schedule, governance} que suma 100.

	Sin `company` (o sin registro para ella) → defaults versionados; nunca se usa la config de otra empresa."""
	from pmo.health import PHI_WEIGHTS

	if company:
		try:
			name = frappe.db.get_value("PMO Settings", {"company": company}, "name")
			if name:
				doc = frappe.get_cached_doc("PMO Settings", name)
				exe = cint(doc.execution_weight)
				sch = cint(doc.schedule_weight)
				gov = cint(doc.governance_weight) or (100 - exe - sch)
				if exe > 0 and sch > 0 and gov > 0 and exe + sch + gov == 100:
					return {"execution": exe, "schedule": sch, "governance": gov}
		except Exception:
			frappe.logger("pmo").warning("PMO Settings no disponible; PHI usa pesos por defecto")
	return dict(PHI_WEIGHTS)
