// Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
// For license information, please see license.txt

// PMO Project Risk — transiciones de estado EXPLÍCITAS (ADR-0016, Modelo B).
//
// Identified / Open / Managing se DERIVAN de la completitud en servidor (`status` es read-only).
// Cerrar, materializar y reabrir son acciones deliberadas: botón nativo + confirmación + motivo
// obligatorio. El motivo viaja en `update_note` y queda en el Timeline (Comment nativo). El servidor
// vuelve a validar la transición y el motivo (no se confía solo en la UI). Al reabrir, el servidor
// recalcula el estado derivado desde los campos actuales.

const TERMINAL = ["Closed", "Materialized"];

frappe.ui.form.on("PMO Project Risk", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}
		const is_terminal = TERMINAL.includes(frm.doc.status);
		if (!is_terminal) {
			frm.add_custom_button(
				__("Close risk"),
				() => pmo_risk_transition(frm, "Closed", __("Close this risk?")),
				__("Risk")
			);
			frm.add_custom_button(
				__("Mark as materialized"),
				() =>
					pmo_risk_transition(
						frm,
						"Materialized",
						__("Mark this risk as materialized?")
					),
				__("Risk")
			);
		} else {
			frm.add_custom_button(
				__("Reopen risk"),
				// Estado no-terminal provisional: el servidor recalcula el derivado desde los campos.
				() => pmo_risk_transition(frm, "Identified", __("Reopen this risk?")),
				__("Risk")
			);
		}
	},
});

function pmo_risk_transition(frm, target, title) {
	frappe.prompt(
		[
			{
				fieldname: "reason",
				fieldtype: "Small Text",
				label: __("Reason"),
				reqd: 1,
			},
		],
		(values) => {
			frappe.confirm(title, () => {
				frm.set_value("update_note", values.reason);
				frm.set_value("status", target);
				frm.save();
			});
		},
		title,
		__("Continue")
	);
}
