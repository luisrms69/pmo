# Changelog — pmo

## [0.30.2] — 2026-12-27

### Fixed
- **PHI — falso positivo del cap de riesgo corregido.** El cap "High-exposure risk pending management" ya no
  se dispara cuando el riesgo de alta exposición **sí** está gestionado y la ausencia de dueño/respuesta
  corresponde a **otro** riesgo distinto. Se evalúa **por riesgo** (nueva señal derivada
  `high_exposure_unmanaged` en `risk_signals`); mismos pesos, bandas y caps del PHI (sin recalibración).
- **Dependencias incoherentes — se elimina el doble conteo.** `incoherencias` del diagnóstico de cronograma
  cuenta ahora **tareas distintas** afectadas (unión de `incoherent` y `multi_predecessor`), no la suma de
  filas; el detalle por fila se conserva.
- **Planeación — hitos y tareas terminadas dejan de generar pendientes espurios.** `schedule_incomplete`
  (Calidad de Planeación) excluye tareas Completed/Cancelled y, para hitos, no exige esfuerzo (solo fechas).

### Changed
- **Avisos de cronograma: clasificación información vs advertencia.** La **ruta crítica** (tener holgura 0 es
  normal) pasa a severidad **informativa** (ya no advertencia). La **divergencia días hábiles vs naturales**
  (tareas que cruzan fines de semana/feriados) y la divergencia de fechas de fin salen del **listado de
  incidencias** y se presentan como **notas informativas** (conservan su valor, sin tratarse como problema).
- Los **dos cálculos de incumplimiento de fecha comprometida se conservan y diferencian**: fin del plan
  vigente (`exp_end` > `pmo_deadline`) vs forecast calculado por CPM (early finish > deadline).

### Notes
- Alcance acotado: sin nuevos DocTypes/campos/parámetros, sin recalibración del PHI, sin cambios de
  esquema/fixtures/patches; sin tocar Frappe/ERPNext/HRMS. Solo clasificación/presentación y correcciones.
- Tests: suite PMO 844 → 849, todo OK (regresión de no-duplicidad, severidades, divergencia informativa,
  falso positivo del PHI y planeación de hitos/terminadas).

## [0.30.1] — 2026-12-26

### Performance
- **Project Control (Resumen y Estado del cronograma) — optimización de rendimiento sin cambio funcional.**
  Las dos pestañas más pesadas pasan de segundos a decenas/centenas de milisegundos en proyectos grandes con
  calendario laboral y cronogramas de varios meses. Medición local (50/100/150 tareas): 150 tareas ~4.5 s →
  ~0.25 s (~18×) y ~95% menos consultas; las consultas por día al calendario se reducen a cero.
  - **Calendario por petición:** `pmo.scheduling` carga los días festivos (`is_half_day=0`) del calendario a
    un `set` en memoria **una sola vez por petición** (en `frappe.local`, sin persistencia entre peticiones),
    en lugar de una consulta `is_holiday` por cada día de cada tarea en cada pasada. Semántica idéntica
    (incluye el filtro de medio día).
  - **Reuso del CPM:** `analyze_critical_path` acepta el `slack` ya calculado y evita recomputar el
    forward/backward pass cuando Project Control ya lo resolvió en la misma petición.
  - **Reuso de `sr`/snapshot:** el Resumen calcula `build_status_report` una sola vez y lo reutiliza en el
    compositor y en el PHI; el Estado construye el snapshot del plan vigente una sola vez (tras el gate P4)
    y lo reutiliza.

### Notes
- **Comportamiento preservado:** indicadores, PHI, líneas base, snapshots, permisos (P4), contratos
  whitelisted y el HTML renderizado son **idénticos** antes y después (verificado por equivalencia y por
  validación funcional). Sin cambios de metadata/fixtures/schema; sin patches; sin tocar
  Frappe/ERPNext/HRMS. Firmas públicas intactas (solo parámetros internos opcionales, retrocompatibles).
- **Tests:** +41 pruebas nuevas/adaptadas (referencia, equivalencia, aislamiento y vigencia del calendario,
  P4 en los endpoints); suite PMO 803 → 844, todo OK.

## [0.30.0] — 2026-12-25

### Added
- **Filtro por Company en Capacity Planning** (ADR-0020). Selector en la barra superior (**Todas las
  empresas** por defecto / una empresa específica), combinable con elegibilidad, búsqueda y selección;
  **client-side** (refina el alcance ya cargado; no recarga ni toca reportes/P4). Se aplica a las 5 vistas y
  gráficas vía la selección efectiva (`seleccionados ∩ modo ∩ empresa`), preservando la selección al alternar
  empresas. El aviso de elegibilidad responde **solo** a las empresas incluidas en el filtro. `get_resources`
  añade `company` al payload.
- **Filtrado de recursos elegibles en Capacity Planning** (ADR-0020). Selector compacto en el panel lateral
  de empleados: **"Todo el personal"** (predeterminado, comportamiento actual) / **"Recursos elegibles"**.
  La elegibilidad se resuelve **server-side por la Company de cada empleado** (`Employee.company`) según el
  **Employee Grade** y el origen configurado en `PMO Settings`: **Local** (child table `PMO Eligible Grade`)
  o **ERPNext Proposals** (grados comercializables, integración **opcional** con import guardado; sin tocar
  `required_apps`).
- **PMO Settings (por Company):** campos `resource_eligibility_source` (Select) y `eligible_grades` (tabla
  de Employee Grades, visible con origen Local). DocTypes propios; metadata sincronizada por `migrate`.

### Changed
- **Selección efectiva en la Page:** las cinco vistas y los gráficos usan `seleccionados ∩ modo activo`.
  Alternar modos **preserva** la selección; en "Recursos elegibles" los empleados no elegibles no afectan
  los resultados. Contador, búsqueda, "Seleccionar todos" y "Limpiar" operan sobre el universo del modo.
- **Fail-open por Company:** si una Company no tiene configuración resoluble (sin PMO Settings, origen
  vacío, lista vacía o Proposals no disponible), su personal se muestra completo y se marca con un **aviso
  discreto** (icono + notificación temporal; parcial si hay varias Companies). Sin paneles permanentes.

### Notes
- Sin cambios en motores de cálculo, asignaciones, Timesheets, líneas base, reportes existentes ni P4.
  Sin patches; sin modificar Frappe/ERPNext/HRMS/Proposals. Traducciones ES (`es.po` + `compile-po-to-mo`).

## [0.29.0] — 2026-12-25

### Changed
- **`PMO Settings` pasa de DocType Single a DocType normal con un registro por Company** (ADR-0019).
  `autoname: field:company`, campo `company` **reqd + unique** y validación explícita de unicidad. Resuelve
  la configuración de forma **estricta por empresa, sin fallback a otra Company**: el PHI por `Project.company`
  y la jornada predeterminada por `Employee.company`. La firma pública
  `pmo.capacity.get_employee_daily_capacity(employee, date)` **no cambia** (la company se deriva internamente).
- **Empresa sin configuración → valores predeterminados versionados, sin creación automática de registros.**
  PHI → `PHI_WEIGHTS` (50/35/15); capacidad → `pmo.capacity.DEFAULT_CAPACITY_HOURS_PER_DAY = 8`. Semántica
  preservada: un registro con `0`/vacío significa "sin default" (`None`); solo la **ausencia** de registro cae
  al predeterminado.
- **Portafolio (`PMO Portfolio`):** nota discreta a nivel de reporte cuando los proyectos listados usan más de
  un conjunto de ponderaciones PHI (configuración distinta por Company → PHI no directamente comparables).

### Migration / Ops
- **Sin patches** (regla de desarrollo): la conversión de esquema la realiza `bench migrate` de forma nativa;
  `tabSingles` se conserva (rollback). En los sitios reales los valores almacenados **igualaban** los
  predeterminados, por lo que la migración de datos es un **no-op** (cero registros a crear; resultados de PHI
  y Capacity idénticos antes/después, verificado en los sitios de desarrollo existentes, incluido uno
  multi-Company).
  Compatibilidad con el patch histórico `init_default_capacity_hours` **sin modificarlo**. Runbook reproducible
  en el inventario privado (`frappe-infrastructure/checkpoints/`).

