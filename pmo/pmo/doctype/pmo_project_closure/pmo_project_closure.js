// Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
// For license information, please see license.txt

// Advertencias NO bloqueantes previas a emitir el Acta de Cierre (ADR-0014). Reutiliza el patrón de la
// línea base: el servidor (`get_closure_preflight`) compone los conteos desde las señales existentes
// (tareas no terminales + señales de riesgo) y el cliente solo arma las etiquetas traducibles y las muestra
// como intro del formulario mientras el documento está en borrador. NO altera validaciones ni agrega
// bloqueos (la validación nativa de ERPNext ya impide completar un Project con tareas abiertas).
const PMO_CLOSURE_WARN_LABELS = {
	nonterminal_tasks: (n) => __("{0} non-terminal activity(ies)", [n]),
	risks_pending_evaluation: (n) => __("{0} identified not assessed", [n]),
	risks_no_owner: (n) => __("{0} without owner", [n]),
	risks_no_response: (n) => __("{0} without response plan", [n]),
};

function pmo_closure_warn_label(w) {
	const f = PMO_CLOSURE_WARN_LABELS[w.code];
	return f ? f(w.count) : `${frappe.utils.escape_html(w.code)} (${w.count})`;
}

frappe.ui.form.on("PMO Project Closure", {
	refresh(frm) {
		frm.set_intro("");
		if (frm.doc.docstatus !== 0 || !frm.doc.project) return;
		frappe
			.xcall(
				"pmo.pmo.doctype.pmo_project_closure.pmo_project_closure.get_closure_preflight",
				{ project: frm.doc.project }
			)
			.then((pf) => {
				const warnings = (pf && pf.warnings) || [];
				if (!warnings.length) return;
				const items = warnings
					.map((w) => `<li>${pmo_closure_warn_label(w)}</li>`)
					.join("");
				frm.set_intro(
					`<b>${__("Review before formalizing (does not block)")}:</b>` +
						`<ul style="margin:4px 0 0 18px">${items}</ul>`,
					"orange"
				);
			});
	},
	project(frm) {
		frm.trigger("refresh");
	},
});
