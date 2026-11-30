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
    rubros = data.get("rubros_financieros") or []
    tco = 0.0
    for r in rubros:
        cant = float(r.get("cantidad_o_horas") or 0.0)
        unit = float(r.get("costo_unitario_usd") or 0.0)
        sub = round(cant * unit, 2)
        r["subtotal_usd"] = sub
        tco += sub
    data["tco_total_usd"] = round(tco, 2)
    return data


def generar_docx_bytes(data: dict, meta_cliente: dict | None = None) -> bytes:
    prop = _normalizar_propuesta(dict(data))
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
    r_tit = p_tit.add_run(prop.get("titulo_propuesta") or "Propuesta Técnica y Financiera")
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
    if sub_info:
        p_meta = doc.add_paragraph(" | ".join(sub_info))
        p_meta.runs[0].font.size = Pt(9.5)
        p_meta.runs[0].font.color.rgb = RGBColor(100, 116, 139)

    doc.add_paragraph()

    doc.add_heading("Índice del Documento", level=1)
    for item in [
        "1. Resumen Ejecutivo y Clasificación",
        "2. Arquitectura Técnica y Ciberseguridad",
        "3. Matriz Comparativa y Términos de Referencia (TDR)",
        "4. Marco Normativo ISO",
        "5. Flujo de Procesos y Metodología de Entrega",
        "6. Diagrama de Arquitectura",
        "7. Informe Financiero y TCO",
    ]:
        doc.add_paragraph(item, style="List Number")

    doc.add_heading("1. Resumen Ejecutivo y Clasificación", level=1)
    doc.add_paragraph(prop.get("resumen_ejecutivo") or "")
    p_cls = doc.add_paragraph()
    p_cls.add_run("Clasificación / Alcance: ").bold = True
    p_cls.add_run(prop.get("clasificacion_modulo_y_nivel_ia") or "")

    doc.add_heading("2. Arquitectura Técnica y Ciberseguridad", level=1)
    doc.add_paragraph(prop.get("arquitectura_tecnica_detallada") or "")
    p_sec = doc.add_paragraph()
    p_sec.add_run("Esquema de Ciberseguridad: ").bold = True
    p_sec.add_run(prop.get("esquema_ciberseguridad_aplicado") or "")

    doc.add_heading("3. Matriz Comparativa y Términos de Referencia (TDR)", level=1)
    comp_items = prop.get("tdr_y_comparativa_licitacion") or []
    if comp_items:
        tbl_comp = doc.add_table(rows=1, cols=5)
        tbl_comp.style = "Table Grid"
        for idx, h in enumerate(["Opción / Proveedor", "Capacidades", "Seguridad / ISO", "Costos / SLA", "Recomendación"]):
            tbl_comp.rows[0].cells[idx].text = h
        for row in comp_items:
            cells = tbl_comp.add_row().cells
            cells[0].text = str(row.get("opcion_o_proveedor", ""))
            cells[1].text = str(row.get("capacidades_clave", ""))
            cells[2].text = str(row.get("cumplimiento_seguridad_iso", ""))
            cells[3].text = str(row.get("modelo_costos_sla", ""))
            cells[4].text = str(row.get("recomendacion", ""))

    doc.add_heading("4. Marco Normativo ISO", level=1)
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

    doc.add_heading("5. Flujo de Procesos y Metodología de Entrega", level=1)
    fases = prop.get("flujo_procesos_y_entrega") or []
    if fases:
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

    doc.add_heading("6. Diagrama de Arquitectura", level=1)
    mermaid_src = prop.get("diagrama_mermaid") or ""
    png_bytes = mermaid_a_png_bytes(mermaid_src)
    if png_bytes:
        doc.add_picture(BytesIO(png_bytes), width=Inches(6.2))
    else:
        doc.add_paragraph("Diagrama Mermaid (referencia técnica):")
        doc.add_paragraph(mermaid_src)

    doc.add_heading("7. Informe Financiero y TCO", level=1)
    rubros = prop.get("rubros_financieros") or []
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
    p_tco.add_run(f"\nTCO Total Estimado: ${prop['tco_total_usd']:,.2f} USD").bold = True
    if prop.get("notas_validacion_financiera"):
        doc.add_paragraph(f"Notas financieras: {prop['notas_validacion_financiera']}")

    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def generar_pdf_bytes(data: dict, meta_cliente: dict | None = None) -> bytes:
    prop = _normalizar_propuesta(dict(data))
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
    h1 = ParagraphStyle("H1Custom", parent=styles["Heading1"], fontSize=14, spaceBefore=12, spaceAfter=6, textColor=colors.HexColor("#1e1b4b"))
    body = ParagraphStyle("BodyCustom", parent=styles["Normal"], fontSize=9.5, leading=13, spaceAfter=6, textColor=colors.HexColor("#1e293b"))

    story = []
    titulo = escape(prop.get("titulo_propuesta") or "Propuesta Técnica y Financiera")
    story.append(Paragraph("<b>COMPTECH · comptech-arquitecto-interactivo</b>", body))
    story.append(Paragraph(f"<b>{titulo}</b>", styles["Title"]))
    if meta_cliente and meta_cliente.get("cliente_nombre"):
        story.append(Paragraph(f"<b>Cliente:</b> {escape(str(meta_cliente['cliente_nombre']))} | <b>Moneda/Región:</b> {escape(str(meta_cliente.get('pais_moneda', 'USD')))}", body))
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Resumen Ejecutivo", h1))
    story.append(Paragraph(escape(prop.get("resumen_ejecutivo") or ""), body))
    story.append(Paragraph(f"<b>Clasificación:</b> {escape(prop.get('clasificacion_modulo_y_nivel_ia') or '')}", body))

    story.append(Paragraph("2. Arquitectura Técnica y Ciberseguridad", h1))
    story.append(Paragraph(escape(prop.get("arquitectura_tecnica_detallada") or ""), body))
    story.append(Paragraph(f"<b>Ciberseguridad:</b> {escape(prop.get('esquema_ciberseguridad_aplicado') or '')}", body))

    story.append(Paragraph("3. Marco Normativo ISO", h1))
    for iso in prop.get("marco_normativo_iso") or []:
        linea_iso = f"<b>{escape(str(iso.get('norma', '')))}:</b> {escape(str(iso.get('controles_tecnicos', '')))} — <i>Entregables:</i> {escape(str(iso.get('entregables_documentales', '')))}"
        story.append(Paragraph(linea_iso, body))

    story.append(Paragraph("4. Flujo de Procesos y Metodología de Entrega", h1))
    for f in prop.get("flujo_procesos_y_entrega") or []:
        linea_f = f"<b>{escape(str(f.get('fase', '')))}</b> ({escape(str(f.get('duracion_estimada', '')))}): {escape(str(f.get('actividades_clave', '')))} | <i>Salida:</i> {escape(str(f.get('criterio_salida', '')))}"
        story.append(Paragraph(linea_f, body))

    png_bytes = mermaid_a_png_bytes(prop.get("diagrama_mermaid") or "")
    if png_bytes:
        story.append(Paragraph("5. Diagrama de Arquitectura", h1))
        img = RLImage(BytesIO(png_bytes), width=6.6 * inch, height=3.3 * inch, kind="proportional")
        story.append(img)
        story.append(Spacer(1, 8))

    story.append(Paragraph("6. Informe Financiero y TCO", h1))
    tabla_data = [["Rubro", "Concepto", "Cant./Hrs", "Unit. USD", "Subtotal USD"]]
    for r in prop.get("rubros_financieros") or []:
        tabla_data.append([
            escape(str(r.get("rubro", "")))[:26],
            escape(str(r.get("concepto", "")))[:34],
            f"{float(r.get('cantidad_o_horas', 0)):.1f}",
            f"${float(r.get('costo_unitario_usd', 0)):,.2f}",
            f"${float(r.get('subtotal_usd', 0)):,.2f}",
        ])
    tabla_data.append(["", "TCO TOTAL ESTIMADO", "", "", f"${prop['tco_total_usd']:,.2f}"])

    tbl = Table(tabla_data, colWidths=[1.35 * inch, 2.35 * inch, 0.8 * inch, 0.95 * inch, 1.05 * inch])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e1b4b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#eef2ff")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
            ]
        )
    )
    story.append(tbl)

    doc.build(story)
    return buf.getvalue()
