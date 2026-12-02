# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""PMO Project Risk Assessment (ADR-0016 R1, modelo definitivo) — cribado/identificación VIVO por Project.

Uno por Project (`project` unique + **inmutable** una vez creado), NO submittable, vivo/reevaluable durante el
proyecto. El workflow usa el **Guardar nativo de Frappe** (sin acciones/botones extra):

Al guardar, el Save **sincroniza únicamente identificaciones nuevas todavía no materializadas**:
- filas `Applies = No` no generan Risk;
- una fila `Applies = Yes` que ya tiene `item.risk` NO regenera ni modifica el `PMO Project Risk` existente;
- una fila `Applies = Yes` **completa** y sin `item.risk` genera su `PMO Project Risk` (riesgo nuevo);
- filas manuales nuevas siguen el mismo principio; idempotente (clave `item.risk`) → guardar repetido no duplica.

Antes de generar, una fila `Applies = Yes` debe estar **completa** (description + probability + impact); la
validación server-side impide guardar una identificación incompleta. `exposure` se deriva server-side (nunca
captura manual). Tras generarse, el *as-identified* del item queda congelado; la evolución ocurre EXCLUSIVAMENTE
en `PMO Project Risk`. El cuestionario se precarga desde `PMO Risk Question` (activas) con SNAPSHOT.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import today

from pmo.risk_matrix import derive_exposure  # re-exportado para compatibilidad de imports

# Orden de presentación de rubros: secciones GENERALES primero (en el orden del modelo) y la ESPECIALIZADA
# (Information Technology) al final. Agrupa visualmente el cuestionario por rubro.
SECTION_ORDER = (
	"External dependencies",
	"Scope & requirements",
	"Schedule",
	"Cost / economic",
	"Resources & team",
	"Stakeholders & governance",
	"Information Technology",
)


def get_active_catalog_questions() -> list:
	"""Preguntas activas del catálogo `PMO Risk Question`, agrupadas por rubro (secciones generales primero y la
	especializada al final) y ordenadas por `sort_order` dentro de cada rubro. Fuente de la precarga (se
	snapshotean en el assessment; el catálogo no vuelve a consultarse después del insert)."""
	rows = frappe.get_all(
		"PMO Risk Question",
		filters={"active": 1},
		fields=["name as question_code", "question", "section", "sort_order"],
	)
	order = {s: i for i, s in enumerate(SECTION_ORDER)}
	rows.sort(key=lambda r: (order.get(r.section, len(SECTION_ORDER)), r.sort_order or 0, r.question_code))
	for r in rows:
		r.pop("sort_order", None)
	return rows


@frappe.whitelist()
def get_catalog_questions_for_form() -> list:
	"""Endpoint de solo lectura para precargar el cuestionario en el FORM de un assessment nuevo (sin guardar).
	Devuelve las mismas preguntas y orden que la precarga server-side; el snapshot autoritativo sigue en
	`before_insert`. No escribe nada."""
	return get_active_catalog_questions()


class PMOProjectRiskAssessment(Document):
	def before_insert(self):
		# Unicidad por proyecto: un proyecto tiene UNA evaluación reutilizable. Si ya existe, se bloquea con
		# enlace a la existente (además del índice unique de BD, para un mensaje claro y accionable). La
		# navegación del form de Project ya enruta a "abrir la existente"; esto cierra el camino de "crear otra".
		if self.project:
			existing = frappe.db.get_value("PMO Project Risk Assessment", {"project": self.project}, "name")
			if existing:
				frappe.throw(
					_(
						"This project already has a risk assessment: {0}. Open it instead of creating a new one."
					).format(frappe.utils.get_link_to_form("PMO Project Risk Assessment", existing)),
					title=_("Risk assessment already exists"),
				)
		# Precarga desde el catálogo: snapshot de code/texto/sección. Si el catálogo está vacío, el assessment
		# nace sin filas de catálogo (el equipo puede añadir riesgos manuales). No se re-precarga en saves.
		if not self.questions:
			for q in get_active_catalog_questions():
				self.append(
					"questions",
					{
						"question_code": q.question_code,
						"question": q.question,
						"section": q.section,
						"applies": "No",
					},
				)

	def validate(self):
		# `project` inmutable: lo impone el helper compartido vía doc_events (pmo.project_link).
		# El cuestionario SOLO identifica: marcar `Applies=Yes` NO exige descripción/probabilidad/impacto; eso
		# se captura al EVALUAR el riesgo en `PMO Project Risk`. Las filas no aplicables se limpian.
		for row in self.questions or []:
			row.is_manual = 0 if row.question_code else 1
			if row.applies != "Yes":
				row.probability = None
				row.impact = None
				row.exposure = None
				row.may_affect_controlled = None
				row.description = None

	def on_update(self):
		# El Save sincroniza SOLO identificaciones nuevas todavía no materializadas (idempotente).
		self._generate_risks()

	def _generate_risks(self):
		"""Materializa un `PMO Project Risk` en estado **Identified** por cada item aplicable que aún no tenga
		riesgo (el cuestionario solo identifica). Copia el enunciado de la pregunta como **referencia**
		(`source_question`), NO como descripción. La documentación/evaluación posterior ocurre en el Risk.
		Idempotente (clave por `item.risk` / origen `(assessment, source_item)`): no duplica ni toca existentes."""
		for row in self.questions or []:
			if row.applies != "Yes" or row.risk:
				continue
			# Idempotencia adicional: por si el link del item no está sincronizado, buscar por origen.
			existing = frappe.db.get_value(
				"PMO Project Risk",
				{"assessment": self.name, "source_item": row.name},
				"name",
			)
			if existing:
				frappe.db.set_value("PMO Project Risk Item", row.name, "risk", existing)
				row.risk = existing
				continue
			risk = frappe.get_doc(
				{
					"doctype": "PMO Project Risk",
					"project": self.project,
					"assessment": self.name,
					"source_item": row.name,
					"source_question_code": row.question_code,
					"source_question": row.question,
					"source_section": row.section,
					"status": "Identified",
					"identified_on": today(),
				}
			).insert(ignore_permissions=True)
			# Fija el vínculo directamente (no re-dispara el save del Assessment).
			frappe.db.set_value("PMO Project Risk Item", row.name, "risk", risk.name)
			row.risk = risk.name
