from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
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


def _s(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return "; ".join(str(x).strip() for x in val if x is not None and str(x).strip())
    return str(val).strip()


def _normalizar_propuesta(data: dict) -> dict:
    if not isinstance(data, dict):
        data = {}

    meses = max(1, int(data.get("horizonte_meses") or 12))
    data["horizonte_meses"] = meses

    herramientas = data.get("desglose_herramientas_y_soporte") or []
    total_impl = 0.0
    total_cons_m = 0.0
    total_sop_m = 0.0
    total_cons_h = 0.0
    total_sop_h = 0.0

    for h in herramientas:
        if not isinstance(h, dict):
            continue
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

    rubros = data.get("rubros_financieros") or []
    total_rubros = 0.0
    for r in rubros:
        if not isinstance(r, dict):
            continue
        cant = float(r.get("cantidad_o_horas") or 0.0)
        unit = float(r.get("costo_unitario_usd") or 0.0)
        sub = round(cant * unit, 2)
        r["cantidad_o_horas"] = cant
        r["costo_unitario_usd"] = unit
        r["subtotal_usd"] = sub
        total_rubros += sub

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
        tco_base = round(total_rubros, 2)
        data["total_implementacion_usd"] = tco_base
        data["consumo_base_mensual_usd"] = 0.0
        data["consumo_blindado_mensual_usd"] = 0.0
        data["total_consumo_horizonte_usd"] = 0.0
        data["total_consumo_blindado_horizonte_usd"] = 0.0
        data["total_soporte_horizonte_usd"] = 0.0
        data["tco_total_usd"] = tco_base
        data["tco_blindado_total_usd"] = tco_base

    return data


def _add_styled_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    if not rows:
        return
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, h in enumerate(headers):
        cell = tbl.rows[0].cells[idx]
        cell.text = h
        for p in cell.paragraphs:
            for run in p.runs:
                run.bold = True
                run.font.size = Pt(9.5)
                run.font.color.rgb = RGBColor(15, 23, 42)
    for row in rows:
        cells = tbl.add_row().cells
        for idx, val in enumerate(row):
            cells[idx].text = _s(val)
            for p in cells[idx].paragraphs:
                for run in p.runs:
                    run.font.size = Pt(9.5)
                    run.font.color.rgb = RGBColor(30, 41, 59)
    doc.add_paragraph()


def generar_docx_bytes(data: dict, meta_cliente: dict | None = None) -> bytes:
    prop = _normalizar_propuesta(dict(data or {}))
    meses = prop["horizonte_meses"]
    doc = Document()

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)

    p_kicker = doc.add_paragraph()
    r_k = p_kicker.add_run("INFORME EJECUTIVO DE CONSULTORÍA · COMPTECH")
    r_k.bold = True
    r_k.font.size = Pt(10)
    r_k.font.color.rgb = RGBColor(29, 78, 216)

    p_tit = doc.add_paragraph()
    r_t = p_tit.add_run(_s(prop.get("titulo_propuesta")) or "Arquitectura Empresarial, Cloud, Datos, ML e IA")
    r_t.bold = True
    r_t.font.size = Pt(21)
    r_t.font.color.rgb = RGBColor(15, 23, 42)

    meta_parts = []
    if meta_cliente and meta_cliente.get("cliente_nombre"):
        meta_parts.append(f"Cliente: {_s(meta_cliente['cliente_nombre'])}")
    if meta_cliente and meta_cliente.get("pais_moneda"):
        meta_parts.append(f"País / Moneda: {_s(meta_cliente['pais_moneda'])}")
    if meta_cliente and meta_cliente.get("usuario_email"):
        meta_parts.append(f"Elaborado por: {_s(meta_cliente['usuario_email'])}")
    meta_parts.append(f"Horizonte: {meses} meses")
    p_m = doc.add_paragraph(" | ".join(meta_parts))
    p_m.runs[0].font.size = Pt(9.5)
    p_m.runs[0].font.color.rgb = RGBColor(100, 116, 139)

    doc.add_heading("1. Resumen Ejecutivo, Alcance y Tarifario Fase 0", level=1)
    doc.add_paragraph(_s(prop.get("resumen_ejecutivo")))
    if prop.get("clasificacion_modulo_y_nivel_ia"):
        p = doc.add_paragraph()
        p.add_run("Clasificación del Alcance: ").bold = True
        p.add_run(_s(prop.get("clasificacion_modulo_y_nivel_ia")))
    if prop.get("tarifario_fase0_diagnostico"):
        p = doc.add_paragraph()
        p.add_run("Fase 0 · Diagnóstico y Tarifario Referencial: ").bold = True
        p.add_run(_s(prop.get("tarifario_fase0_diagnostico")))

    doc.add_heading("2. Arquitectura de la Solución y Diagrama Canvas", level=1)
    png_arq = mermaid_a_png_bytes(_s(prop.get("diagrama_mermaid")), "arquitectura")
    if png_arq:
        p_img = doc.add_paragraph()
        p_img.add_run("Diagrama Visual de Arquitectura (Canvas):").bold = True
        doc.add_picture(BytesIO(png_arq), width=Inches(6.2))
    elif prop.get("diagrama_mermaid"):
        doc.add_paragraph(f"Fuente de Diagrama de Arquitectura (Mermaid):\n{_s(prop.get('diagrama_mermaid'))}")

    arq_det = prop.get("arquitectura_solucion_detallada") or {}
    if isinstance(arq_det, dict) and any(arq_det.values()):
        for label, key in [
            ("Diseño Técnico (Alto y Bajo Nivel)", "diseno_tecnico_alto_y_bajo_nivel"),
            ("Ciberseguridad Zero-Trust y Cumplimiento", "ciberseguridad_zero_trust_y_cumplimiento"),
            ("Sistemas Agénticos, IA y MLOps", "sistemas_agenticos_ia_y_mlops"),
            ("Procesamiento de Datos y Gobernanza", "procesamiento_datos_y_gobernanza"),
        ]:
            if arq_det.get(key):
                p = doc.add_paragraph()
                p.add_run(f"{label}: ").bold = True
                p.add_run(_s(arq_det.get(key)))
    else:
        doc.add_paragraph(_s(prop.get("arquitectura_tecnica_detallada")))
        if prop.get("esquema_ciberseguridad_aplicado"):
            doc.add_paragraph(_s(prop.get("esquema_ciberseguridad_aplicado")))

    dim = prop.get("dimensionamiento_estructurado") or {}
    if isinstance(dim, dict) and (dim.get("resumen_dimensionamiento") or dim.get("filas") or dim.get("mlops_detalle") or dim.get("ciberseguridad_y_pentesting_detalle")):
        doc.add_heading("3. Dimensionamiento: Parámetros, ML/MLOps y Ciberseguridad / Pentesting", level=1)
        if dim.get("resumen_dimensionamiento"):
            doc.add_paragraph(_s(dim.get("resumen_dimensionamiento")))

        filas_d = [
            [
                _s(fd.get("parametro_o_variable")),
                _s(fd.get("valor_solicitado_o_base")),
                _s(fd.get("dimensionamiento_aplicado")),
                _s(fd.get("supuesto_o_validacion")),
            ]
            for fd in (dim.get("filas") or [])
            if isinstance(fd, dict)
        ]
        _add_styled_table(
            doc,
            ["Parámetro / Variable", "Valor Solicitado / Base", "Dimensionamiento", "Supuesto / Validación"],
            filas_d,
        )

        ml_rows = [
            [
                _s(ml.get("componente_mlops")),
                _s(ml.get("parametro_entrada")),
                _s(ml.get("dimensionamiento_y_flujo")),
                _s(ml.get("consumo_y_esfuerzo_estimado")),
            ]
            for ml in (dim.get("mlops_detalle") or [])
            if isinstance(ml, dict)
        ]
        _add_styled_table(
            doc,
            ["Componente ML / MLOps", "Parámetro de Entrada", "Dimensionamiento y Flujo", "Consumo y Esfuerzo"],
            ml_rows,
        )

        cs_rows = [
            [
                _s(cs.get("linea_ciberseguridad")),
                _s(cs.get("parametros_caso_negocio")),
                _s(cs.get("estandar_y_metodologia")),
                f"${float(cs.get('costo_implementacion_o_consultoria_usd') or 0):,.2f}",
                f"${float(cs.get('costo_consumo_u_operacion_mensual_usd') or 0):,.2f}",
            ]
            for cs in (dim.get("ciberseguridad_y_pentesting_detalle") or [])
            if isinstance(cs, dict)
        ]
        _add_styled_table(
            doc,
            ["Línea Ciber / Pentesting / Teams", "Parámetros", "Estándar / Metodología", "Impl./Consultoría", "Consumo/Op. Mes"],
            cs_rows,
        )

    comp_items = prop.get("tdr_y_comparativa_licitacion") or []
    if comp_items:
        doc.add_heading("4. Comparativa Multi-Cloud Obligatoria (AWS vs. Azure vs. GCP)", level=1)
        filas_c = [
            [
                _s(row.get("opcion_o_proveedor")),
                _s(row.get("capacidades_clave")),
                _s(row.get("cumplimiento_seguridad_iso")),
                _s(row.get("modelo_costos_sla")),
                _s(row.get("recomendacion")),
            ]
            for row in comp_items
            if isinstance(row, dict)
        ]
        _add_styled_table(
            doc,
            ["Proveedor / Nube", "Capacidades y Escalabilidad", "Seguridad / Cumplimiento", "Costos / SLA", "Recomendación"],
            filas_c,
        )

    mig = prop.get("migracion_y_continuidad_drp") or {}
    if isinstance(mig, dict) and any(mig.values()):
        doc.add_heading("5. Escenarios de Migración y Continuidad de Negocio (DRP)", level=1)
        for label, key in [
            ("Migración Colaborativa (Google Workspace ↔ Microsoft 365)", "migracion_colaborativa_workspace_m365"),
            ("Migración de Infraestructura (7 Rs y Cutover)", "migracion_infraestructura_7rs_y_cutover"),
            ("DRP (RTO / RPO y Respaldo Inmutable)", "drp_rto_rpo_y_respaldo_inmutable"),
        ]:
            if mig.get(key):
                p = doc.add_paragraph()
                p.add_run(f"{label}: ").bold = True
                p.add_run(_s(mig.get(key)))

    doc.add_heading("6. Procesos, Flujos de Trabajo (Canvas) y TDR", level=1)
    png_flujo = mermaid_a_png_bytes(_s(prop.get("diagrama_flujo_mermaid")), "flujo")
    if png_flujo:
        p_img_f = doc.add_paragraph()
        p_img_f.add_run("Diagrama Visual de Flujo de Trabajo (Canvas):").bold = True
        doc.add_picture(BytesIO(png_flujo), width=Inches(6.2))
    elif prop.get("diagrama_flujo_mermaid"):
        doc.add_paragraph(f"Fuente de Diagrama de Flujo (Mermaid):\n{_s(prop.get('diagrama_flujo_mermaid'))}")

    if prop.get("proceso_explicativo_implementacion"):
        doc.add_paragraph(_s(prop.get("proceso_explicativo_implementacion")))

    tdr = prop.get("terminos_de_referencia_tdr") or {}
    if isinstance(tdr, dict) and any(tdr.values()):
        for label, key in [
            ("TDR · Objeto y Alcance", "objeto_y_alcance"),
            ("TDR · Entregables Obligatorios", "entregables_obligatorios"),
            ("TDR · SLAs Exigidos", "slas_exigidos"),
            ("TDR · Equipo Técnico y Criterios de Aceptación", "perfil_equipo_y_criterios_aceptacion"),
        ]:
            if tdr.get(key):
                p = doc.add_paragraph()
                p.add_run(f"{label}: ").bold = True
                p.add_run(_s(tdr.get(key)))

    arte = prop.get("arte_y_diagramas_specs") or {}
    if isinstance(arte, dict) and arte.get("prompt_maestro_infografia_ingles"):
        p_pr = doc.add_paragraph()
        p_pr.add_run("Prompt Maestro para Infografía Técnica (Inglés): ").bold = True
        p_pr.add_run(_s(arte.get("prompt_maestro_infografia_ingles")))

    doc.add_heading("7. Desglose Financiero y TCO (Base vs. Blindado +15%)", level=1)
    fin3 = prop.get("desglose_financiero_tres_rubros") or {}
    if isinstance(fin3, dict) and any(fin3.values()):
        for label, key in [
            ("1. Costo por Herramienta / Licenciamiento", "rubro_1_licenciamiento_herramientas"),
            ("2. Costo por Consumo (OPEX Cloud / Tokens / Inferencia ML)", "rubro_2_consumo_opex_cloud_y_tokens"),
            ("3. Costo de Implementación, Pentesting/Teams y Soporte", "rubro_3_implementacion_soporte_capex"),
        ]:
            if fin3.get(key):
                p = doc.add_paragraph()
                p.add_run(f"{label}: ").bold = True
                p.add_run(_s(fin3.get(key)))

    herramientas = [
        [
            _s(item.get("herramienta_o_servicio")),
            _s(item.get("modulo_y_nube")),
            f"${float(item.get('costo_implementacion_usd') or 0):,.2f}",
            f"${float(item.get('costo_consumo_mensual_usd') or 0):,.2f}",
            f"${float(item.get('costo_soporte_mensual_usd') or 0):,.2f}",
            f"${float(item.get('subtotal_horizonte_usd') or 0):,.2f}",
        ]
        for item in (prop.get("desglose_herramientas_y_soporte") or [])
        if isinstance(item, dict)
    ]
    _add_styled_table(
        doc,
        ["Herramienta / Servicio", "Módulo / Nube", "Impl. USD", "Cons./Mes", "Sop./Mes", f"Total ({meses}m)"],
        herramientas,
    )

    p_tco = doc.add_paragraph()
    r_tco = p_tco.add_run(
        f"Implementación: ${prop['total_implementacion_usd']:,.2f} USD | "
        f"Consumo Base ({meses}m): ${prop['total_consumo_horizonte_usd']:,.2f} USD | "
        f"Consumo Blindado +15% ({meses}m): ${prop['total_consumo_blindado_horizonte_usd']:,.2f} USD | "
        f"Soporte ({meses}m): ${prop['total_soporte_horizonte_usd']:,.2f} USD\n"
        f"TCO Base ({meses}m): ${prop['tco_total_usd']:,.2f} USD | "
        f"TCO Blindado +15% ({meses}m): ${prop['tco_blindado_total_usd']:,.2f} USD"
    )
    r_tco.bold = True

    if isinstance(fin3, dict) and (fin3.get("preguntas_parametros_recalculo") or []):
        doc.add_heading("8. Parámetros Sugeridos para Recalcular", level=1)
        for q in (fin3.get("preguntas_parametros_recalculo") or []):
            doc.add_paragraph(_s(q), style="List Bullet")

    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def generar_pdf_bytes(data: dict, meta_cliente: dict | None = None) -> bytes:
    prop = _normalizar_propuesta(dict(data or {}))
    meses = prop["horizonte_meses"]
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.68 * inch,
        rightMargin=0.68 * inch,
        topMargin=0.68 * inch,
        bottomMargin=0.68 * inch,
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle(
        "H1Consultoria",
        parent=styles["Heading1"],
        fontSize=12.5,
        spaceBefore=12,
        spaceAfter=5,
        textColor=colors.HexColor("#0f172a"),
    )
    body = ParagraphStyle(
        "BodyConsultoria",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13.5,
        spaceAfter=6,
        textColor=colors.HexColor("#1e293b"),
    )

    story = []
    story.append(Paragraph("<b>INFORME EJECUTIVO DE CONSULTORÍA · COMPTECH</b>", body))
    story.append(
        Paragraph(
            f"<b>{escape(_s(prop.get('titulo_propuesta')) or 'Arquitectura Empresarial, Cloud, Datos, ML e IA')}</b>",
            styles["Title"],
        )
    )
    meta_parts = []
    if meta_cliente and meta_cliente.get("cliente_nombre"):
        meta_parts.append(f"<b>Cliente:</b> {escape(_s(meta_cliente['cliente_nombre']))}")
    if meta_cliente and meta_cliente.get("pais_moneda"):
        meta_parts.append(f"<b>País / Moneda:</b> {escape(_s(meta_cliente['pais_moneda']))}")
    meta_parts.append(f"<b>Horizonte:</b> {meses} meses")
    story.append(Paragraph(" | ".join(meta_parts), body))
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Resumen Ejecutivo", h1))
    story.append(Paragraph(escape(_s(prop.get("resumen_ejecutivo"))), body))

    story.append(Paragraph("2. Arquitectura de la Solución y Diagrama Canvas", h1))
    arq_det = prop.get("arquitectura_solucion_detallada") or {}
    if isinstance(arq_det, dict) and any(arq_det.values()):
        for label, key in [
            ("Diseño Técnico", "diseno_tecnico_alto_y_bajo_nivel"),
            ("Ciberseguridad Zero-Trust", "ciberseguridad_zero_trust_y_cumplimiento"),
            ("Sistemas Agénticos, IA y MLOps", "sistemas_agenticos_ia_y_mlops"),
            ("Procesamiento de Datos", "procesamiento_datos_y_gobernanza"),
        ]:
            if arq_det.get(key):
                story.append(Paragraph(f"<b>{label}:</b> {escape(_s(arq_det.get(key)))}", body))
    else:
        story.append(Paragraph(escape(_s(prop.get("arquitectura_tecnica_detallada"))), body))

    png_arq = mermaid_a_png_bytes(_s(prop.get("diagrama_mermaid")), "arquitectura")
    if png_arq:
        story.append(RLImage(BytesIO(png_arq), width=6.6 * inch, height=3.1 * inch, kind="proportional"))
        story.append(Spacer(1, 6))

    dim = prop.get("dimensionamiento_estructurado") or {}
    if isinstance(dim, dict) and (dim.get("resumen_dimensionamiento") or dim.get("filas") or dim.get("mlops_detalle") or dim.get("ciberseguridad_y_pentesting_detalle")):
        story.append(Paragraph("3. Dimensionamiento: Parámetros, ML/MLOps y Ciberseguridad / Pentesting", h1))
        if dim.get("resumen_dimensionamiento"):
            story.append(Paragraph(escape(_s(dim.get("resumen_dimensionamiento"))), body))
        for fd in (dim.get("filas") or []):
            if isinstance(fd, dict):
                story.append(
                    Paragraph(
                        f"• <b>{escape(_s(fd.get('parametro_o_variable')))}:</b> "
                        f"{escape(_s(fd.get('valor_solicitado_o_base')))} → "
                        f"{escape(_s(fd.get('dimensionamiento_aplicado')))} "
                        f"(<i>{escape(_s(fd.get('supuesto_o_validacion')))}</i>)",
                        body,
                    )
                )
        for ml in (dim.get("mlops_detalle") or []):
            if isinstance(ml, dict):
                story.append(
                    Paragraph(
                        f"• <b>ML/MLOps ({escape(_s(ml.get('componente_mlops')))}):</b> "
                        f"{escape(_s(ml.get('parametro_entrada')))} → {escape(_s(ml.get('dimensionamiento_y_flujo')))} "
                        f"(<i>{escape(_s(ml.get('consumo_y_esfuerzo_estimado')))}</i>)",
                        body,
                    )
                )
        for cs in (dim.get("ciberseguridad_y_pentesting_detalle") or []):
            if isinstance(cs, dict):
                story.append(
                    Paragraph(
                        f"• <b>Ciber/Pentest ({escape(_s(cs.get('linea_ciberseguridad')))}):</b> "
                        f"{escape(_s(cs.get('parametros_caso_negocio')))} | <i>{escape(_s(cs.get('estandar_y_metodologia')))}</i> | "
                        f"Impl./Consultoría: ${float(cs.get('costo_implementacion_o_consultoria_usd') or 0):,.2f} | "
                        f"Op./Mes: ${float(cs.get('costo_consumo_u_operacion_mensual_usd') or 0):,.2f}",
                        body,
                    )
                )

    comp_items = prop.get("tdr_y_comparativa_licitacion") or []
    if comp_items:
        story.append(Paragraph("4. Comparativa Multi-Cloud (AWS vs. Azure vs. GCP)", h1))
        filas_c = [["Proveedor / Nube", "Capacidades", "Seguridad / ISO", "Recomendación"]]
        for row in comp_items:
            if isinstance(row, dict):
                filas_c.append([
                    escape(_s(row.get("opcion_o_proveedor")))[:26],
                    escape(_s(row.get("capacidades_clave")))[:38],
                    escape(_s(row.get("cumplimiento_seguridad_iso")))[:32],
                    escape(_s(row.get("recomendacion")))[:34],
                ])
        tbl_c = Table(filas_c, colWidths=[1.4 * inch, 2.05 * inch, 1.6 * inch, 1.6 * inch])
        tbl_c.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ]
            )
        )
        story.append(tbl_c)
        story.append(Spacer(1, 8))

    mig = prop.get("migracion_y_continuidad_drp") or {}
    if isinstance(mig, dict) and any(mig.values()):
        story.append(Paragraph("5. Migración y Continuidad de Negocio (DRP)", h1))
        for label, key in [
            ("Migración Colaborativa", "migracion_colaborativa_workspace_m365"),
            ("Migración de Infraestructura", "migracion_infraestructura_7rs_y_cutover"),
            ("DRP / RTO / RPO", "drp_rto_rpo_y_respaldo_inmutable"),
        ]:
            if mig.get(key):
                story.append(Paragraph(f"<b>{label}:</b> {escape(_s(mig.get(key)))}", body))

    png_flujo = mermaid_a_png_bytes(_s(prop.get("diagrama_flujo_mermaid")), "flujo")
    if png_flujo:
        story.append(Paragraph("6. Diagrama Visual de Flujo de Trabajo (Canvas)", h1))
        story.append(RLImage(BytesIO(png_flujo), width=6.6 * inch, height=3.1 * inch, kind="proportional"))
        story.append(Spacer(1, 6))

    tdr = prop.get("terminos_de_referencia_tdr") or {}
    if isinstance(tdr, dict) and any(tdr.values()):
        story.append(Paragraph("7. Términos de Referencia (TDR)", h1))
        for label, key in [
            ("Objeto y Alcance", "objeto_y_alcance"),
            ("Entregables Obligatorios", "entregables_obligatorios"),
            ("SLAs Exigidos", "slas_exigidos"),
            ("Equipo y Criterios de Aceptación", "perfil_equipo_y_criterios_aceptacion"),
        ]:
            if tdr.get(key):
                story.append(Paragraph(f"<b>{label}:</b> {escape(_s(tdr.get(key)))}", body))

    story.append(Paragraph("8. Desglose Financiero y TCO", h1))
    fin3 = prop.get("desglose_financiero_tres_rubros") or {}
    if isinstance(fin3, dict) and any(fin3.values()):
        for label, key in [
            ("1. Licenciamiento / Herramientas", "rubro_1_licenciamiento_herramientas"),
            ("2. Consumo OPEX Cloud / Tokens", "rubro_2_consumo_opex_cloud_y_tokens"),
            ("3. Implementación y Soporte", "rubro_3_implementacion_soporte_capex"),
        ]:
            if fin3.get(key):
                story.append(Paragraph(f"<b>{label}:</b> {escape(_s(fin3.get(key)))}", body))

    story.append(
        Paragraph(
            f"<b>Implementación:</b> ${prop['total_implementacion_usd']:,.2f} USD | "
            f"<b>Consumo Base ({meses}m):</b> ${prop['total_consumo_horizonte_usd']:,.2f} USD | "
            f"<b>Consumo Blindado +15% ({meses}m):</b> ${prop['total_consumo_blindado_horizonte_usd']:,.2f} USD | "
            f"<b>Soporte ({meses}m):</b> ${prop['total_soporte_horizonte_usd']:,.2f} USD<br/>"
            f"<b>TCO Base ({meses}m):</b> ${prop['tco_total_usd']:,.2f} USD | "
            f"<b>TCO Blindado +15% ({meses}m):</b> ${prop['tco_blindado_total_usd']:,.2f} USD",
            body,
        )
    )

    doc.build(story)
    return buf.getvalue()
