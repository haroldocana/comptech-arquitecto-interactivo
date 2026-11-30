from io import BytesIO
from xml.sax.saxutils import escape

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ai_engine import mermaid_a_png_bytes


def _normalizar_propuesta(data: dict) -> dict:
    meses = max(1, int(data.get("horizonte_meses") or 12))
    data["horizonte_meses"] = meses
    herramientas = data.get("desglose_herramientas_y_soporte") or []

    total_impl = 0.0
    total_cons_m = 0.0
    total_sop_m = 0.0
    total_cons_h = 0.0
    total_sop_h = 0.0

    for h in herramientas:
        impl = float(h.get("costo_implementacion_usd") or 0.0)
        cons_m = float(h.get("costo_consumo_mensual_usd") or 0.0)
        sop_m = float(h.get("costo_soporte_mensual_usd") or 0.0)
        sub_h = round(impl + (cons_m + sop_m) * meses, 2)

        h["costo_implementacion_usd"] = round(impl, 2)
        h["costo_consumo_mensual_usd"] = round(cons_m, 2)
        h["costo_soporte_mensual_usd"] = round(sop_m, 2)
        h["subtotal_horizonte_usd"] = sub_h

        total_impl += impl
        total_cons_m += cons_m
        total_sop_m += sop_m
        total_cons_h += cons_m * meses
        total_sop_h += sop_m * meses

    fases_inv = data.get("inversion_por_fase_punta_a_punta") or []
    total_fases = 0.0
    for f in fases_inv:
        costo_f = round(float(f.get("costo_implementacion_fase_usd") or 0.0), 2)
        f["costo_implementacion_fase_usd"] = costo_f
        f["duracion_semanas"] = round(float(f.get("duracion_semanas") or 0.0), 1)
        f["horas_ingenieria"] = round(float(f.get("horas_ingenieria") or 0.0), 1)
        total_fases += costo_f

    rubros = data.get("rubros_financieros") or []
    tco_rubros = 0.0
    for r in rubros:
        cant = float(r.get("cantidad_o_horas") or 0.0)
        unit = float(r.get("costo_unitario_usd") or 0.0)
        sub = round(cant * unit, 2)
        r["cantidad_o_horas"] = cant
        r["costo_unitario_usd"] = unit
        r["subtotal_usd"] = sub
        tco_rubros += sub

    if herramientas:
        tco_base = round(total_impl + total_cons_h + total_sop_h, 2)
        cons_blindado_m = round(total_cons_m * 1.15, 2)
        cons_blindado_h = round(total_cons_h * 1.15, 2)
        tco_blindado = round(total_impl + cons_blindado_h + total_sop_h, 2)

        data["total_implementacion_usd"] = round(total_impl, 2)
        data["consumo_base_mensual_usd"] = round(total_cons_m, 2)
        data["consumo_blindado_mensual_usd"] = cons_blindado_m
        data["total_consumo_horizonte_usd"] = round(total_cons_h, 2)
        data["total_consumo_blindado_horizonte_usd"] = cons_blindado_h
        data["total_soporte_horizonte_usd"] = round(total_sop_h, 2)
        data["tco_total_usd"] = tco_base
        data["tco_blindado_total_usd"] = tco_blindado
    else:
        tco_base = round(total_fases + total_rubros, 2)
        data["total_implementacion_usd"] = round(total_fases, 2)
        data["consumo_base_mensual_usd"] = 0.0
        data["consumo_blindado_mensual_usd"] = 0.0
        data["total_consumo_horizonte_usd"] = 0.0
        data["total_consumo_blindado_horizonte_usd"] = 0.0
        data["total_soporte_horizonte_usd"] = 0.0
        data["tco_total_usd"] = tco_base
        data["tco_blindado_total_usd"] = tco_base

    return data


