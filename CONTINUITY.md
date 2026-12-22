# CONTINUITY.md — pmo

**Fecha:** 2026-12-22
**Rama activa:** `feat/pmo-project-control-plazos-y-copys` (base `version-16` @ v0.26.0 → objetivo PR **v0.27.0**, MINOR)
**Tarea actual:** cierre `/ship pr` de la preparación funcional de PMO para la sesión integral del cliente.

---

## Recuperación rápida

Estoy cerrando por `/ship pr` la rama `feat/pmo-project-control-plazos-y-copys` hacia `version-16`
(objetivo **v0.27.0**, MINOR). Cambios exclusivamente de presentación/metadata, validados en GUI por el
usuario en los sitios locales de desarrollo (8410 y 8412).

Contenido del PR (commit `6842a01`):
- **Estado/Cronograma:** barra de cumplimiento de plazos (inicio/fin previsto + fecha comprometida) con
  margen (verde) / desviación (rojo) en días naturales; indicador de corte efectivo (consulta actual vs.
  fecha anterior).
- **Estado/Cronograma:** pie de conciliación "Horas registradas sin tarea" en Esfuerzo por tarea.
- **Homologación** de etiquetas/descripciones de responsables (pestaña PMO + Acta de inicio) y de la
  fecha de corte; traducciones es-MX; diálogo "Cambiar fecha comprometida de finalización".
- Bump 0.27.0 (MINOR). Sin cambios en motores de planeación/capacidad/costos/gobernanza.

Plan: `/ship pr` (bump + CONTINUITY + doc-review + tests) → push + PR → CI → **DETENER antes del merge**.

---

## Estado actual

### Ya cerrado
- Implementación + bump commiteados (`6842a01`): 7 archivos aprobados.
- Traducciones compiladas (`compile-po-to-mo`) + `build`; `migrate` + `clear-cache` aplicados en 8410 y 8412 (autorizado).
- Validación visual del usuario en 8410/8412: aprobada.
- Tests: `test_project_control` (44), `test_status_date` (14), `test_committed_change` (9) — OK.

### En progreso
- `/ship pr`: push + creación del PR hacia `version-16`; reporte de CI. Detener antes del merge.

---

## Pendientes funcionales (retomar DESPUÉS de la reunión)

1. **Sincronizar documentación de usuario** con los nuevos copys y los elementos nuevos de
   Estado/Cronograma. Afecta: `docs/usuario/status-date.md`, `fechas-comprometidas.md`,
   `acta-de-inicio.md`, `planificado-vs-real.md`, `project-control.md`, `reporte-status-presentable.md`,
   `index.md`. Diferido: las etiquetas no son visibles hasta aplicar `bench migrate` por sitio; se
   sincroniza junto con ese rollout.
2. **Consistencia multimoneda** (issue [#44](https://github.com/luisrms69/pmo/issues/44)): verificar
   USD ingreso / MXN costo, conversión a base y márgenes. Riesgo pendiente, no defecto confirmado.
3. **Rollout de copys** a otros sitios/entornos: requiere `bench migrate` (metadata) donde aplique.
4. **"Responsable de tarea"**: no existe campo PMO (asignación nativa vía ToDo). Si se quiere una
   etiqueta/campo propio, es decisión futura (no implementado en este PR).
5. **Costos comprometidos por OC**: ni ERPNext (`total_purchase_cost`) ni PMO reflejan compromisos de
   Purchase Order (solo costo facturado). Evaluar si se desea un indicador de comprometido.
6. **Diferidos explícitos del usuario:** filtro de recursos *Marketable* y la incidencia de asignación
   desde edición rápida — NO abordar aún.
7. **Regularización de CTC** (costo laboral por empleado): fuera de alcance; en snapshots locales de
   staging/prod los empleados no tienen `ctc` configurado.

### Operativos para la reunión (datos, no código)
- Registrar horas **con Task** seleccionada para que aparezcan por tarea en Estado/Cronograma.
- Compras: capturar el **importe real** en la Purchase Invoice (los documentos de PROJ-0086 quedaron en 0).

---

## Decisiones vigentes
- Alcance congelado: solo los cambios aprobados en esta revisión. Versionado/CONTINUITY/doc/tests son artefactos del procedimiento.
- SemVer **MINOR** (0.26.0 → **0.27.0**): nueva visualización de cumplimiento de plazos (funcionalidad visible).
- Presentación pura: la barra y la conciliación reutilizan los valores que PMO ya calcula; no tocan motores.
- Moneda de PMO Financiera = `Company.default_currency` (derivada, no hardcoded).
- **Merge = acción manual del usuario** en GitHub (Squash & Merge); este `/ship pr` se detiene antes del merge.

---

## No tocar
- `working_docs/revision-workflow-iso-ipa.md` (untracked pre-existente, ajeno a la rama).
- Motores de planeación, capacidad, costos laborales/CTC y gobernanza.

---

## Información faltante
- Ninguna conocida para abrir el PR. El `migrate` de rollout en otros entornos queda para después de la reunión.
