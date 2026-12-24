app_name = "pmo"
app_title = "PMO"
app_publisher = "Consultoria en Negocios y Aplicaciones"
app_description = "Project Management Office"
app_email = "it@buzola.mx"
app_license = "mit"

# Apps
# ------------------

required_apps = ["erpnext", "hrms"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "pmo",
# 		"logo": "/assets/pmo/logo.png",
# 		"title": "PMO",
# 		"route": "/pmo",
# 		"has_permission": "pmo.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# Cierre visual de los reportes HTML propios de PMO (clase `.pmo-report`, scoping propio → no afecta nativo).
# pmo_ui.css: sistema de estilos centralizado (tokens + primitivos .pmo-pc/.pmo-ui) del uplift visual.
app_include_css = ["/assets/pmo/css/pmo_reports.css", "/assets/pmo/css/pmo_ui.css"]
# app_include_js = "/assets/pmo/js/pmo.js"

# include js, css files in header of web template
# web_include_css = "/assets/pmo/css/pmo.css"
# web_include_js = "/assets/pmo/js/pmo.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "pmo/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# PMO — Task > Gantt ordenado por lft (nested set) en lugar de por fechas.
# El archivo se carga después del task_calendar.js de ERPNext y extiende
# frappe.views.calendar["Task"].gantt.order_by = "lft" (ASC nativo en GanttView).
doctype_calendar_js = {"Task": "public/js/task_calendar_pmo.js"}

# ADR-0005 D7/D11: acciones en los forms del Change Request y del Baseline (abren el reporte
# PMO Baseline Comparison ya parametrizado).
doctype_js = {
	"PMO Change Request": "public/js/pmo_change_request.js",
	"PMO Project Baseline": "public/js/pmo_project_baseline.js",
	# ADR-0018 II.2: indicador DERIVADO de restricción de cronograma en el form de Task (read-only;
	# consume pmo.constraints.get_constraint_status; sin persistencia; no toca core).
	"Task": "public/js/task_pmo.js",
	# El JS del Handoff vive en su carpeta de doctype (pmo/pmo/doctype/pmo_project_handoff/*.js), auto-cargado
	# por Frappe: filtra el Contacto por el Customer del Project (captura en el Acta → sincroniza al Project).
	# Solo navegación: botón "PMO Project Control" en el form nativo de Project (no toca core).
	"Project": "public/js/project_pmo.js",
}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "pmo/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# `pmo_project_status(project, status_date=None)` alimenta el Print Format "PMO Project Status"
# (reutiliza build_status_report; P4 lo impone esa función).
jinja = {
	"methods": [
		"pmo.print_status.pmo_project_status",
		# ADR-0014 D4: gate económico reutilizado en el Print Format del Closure (aislamiento económico).
		"pmo.project_economics.can_see_project_economics",
		# ADR-0016: historia nativa (Version + Comment) del Risk para el Print Format (solo lectura, P4).
		"pmo.risk_history.get_risk_history",
	],
}

# Installation
# ------------

# before_install = "pmo.install.before_install"
# after_install = "pmo.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "pmo.uninstall.before_uninstall"
# after_uninstall = "pmo.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "pmo.utils.before_app_install"
# after_app_install = "pmo.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "pmo.utils.before_app_uninstall"
# after_app_uninstall = "pmo.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "pmo.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "pmo.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# P0 — Aislamiento READ de Project/Task (ADR-0002). Ver pmo/permissions.py.
permission_query_conditions = {
	"Project": "pmo.permissions.get_permission_query_conditions_project",
	"Task": "pmo.permissions.get_permission_query_conditions_task",
	# ADR-0004 D7: el Baseline hereda la visibilidad del Project.
	"PMO Project Baseline": "pmo.permissions.get_permission_query_conditions_baseline",
	# ADR-0005 D13: el Change Request hereda la visibilidad del Project.
	"PMO Change Request": "pmo.permissions.get_permission_query_conditions_change_request",
	# ADR-0014 D3/D10: el Handoff hereda la visibilidad del Project.
	"PMO Project Handoff": "pmo.permissions.get_permission_query_conditions_handoff",
	# ADR-0014 D4/D10: el Closure hereda la visibilidad del Project.
	"PMO Project Closure": "pmo.permissions.get_permission_query_conditions_closure",
	# ADR-0014 D5/D10: el Post-Project Review hereda la visibilidad del Project.
	"PMO Post-Project Review": "pmo.permissions.get_permission_query_conditions_review",
	# ADR-0014 Risk/D10: el Risk Assessment hereda la visibilidad del Project.
	"PMO Project Risk Assessment": "pmo.permissions.get_permission_query_conditions_risk_assessment",
	# ADR-0016: el Risk (registro vivo) hereda la visibilidad del Project.
	"PMO Project Risk": "pmo.permissions.get_permission_query_conditions_risk",
}

has_permission = {
	"Project": "pmo.permissions.has_permission_project",
	"Task": "pmo.permissions.has_permission_task",
	"PMO Project Baseline": "pmo.permissions.has_permission_baseline",
	"PMO Change Request": "pmo.permissions.has_permission_change_request",
	"PMO Project Handoff": "pmo.permissions.has_permission_handoff",
	"PMO Project Closure": "pmo.permissions.has_permission_closure",
	"PMO Post-Project Review": "pmo.permissions.has_permission_review",
	"PMO Project Risk Assessment": "pmo.permissions.has_permission_risk_assessment",
	"PMO Project Risk": "pmo.permissions.has_permission_risk",
}

# ADR-0006 D2: la Status Date (Data Date) del Project solo puede ser hoy o pasada (no futura en v0.7.0).
doc_events = {
	"Project": {
		"validate": [
			"pmo.status_date.validate_project_status_date",  # ADR-0006 D2
			"pmo.governance_project.guard_governance_exemption",  # Gobernanza V1: exclusión gobernada + auditoría
			"pmo.schedule_commit.validate_project_committed_end",  # ADR-0007 D4 (warning)
		],
	},
	"Task": {
		# ADR-0018 II.1: normalización SNET local ANTES del validate nativo (coherencia sobre la fecha ya
		# corregida). Muta solo la propia Task; ERPNext sigue siendo el único propagador FS.
		"before_validate": "pmo.constraints.apply_start_constraint",
		"validate": "pmo.schedule_commit.validate_task_deadline",  # ADR-0007 D4 (warning)
		# ADR-0018 II.1: aviso final (no bloqueante) si SNET movió el inicio; solo en la Task editada, no en
		# las sucesoras de la cascada (guard por flags.ignore_recursion_check).
		"on_update": "pmo.constraints.notify_start_constraint",
	},
	# ADR-0016 / auditoría de integridad: `project` inmutable tras crear en TODOS los DocTypes pmo con Link
	# estructural a Project (un documento pertenece al Project en que se creó). Helper único compartido.
	"PMO Project Risk": {"validate": "pmo.project_link.enforce_immutable_project"},
	"PMO Project Risk Assessment": {"validate": "pmo.project_link.enforce_immutable_project"},
	"PMO Project Baseline": {"validate": "pmo.project_link.enforce_immutable_project"},
	"PMO Change Request": {"validate": "pmo.project_link.enforce_immutable_project"},
	"PMO Project Closure": {"validate": "pmo.project_link.enforce_immutable_project"},
	"PMO Project Handoff": {"validate": "pmo.project_link.enforce_immutable_project"},
	"PMO Post-Project Review": {"validate": "pmo.project_link.enforce_immutable_project"},
	# Change Control v2 D7 (B7): enforcement server-side del orden de la Addenda. Se engancha en los mismos
	# dos eventos que usa erpnext_proposals para las transiciones (docstatus 0 y docstatus 1), que corren
	# ANTES del write → un throw bloquea la transición. Solo permite/bloquea (no escribe). erpnext_proposals
	# sigue sin conocer al CR (dependencia pmo → erpnext_proposals intacta).
	"Quotation": {
		"validate": "pmo.quotation_guard.enforce_change_control_order",
		"before_update_after_submit": "pmo.quotation_guard.enforce_change_control_order",
	},
}

# Fixtures: Custom Fields (Project-pmo_status_date, Project-pmo_committed_end_date, Project-pmo_operational_owner,
# Project-pmo_customer_contact, Task-pmo_deadline, ToDo-pmo_planned_hours) + roles PMO + Custom Role de reports.
# (La membresía de Project ya NO usa un Custom Field/child: se deriva de owner + DocShare + ToDo; ADR-0002.)
# Los Custom Role restringen 3 Script Reports de ERPNext (que ignoran pqc vía get_all/db.sql) a
# `PMO Executive Access`/`Administrator`. Viven en doctype aparte (el sync del Report no los pisa) y el
# fixture los re-aplica en cada migrate → self-heal del drift. Ver pmo/overrides.py y ADR-0002.
fixtures = [
	{
		"dt": "Custom Field",
		"filters": [
			[
				"name",
				"in",
				[
					# Project — pestaña PMO (Tab/Section/Column Breaks + HTML + campos) y Status Date.
					# Alineado 1:1 con fixtures/custom_field.json (20 Custom Fields vigentes). NO incluir
					# pmo_committed_html ni pmo_sec_ctrl (residuos v0.18.0 retirados del diseño).
					"Project-pmo_tab",
					"Project-pmo_sec_gov",
					"Project-pmo_governance_exempt",
					"Project-pmo_exempt_reason",
					"Project-pmo_exempt_by",
					"Project-pmo_exempt_on",
					"Project-pmo_sec_resp",
					"Project-pmo_project_manager",
					"Project-pmo_operational_owner",
					"Project-pmo_col_resp",
					"Project-pmo_customer_contact",
					"Project-pmo_committed_end_date",
					"Project-pmo_sec_access",
					"Project-pmo_access_html",
					"Project-pmo_status_date",
					"Task-pmo_deadline",
					"Task-pmo_constraint_type",
					"Task-pmo_constraint_date",
					"ToDo-pmo_planned_hours",
					"Shift Type-pmo_unpaid_break_minutes",
				],
			]
		],
	},
	{
		"dt": "Role",
		"filters": [["name", "in", ["PMO Manager", "PMO Executive Access", "PMO Project Viewer"]]],
	},
	# ADR-0002: rol transversal de SOLO lectura/selección de Project (lector global read-only).
	# El Custom DocPerm concede read+select; permissions.py exime a este rol del filtro P4 solo en
	# lectura de Project. Write/create/delete siguen negados por DocPerm y por has_permission_project.
	{
		"dt": "Custom DocPerm",
		"filters": [
			["parent", "=", "Project"],
			["role", "=", "PMO Project Viewer"],
		],
	},
	{
		"dt": "Custom Role",
		"filters": [
			[
				"report",
				"in",
				["Project Summary", "Delayed Tasks Summary", "Project wise Stock Tracking"],
			]
		],
	},
	# ADR-0005 D3: Workflow del Change Request + sus Workflow State masters (custom, inglés canónico).
	{"dt": "Workflow", "filters": [["name", "=", "PMO Change Request"]]},
	{
		"dt": "Workflow State",
		"filters": [
			[
				"workflow_state_name",
				"in",
				["Draft", "In Review", "Approved", "Rejected", "Implemented", "Closed"],
			]
		],
	},
	# Custom HTML Blocks del Workspace PMO (native-first: solo lo derivado sin equivalente nativo).
	# No se sincronizan por migrate como doc estándar → se envían por fixture. Datos server-side
	# P4-safe (pmo.dashboard.attention_block / customers_block); caché por-usuario, nunca global.
	{
		"dt": "Custom HTML Block",
		"filters": [
			[
				"name",
				"in",
				[
					"PMO Resumen Ejecutivo",
					"PMO Situación Económica",
					"PMO Panorama Operativo",
					"PMO Customers",
					"PMO Attention",
					"PMO Governance",
				],
			]
		],
	},
]

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"pmo.tasks.all"
# 	],
# 	"daily": [
# 		"pmo.tasks.daily"
# 	],
# 	"hourly": [
# 		"pmo.tasks.hourly"
# 	],
# 	"weekly": [
# 		"pmo.tasks.weekly"
# 	],
# 	"monthly": [
# 		"pmo.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "pmo.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# ADR-0004 (D3): Schedule Governance sobre Task. Mixin que redefine SOLO las dos validaciones de fecha
# cuya semantica cambiamos (summary/parent = envelope no vinculante; Project.expected_* = forecast; el
# Actual nunca se bloquea), dejando `validate_dates()` y el resto nativo. Upgrade-safe (no copia el cuerpo
# upstream; guard de drift en test_schedule_governance).
extend_doctype_class = {
	"Task": "pmo.overrides.PMOTaskScheduleMixin",
}

# Overriding Methods
# ------------------------------
#
# P0 Inc. 4 (ADR-0002): create_duplicate_project nativo hace get_all("Task", project=...) ignorando
# pqc → exfiltración de Tasks conociendo el nombre del Project. El override valida READ del origen.
override_whitelisted_methods = {
	"erpnext.projects.doctype.project.project.create_duplicate_project": "pmo.overrides.create_duplicate_project"
}
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "pmo.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "pmo.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["pmo.utils.before_request"]
# after_request = ["pmo.utils.after_request"]

# Job Events
# ----------
# before_job = ["pmo.utils.before_job"]
# after_job = ["pmo.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"pmo.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# Excluye del POT/PO propio de pmo los strings ya presentes en frappe/erpnext (se heredan en runtime
# vía el diccionario fusionado por idioma). Coincide con la cadena de dependencias (pmo → erpnext).
# NO incluir hrms: pmo no depende de hrms y podría dejar sin traducir strings propios en sitios sin hrms.
ignore_translatable_strings_from = ["frappe", "erpnext"]