def generar_docx_bytes(data: dict, meta_cliente: dict | None = None) -> bytes:
    prop = _normalizar_propuesta(dict(data))
    meses = prop["horizonte_meses"]
    doc = Document()

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)

    p_marca = doc.add_paragraph()
    r_marca = p_marca.add_run("COMPTECH · comptech-arquitecto-interactivo")
    r_marca.bold = True
    r_marca.font.size = Pt(11)
    r_marca.font.color.rgb = RGBColor(79, 70, 229)

    p_tit = doc.add_paragraph()
    r_tit = p_tit.add_run(prop.get("titulo_propuesta") or "Propuesta Técnica, Operativa y Financiera")
    r_tit.bold = True
    r_tit.font.size = Pt(20)
    r_tit.font.color.rgb = RGBColor(15, 23, 42)

    sub_info = []
    if meta_cliente and meta_cliente.get("cliente_nombre"):
        sub_info.append(f"Cliente: {meta_cliente['cliente_nombre']}")
    if meta_cliente and meta_cliente.get("pais_moneda"):
        sub_info.append(f"Moneda/Región: {meta_cliente['pais_moneda']}")
    if meta_cliente and meta_cliente.get("usuario_email"):
        sub_info.append(f"Elaborado por: {meta_cliente['usuario_email']}")
    sub_info.append(f"Horizonte: {meses} meses")
    p_meta = doc.add_paragraph(" | ".join(sub_info))
    p_meta.runs[0].font.size = Pt(9.5)
    p_meta.runs[0].font.color.rgb = RGBColor(100, 116, 139)

    doc.add_paragraph()

    doc.add_heading("Índice del Documento", level=1)
    for item in [
        "1. Resumen Ejecutivo, Tarifario Fase 0 y Modelo BOOST / HITL",
        "2. Ingesta de Documento / RFP: Extracción, Faltantes, Mapeo y Cuestionario",
        "3. Arquitectura Técnica (IA, ML, Ciber, Backup/Nube, Migración y OT/IoT)",
        "4. Proceso Explicativo de Implementación (Metodología TCO FinOps/TBM y SOPs)",
        "5. Auditoría de Brechas ('Factores al Descubierto')",
        "6. Comparativa de Nubes Públicas y TDR / Licitación",
        "7. Análisis Competitivo y Ventaja Comercial",
        "8. Marco Normativo ISO y Metodología Punta a Punta (5 Fases)",
        "9. Estándares Corporativos de Entrega (RACI, SIB/Normativa, Capacitación, Hypercare y Paquete)",
        "10. Diagrama de Arquitectura, Flujo de Procesos y Dirección de Arte Técnico",
        "11. Auditoría y Ratificación Costo-Beneficio",
        "12. Tablas Financieras: TCO Metodológico, Herramientas, Fases y TCO Base / Blindado (+15%)",
    ]:
        doc.add_paragraph(item, style="List Number")

    doc.add_heading("1. Resumen Ejecutivo, Tarifario Fase 0 y Modelo BOOST / HITL", level=1)
    doc.add_paragraph(prop.get("resumen_ejecutivo") or "")
    if prop.get("tarifario_fase0_diagnostico"):
        p_tar = doc.add_paragraph()
        p_tar.add_run("Tarifario Oficial de Consultoría (Fase 0): ").bold = True
        p_tar.add_run(str(prop.get("tarifario_fase0_diagnostico")))
    p_cls = doc.add_paragraph()
    p_cls.add_run("Clasificación / Alcance: ").bold = True
    p_cls.add_run(prop.get("clasificacion_modulo_y_nivel_ia") or "")

    boost = prop.get("modelo_ejecucion_boost") or {}
    if boost:
        p_b = doc.add_paragraph()
        if boost.get("esquema_comercial_y_marketplace"):
            p_b.add_run("Esquema Comercial / Private Offer / Turnkey: ").bold = True
            p_b.add_run(str(boost.get("esquema_comercial_y_marketplace")) + "\n")
        if boost.get("dimensionamiento_agentico_y_hitl"):
            p_b.add_run("Flujo Agéntico, RAG y Compuerta HITL: ").bold = True
            p_b.add_run(str(boost.get("dimensionamiento_agentico_y_hitl")) + "\n")
        if boost.get("integraciones_identidad_y_conectores"):
            p_b.add_run("Identidad, Seguridad y Conectores: ").bold = True
            p_b.add_run(str(boost.get("integraciones_identidad_y_conectores")))

    ing = prop.get("ingesta_documento_cliente") or {}
    if ing:
        doc.add_heading("2. Ingesta de Documento / RFP: Extracción, Faltantes, Mapeo y Cuestionario", level=1)
        ext_rows = ing.get("tabla_resumen_extraccion") or []
        if ext_rows:
            doc.add_heading("2.1 Resumen de Datos Extraídos del Levantamiento", level=2)
            tbl_ext = doc.add_table(rows=1, cols=3)
            tbl_ext.style = "Table Grid"
            for idx, h in enumerate(["Categoría", "Dato Extraído", "Observación / Fuente"]):
                tbl_ext.rows[0].cells[idx].text = h
            for er in ext_rows:
                cells = tbl_ext.add_row().cells
                cells[0].text = str(er.get("categoria", ""))
                cells[1].text = str(er.get("dato_extraido", ""))
                cells[2].text = str(er.get("observacion_o_fuente", ""))

        faltantes = ing.get("datos_faltantes_en_el_levantamiento") or []
        if faltantes:
            doc.add_heading("2.2 Datos Faltantes en el Levantamiento y Supuestos Conservadores", level=2)
            for df in faltantes:
                doc.add_paragraph(f"Dato faltante / supuesto: {df}", style="List Bullet")

        mapeos = ing.get("mapeo_estricto_portafolio") or []
        if mapeos:
            doc.add_heading("2.3 Mapeo Estricto al Portafolio Oficial", level=2)
            tbl_mp = doc.add_table(rows=1, cols=3)
            tbl_mp.style = "Table Grid"
            for idx, h in enumerate(["Marca / Recurso en Documento", "Solución Catálogo Oficial", "Justificación"]):
                tbl_mp.rows[0].cells[idx].text = h
            for mp in mapeos:
                cells = tbl_mp.add_row().cells
                cells[0].text = str(mp.get("marca_o_recurso_origen", ""))
                cells[1].text = str(mp.get("solucion_portafolio_oficial", ""))
                cells[2].text = str(mp.get("justificacion_y_consideraciones", ""))

        cuest = ing.get("cuestionario_aclaracion_cliente") or []
        if cuest:
            doc.add_heading("2.4 Cuestionario de Aclaración para el Cliente", level=2)
            for idx_q, q in enumerate(cuest, start=1):
                doc.add_paragraph(f"{idx_q}. {q}", style="List Number")

    doc.add_heading("3. Arquitectura Técnica (IA, ML, Ciber, Backup/Nube, Migración y OT/IoT)", level=1)
    doc.add_paragraph(prop.get("arquitectura_tecnica_detallada") or "")
    p_sec = doc.add_paragraph()
    p_sec.add_run("Esquema de Ciberseguridad: ").bold = True
    p_sec.add_run(prop.get("esquema_ciberseguridad_aplicado") or "")

    doc.add_heading("4. Proceso Explicativo de Implementación (Metodología TCO FinOps/TBM y SOPs)", level=1)
    doc.add_paragraph(prop.get("proceso_explicativo_implementacion") or "")
    procs = prop.get("procedimientos_operativos") or []
    if procs:
        tbl_proc = doc.add_table(rows=1, cols=6)
        tbl_proc.style = "Table Grid"
        for idx, h in enumerate([
            "Código",
            "Procedimiento",
            "Módulo / Herramienta",
            "Responsable",
            "Pasos y Controles",
            "Frecuencia / Evidencia",
        ]):
            tbl_proc.rows[0].cells[idx].text = h
        for pr in procs:
            cells = tbl_proc.add_row().cells
            cells[0].text = str(pr.get("codigo_procedimiento", ""))
            cells[1].text = str(pr.get("nombre_procedimiento", ""))
            cells[2].text = str(pr.get("modulo_o_herramienta_asociada", ""))
            cells[3].text = str(pr.get("rol_responsable", ""))
            cells[4].text = str(pr.get("pasos_y_controles", ""))
            cells[5].text = str(pr.get("frecuencia_y_evidencia", ""))

    brechas = prop.get("auditoria_de_brechas") or {}
    if brechas:
        doc.add_heading("5. Auditoría de Brechas ('Factores al Descubierto')", level=1)
        if brechas.get("supuestos_y_datos_faltantes"):
            p_sup = doc.add_paragraph()
            p_sup.add_run("Supuestos y Datos Base / Faltantes: ").bold = True
            p_sup.add_run(str(brechas.get("supuestos_y_datos_faltantes")))
        for br in brechas.get("factores_al_descubierto") or []:
            doc.add_paragraph(f"Brecha al descubierto: {br}", style="List Bullet")
        for rc in brechas.get("recomendaciones_priorizadas") or []:
            doc.add_paragraph(f"Recomendación priorizada: {rc}", style="List Bullet")

    doc.add_heading("6. Comparativa de Nubes Públicas y TDR / Licitación", level=1)
    comp_items = prop.get("tdr_y_comparativa_licitacion") or []
    if comp_items:
        tbl_comp = doc.add_table(rows=1, cols=5)
        tbl_comp.style = "Table Grid"
        for idx, h in enumerate(["Opción / Nube", "Capacidades", "Seguridad / ISO", "Costos / SLA", "Recomendación"]):
            tbl_comp.rows[0].cells[idx].text = h
        for row in comp_items:
            cells = tbl_comp.add_row().cells
            cells[0].text = str(row.get("opcion_o_proveedor", ""))
            cells[1].text = str(row.get("capacidades_clave", ""))
            cells[2].text = str(row.get("cumplimiento_seguridad_iso", ""))
            cells[3].text = str(row.get("modelo_costos_sla", ""))
            cells[4].text = str(row.get("recomendacion", ""))

    comp_com = prop.get("analisis_competitivo_y_ventaja_comercial") or {}
    if comp_com:
        doc.add_heading("7. Análisis Competitivo y Ventaja Comercial", level=1)
        if comp_com.get("resumen_ventaja_comercial"):
            doc.add_paragraph(str(comp_com.get("resumen_ventaja_comercial")))
        rivales = comp_com.get("comparativa_vs_competencia") or []
        if rivales:
            tbl_riv = doc.add_table(rows=1, cols=4)
            tbl_riv.style = "Table Grid"
            for idx, h in enumerate([
                "Marca Competencia",
                "Enfoque / Fortalezas",
                "Limitaciones / Riesgos",
                "Por Qué Es Mejor la Propuesta",
            ]):
                tbl_riv.rows[0].cells[idx].text = h
            for rv in rivales:
                cells = tbl_riv.add_row().cells
                cells[0].text = str(rv.get("marca_competencia", ""))
                cells[1].text = str(rv.get("enfoque_y_fortalezas", ""))
                cells[2].text = str(rv.get("limitaciones_o_riesgos_frente_a_propuesta", ""))
                cells[3].text = str(rv.get("por_que_es_mejor_la_opcion_comptech", ""))
        for ben in comp_com.get("beneficios_clave_para_el_cliente") or []:
            doc.add_paragraph(f"Beneficio clave: {ben}", style="List Bullet")
        if comp_com.get("recomendacion_comercial_final"):
            p_rec = doc.add_paragraph()
            p_rec.add_run("Recomendación Comercial Final: ").bold = True
            p_rec.add_run(str(comp_com.get("recomendacion_comercial_final")))

    doc.add_heading("8. Marco Normativo ISO y Metodología Punta a Punta (5 Fases)", level=1)
    iso_items = prop.get("marco_normativo_iso") or []
    if iso_items:
        tbl_iso = doc.add_table(rows=1, cols=3)
        tbl_iso.style = "Table Grid"
        for idx, h in enumerate(["Norma ISO", "Controles Técnicos", "Entregables Documentales"]):
            tbl_iso.rows[0].cells[idx].text = h
        for iso in iso_items:
            cells = tbl_iso.add_row().cells
            cells[0].text = str(iso.get("norma", ""))
            cells[1].text = str(iso.get("controles_tecnicos", ""))
            cells[2].text = str(iso.get("entregables_documentales", ""))

    fases = prop.get("flujo_procesos_y_entrega") or []
    if fases:
        doc.add_paragraph()
        tbl_fases = doc.add_table(rows=1, cols=4)
        tbl_fases.style = "Table Grid"
        for idx, h in enumerate(["Fase", "Duración", "Actividades Clave", "Criterio de Salida"]):
            tbl_fases.rows[0].cells[idx].text = h
        for f in fases:
            cells = tbl_fases.add_row().cells
            cells[0].text = str(f.get("fase", ""))
            cells[1].text = str(f.get("duracion_estimada", ""))
            cells[2].text = str(f.get("actividades_clave", ""))
            cells[3].text = str(f.get("criterio_salida", ""))

    est_corp = prop.get("estandares_corporativos_entrega") or {}
    if est_corp:
        doc.add_heading("9. Estándares Corporativos de Entrega (Guatemala / Centroamérica)", level=1)
        if est_corp.get("alineacion_normativa_y_sib"):
            p_sib = doc.add_paragraph()
            p_sib.add_run("Alineación Normativa y SIB Guatemala (ISO 27001, NIST, PCI-DSS): ").bold = True
            p_sib.add_run(str(est_corp.get("alineacion_normativa_y_sib")))
        if est_corp.get("gestion_cambio_y_capacitacion"):
            p_cap = doc.add_paragraph()
            p_cap.add_run("Gestión del Cambio y Capacitación: ").bold = True
            p_cap.add_run(str(est_corp.get("gestion_cambio_y_capacitacion")))
        if est_corp.get("hypercare_post_implementacion"):
            p_hyp = doc.add_paragraph()
            p_hyp.add_run("Soporte Post-Implementación (Hypercare 15-30 días): ").bold = True
            p_hyp.add_run(str(est_corp.get("hypercare_post_implementacion")))
        if est_corp.get("paquete_de_entrega"):
            p_paq = doc.add_paragraph()
            p_paq.add_run("Paquete de Entrega (PDF, Presentación, Excel/CSV): ").bold = True
            p_paq.add_run(str(est_corp.get("paquete_de_entrega")))

        raci_rows = est_corp.get("matriz_raci_por_fase") or []
        if raci_rows:
            doc.add_heading("9.1 Matriz RACI por Fase", level=2)
            tbl_raci = doc.add_table(rows=1, cols=4)
            tbl_raci.style = "Table Grid"
            for idx, h in enumerate([
                "Fase / Hito",
                "Consultor (R/A)",
                "Cliente (C/I)",
                "Fabricante (S)",
            ]):
                tbl_raci.rows[0].cells[idx].text = h
            for rc in raci_rows:
                cells = tbl_raci.add_row().cells
                cells[0].text = str(rc.get("fase_o_hito", ""))
                cells[1].text = str(rc.get("consultor_r_a", ""))
                cells[2].text = str(rc.get("cliente_c_i", ""))
                cells[3].text = str(rc.get("fabricante_s", ""))

    doc.add_heading("10. Diagrama de Arquitectura, Flujo de Procesos y Dirección de Arte Técnico", level=1)
    doc.add_heading("10.1 Diagrama de Arquitectura", level=2)
    mermaid_arq = prop.get("diagrama_mermaid") or ""
    png_arq = mermaid_a_png_bytes(mermaid_arq, "arquitectura")
    if png_arq:
        doc.add_picture(BytesIO(png_arq), width=Inches(6.2))
    else:
        doc.add_paragraph("Diagrama Mermaid de Arquitectura (referencia):")
        doc.add_paragraph(mermaid_arq)

    doc.add_heading("10.2 Diagrama de Flujo de Procesos y Procedimientos", level=2)
    mermaid_flujo = prop.get("diagrama_flujo_mermaid") or ""
    png_flujo = mermaid_a_png_bytes(mermaid_flujo, "flujo")
    if png_flujo:
        doc.add_picture(BytesIO(png_flujo), width=Inches(6.2))
    else:
        doc.add_paragraph("Diagrama Mermaid de Flujo (referencia):")
        doc.add_paragraph(mermaid_flujo)

    arte_sp = prop.get("arte_y_diagramas_specs") or {}
    if arte_sp:
        doc.add_heading("10.3 Validación de Arte, Prompt Maestro Visual y Regla de Mejora", level=2)
        p_arte = doc.add_paragraph()
        p_arte.add_run("Autocrítica y Validación: ").bold = True
        p_arte.add_run(str(arte_sp.get("validacion_autocritica", "")))
        p_arte.add_run("\nPrompt Maestro para Imagen Visual (EN): ").bold = True
        p_arte.add_run(str(arte_sp.get("prompt_maestro_infografia_ingles", "")))
        p_arte.add_run("\nRegla de Mejora Sugerida: ").bold = True
        p_arte.add_run(str(arte_sp.get("regla_mejora_sugerida", "")))

    aud = prop.get("auditoria_y_ratificacion") or {}
    if aud:
        doc.add_heading("11. Auditoría y Ratificación Costo-Beneficio", level=1)
        p_aud = doc.add_paragraph()
        p_aud.add_run("Estado de Auditoría: ").bold = True
        p_aud.add_run(str(aud.get("estado_auditoria", "")))
        p_aud.add_run("\nEvaluación Anti-Exageración: ").bold = True
        p_aud.add_run(str(aud.get("evaluacion_anti_exageracion", "")))
        p_aud.add_run("\nRatificación de Implementación: ").bold = True
        p_aud.add_run(str(aud.get("ratificacion_esquema_implementacion", "")))
        p_aud.add_run("\nOpción Elegida (Mejor Costo-Beneficio): ").bold = True
        p_aud.add_run(str(aud.get("opcion_elegida_mejor_costo_beneficio", "")))
        p_aud.add_run("\nPor Qué se Elige: ").bold = True
        p_aud.add_run(str(aud.get("por_que_se_elige", "")))
        for aj in aud.get("ajustes_aplicados_a_la_lista") or []:
            doc.add_paragraph(f"Ajuste aplicado: {aj}", style="List Bullet")

    doc.add_heading("12. Tablas Financieras: TCO Metodológico, Herramientas, Fases y TCO Base / Blindado (+15%)", level=1)
    filas_tco = prop.get("tabla_tco_metodologia") or []
    if filas_tco:
        doc.add_heading("12.1 Tabla TCO (Metodología FinOps / TBM en Implementación)", level=2)
        tbl_tco_m = doc.add_table(rows=1, cols=5)
        tbl_tco_m.style = "Table Grid"
        for idx, h in enumerate([
            "Pilar TCO",
            "Metodología en Implementación",
            "Fórmula / Métrica",
            f"Monto ({meses}m) USD",
            "Control Anti-Exageración",
        ]):
            tbl_tco_m.rows[0].cells[idx].text = h
        for ft in filas_tco:
            cells = tbl_tco_m.add_row().cells
            cells[0].text = str(ft.get("pilar_tco", ""))
            cells[1].text = str(ft.get("metodologia_finops_en_implementacion", ""))
            cells[2].text = str(ft.get("formula_o_metrica", ""))
            cells[3].text = f"${float(ft.get('monto_horizonte_usd', 0)):,.2f}"
            cells[4].text = str(ft.get("control_anti_exageracion", ""))

    herramientas = prop.get("desglose_herramientas_y_soporte") or []
    if herramientas:
        doc.add_heading("12.2 Consumo y Licenciamiento por Herramienta", level=2)
        tbl_h = doc.add_table(rows=1, cols=7)
        tbl_h.style = "Table Grid"
        for idx, h in enumerate([
            "Herramienta",
            "Métrica / Nube",
            "Impl. USD",
            "Consumo/Mes",
            "Soporte/Mes",
            f"Total ({meses}m)",
            "Dictamen Auditoría",
        ]):
            tbl_h.rows[0].cells[idx].text = h
        for item in herramientas:
            cells = tbl_h.add_row().cells
            cells[0].text = str(item.get("herramienta_o_servicio", ""))
            cells[1].text = str(item.get("modulo_y_nube", ""))
            cells[2].text = f"${float(item.get('costo_implementacion_usd', 0)):,.2f}"
            cells[3].text = f"${float(item.get('costo_consumo_mensual_usd', 0)):,.2f}"
            cells[4].text = f"${float(item.get('costo_soporte_mensual_usd', 0)):,.2f}"
            cells[5].text = f"${float(item.get('subtotal_horizonte_usd', 0)):,.2f}"
            cells[6].text = str(item.get("dictamen_auditoria_herramienta", ""))

    fases_inv = prop.get("inversion_por_fase_punta_a_punta") or []
    if fases_inv:
        doc.add_heading("12.3 Inversión de Implementación por Fase (Metodología Punta a Punta)", level=2)
        tbl_fp = doc.add_table(rows=1, cols=5)
        tbl_fp.style = "Table Grid"
        for idx, h in enumerate([
            "Fase Punta a Punta",
            "Semanas",
            "Hrs Ingeniería",
            "Responsables y Entregables",
            "Costo Fase USD",
        ]):
            tbl_fp.rows[0].cells[idx].text = h
        for f_inv in fases_inv:
            cells = tbl_fp.add_row().cells
            cells[0].text = str(f_inv.get("fase_numero_y_nombre", ""))
            cells[1].text = f"{float(f_inv.get('duracion_semanas', 0)):.1f}"
            cells[2].text = f"{float(f_inv.get('horas_ingenieria', 0)):.1f}"
            cells[3].text = str(f_inv.get("responsables_y_entregables", ""))
            cells[4].text = f"${float(f_inv.get('costo_implementacion_fase_usd', 0)):,.2f}"

    rubros = prop.get("rubros_financieros") or []
    if rubros:
        doc.add_paragraph()
        tbl_fin = doc.add_table(rows=1, cols=6)
        tbl_fin.style = "Table Grid"
        for idx, h in enumerate(["Rubro", "Concepto", "Métrica / Perfil", "Cant./Hrs", "Unit. USD", "Subtotal USD"]):
            tbl_fin.rows[0].cells[idx].text = h
        for r in rubros:
            cells = tbl_fin.add_row().cells
            cells[0].text = str(r.get("rubro", ""))
            cells[1].text = str(r.get("concepto", ""))
            cells[2].text = str(r.get("detalle_metrica_o_perfil", ""))
            cells[3].text = f"{float(r.get('cantidad_o_horas', 0)):.2f}"
            cells[4].text = f"${float(r.get('costo_unitario_usd', 0)):,.2f}"
            cells[5].text = f"${float(r.get('subtotal_usd', 0)):,.2f}"

    p_tco = doc.add_paragraph()
    p_tco.add_run(
        f"\nImplementación Global: ${prop.get('total_implementacion_usd', 0):,.2f} USD | "
        f"Consumo Base/Mes: ${prop.get('consumo_base_mensual_usd', 0):,.2f} USD | "
        f"Consumo Blindado (+15%)/Mes: ${prop.get('consumo_blindado_mensual_usd', 0):,.2f} USD\n"
        f"Consumo ({meses}m): ${prop.get('total_consumo_horizonte_usd', 0):,.2f} USD | "
        f"Consumo Blindado ({meses}m): ${prop.get('total_consumo_blindado_horizonte_usd', 0):,.2f} USD | "
        f"Soporte ({meses}m): ${prop.get('total_soporte_horizonte_usd', 0):,.2f} USD\n"
        f"TCO Base ({meses}m): ${prop['tco_total_usd']:,.2f} USD | "
        f"TCO Blindado (+15%) ({meses}m): ${prop['tco_blindado_total_usd']:,.2f} USD"
    ).bold = True
    if prop.get("notas_validacion_financiera"):
        doc.add_paragraph(f"Notas financieras: {prop['notas_validacion_financiera']}")

    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def generar_pdf_bytes(data: dict, meta_cliente: dict | None = None) -> bytes:
    prop = _normalizar_propuesta(dict(data))
    meses = prop["horizonte_meses"]
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle(
        "H1Custom",
        parent=styles["Heading1"],
        fontSize=13.5,
        spaceBefore=12,
        spaceAfter=6,
        textColor=colors.HexColor("#1e1b4b"),
    )
    h2 = ParagraphStyle(
        "H2Custom",
        parent=styles["Heading2"],
        fontSize=10.5,
        spaceBefore=8,
        spaceAfter=4,
        textColor=colors.HexColor("#3730a3"),
    )
    body = ParagraphStyle(
        "BodyCustom",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        spaceAfter=6,
        textColor=colors.HexColor("#1e293b"),
    )

    story = []
    titulo = escape(prop.get("titulo_propuesta") or "Propuesta Técnica, Operativa y Financiera")
    story.append(Paragraph("<b>COMPTECH · comptech-arquitecto-interactivo</b>", body))
    story.append(Paragraph(f"<b>{titulo}</b>", styles["Title"]))
    if meta_cliente and meta_cliente.get("cliente_nombre"):
        story.append(
            Paragraph(
                f"<b>Cliente:</b> {escape(str(meta_cliente['cliente_nombre']))} | "
                f"<b>Moneda/Región:</b> {escape(str(meta_cliente.get('pais_moneda', 'USD')))} | "
                f"<b>Horizonte:</b> {meses} meses",
                body,
            )
        )
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Resumen Ejecutivo, Tarifario Fase 0 y Modelo BOOST / HITL", h1))
    story.append(Paragraph(escape(prop.get("resumen_ejecutivo") or ""), body))
    if prop.get("tarifario_fase0_diagnostico"):
        story.append(
            Paragraph(
                f"<b>Tarifario Oficial (Fase 0):</b> {escape(str(prop.get('tarifario_fase0_diagnostico')))}",
                body,
            )
        )
    story.append(Paragraph(f"<b>Clasificación:</b> {escape(prop.get('clasificacion_modulo_y_nivel_ia') or '')}", body))

    boost = prop.get("modelo_ejecucion_boost") or {}
    if boost:
        if boost.get("esquema_comercial_y_marketplace"):
            story.append(
                Paragraph(
                    f"<b>Esquema Comercial / Private Offer / Turnkey:</b> {escape(str(boost.get('esquema_comercial_y_marketplace')))}",
                    body,
                )
            )
        if boost.get("dimensionamiento_agentico_y_hitl"):
            story.append(
                Paragraph(
                    f"<b>Flujo Agéntico, RAG y Compuerta HITL:</b> {escape(str(boost.get('dimensionamiento_agentico_y_hitl')))}",
                    body,
                )
            )
        if boost.get("integraciones_identidad_y_conectores"):
            story.append(
                Paragraph(
                    f"<b>Identidad, Seguridad y Conectores:</b> {escape(str(boost.get('integraciones_identidad_y_conectores')))}",
                    body,
                )
            )

    ing = prop.get("ingesta_documento_cliente") or {}
    if ing:
        story.append(Paragraph("2. Ingesta de Documento / RFP: Extracción, Faltantes, Mapeo y Cuestionario", h1))
        for er in ing.get("tabla_resumen_extraccion") or []:
            story.append(
                Paragraph(
                    f"• <b>{escape(str(er.get('categoria', '')))}:</b> {escape(str(er.get('dato_extraido', '')))} "
                    f"(<i>{escape(str(er.get('observacion_o_fuente', '')))}</i>)",
                    body,
                )
            )
        for df in ing.get("datos_faltantes_en_el_levantamiento") or []:
            story.append(Paragraph(f"• <b>Faltante / Supuesto:</b> {escape(str(df))}", body))
        for mp in ing.get("mapeo_estricto_portafolio") or []:
            story.append(
                Paragraph(
                    f"• <b>Mapeo ({escape(str(mp.get('marca_o_recurso_origen', '')))}):</b> "
                    f"{escape(str(mp.get('solucion_portafolio_oficial', '')))} — "
                    f"{escape(str(mp.get('justificacion_y_consideraciones', '')))}",
                    body,
                )
            )
        for idx_q, q in enumerate(ing.get("cuestionario_aclaracion_cliente") or [], start=1):
            story.append(Paragraph(f"{idx_q}. {escape(str(q))}", body))

    story.append(Paragraph("3. Arquitectura Técnica (IA, ML, Ciber, Backup/Nube, Migración y OT/IoT)", h1))
    story.append(Paragraph(escape(prop.get("arquitectura_tecnica_detallada") or ""), body))
    story.append(Paragraph(f"<b>Ciberseguridad:</b> {escape(prop.get('esquema_ciberseguridad_aplicado') or '')}", body))

    story.append(Paragraph("4. Proceso Explicativo de Implementación (Metodología TCO FinOps/TBM y SOPs)", h1))
    story.append(Paragraph(escape(prop.get("proceso_explicativo_implementacion") or ""), body))
    for pr in prop.get("procedimientos_operativos") or []:
        linea_p = (
            f"<b>{escape(str(pr.get('codigo_procedimiento', '')))} - {escape(str(pr.get('nombre_procedimiento', '')))}</b> "
            f"[{escape(str(pr.get('modulo_o_herramienta_asociada', '')))}] "
            f"(<i>{escape(str(pr.get('rol_responsable', '')))}</i>): {escape(str(pr.get('pasos_y_controles', '')))} "
            f"[<i>Evidencia:</i> {escape(str(pr.get('frecuencia_y_evidencia', '')))}]"
        )
        story.append(Paragraph(linea_p, body))

    brechas = prop.get("auditoria_de_brechas") or {}
    if brechas:
        story.append(Paragraph("5. Auditoría de Brechas ('Factores al Descubierto')", h1))
        if brechas.get("supuestos_y_datos_faltantes"):
            story.append(
                Paragraph(
                    f"<b>Supuestos y Datos Base / Faltantes:</b> {escape(str(brechas.get('supuestos_y_datos_faltantes')))}",
                    body,
                )
            )
        for br in brechas.get("factores_al_descubierto") or []:
            story.append(Paragraph(f"• <b>Brecha:</b> {escape(str(br))}", body))
        for rc in brechas.get("recomendaciones_priorizadas") or []:
            story.append(Paragraph(f"• <b>Recomendación:</b> {escape(str(rc))}", body))

    comp_com = prop.get("analisis_competitivo_y_ventaja_comercial") or {}
    if comp_com:
        story.append(Paragraph("6. Análisis Competitivo y Ventaja Comercial", h1))
        if comp_com.get("resumen_ventaja_comercial"):
            story.append(Paragraph(escape(str(comp_com.get("resumen_ventaja_comercial"))), body))
        for rv in comp_com.get("comparativa_vs_competencia") or []:
            linea_rv = (
                f"<b>{escape(str(rv.get('marca_competencia', '')))}:</b> "
                f"Fortalezas: {escape(str(rv.get('enfoque_y_fortalezas', '')))} | "
                f"Limitaciones: {escape(str(rv.get('limitaciones_o_riesgos_frente_a_propuesta', '')))} | "
                f"<b>Ventaja Propuesta:</b> {escape(str(rv.get('por_que_es_mejor_la_opcion_comptech', '')))}"
            )
            story.append(Paragraph(linea_rv, body))
        for ben in comp_com.get("beneficios_clave_para_el_cliente") or []:
            story.append(Paragraph(f"• <b>Beneficio:</b> {escape(str(ben))}", body))
        if comp_com.get("recomendacion_comercial_final"):
            story.append(
                Paragraph(
                    f"<b>Recomendación Comercial Final:</b> {escape(str(comp_com.get('recomendacion_comercial_final')))}",
                    body,
                )
            )

    story.append(Paragraph("7. Marco Normativo ISO y Metodología Punta a Punta (5 Fases)", h1))
    for iso in prop.get("marco_normativo_iso") or []:
        linea_iso = (
            f"<b>{escape(str(iso.get('norma', '')))}:</b> {escape(str(iso.get('controles_tecnicos', '')))} — "
            f"<i>Entregables:</i> {escape(str(iso.get('entregables_documentales', '')))}"
        )
        story.append(Paragraph(linea_iso, body))

    for f in prop.get("flujo_procesos_y_entrega") or []:
        linea_f = (
            f"<b>{escape(str(f.get('fase', '')))}</b> ({escape(str(f.get('duracion_estimada', '')))}): "
            f"{escape(str(f.get('actividades_clave', '')))} | <i>Salida:</i> {escape(str(f.get('criterio_salida', '')))}"
        )
        story.append(Paragraph(linea_f, body))

    est_corp = prop.get("estandares_corporativos_entrega") or {}
    if est_corp:
        story.append(Paragraph("8. Estándares Corporativos de Entrega (Guatemala / Centroamérica)", h1))
        if est_corp.get("alineacion_normativa_y_sib"):
            story.append(
                Paragraph(
                    f"<b>Alineación Normativa y SIB Guatemala (ISO 27001, NIST, PCI-DSS):</b> "
                    f"{escape(str(est_corp.get('alineacion_normativa_y_sib')))}",
                    body,
                )
            )
        if est_corp.get("gestion_cambio_y_capacitacion"):
            story.append(
                Paragraph(
                    f"<b>Gestión del Cambio y Capacitación:</b> {escape(str(est_corp.get('gestion_cambio_y_capacitacion')))}",
                    body,
                )
            )
        if est_corp.get("hypercare_post_implementacion"):
            story.append(
                Paragraph(
                    f"<b>Hypercare Post-Implementación (15-30 días):</b> {escape(str(est_corp.get('hypercare_post_implementacion')))}",
                    body,
                )
            )
        if est_corp.get("paquete_de_entrega"):
            story.append(
                Paragraph(
                    f"<b>Paquete de Entrega:</b> {escape(str(est_corp.get('paquete_de_entrega')))}",
                    body,
                )
            )
        for rc in est_corp.get("matriz_raci_por_fase") or []:
            linea_rc = (
                f"<b>{escape(str(rc.get('fase_o_hito', '')))}:</b> "
                f"Consultor (R/A): {escape(str(rc.get('consultor_r_a', '')))} | "
                f"Cliente (C/I): {escape(str(rc.get('cliente_c_i', '')))} | "
                f"Fabricante (S): {escape(str(rc.get('fabricante_s', '')))}"
            )
            story.append(Paragraph(linea_rc, body))

    png_arq = mermaid_a_png_bytes(prop.get("diagrama_mermaid") or "", "arquitectura")
    if png_arq:
        story.append(Paragraph("9. Diagrama de Arquitectura", h1))
        story.append(Paragraph("Arquitectura de componentes, IA/ML, ciber, backup/nube, migración y OT/IoT", h2))
        story.append(RLImage(BytesIO(png_arq), width=6.6 * inch, height=3.1 * inch, kind="proportional"))
        story.append(Spacer(1, 6))

    png_flujo = mermaid_a_png_bytes(prop.get("diagrama_flujo_mermaid") or "", "flujo")
    if png_flujo:
        story.append(Paragraph("10. Diagrama de Flujo de Procesos y Procedimientos", h1))
        story.append(Paragraph("Flujo operativo, decisiones y controles", h2))
        story.append(RLImage(BytesIO(png_flujo), width=6.6 * inch, height=3.1 * inch, kind="proportional"))
        story.append(Spacer(1, 6))

    arte_sp = prop.get("arte_y_diagramas_specs") or {}
    if arte_sp:
        story.append(Paragraph("11. Dirección de Arte Técnico, Prompt Maestro Visual y Regla de Mejora", h1))
        story.append(Paragraph(f"<b>Autocrítica y Validación:</b> {escape(str(arte_sp.get('validacion_autocritica', '')))}", body))
        story.append(
            Paragraph(
                f"<b>Prompt Maestro para Imagen Visual (EN):</b> {escape(str(arte_sp.get('prompt_maestro_infografia_ingles', '')))}",
                body,
            )
        )
        story.append(Paragraph(f"<b>Regla de Mejora Sugerida:</b> {escape(str(arte_sp.get('regla_mejora_sugerida', '')))}", body))

    aud = prop.get("auditoria_y_ratificacion") or {}
    if aud:
        story.append(Paragraph("12. Auditoría y Ratificación Costo-Beneficio", h1))
        p_aud = doc.add_paragraph()
        p_aud.add_run("Estado de Auditoría: ").bold = True
        p_aud.add_run(str(aud.get("estado_auditoria", "")))
        p_aud.add_run("\nEvaluación Anti-Exageración: ").bold = True
        p_aud.add_run(str(aud.get("evaluacion_anti_exageracion", "")))
        p_aud.add_run("\nRatificación de Implementación: ").bold = True
        p_aud.add_run(str(aud.get("ratificacion_esquema_implementacion", "")))
        p_aud.add_run("\nOpción Elegida (Mejor Costo-Beneficio): ").bold = True
        p_aud.add_run(str(aud.get("opcion_elegida_mejor_costo_beneficio", "")))
        p_aud.add_run("\nPor Qué se Elige: ").bold = True
        p_aud.add_run(str(aud.get("por_que_se_elige", "")))
        for aj in aud.get("ajustes_aplicados_a_la_lista") or []:
            doc.add_paragraph(f"Ajuste aplicado: {aj}", style="List Bullet")

    story.append(Paragraph("13. Tabla TCO Metodológica, Herramientas, Fases y TCO Base / Blindado (+15%)", h1))
    filas_tco = prop.get("tabla_tco_metodologia") or []
    if filas_tco:
        story.append(Paragraph("Tabla TCO (Metodología FinOps / TBM en Implementación)", h2))
        tabla_tco_m = [["Pilar TCO", "Aplicación en Impl.", "Métrica / Fórmula", f"Monto ({meses}m)"]]
        for ft in filas_tco:
            tabla_tco_m.append([
                escape(str(ft.get("pilar_tco", "")))[:26],
                escape(str(ft.get("metodologia_finops_en_implementacion", "")))[:34],
                escape(str(ft.get("formula_o_metrica", "")))[:28],
                f"${float(ft.get('monto_horizonte_usd', 0)):,.2f}",
            ])
        tbl_tco_m = Table(tabla_tco_m, colWidths=[1.55 * inch, 2.15 * inch, 1.8 * inch, 1.1 * inch])
        tbl_tco_m.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e1b4b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ALIGN", (3, 1), (3, -1), "RIGHT"),
                ]
            )
        )
        story.append(tbl_tco_m)
        story.append(Spacer(1, 8))

    tabla_h = [["Herramienta", "Impl. USD", "Cons./Mes", "Sop./Mes", f"Total ({meses}m)"]]
    for h_item in prop.get("desglose_herramientas_y_soporte") or []:
        tabla_h.append([
            escape(str(h_item.get("herramienta_o_servicio", "")))[:34],
            f"${float(h_item.get('costo_implementacion_usd', 0)):,.2f}",
            f"${float(h_item.get('costo_consumo_mensual_usd', 0)):,.2f}",
            f"${float(h_item.get('costo_soporte_mensual_usd', 0)):,.2f}",
            f"${float(h_item.get('subtotal_horizonte_usd', 0)):,.2f}",
        ])
    tabla_h.append([
        f"TCO BASE ({meses}m)",
        f"${prop.get('total_implementacion_usd', 0):,.2f}",
        f"${prop.get('consumo_base_mensual_usd', 0):,.2f}",
        f"${prop.get('total_soporte_horizonte_usd', 0):,.2f}",
        f"${prop['tco_total_usd']:,.2f}",
    ])
    tabla_h.append([
        f"TCO BLINDADO +15% ({meses}m)",
        f"${prop.get('total_implementacion_usd', 0):,.2f}",
        f"${prop.get('consumo_blindado_mensual_usd', 0):,.2f}",
        f"${prop.get('total_soporte_horizonte_usd', 0):,.2f}",
        f"${prop['tco_blindado_total_usd']:,.2f}",
    ])

    tbl_h = Table(tabla_h, colWidths=[2.5 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch, 1.1 * inch])
    tbl_h.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e1b4b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("BACKGROUND", (0, -2), (-1, -1), colors.HexColor("#eef2ff")),
                ("FONTNAME", (0, -2), (-1, -1), "Helvetica-Bold"),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
            ]
        )
    )
    story.append(tbl_h)
    story.append(Spacer(1, 8))

    fases_inv = prop.get("inversion_por_fase_punta_a_punta") or []
    if fases_inv:
        story.append(Paragraph("Inversión de Implementación por Fase (Metodología Punta a Punta)", h2))
        tabla_fp = [["Fase Punta a Punta", "Sem.", "Hrs Ing.", "Entregables / Cierre", "Costo Fase"]]
        for f_inv in fases_inv:
            tabla_fp.append([
                escape(str(f_inv.get("fase_numero_y_nombre", "")))[:28],
                f"{float(f_inv.get('duracion_semanas', 0)):.1f}",
                f"{float(f_inv.get('horas_ingenieria', 0)):.1f}",
                escape(str(f_inv.get("responsables_y_entregables", "")))[:34],
                f"${float(f_inv.get('costo_implementacion_fase_usd', 0)):,.2f}",
            ])
        tbl_fp = Table(tabla_fp, colWidths=[1.85 * inch, 0.55 * inch, 0.65 * inch, 2.45 * inch, 1.1 * inch])
        tbl_fp.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#3730a3")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ALIGN", (1, 1), (2, -1), "RIGHT"),
                    ("ALIGN", (4, 1), (4, -1), "RIGHT"),
                ]
            )
        )
        story.append(tbl_fp)

    doc.build(story)
    return buf.getvalue()