## [0.28.0] — 2026-12-23

### Added
- **Rol transversal `PMO Project Viewer` (solo lectura de Project).** Perfiles financieros/administrativos
  pueden **consultar y seleccionar** cualquier proyecto sin participar en él y **sin** compartición
  individual. Rol (`role.json`) + **Custom DocPerm** sobre `Project` con `read=1`/`select=1` y el resto de
  flags en `0` (`custom_docperm.json`), declarados en `hooks.py`.

### Changed
- **ADR-0002 (aislamiento P4 de Project/Task) — excepción documentada de solo lectura.** `permissions.py`
  trata a `PMO Project Viewer` como lector global **solo en Project**: exención del filtro P4 en
  `get_permission_query_conditions_project` y `read` concedido en `has_permission_project` tras las ramas
  de `share`/`write`. **No** altera write/create/delete/share ni toca Task, Baseline, Change Request u
  otros artefactos (el rol no tiene DocPerm sobre ellos). Ver `docs/adr/0002-project-task-privacy.md`
  (Addendum).

## [0.26.0] — 2026-12-09

Mejoras exclusivamente **visuales y de usabilidad**; sin cambios funcionales, de indicadores, cálculos,
consultas, permisos ni reglas de negocio.

### Added
- **Secciones colapsables en el Portafolio** (`PMO Portfolio`): las cinco secciones (salud PHI, proyectos
  por cliente, requiere atención, cronograma y la tabla completa) se expanden/contraen desde su encabezado
  (clic y teclado *Enter*/*Espacio*), con indicador de estado accesible (`aria-expanded`) y conservación del
  estado al refrescar o cambiar filtros. Estado en memoria, sin persistencia. Cambio solo de presentación:
  no toca datos, indicadores, consultas ni el orden de las secciones.

### Fixed
- **Footer de Gobernanza descentrado:** el footer institucional del Custom HTML Block del Workspace
  Gobernanza se renderiza en *shadow DOM*, al que no llega `pmo_ui.css`; se incorporan sus reglas de estilo
  en el propio bloque para que quede **centrado** e idéntico al de Portafolio, Project Control y Capacity
  Planning.

## [0.25.1] — 2026-12-05

Mejora visual del panel de Control de Proyecto y optimización de la carga del Workspace PMO.
Cambios acotados a **presentación** y **transporte de datos**; sin cambios de motores, fórmulas,
indicadores, permisos ni reglas de negocio.

### Added
- **Sistema de estilos centralizado** `pmo/public/css/pmo_ui.css` (tokens theme-aware, primitivos
  `.pmo-pc`/`.pmo-ui`, elevación, encabezados de sección), registrado en `app_include_css` y con carga
  resiliente vía `<link>` on-demand en las páginas.
- **Footer institucional único** («Powered by: Buzola - Consultoría en Negocios y Aplicaciones») en
  Project Control, Portafolio, Capacity Planning y el bloque del Workspace Gobernanza PMO.
- **`dashboard_bundle()`**: endpoint que reúne los datos de los bloques del Workspace PMO en una sola
  ejecución de `_data()` (P1), consumido por los bloques mediante un *single-flight* compartido en cliente
  (P2). Reutiliza la caché por-usuario de 60 s y la P4 existentes; **no** introduce caché nueva.

### Changed
- **Uplift visual de Project Control** (6 pestañas como unidad coherente): más espaciado, presencia de
  indicadores, pulido de tablas y armonización de encabezados, consumiendo los tokens centrales.
- **Mejora moderada de presentación del Portafolio** (elevación y encabezados con acento).
- **Carga del Workspace PMO**: los 4 bloques pasan de 6 peticiones concurrentes a 1 petición compartida,
  eliminando el *cache stampede* del primer acceso. Render y manejo de error de cada bloque sin cambios.

### Performance (benchmark Playwright — 37 proyectos, 10 corridas/escenario, objetivo)
- **Primer acceso (caché fría)** — tiempo hasta disponer de toda la información: **~19.1 s → ~3.2 s
  (-83 %)**; peticiones al dashboard **7 → 1**; bloques con error de carga **3 → 0**.
- **Acceso con caché caliente (< 60 s)** — mejora **marginal (~13 %)**: ambos ~2 s. El beneficio se
  concentra en el **primer acceso**; reaperturas dentro de la ventana de 60 s se perciben similares.

### Limitaciones observadas (pruebas manuales)
- La optimización **no modifica el motor de cálculo** (fuera de alcance); el costo de un cómputo en frío
  permanece (~2.4 s) — la ganancia proviene de eliminar los cómputos concurrentes redundantes.
- El resultado **visual** es una mejora moderada dentro del lenguaje nativo de Frappe; el footer se
  consideró **pequeño y con consistencia mejorable**, sin refinamiento adicional por decisión de alcance.

## [0.25.0] — 2026-12-03

Cierre funcional de los cinco bloques del workflow PMO (gobernanza end-to-end), riesgos **Modelo B**,
regularización **i18n** y **corrección de los indicadores de cronograma**.

### Added
- **Advertencias no bloqueantes** antes de emitir la **Línea base** y el **Acta de Cierre** (tareas no
  terminales y riesgos pendientes de evaluación/gestión), reutilizando las señales de gobernanza.
- **Riesgos — Modelo B**: ciclo integral de administración con estados derivados y catálogo ampliado.
- **Capacity Planning**: indicadores de trabajo asignado sin programar.
- **Reportes PMO**: footer compartido y cierre visual (CSS propio *scoped* `.pmo-report`).
- **Acta de Cierre**: evidencia de **fin real** (`actual_end`/`end_basis`) en el snapshot y el Print Format.

### Changed
- **Indicadores de cronograma a nivel proyecto** (`baseline_end`, `forecast_end`, deslizamientos) se derivan
  de las **tareas hoja** (fin de línea base congelado · fin previsto vigente · fin real por evidencia de
  terminación), ya no del campo nativo `Project.expected_end_date`. Se preserva la **no evaluabilidad** ante
  programación incompleta y se distingue **Completed/Cancelled**. Con cronograma completo, la dimensión
  Schedule del **PHI** vuelve a reflejar el deslizamiento; **fórmulas y ponderaciones del PHI sin cambios**.
- **i18n**: fuente de texto a **inglés canónico** + traducciones `es.po` en toda la UI (JSON de DocTypes,
  plantillas de Project Control, gobernanza, orientación, Handoff y claves de desviación).
- **PHI**: la etiqueta de la condición de riesgo se alinea al **modelo de exposición** ("Riesgo de alta
  exposición pendiente de gestión"), sin cambiar la lógica.

### Fixed
- Las **desviaciones finales** vs línea base/compromiso dejaban de calcularse en proyectos PMO (leían un
  campo nativo que PMO no gestiona).

### Notas de actualización
- Ejecutar **`bench migrate`** (schema de riesgos + 2 patches idempotentes: `rederive_risk_status`,
  `expand_risk_catalog_23`), **`bench compile-po-to-mo`** (traducciones) y **`bench build`** (assets).
- Sin cambios de `required_apps` (`erpnext`, `hrms`). **Actas y líneas base emitidas permanecen inmutables.**

### Conocido / fuera de alcance
- Aplicar una addenda genera tareas de coordinación aunque el delta sea $0 (pendiente en
  `erpnext_proposals`; **no bloquea** PMO).

## [0.24.1] — 2026-11-29

Regularización documental conforme al estándar del ecosistema. Sin cambios de código ni de comportamiento.

### Changed
- Estructura **MkDocs** con navegación completa e índices por sección (usuario / técnico / ADR).
- **CHANGELOG** retro-poblado desde los GitHub Releases históricos.
- **CLAUDE.md**: baseline real del app (versión, `required_apps`, apps del site de tests) y hostnames de
  entorno genericados a placeholders para cumplir el guard de datos de cliente del repositorio público.
- Material histórico (roadmap, inventario de rescate) movido a `working_docs/archive/`.

## [0.24.0] — 2026-11-28

Recuperación y endurecimiento de Planificación de Capacidad, nueva modalidad de **seguimiento básico**
para proyectos excluidos de gobernanza, y optimizaciones de rendimiento del motor de capacidad — todo con
**equivalencia exacta de resultados** (golden byte a byte) y **782 pruebas** en verde.

### Fixed
- **Planificación de Capacidad dejaba de mostrarse** cuando el Report `PMO Capacity Planning` quedaba con
  `prepared_report=1` (auto-activado por HRMS/Frappe a los 15 s en reportes lentos): la Page recibía
  `result=[]`. Las 3 llamadas `query_report.run` de la Page pasan a **ejecución síncrona**
  (`ignore_prepared_report: 1`), inmunes al flag, sin tocar BD.

### Added
- **Seguimiento básico para proyectos excluidos** (`pmo_governance_exempt=1`, ADR-0014 **D14**): gestión
  operativa y financiera **sin avisos automáticos PMO** en el form nativo de Project. Se suprime (solo
  presentación) el encabezado "Pendientes del proyecto", los indicadores automáticos de riesgo y la
  advertencia de desviación de fin comprometido. Se conserva el cálculo (Financial Health, PHI "Basic
  tracking", capacidad, consulta voluntaria de ejecución/riesgos, historial/baselines/compromisos) y la
  edición gobernada del fin comprometido.

### Changed / Performance
- **Opt-A — reutilizar la capacidad ya resuelta** en Availability (helper puro `_availability_from_capacity`;
  `get_availability` delega, contrato intacto).
- **Opt-C — ausencias por rango** (`_approved_leaves_range`, una consulta por empleado en vez de por día).
- **Reducción comprobada de ~39.8 % de consultas SQL** (53 emp × Day × 1 mes: 16,454 → 9,910) y **mejora
  acumulada estimada ~53 %** del tiempo de procesamiento. Sin caché ni SQL crudo; matemática del motor y
  contratos públicos sin cambios (A/C medidas con equivalencia byte a byte).

## [0.23.3] — 2026-11-27

Mejora de **semántica y presentación** de la planificación de capacidad (sin cambios en el motor de
cálculo). Hace visible el trabajo asignado que aún no tiene fechas y aclara la terminología de cara al
usuario.

### Added
- **Trabajo sin programar visible**: el reporte `PMO Capacity Planning` expone `unscheduled_hours` (horas
  asignadas sin fechas) **una sola vez por empleado**, y la página lo muestra en la cabecera del recurso con
  la aclaración "no consume capacidad libre". No entra en `planned_total`, `free` ni en las series
  temporales, y no se duplica al cambiar granularidad, agregar o exportar.
- **Separación Programado / Sin programar** en `PMO Work by Resource`: cada tarea trae el flag `scheduled`
  (resuelto en servidor) y una columna **Scheduling**; el bucket confidencial se divide en programado y sin
  programar, preservando P4 (solo horas, sin identidad). La página agrupa ambas secciones con subtotales.

### Changed
- **Terminología de capacidad** (vistas de capacidad): *Capacidad* → **Capacidad teórica**, *Planificado* →
  **Programado**, *Libre* → **Capacidad libre**, *Utilización planificada* → **Utilización programada**.
- **Gráfica agregada** de la página: tres series — Disponibilidad, Programado y **Capacidad libre**
  (punteada para distinguirla cuando coincide con Disponibilidad); se retira la serie de capacidad teórica.
- **Desglose de disponibilidad**: tooltip que explica la reducción por fines de semana, festivos y
  ausencias (capacidad teórica − no disponible = disponibilidad), reutilizando datos ya calculados.

## [0.23.2] — 2026-10-26

Fix de locale (PATCH). Corrige el offset de timezone inválido (`-0723` → `-0600`, America/Mexico_City) en
las cabeceras RFC 822 de la plantilla `pmo/locale/main.pot` (`POT-Creation-Date`/`PO-Revision-Date`); no
regenera mensajes ni toca `msgid`s. Follow-up de v0.23.1. (PR #30)

## [0.23.1] — 2026-10-26

Fix de locale (PATCH). Corrige los offsets de timezone inválidos en las cabeceras de `pmo/locale/es.po`;
incluye reconversión del guard de drift por alineación con ERPNext upstream post-16.34.2
(`validate_parent_project_dates`, campos `act_*`). (PR #29)

## [0.23.0] — 2026-10-11

**Pendientes del proyecto** (MINOR) — encabezado de excepciones accionables en el form de Project.

### Added
- Panel superior «Pendientes del proyecto»: hasta 3 excepciones accionables (PM/PMO · situación · acción),
  compositor read-only `pmo.orientation.get_orientation` (P4), corte = `today()`. Exención = operativas
  visibles, gobernanza suprimida.
- `_planning_section`: claves aditivas `total` y `schedule_incomplete`.

### Changed
- Encabezado único vía `set_headline`; se retiran los `set_intro` de baseline. 18 tests nuevos. (PR #28)

## [0.22.1] — 2026-10-10

Corrección de portabilidad de fixtures (PATCH). Alinea el filtro `fixtures` de `hooks.py` con
`fixtures/custom_field.json` (20 Custom Fields), retira dos residuos sin uso (`pmo_committed_html`,
`pmo_sec_ctrl`) y agrega el guard de regresión `test_fixture_integrity.py`. Sin cambios funcionales. (PR #27)

## [0.22.0] — 2026-10-09

**Capacity — jornada neta desde HRMS Shift** (HRMS requerido). ADR-0003/0010.

### Changed
- Capacidad por Employee = jornada neta del Shift de HRMS (Shift Assignment → `Employee.default_shift`)
  menos `Shift Type.pmo_unpaid_break_minutes`; fallback al default de PMO Settings; `None` si no hay nada.
  No consulta `PMO Capacity` (deprecado).
- **HRMS pasa a dependencia requerida** (`required_apps = ["erpnext","hrms"]`). Calendario por
  `Holiday List Assignment`.

### Added
- Reporte `PMO Resource Capacity` (origen Turno/Predeterminado/Faltante). (PR #26)

## [0.21.0] — 2026-10-07

**Schedule Constraints — SNET + FNLT** (ADR-0018). ERPNext sigue siendo el único propagador FS.

### Added
- **SNET** (write-path acotado): normaliza solo la Task que se guarda (`before_validate`), nunca propaga.
- **FNLT** (diagnóstico read-only): no mueve fechas ni bloquea; clasificador SSOT + endpoint + indicador en
  Task y contadores en Project Control.

### Changed
- Adaptación de navegación a Workspaces de Frappe v16.5+; retiro de Workspaces legacy `PMO Capacity`/`PMO
  Control`. (PR #25)

## [0.20.0] — 2026-10-05

**Schedule Intelligence** — capa de análisis de cronograma **estrictamente read-only** sobre la red nativa
`Task Depends On` (FS implícito) + calendario laboral. No crea un segundo modelo de forecast, no reprograma
y no toca la cascada FS nativa de ERPNext. Cubre el alcance del issue #9 (CPM / ruta crítica). ADR-0017.

### Added
- **ADR-0017** — fundamento (duración en días hábiles, calendario `Project.holiday_list` →
  `Company.default_holiday_list`, degradación segura), decisiones de read-only y SSOT de clasificación.
- **I.1 — Revisión del cronograma (diagnóstico de integridad)**: dependencias incoherentes (FS),
  multi-predecesora inconsistente, ciclos, tareas sin fecha de inicio/fin, día no laborable, divergencia
  hábil vs natural, deadline incumplido (plan) y reconciliación de fines. Forward pass (ES/EF) reutilizable.
- **I.2 — Holgura de tareas (Slack/Float)**: backward pass anclado en el `max EF` de la red; holgura total
  y libre; criticidad = holgura ≤ 0. Señales **separadas** del ancla: margen vs `pmo_committed_end_date` y
  deadline incumplido = `EF > pmo_deadline` (con margen al deadline).
- **I.3 — Ruta crítica**: interpretación del CPM de I.2 — secuencia(s) legible(s), múltiples ramas críticas
  (sin inventar una cadena única), periodo y duración, resaltado en el Gantt propio de Estado.
- **Calendario del cronograma (Schedule Readiness)**: indica si el cálculo es confiable en días hábiles;
  precedencia explícita Project→Company; cobertura de rango sin fallback silencioso; estados ready /
  missing / insufficient_coverage.
- **PMO Portfolio — tabla "Cronograma"**: segunda tabla read-only en la Page que consume las señales de
  Schedule Intelligence (fin pronosticado, slips, margen vs compromiso, tareas críticas, deadlines
  incumplidos, problemas de planeación, calendario) sin inflar la tabla ejecutiva existente.

### Changed
- **SSOT de clasificación**: toda severidad/estado/label/visibilidad se decide en el dominio
  (`pmo/scheduling.py`); los templates y el JS solo presentan (mapean token→clase). Sin umbrales en
  plantillas/JS.
- **Renombrado de UI a lenguaje claro** (sin jerga "red"): "Revisión del cronograma", "Holgura de tareas",
  "Tareas sin fecha de inicio o fin", "Periodo de la ruta crítica"; "Ruta crítica" se mantiene.

## [0.19.0] — 2026-09-30

Ajustes pequeños sobre Project Control y Change Control (sin tocar PHI/Financial): desviación accionable de
responsables, prioridad obligatoria en Change Requests y un acceso más visible al Project.

### Added
- **Tasks exigibles sin responsable (desviación accionable)** — `_planning_section.unassigned` ahora cuenta
  solo Tasks hoja **activas, sin ToDo abierto, con `exp_start_date` y `exp_start_date ≤ Status Date`**. Las
  tareas futuras o sin fecha de inicio ya no penalizan. `with_responsible_pct`/Planning Maturity intactos.
  Señal visible en **Project Control → Resumen** (bloque compacto de Planeación) y con la semántica
  correspondiente en el Reporte Ejecutivo / Print Format (etiquetas es-MX "exigibles").
- **Change Request Priority** — `priority` existente ahora **obligatorio** (default **Medium**; sin `severity`).
  Visible en la tabla de Change Requests del Reporte Ejecutivo y en la bandeja de Gobernanza, que **ordena**
  las desviaciones de CR **High → Medium → Low** (solo orden visual/operativo: no altera cumplimiento de
  Governance, workflow ni PHI).

### Changed
- **Acceso "Ir a proyecto"** en Project Control: la acción `Open Project` pasa a **botón secundario Frappe**
  con etiqueta **"Ir a proyecto"**; navegación sin cambios (`frappe.set_route("Form", "Project", …)`).

### Fixed
- **Normalización `datetime.date → str` del cutoff** en `build_project_control` y `get_summary_html`:
  `Project.pmo_status_date` (nativo `datetime.date`) se pasa como `str` a `build_status_report` (que exige
  `str | None`), evitando un `FrappeTypeError` (417) al abrir Resumen / imprimir en proyectos con
  `pmo_status_date`. Bug real y reproducible; con test de regresión.

## [0.18.0] — 2026-09-28

Rescate UX de PMO + evolución del Handoff a **Acta de Inicio / Charter** con autorización, gobierno del
**Fin comprometido**, y fusión de "Planificado vs Real" dentro de Estado/Cronograma.

### Added
- **Panel PMO / Ciclo de Gobernanza en Project** — pestaña "PMO" nativa en el form del Project: "Responsables
  y contexto" (PM editable + responsable operativo / contacto / Fin comprometido como campos **nativos
  read-only**, visibles con `depends_on`) y **"Ciclo de Gobernanza"** operable 2×3
  (Acta→Línea base→Riesgos→Cambios→Cierre→Revisión), reutilizando `project_governance_state` (mismo motor
  `_evaluate`). Dropdown **PMO** con acciones + "Cambiar fin comprometido".
- **PMO Project Handoff = Acta de Inicio / Charter (ADR-0014 D3 enmendado, snapshot v2)** — captura server-side
  de objetivo, alcance de alto nivel, Fin comprometido (obligatorio), checks de coordinación, readiness
  contractual/legal y **autorización formal** (`authorized_by` + confirmación explícita). PM canónico
  (`Project.pmo_project_manager`) read-only/sellado; `operational_owner`/`customer_contact` capturados en el
  Acta (contacto filtrado por Customer vía Dynamic Link) y **sincronizados al Project** en `on_submit`.
- **Cambio gobernado de Fin comprometido (ADR-0007 D6)** — endpoint `pmo.schedule_commit.change_committed_end_date`
  (autoridad PMO + motivo obligatorio); registra Version + Comment; el campo del Project es read-only.

- **Estado/Cronograma — sección "Consumo de esfuerzo por tarea"** (aditiva; secciones 1–4 intactas):
  por tarea hoja, estimado TOTAL (`Task.expected_time`) vs real ACUMULADO al corte
  (`get_actual_hours_by_task_asof`) + % consumido con barra. Funciona con o sin baseline; NO calcula
  "planificado al corte" ni prorratea `expected_time`.
- **PMO Project Health Index (PHI) v1 (ADR-0013/0013a)** — índice compuesto de salud del proyecto
  (Execution 50 · Commitment 35 · Governance 15) que **compone** señales canónicas existentes (no recalcula):
  motor puro `compute_phi` (`health.py`) + adaptador `pmo/phi.py`; gate Execution-evaluable, Model Scope /
  Evidence Coverage, y caps categóricos (techo At Risk, sin alterar el número) por inconsistencia económica,
  riesgo de alta exposición no gestionado y baseline faltante. Financial/Resources/Risk actúan como
  guardrails/condiciones (sin peso). Cronograma = **check único** con precedencia fecha comprometida →
  fin de línea base vigente → N/E. **PMO Settings** (Single) para los pesos de dimensión (Governance
  calculado). Integrado en Project Control → Resumen (bloque "Salud del proyecto" con tooltips) y Portfolio.
- **Financial Health / Salud financiera v1 (ADR-0013b)** — indicador financiero **independiente del PHI**:
  `cost_gap = comparable_cost/authorized_cost − Project.percent_complete` (avance nativo, sin recalcular; no
  EVM); estados Healthy / Cost pressure / Unfavorable / Over budget + N/A. Integrado en Resumen y Portfolio.
- **`project_economics.get_native_real_cost()`** — definición canónica única de `comparable_cost`
  (labor + externo, excluye material); de-duplicados los 5 consumidores previos (Financiera, PHI, dashboard
  económico, Closure, Financial Health), sin cambio de fórmula.
- **Project Executive Report (Print Format estándar)** — reporte ejecutivo imprimible del Project (A4
  landscape: encabezado, KPIs, distribución de Tasks por estado, horas previstas/registradas, hitos y
  avance por fase con `Task.progress` nativo), **autocontenido en Jinja** sobre campos nativos de
  Project/Task. **Único avance general = `Project.percent_complete`** (sin motor/`planned_progress`
  paralelo; sin detalle Task-by-Task ni economía). Accesible desde Project → **PMO → "Reporte para
  cliente"** (abre `/printview` con este formato).

### Changed
- Indicador de cronograma previo (`_health`) renombrado a **"Estado de cronograma"** (En plazo / Con atraso /
  Desviado) en Portfolio, Workspace y Print; **"Salud del proyecto" queda reservado al PHI** y se retiró el
  pill antiguo de la cabecera de Resumen.
- Retirada la pestaña **"Planned vs Actual"** de Project Control (absorbida por Estado/Cronograma); el
  Script Report `PMO Planned vs Actual` y su shortcut de Workspace se conservan.
- Retirado el JS legado del flujo Project→Handoff (`public/js/pmo_project_handoff.js`) y su `doctype_js`.
- Docs actualizadas: ADR-0007, ADR-0008, ADR-0011, ADR-0014, `arquitectura.md`, `fechas-comprometidas.md`,
  `planificado-vs-real.md`, `change-control.md`; nuevas guías `acta-de-inicio.md` y `cierre-y-revision.md`;
  nuevos ADR-0013 (PHI marco), ADR-0013a (calibración `phi-v1`) y ADR-0013b (Financial Health `fin-v1`).

## [0.17.0] — 2026-09-25

Governance Lifecycle completo (ADR-0014) + Risk Analysis ligero (ADR-0016). Ciclo documental de gobierno del
Project reutilizando lo existente, sin motores/aprobaciones/workflows paralelos.

### Added
- **Ciclo de Gobernanza (ADR-0014)** — `PMO Project Handoff` (transferencia), `PMO Project Closure`
  (snapshot-only, guard terminal + CR abiertos + aceptación), `PMO Post-Project Review` + child
  `PMO Lessons Learned` (mejora continua vía ToDo). Motor único `pmo/governance_inbox.py` (`_evaluate`/
  `_facts`); estado de ciclo derivado (`pmo/governance.py`, sin workflow); exclusión de gobernanza con
  autoridad PMO server-side. Dashboard transversal (`governance_board` + Custom HTML Block) e índice de
  expediente en Project Control.
- **Risk Analysis ligero (ADR-0016)** — `PMO Project Risk Assessment` + `PMO Project Risk Item` (cuestionario
  administrable `PMO Risk Question`, exposición 3×3, owner/status, reporte `PMO Project Risk Register`).

### Notes
- Residuo de BD registrado: `tabPMO Project Charter` huérfano tras reemplazar Charter por Handoff (sin impacto
  funcional; reconciliación diferida).

## [0.16.0] — 2026-09-12

Arquitectura de reporting canónica de Project Control: una fuente, muchas vistas. Introduce el contexto
canónico `build_project_control` (ADR-0011), el Reporte Ejecutivo v1, Calidad de Planeación y el **bloque
económico** que consume el contrato de `erpnext_proposals` sin recalcular economía (ADR-0012).

### Added
- **ADR-0011** — contexto canónico único `build_project_control(project, cutoff, sections, audience)`:
  compone (no recalcula) los motores de dominio; Page/HTML/PDF/Portal son consumidores.
- **Reporte Ejecutivo v1** — vista integral en la Page `PMO Control de Proyecto`, con template único
  (`templates/project_control/executive.html`) compartido con el Print Format `PMO Project Status`.
- **Calidad de Planeación** — Madurez de planeación (5 componentes evaluables) + tareas activas sin
  responsable (responsable vigente = ToDo `Open`).
- **Bloque económico (ADR-0012)** — sección `costs`:
  - Frontera opcional `pmo/project_economics.py` (import lazy a `erpnext_proposals`; `required_apps` sigue
    `["erpnext"]`); 3 estados diferenciados (`app_absent`/`no_proposal`/`inconsistent`) + ok, sin degradar
    inconsistencia a ausencia.
  - Gate económico único server-side (`can_see_project_economics`): rol {PMO Manager, PMO Executive Access,
    System Manager} **AND** Project READ, evaluado antes de componer; sin él la sección no existe en el payload.
  - `comparable_cost` (costing+purchase, vs autorizado) separado de `gross_margin_cost_basis` (+material,
    base del margen bruto nativo); margen autorizado y bruto registrado lado a lado, sin recalcular.
  - Bloque compacto en el Reporte Ejecutivo (solo Page) + pestaña **Financiera** (`financial.html` vía
    `get_financial_html`). **Excluida del Print Format/PDF** (decisión estructural).
- Documentación: `docs/adr/0011-*`, `docs/adr/0012-*`, `docs/tecnico/arquitectura.md`,
  `docs/usuario/project-control.md`. Tests: `test_project_control.py` (ampliado), `test_project_economics.py`.

### Changed
- `pmo_project_status()` converge hacia el builder canónico (wrapper delgado); `pmo/health.py` confirmado
  como fuente única de salud.
- `impact_amount`/`impact_days` de `PMO Change Request`: descripción explícita de **estimación no
  vinculante** (la valuación autoritativa vive en la Quotation).

## [0.15.0] — 2026-09-12

**PMO product UI** — tablero operativo native-first en `/desk/pmo` (MINOR).

### Added
- Sidebar PMO de acceso único (PMO · Portfolio · Project Control · Capacity Planning).
- Dashboard híbrido (7 secciones): Number Cards, donuts de salud/capacidad, top projects, "Requires
  attention", portfolio por cliente, PMO Governance, Explore. Charts solo Report-type.
- **Gantt estático imprimible** en el Print Format `PMO Project Status`; política técnica `native-first`
  documentada. P4 preservado (sin `get_all` sobre datos P4, caché por usuario). (PR #19)

## [0.14.0] — 2026-09-11

**Navegación PMO** — Pages Portfolio & Project Control + agrupación de reportes (MINOR).

### Added
- Page `pmo_portfolio` (salud multi-proyecto) sobre el Script Report `PMO Portfolio`.
- Page `pmo_project_control` (Status/Schedule · Planned vs Actual · Baseline Comparison · Change Control)
  sobre los reportes existentes; P4 respetado.
- Navegación Portfolio → Project Control → Project; Script Reports agrupados en la card **Reports**.
  Sin cambios en motores ni Capacity Planning. (PR #18)

## [0.13.0] — 2026-09-10

Ronda i18n: la app pasa a **inglés como fuente canónica** y trae su **propio catálogo español**
(`pmo/pmo/locale/es.po`), quedando autónoma en `en`/`es` sin depender de `buzola_translations`.
Sin cambios de esquema ni de lógica (la lógica compara claves internas estables; `_()`/`__()` solo
en presentación). Detalle en `docs/tecnico/i18n.md`.

### Changed
- Todo el texto visible (Python/JS/Jinja/DocType JSON/reportes/workspaces/Print Format) normalizado a
  **inglés como fuente**; el español lo aporta el catálogo propio.
- **Workflow States/Actions** de `PMO Change Request` canónicos en inglés (Draft/In Review/Approved/
  Rejected/Implemented/Closed; Send for Review/Return to Draft/Approve/Reject/Mark Implemented/Close):
  masters ingleses creados vía fixtures **sin renombrar** los compartidos con `erpnext_proposals`.
- Valores de Select propios (`priority`, `origin`) canónicos en inglés.

### Added
- Catálogo propio: `pmo/pmo/locale/main.pot` + `pmo/pmo/locale/es.po`.
- `ignore_translatable_strings_from = ["frappe", "erpnext"]` (hereda base, no duplica; **no** `hrms`).
- Marcadores `N_()` para strings que gettext no extrae solo (Workflow, Print Format, labels de reportes).
- `docs/tecnico/i18n.md`.

## [0.12.0] — 2026-09-10

Ronda "product-readiness": preparar PMO para uso/venta cerrando huecos de consumo (visión de portafolio,
captura de capacidad, salida presentable) sin nueva capa de planificación. Solo capa de reporte/navegación;
sin DocTypes/Custom Fields/esquema. Backlog diferido preservado en `docs/roadmap.md`.

### Added
- **`PMO Resource Capacity`** (Script Report) — cobertura/mantenimiento de capacidad: por recurso, capacidad
  efectiva a una fecha, **origen** (Override/Global/**Faltante**) y vigencia; scope por observador. Nuevo
  resolver único `pmo.capacity.get_capacity_detail` (`get_capacity` queda como wrapper). Ergonomía del
  formulario `PMO Capacity` (default From Date + ayuda).
- **`PMO Portfolio`** (Script Report P4) — salud multi-proyecto: una fila por Project visible (En plan/En
  riesgo/Desviado, forecast, slip vs Baseline/compromiso, vencidas, forecast>compromiso, Planned/Actual/%).
  Reutiliza `build_status_report` + esfuerzo nativo; sin motor nuevo.
- **`PMO Project Status`** (Print Format estándar Jinja, doc_type Project) — salida presentable a stakeholder
  (HTML/PDF): resumen ejecutivo + evaluación organizada de tareas **relevantes** (vencidas/slip≠0/forecast>
  deadline/hitos) con conteo de omitidas. Método Jinja `pmo.print_status.pmo_project_status`. Fechas ISO;
  agnóstico al generador PDF (wkhtmltopdf por defecto; Gotenberg vía config del site).
- **Workspace `PMO`** (landing) — punto de entrada único: shortcuts hero + cards que agrupan los reportes de
  control y capacidad + configuración. No modifica `PMO Capacity`/`PMO Control`.

### Changed
- **`docs/usuario/capacity-planning.md`** — corrige nota stale: `PMO Capacity Planning` **sí** muestra Actual
  (columnas + Util. real %); Planned y Actual no se suman.
- **`docs/roadmap.md`** — índice consolidado del backlog (entregado vs diferido con tiers).

### Notes
- Sin DocTypes/Custom Fields/esquema; requiere `bench migrate` (sincroniza reportes, Print Format y
  workspace, fixtures `is_standard`). No toca el modelo derivado de ADR-0003 ni el Print Format del cliente.

## [0.11.0] — 2026-09-09

Confiabilidad de Capacity Planning (ADR-0010, Accepted): señal de sobreasignación honesta y visibilidad de
cobertura de capacidad. Solo capa de reporte; sin esquema. **Último ciclo funcional** de la ronda; después,
revisión global de producto (backlog en `docs/roadmap.md`).

### Changed
- **`PMO Capacity Planning` — señal honesta (A):** si un recurso no tiene `PMO Capacity` vigente en el
  periodo, `capacity`/`availability`/`free`/`overallocation`/`util_planned`/`util_actual` quedan en **`None`**
  (no 0); ya **no** se marca como sobreasignado por falta de capacidad (conserva `status="capacidad faltante"`).
- **KPI *Sobreasignados*** ahora cuenta solo sobreasignación **real** (con capacidad presente).

### Added
- **KPI "Recursos sin capacidad vigente" (B):** nº de recursos **con actividad** en el periodo sin capacidad
  configurada, para detectar y corregir el hueco.
- **`docs/roadmap.md`:** backlog técnico durable con los pendientes diferidos (Tentativo/Confirmado; reservas
  #10; CPM #9; constraints SNET/FNLT/MSO/MFO; UX `pmo_planned_hours`; UX captura `PMO Capacity`) y la regla de
  revisión global posterior a v0.11.0.

### Notes
- Sin DocTypes/Custom Fields/fixtures; sin cambios a `capacity.py`/`availability.py`/`planned_load.py`;
  ADR-0003 sin modificar. No requiere `bench migrate`.

## [0.10.0] — 2026-09-09

Forecast vigente y desviaciones (ADR-0009, Accepted): el forecast es el plan vivo de ERPNext
(`expected_end_date`); PMO **no** crea un segundo motor predictivo, agrega señales de desviación al
`PMO Status Report`.

### Added
- **`PMO Status Report` — desviaciones nuevas:** deslizamiento **vs fecha comprometida**
  (`expected_end_date - pmo_committed_end_date`), conteo de **Tasks cuyo forecast excede la fecha
  comprometida** (`exp_end_date > pmo_deadline`, distinto de "vencida"), y tarjeta **"Forecast vigente
  (plan)"** con el `expected_end_date` como forecast del plan (no una segunda fecha calculada).
- **Tabla única por Task** (con baseline): fin Baseline, fin Forecast, **slip (días)**, fecha comprometida y
  marca de **vencida al corte**, ordenada por slip descendente. Subsume la antigua tabla de solo vencidas.
- **Motor** (`pmo/status_date.py`): `compute_status`/`build_status_report` amplían de forma retrocompatible
  con `slip_vs_committed_days`, `forecast_exceeds_commitment`, `tasks_vs_baseline` y `committed_end_date`.

### Notes
- `tasks_overdue_at_cutoff` (vencidas al Status Date) se mantiene como indicador diferenciado.
- Sin DocTypes/Custom Fields/esquema (`snapshot_schema_version` = 1). `PMO Planned vs Actual` intacto.
- Fuera de alcance: EAC/ETC, forecast por `progress`, EVM/CPI/SPI, CPM (#9), reservas (#10), constraints
  tipados, segunda fecha final calculada.

## [0.9.0] — 2026-09-09

Planificado vs Real (ADR-0008, Proposed): reporte de esfuerzo que responde "¿cuánto planificamos vs cuánto
hemos consumido?" por Project/Task. Es un **hueco de reporting** — los datos ya son nativos —, no una nueva
capa de planificación.

### Added
- **Report `PMO Planned vs Actual`** (Script Report `is_standard`, `ref_doctype` Project) — Planned =
  `Task.expected_time`; Actual = `Task.actual_time` (nativo) o Σ Timesheet submitted **as-of** `status_date`;
  indicadores **Variance Hours** (`Actual - Planned`) y **% Consumed** (`Actual / Planned`, guarda /0). Detalle
  por Task hoja + total de Project excluyendo `is_group` del rollup. P4 impuesto en `execute()`. Filtro
  `status_date` (default `Project.pmo_status_date`). Requiere `bench migrate` (fixture `is_standard`).
- **Helpers `as-of`** en `pmo/actual.py` (`get_actual_hours_asof`, `get_actual_hours_by_task_asof`) — corte
  inclusivo hasta el fin del día de `status_date` (`date(from_time) <= status_date`), `docstatus = 1`, SQL
  estática parametrizada. Único código nuevo de cálculo.
- **Workspace público `PMO Control`** (module PMO, `is_standard`) — punto de acceso a los reportes de
  control con shortcuts a `PMO Planned vs Actual`, `PMO Status Report`, `PMO Baseline Comparison` y
  `PMO Change Register`. Solo navegación (sin Number Cards ni charts). `PMO Capacity` queda intacto
  (dedicado a capacidad). Requiere `bench migrate`.

### Notes
- Sin motor nuevo, DocTypes, Custom Fields ni cambios a Baseline (`snapshot_schema_version` sigue en 1).
- Fuera de alcance (ADR-0008): EVM, CPI/SPI, forecast (EAC/ETC), planned time-phased/BCWS, Baseline como
  fuente del plan, Number Cards/charts.

## [0.8.0] — 2026-09-09

Gobierno avanzado del cronograma, fase 1 — **fecha comprometida** (ADR-0007, Accepted): distingue la fecha
planeada/calculada (nativa) de la fecha comprometida (compromiso de negocio/acordado).

### Added
- **`Task.pmo_deadline`** (Date, Custom Field por fixture) — fecha comprometida/límite de la tarea.
- **`Project.pmo_committed_end_date`** (Date, Custom Field por fixture) — fecha comprometida de fin del
  proyecto, distinta de `expected_end_date` (calculada).
- **Validaciones suaves** (`pmo/schedule_commit.py`, `doc_events` `Task.validate` + `Project.validate`):
  avisan si el fin planeado supera el compromiso. **No bloquean** el guardado ni el Actual/Timesheet; campos
  vacíos = sin aviso. La fecha comprometida no se desplaza automáticamente (sí puede editarse).

### Notes
- Fuera de alcance (ADR-0007): constraints tipados (SNET/FNLT/MSO/MFO), auto-reprogramación, scheduler.
  `snapshot_schema_version` sigue en 1; Baseline y Status Date sin cambios; ADR-0004/0006 sin modificar.

## [0.7.0] — 2026-09-08

Control a fecha de corte / Status Date (ADR-0006, Accepted): responde "¿cómo estaba el proyecto a una fecha
respecto de lo planeado, la línea base aprobada y lo realmente ejecutado?".

### Added
- **Status Date (Data Date)** — Custom Field `Project.pmo_status_date` (Date, fixture; requiere `bench
  migrate`). Solo `<= today` (validación en `Project.validate`, ADR-0006 D2). Lo edita el owner (P4).
- **Motor** `pmo/status_date.py` — `build_status_report(project, status_date)` (whitelisted, P4) compone a
  la fecha de corte: **Baseline** vigente (`get_effective_baseline` as-of), **Current** (`build_snapshot`,
  plan de hoy) y **Actual** (Timesheet fechado, ADR-0003, + `completed_on` como proxy). Sin reconstrucción
  de % histórico.
- **Indicadores D5** — (1) deslizamiento de fecha final Baseline vs Current (días); (2) tareas que debían
  estar terminadas a la fecha y no lo estaban; (3) Actual hours acumuladas a la fecha; (4) conteos simples
  (previstas/completadas).
- **Reporte** `PMO Status Report` — Script Report **P4-safe** (por delegación en `build_status_report`);
  filtros `project` + `status_date` (default desde `pmo_status_date`, tope `today`); resumen = indicadores
  D5, detalle = tareas vencidas no terminadas.

### Notes
- Fuera de alcance (ADR-0006 D6): EVM/forecast, CPM (#9), reservas de capacidad (#10), comparación completa
  Planificado vs Real de horas, avance % histórico y fecha futura. ADR-0004/0005 sin cambios.

## [0.6.1] — 2026-09-08

### Fixed
- **CHANGELOG** — corrige la sección `[0.6.0]`, que había quedado como "En preparación / Release no
  publicado" con un apartado "Planned (aún no realizada)", cuando `v0.6.0` ya fue implementada y
  publicada (tag `v0.6.0` + GitHub Release). Sin cambios funcionales.

## [0.6.0] — 2026-09-08

Integrated Change Control (ADR-0005): gestión de cambios sobre el `Project` nativo de ERPNext, integrada
con el contrato publicado de `erpnext_proposals v0.22.0`.

### Added
- **DocType `PMO Change Request`** (submittable, `PMO-CR-.#####`) + **Workflow nativo**
  (Borrador → En Revisión → Aprobado/Rechazado → Implementado → Cerrado) que **gobierna** el cambio, con
  permisos **P4** (owner-only en las decisiones de aprobación; acceso ejecutivo read-only). Impacto
  estructurado mínimo (prioridad, checks scope/schedule/effort/commercial/risk, deltas horas/días/monto).
- **Integración con `erpnext_proposals v0.22.0`** por delegación (`pmo/change_control.py`, feature-detection
  vía `frappe.get_attr`): crear addenda comercial (`create_addendum_quotation`) y aplicar la addenda al
  **Project existente** (`apply_addendum_to_project`) — nunca crea otro Project. Acción `crear_addenda` +
  botón "Crear addenda comercial". `Ganada ≠ Aplicada`; aplicación explícita; `applied_*` solo tras éxito.
  Precondición: `erpnext_proposals >= 0.22.0`.
- **Comparador Baseline↔Baseline** — `pmo/compare.py` (`compare_snapshots` puro + `compare_baselines`
  whitelisted P4) y **Script Report `PMO Baseline Comparison`** (una fila por diferencia atómica).
- **Change Register** — Report Builder **P4-safe** (`permission_query_conditions`).
- **Gate de baseline vigente** al formalizar (`baseline_before` congelada); `baseline_before`/
  `baseline_after` del lado del CR (muchos CR → una misma `baseline_after`). **Aprobado ≠ Aplicado ≠
  Implementado**; persistencia post-submit vía `allow_on_submit` (sin bypass).

### Changed
- **Membresía de Project derivada nativa** (`owner + DocShare(Project) + ToDo`) — ADR-0002 revisado.
  DocShare honra sus flags read/write; el owner comparte su propio Project.

### Removed
- **`PMO Project Member`** y el Custom Field `Project-pmo_members` — retirados del código y de las fixtures
  **sin migration patch** (regla del proyecto). Instalación nueva limpia por construcción; los sitios de
  desarrollo existentes se limpian con una operación one-off manual (no distribuida).

### Docs
- **ADR-0005 — Integrated Change Control (Accepted)**; **ADR-0002** revisado; `docs/tecnico/arquitectura.md`
  y `docs/usuario/change-control.md`.

## [0.5.0] — 2026-09-05

### Added
- **Schedule Governance sobre Task (ADR-0004 D1/D2/D3)** — mixin `pmo.overrides.PMOTaskScheduleMixin` vía
  `extend_doctype_class` que redefine **solo** `validate_parent_expected_end_date` y
  `validate_parent_project_dates`: las fechas de summary/`is_group` y `Project.expected_*` pasan a ser
  forecast/envelope **no vinculantes** y el **Actual** (Timesheet) **nunca se bloquea**. Upgrade-safe (no
  copia el cuerpo upstream `7b0df4b`) + guard de drift. `validate_dates()` y el resto de Task quedan nativos.
- **DocType `PMO Project Baseline` (ADR-0004 D4–D7)** — submittable (autoname `PMO-BL-.#####`) que congela
  el plan de un Project como referencia aprobada (**Schedule / Operational Planning Baseline**).
  - **Lineage lineal** (configuration control): `baseline_type` (Original/Approved Change/Replan) +
    `supersedes_baseline`; una sola Original válida por Project, `revision` única, sustituir la cabeza
    vigente Submitted/no-Cancelada, sin ciclos/bifurcación; **`effective_date` monótona en la cadena** y
    **cancelación solo de la cabeza** (no cancelar una baseline con sucesor no-cancelado). Sin `is_current`
    (derivado) ni `change_request`.
  - **Aprobación en Submit**: `approved_by`/`approved_at` (fijados en `before_submit`) + `snapshot_at`.
  - **Snapshot canónico** determinista (`pmo/baseline.py`): WBS por `task_id`+`parent_task`+`wbs_order`
    (no `lft/rgt`), `description`, fechas/horas/estado, `depends_on`, assignments
    `{user, employee, override_hours, effective_hours}` (override solo si `pmo_planned_hours>0`);
    `snapshot_schema_version`=1 + `snapshot_hash` sha256. **Preflight ligero** (warnings; bloquea solo ante
    reparto de horas inconsistente). `get_effective_baseline(project, as_of)` (Opción B, sin future-effective).
  - **P4 (ADR-0002/0004 D7)**: read = `is_project_visible`; write/submit/cancel = **owner** del Project;
    `PMO Executive Access` read-only; `PMO Manager` sin acceso; `permission_query_conditions` en listados.
- Tests: `test_schedule_governance.py` (6) y `test_project_baseline.py` (12). **Suite 149/149.**

### Changed
- **ADR-0004 aceptado** (`Proposed` → `Accepted`): la implementación confirma sus decisiones. Comparación de
  snapshots (Baseline vs Current / Baseline vs Baseline) queda diferida (issue #5).

## [0.4.0] — 2026-09-05

### Added
- **PMO Capacity Page** (`capacity_planning`, arquitectura D) — pantalla Desk dedicada, UX principal de
  Capacity Planning (estilo MS Project). Consume los Script Reports P4-safe vía
  `frappe.desk.query_report.run` (P4 per-usuario) + endpoint `pmo.capacity_page.get_resources`; el cliente
  no recalcula ni reconstruye P4. Gráficas con `frappe.Chart` (sin infraestructura frontend nueva).
  - **Selector de Empleados** (buscador, multiselección, Todos/Limpiar, selección persistente entre vistas).
  - Controles **Desde/Hasta** + escala **Día/Semana/Mes** (unidad fija Horas), visibles en el contenido.
  - **Cinco vistas:** **Mapa de calor de capacidad** (util. planificada por empleado×periodo),
    **Uso de recursos** (detalle Capacity/Availability/Planned/Free/Utilización), **Uso de recursos por
    proyecto** (un empleado; matriz Proyecto×periodo), **Disponibilidad restante** (Free; Availability=0 →
    estado propio), **Trabajo por recurso** (un empleado; jerarquía Proyecto→Tarea con fechas/estado).
- **Vistas de Capacity Planning — Script Reports** (base P4 que consume la Page) sobre el motor v0.3.0,
  sin recalcular; enmascarado P4 dentro de cada `execute()`:
  - **`PMO Capacity Planning`** (extendido): granularidad **Total** (Centro de recursos), columnas
    `designation`/`department`, **gráfica** (Availability vs Planned total; agregada por Employee sin
    filtro), **`report_summary`** (Recursos, Sobreasignados, Utilización) y **formatter** de
    sobreasignación (util <80 normal / 80–100 ámbar / >100 rojo; overallocation>0 y free<0 en rojo).
  - **`PMO Resource Usage by Project`**: árbol Employee→Project; visibles identificados, no-visibles en
    una fila `Comprometido (confidencial)`, bucket `Sin proyecto`; `Total = visibles + Sin proyecto +
    confidencial`. **Ampliación temporal P4-safe:** con `granularity = Day/Week/Month`, `execute()`
    expone Planned por proyecto y periodo (matriz Proyecto×periodo, solo Planned); la ruta previa **sin
    `granularity` permanece compatible** (totales).
  - **`PMO Work by Resource`**: tareas por recurso con **doble boundary Task≠Project**
    (`is_task_visible` canónico, incluye DocShare); `planned_hours` del periodo; Task no visible →
    agregado confidencial; sin Actual por Task.
  - **Workspace `PMO Capacity`** (navegación shortcuts-only): 3 shortcuts a los reports; sin
    `charts`/`number_cards`.
  - Helpers internos `get_planned_load_by_task`, `get_actual_by_project`, `permissions.is_task_visible`,
    `pmo.capacity_page.get_resources`.
- Tests: `test_capacity_page.py` (incluye el **camino real** de la Page `query_report.run` como Employee
  normal) y `TestResourceUsageTemporal` (Day/Week/Month, P4, totales) en `test_resource_usage.py`.
  Suite **131/131 OK**.

### Changed
- **ADR-0003 aceptado** (`Propuesto` → `Aceptado`): D6 (matiz `Actual`), D7 (modo temporal del report),
  **D8** (arquitectura de presentación Page + Script Reports; spike de Insights descartado para datos P4
  por-observador: caché de query no aislada por observador y sin embedding inline con sesión Desk) y
  **D9** (`Actual` y vista futura).

### Security
- **Regla P4 de presentación:** los KPIs/gráficas se materializan **dentro** del Script Report o
  per-usuario en la Page (sin caché compartida). Prohibido Dashboard Chart / Number Card `type=Report`
  sobre reports enmascarados (`@cache_source` con clave `chart-data:{name}` sin usuario → fuga entre
  usuarios); **Insights** tampoco (su caché de query es observer-agnóstica). Workspace `public=1` =
  **compartido**, restringido por `roles` (no acceso universal).

### Reservado (pendiente futuro, NO implementado)
- Las cinco vistas actuales **no muestran `Actual`** (el backend lo sigue derivando y enmascarando con P4).
  La comparación **Planned vs Actual** se reserva a una futura vista separada **`Planificado vs Real`**
  (*Cumplimiento de planificación*); su fórmula de cumplimiento se definirá al implementarla. No
  modificará motor/Planned/Actual/P4 ni las vistas actuales.

### Docs
- ADR-0003 (Vistas + reglas P4 de presentación + D8/D9), `docs/tecnico/arquitectura.md`,
  `docs/usuario/capacity-planning.md`.

## [0.3.0] — 2026-09-03

### Added
- **Capacity Planning (ADR-0003)** — planificación de capacidad **derivada** de Task + Assignment, sin
  sistema paralelo de asignaciones.
  - **`PMO Capacity`** — capacidad horas/día efectivo-datada (global + override por Employee), resolución
    única `get_capacity` (sin 8h implícitas), validación valor>0 y unicidad scope+`from_date`.
  - **Availability** (derivada) — Capacity − festivos (Holiday List) − Leave aprobada (**HRMS opcional**).
  - **Planned Load** (derivada) — reparte `Task.expected_time` entre asignados activos (`ToDo` Open);
    horas por asignado con override opcional **`ToDo.pmo_planned_hours`** (1/N/overrides + remanente;
    inconsistencias reportadas, sin pérdida silenciosa); distribución diaria respetando Holiday List;
    bridge `Employee.user_id` fail-closed. Retornos estructurados (`issues`/`unscheduled`/`unmapped`).
  - **Actual** (derivada) — horas de Timesheet con la semántica oficial de `daily_timesheet_summary`
    (docstatus=1, `hours`, bornes `from_time`/`to_time`). Planned y Actual nunca se suman.
  - **Reporte `PMO Capacity Planning`** (Script Report) — fila `Employee × periodo` con Capacity,
    Availability, Planned/Actual (visible + `Comprometido (confidencial)` agregado), Libre,
    Sobreasignación y utilizaciones; granularidad Day/Week/Month. **Enmascarado P4 server-side**: los
    proyectos fuera del boundary del observador nunca se enumeran ni se envían al cliente.
  - Se descartó el enfoque inicial (DocTypes `PMO Resource Allocation` + `PMO Allocation Day`) por
    duplicar Task + Assignment (ver ADR-0003, revisión 2026-09-03).

### Docs
- `docs/tecnico/arquitectura.md` (sección Capacity Planning) y `docs/usuario/capacity-planning.md`.

## [0.2.0] — 2026-09-02

### Added
- **Privacidad de Project/Task (P0)** — aislamiento fail-closed: Project y Task privados por defecto.
  - Visibilidad por **owner / `PMO Project Member` / `PMO Executive Access` / DocShare**; una Task
    hereda la frontera de su Project, y la asignación directa (ToDo) da acceso **solo a esa Task**.
  - Enforcement por hooks nativos **sin tocar DocPerms**: `permission_query_conditions` (listados,
    Gantt, calendario, búsquedas, API) + `has_permission` (documento único/URL). SHARE manual
    restringido a `PMO Executive Access`/`Administrator` por el mismo hook (`ptype="share"`), sin
    Custom DocPerm; `assign_to` sin auto-share.
  - Política de WRITE: owner (Project + Tasks), member (Tasks del Project), assignee (su Task);
    `PMO Executive Access` solo lectura; `PMO Manager` sin acceso por el rol.
  - **Cierre de vectores que ignoran `pqc`**: override de `create_duplicate_project` (check READ del
    origen) y `Custom Role` que restringe los reports `Project Summary`, `Delayed Tasks Summary` y
    `Project wise Stock Tracking` a `PMO Executive Access`/`Administrator`. Global Search verificado.
  - Nuevos objetos: child DocType `PMO Project Member` (+ Custom Field `Project-pmo_members`), roles
    `PMO Manager` y `PMO Executive Access`, fixtures (`custom_field`, `role`, `custom_role`).
  - Tests: `test_privacy_{read,write,share,reports}.py`. Decisiones en ADR-0002 (D1–D11).

### Docs
- `docs/tecnico/arquitectura.md` (sección Privacidad P0) y `docs/usuario/privacidad-proyectos.md`.

## [0.1.1] — 2026-09-02

### Added
- ADR-0002 (Project/Task Privacy y Security Boundary) y ADR-0003 (Resource Capacity and Planned
  Allocation) como decisiones arquitectónicas base (estado Propuesto). Solo documentación; sin cambios
  de código ni de esquema.

## [0.1.0] — 2026-08-16

### Added
- Gantt de `Task` ordenado automáticamente por jerarquía (`lft ASC`), no por fechas, vía
  `doctype_calendar_js` (sin tocar core; solo afecta Task > Gantt).
- Importador administrativo de Tags nativos desde CSV (Page `tag_import`): Dry Run sin escritura,
  Aplicar con validación global todo-o-nada, idempotente, con desglose por documento.
- ADR-0001 y documentación técnica/usuario.

## [0.0.1] — 2026-08-14

### Added
- Scaffold inicial del app
- Integración con frappe-infrastructure (symlink `.claude/commands`, CLAUDE.md referencial)
- CI + linter (`.github/workflows/ci.yml`, `linter.yml`)
- `required_apps = ["erpnext"]`
