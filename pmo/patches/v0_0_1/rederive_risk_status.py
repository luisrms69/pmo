# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""ADR-0016 R1 (Modelo B — estado derivado): recalcula `status` de los PMO Project Risk existentes conforme
a la completitud, para corregir riesgos que quedaron en un estado manual desalineado (p. ej. evaluados y
gestionados pero atascados en `Identified`).

Reglas (idénticas a la derivación de `PMOProjectRisk.validate`):
  - Managing  = descripción + probabilidad + impacto + responsable + plan de respuesta.
  - Open      = descripción + probabilidad + impacto.
  - Identified = resto.

RESPETA los estados TERMINALES explícitos (`Closed`, `Materialized`): nunca los recalcula.
CONSERVA el historial: usa `db.set_value(..., update_modified=False)` (silencioso, sin Version ni Comment
nuevos; solo corrige el dato). Idempotente: tras alinear, un segundo pase es no-op.
"""

import frappe

_TERMINAL = ("Closed", "Materialized")


def _derive(r) -> str:
	complete = bool((r.description or "").strip() and r.probability and r.impact)
	managed = complete and bool(r.risk_owner) and bool((r.response or "").strip())
	return "Managing" if managed else ("Open" if complete else "Identified")


def execute():
	if not frappe.db.table_exists("PMO Project Risk"):
		return
	rows = frappe.get_all(
		"PMO Project Risk",
		fields=["name", "status", "description", "probability", "impact", "risk_owner", "response"],
	)
	for r in rows:
		if r.status in _TERMINAL:
			continue  # terminal explícito: no se recalcula
		derived = _derive(r)
		if derived != r.status:
			frappe.db.set_value("PMO Project Risk", r.name, "status", derived, update_modified=False)
