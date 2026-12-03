# Copyright (c) 2026, Consultoria en Negocios y Aplicaciones and contributors
# For license information, please see license.txt

"""ADR-0016 R1 — expansión del catálogo de preguntas de riesgo (11 → 23).

Re-ejecuta la siembra IDEMPOTENTE: inserta SOLO los `code` nuevos del catálogo (EXT-02/03, SCO-02/03,
SCH-02/03, COST-02/03, RES-02/03, STK-02/03) que aún no existan en el sitio. NO sobrescribe ediciones del
administrador (preguntas existentes intactas) NI altera evaluaciones históricas (cada `PMO Project Risk
Assessment` conserva su snapshot). Es un patch NUEVO porque un patch ya ejecutado (`seed_risk_questions`)
no vuelve a correr al agregar preguntas al seed: así se garantiza la distribución del catálogo ampliado
tanto en instalaciones nuevas como en sitios ya migrados."""

from pmo.setup.risk_catalog import seed_risk_questions


def execute():
	seed_risk_questions()
