// Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
// For license information, please see license.txt

// PMO Project Risk Assessment — cuestionario EXCLUSIVO de identificación (sin HTML, sin tablas extra).
// Al abrir un assessment nuevo se precargan las preguntas (sin guardar). Marcar "Applies = Yes" genera, al
// guardar, un `PMO Project Risk` en estado **Identified** (usando el enunciado como referencia; snapshot y
// validación server-side). La descripción, evaluación (probabilidad/impacto), gestión y cierre se realizan
// en el registro (`PMO Project Risk`), no aquí.

const PMO_RA_METHOD =
	"pmo.pmo.doctype.pmo_project_risk_assessment.pmo_project_risk_assessment.get_catalog_questions_for_form";

frappe.ui.form.on("PMO Project Risk Assessment", {
	onload(frm) {
		// Precarga del cuestionario al ABRIR un assessment nuevo (sin guardar). Evita duplicados: solo si es
		// nuevo y vacío. El snapshot autoritativo sigue en before_insert.
		if (!frm.is_new() || (frm.doc.questions && frm.doc.questions.length)) {
			return;
		}
		frappe.call({
			method: PMO_RA_METHOD,
			callback: (r) => {
				if (
					!frm.is_new() ||
					(frm.doc.questions && frm.doc.questions.length) ||
					!r.message ||
					!r.message.length
				) {
					return;
				}
				r.message.forEach((q) => {
					const row = frm.add_child("questions");
					row.question_code = q.question_code;
					row.question = q.question;
					row.section = q.section;
					row.applies = "No";
				});
				frm.refresh_field("questions");
			},
		});
	},

	refresh(frm) {
		// Acceso directo al registro de riesgos (sin duplicar indicadores de Project).
		if (frm.doc.project) {
			frm.add_custom_button(__("Risk register"), () => {
				frappe.set_route("query-report", "PMO Project Risk Register", {
					project: frm.doc.project,
				});
			});
		}
	},
});
