import base64
from io import BytesIO
from pathlib import Path
import re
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

BASE_DIR = Path(__file__).resolve().parent
IMAGES_DIR = BASE_DIR / "generated_images"


def _s(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return "; ".join(_s(x) for x in val if _s(x))
    if isinstance(val, dict):
        partes = [f"{k}: {_s(v)}" for k, v in val.items() if _s(v)]
        return " | ".join(partes)
    return _limpiar_texto_exportacion(str(val).strip())


def _limpiar_texto_exportacion(texto: str) -> str:
    txt = texto or ""
    txt = txt.replace("\\$", "$")
    txt = re.sub(r"\$+\s*\\rightarrow\s*\$+", " → ", txt)
    txt = txt.replace("\\rightarrow", "→")
    txt = re.sub(r"\$([^$\n]{1,60})\$", r"\1", txt)
    txt = txt.replace("~", " ")
    return " ".join(txt.split()).strip()


def _data_url_a_bytes(data_url: str) -> bytes | None:
    txt = (data_url or "").strip()
    if not txt:
        return None
    if txt.startswith("data:image/") and ";base64," in txt:
        b64_part = txt.split(";base64,", 1)[1].strip()
        try:
            return base64.b64decode(b64_part)
        except Exception:
            return None
    if "/consultas/" in txt and txt.endswith(".png"):
        try:
            partes = txt.rstrip("/").split("/")
            idx_c = partes.index("consultas")
            cid = int(partes[idx_c + 1])
            tipo = partes[idx_c + 2].removesuffix(".png")
            if cid > 0 and tipo in ("arquitectura", "flujo"):
                ruta = (IMAGES_DIR / f"consulta_{cid}_{tipo}.png").resolve()
                if ruta.parent == IMAGES_DIR.resolve() and ruta.exists():
                    return ruta.read_bytes()
        except Exception:
            return None
    return None


def _obtener_imagen_arquitectura_bytes(prop: dict) -> bytes | None:
    visuales = prop.get("activos_visuales_patch_v21") or {}
    if isinstance(visuales, dict):
        img_bytes = _data_url_a_bytes(visuales.get("img_arquitectura_url"))
        if img_bytes:
            return img_bytes
    return mermaid_a_png_bytes((prop.get("diagrama_mermaid") or "").strip(), "arquitectura")


def _obtener_imagen_flujo_bytes(prop: dict) -> bytes | None:
    visuales = prop.get("activos_visuales_patch_v21") or {}
    if isinstance(visuales, dict):
        img_bytes = _data_url_a_bytes(visuales.get("img_flujo_url"))
        if img_bytes:
            return img_bytes
    return mermaid_a_png_bytes((prop.get("diagrama_flujo_mermaid") or "").strip(), "flujo")


def _deduplicar_textos(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    vistos: set[str] = set()
    resultado: list[tuple[str, str]] = []
    for label, txt in items:
        limpio = _s(txt)
        if not limpio:
            continue
        clave = " ".join(limpio.lower().split())
        if clave in vistos:
            continue
        vistos.add(clave)
        resultado.append((label, limpio))
    return resultado


def _normalizar_propuesta(data: dict) -> dict:
    if not isinstance(data, dict):
        data = {}

    meses = max(1, int(data.get("horizonte_meses") or 12))
    data["horizonte_meses"] = meses

    margen_pct = data.get("margen_efectivo_pct")
    if margen_pct is None:
        margen_pct = 10.0 if data.get("es_preset_orientativo") else 15.0
    try:
        margen_flt = max(0.0, min(200.0, float(margen_pct)))
    except (ValueError, TypeError):
        margen_flt = 15.0
    data["margen_efectivo_pct"] = margen_flt
    factor_margen = 1.0 + (margen_flt / 100.0)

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
        cons_blindado_m = round(total_cons_m * factor_margen, 2)
        cons_blindado_h = round(total_cons_h * factor_margen, 2)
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
        cell.text = _s(h)
        for p in cell.paragraphs:
            for run in p.runs:
                run.bold = True
                run.font.size = Pt(9.0)
                run.font.color.rgb = RGBColor(15, 23, 42)
    for row in rows:
        cells = tbl.add_row().cells
        for idx, val in enumerate(row):
            cells[idx].text = _s(val)
            for p in cells[idx].paragraphs:
                for run in p.runs:
                    run.font.size = Pt(9.0)
                    run.font.color.rgb = RGBColor(30, 41, 59)
    doc.add_paragraph()


def _agregar_texto_con_marcadores_docx(doc: Document, texto: str, png_flujo: bytes | None, png_arq: bytes | None) -> None:
    raw = _s(texto)
    if not raw:
        return
    segmentos = raw.split("{{IMG_FLUJO}}")
    for i, seg in enumerate(segmentos):
        sub_segs = seg.split("{{IMG_ARQUITECTURA}}")
        for j, s_part in enumerate(sub_segs):
            limpio = s_part.strip()
            if limpio:
                doc.add_paragraph(limpio)
            if j < len(sub_segs) - 1 and png_arq:
                try:
                    doc.add_picture(BytesIO(png_arq), width=Inches(6.2))
                except Exception:
                    pass
        if i < len(segmentos) - 1:
            if png_flujo:
                try:
                    p_lbl = doc.add_paragraph()
                    p_lbl.add_run("Flujo de Trabajo Operativo y Motor ML de Última Generación:").bold = True
                    doc.add_picture(BytesIO(png_flujo), width=Inches(6.2))
                except Exception:
                    doc.add_paragraph("[Flujo de Trabajo Operativo y Motor ML de Última Generación · {{IMG_FLUJO}}]")
            else:
                doc.add_paragraph("[Flujo de Trabajo Operativo y Motor ML de Última Generación · {{IMG_FLUJO}}]")


def generar_docx_bytes(data: dict, meta_cliente: dict | None = None) -> bytes:
    prop = _normalizar_propuesta(dict(data or {}))
    meses = prop["horizonte_meses"]
    margen_lbl = f"{prop['margen_efectivo_pct']:g}%"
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
    solicitante = _s(prop.get("usuario_nombre"))
    cargo = _s(prop.get("usuario_cargo"))
    if solicitante or cargo:
        txt_sol = f"{solicitante} — {cargo}".strip(" —")
        meta_parts.append(f"Preparado para: {txt_sol}")
    if prop.get("modalidad_proyecto"):
        meta_parts.append(f"Modalidad: {_s(prop.get('modalidad_proyecto'))}")
    if meta_cliente and meta_cliente.get("usuario_email"):
        meta_parts.append(f"Elaborado por: {_s(meta_cliente['usuario_email'])}")
    meta_parts.append(f"Horizonte: {meses} meses")
    p_m = doc.add_paragraph(" | ".join(meta_parts))
    if p_m.runs:
        p_m.runs[0].font.size = Pt(9.5)
        p_m.runs[0].font.color.rgb = RGBColor(100, 116, 139)

    png_arq = _obtener_imagen_arquitectura_bytes(prop)
    png_flujo = _obtener_imagen_flujo_bytes(prop)

    doc.add_heading("1. Resumen Ejecutivo, Alcance y Tarifario Fase 0", level=1)
    resumen_items = _deduplicar_textos([
        ("Resumen Ejecutivo", prop.get("resumen_ejecutivo")),
        ("Clasificación del Alcance", prop.get("clasificacion_modulo_y_nivel_ia")),
        ("Fase 0 · Diagnóstico y Tarifario Referencial", prop.get("tarifario_fase0_diagnostico")),
    ])
    for label, txt in resumen_items:
        p = doc.add_paragraph()
        if label != "Resumen Ejecutivo":
            p.add_run(f"{label}: ").bold = True
        p.add_run(txt)

    doc.add_heading("2. Arquitectura de la Solución y Diagrama Técnico", level=1)
    if png_arq:
        try:
            p_img = doc.add_paragraph()
            p_img.add_run("Diagrama Técnico de Arquitectura:").bold = True
            doc.add_picture(BytesIO(png_arq), width=Inches(6.2))
        except Exception:
            pass
    elif prop.get("diagrama_mermaid"):
        doc.add_paragraph(f"Fuente de Diagrama de Arquitectura (Mermaid):\n{_s(prop.get('diagrama_mermaid'))}")

    arq_det = prop.get("arquitectura_solucion_detallada") or {}
    arq_items = _deduplicar_textos([
        ("Diseño Técnico (Alto y Bajo Nivel)", arq_det.get("diseno_tecnico_alto_y_bajo_nivel") if isinstance(arq_det, dict) else prop.get("arquitectura_tecnica_detallada")),
        ("Ciberseguridad Zero-Trust y Cumplimiento", arq_det.get("ciberseguridad_zero_trust_y_cumplimiento") if isinstance(arq_det, dict) else prop.get("esquema_ciberseguridad_aplicado")),
        ("Sistemas Agénticos, IA y MLOps", arq_det.get("sistemas_agenticos_ia_y_mlops") if isinstance(arq_det, dict) else ""),
        ("Procesamiento de Datos y Gobernanza", arq_det.get("procesamiento_datos_y_gobernanza") if isinstance(arq_det, dict) else ""),
    ])
    for label, txt in arq_items:
        p = doc.add_paragraph()
        p.add_run(f"{label}: ").bold = True
        p.add_run(txt)

    guia = prop.get("guia_paso_a_paso_y_recomendacion") or {}
    evo = prop.get("ml_predictivo_y_evolucion_herramientas") or {}
    if isinstance(guia, dict) and (guia.get("recomendacion") or guia.get("paso_a_paso")):
        doc.add_heading("2.1 Paso a Paso de Ejecución y Recomendación", level=2)
        if guia.get("recomendacion"):
            p_rec = doc.add_paragraph()
            p_rec.add_run("Recomendación: ").bold = True
            p_rec.add_run(_s(guia.get("recomendacion")))
        for paso in (guia.get("paso_a_paso") or []):
            doc.add_paragraph(_s(paso), style="List Bullet")

    if isinstance(evo, dict) and (evo.get("modelo_predictivo_objetivo") or evo.get("herramientas_evolucion")):
        doc.add_heading("2.2 ML Predictivo y Evolución de Herramientas", level=2)
        if evo.get("modelo_predictivo_objetivo"):
            doc.add_paragraph(
                f"Objetivo Predictivo: {_s(evo.get('modelo_predictivo_objetivo'))} · "
                f"Analítica: {_s(evo.get('analitica_objetivo'))} · "
                f"Horizonte: {_s(evo.get('horizonte_prediccion'))} · "
                f"Factor ML: {_s(evo.get('factor_evolucion_ml') or 1.0)}x"
            )
        for it in (evo.get("herramientas_evolucion") or []):
            if isinstance(it, dict):
                doc.add_paragraph(
                    f"{_s(it.get('herramienta'))} — {_s(it.get('accion_evolucion'))}: {_s(it.get('justificacion_predictiva'))}",
                    style="List Bullet",
                )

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
        doc.add_heading("4. Comparativa Multi-Cloud (AWS vs. Azure vs. GCP)", level=1)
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
    mig_items = _deduplicar_textos([
        ("Migración Colaborativa (Google Workspace ↔ Microsoft 365)", mig.get("migracion_colaborativa_workspace_m365") if isinstance(mig, dict) else ""),
        ("Migración de Infraestructura (7 Rs y Cutover)", mig.get("migracion_infraestructura_7rs_y_cutover") if isinstance(mig, dict) else ""),
        ("DRP (RTO / RPO y Respaldo Inmutable)", mig.get("drp_rto_rpo_y_respaldo_inmutable") if isinstance(mig, dict) else ""),
    ])
    if mig_items:
        doc.add_heading("5. Escenarios de Migración y Continuidad de Negocio (DRP)", level=1)
        for label, txt in mig_items:
            p = doc.add_paragraph()
            p.add_run(f"{label}: ").bold = True
            p.add_run(txt)

    doc.add_heading("6. Flujo de Trabajo Operativo y Motor ML de Última Generación", level=1)
    if prop.get("proceso_explicativo_implementacion"):
        _agregar_texto_con_marcadores_docx(doc, _s(prop.get("proceso_explicativo_implementacion")), png_flujo, png_arq)

    if "{{IMG_FLUJO}}" not in _s(prop.get("proceso_explicativo_implementacion")):
        if png_flujo:
            try:
                p_img_f = doc.add_paragraph()
                p_img_f.add_run("Flujo de Trabajo Operativo y Motor ML de Última Generación:").bold = True
                doc.add_picture(BytesIO(png_flujo), width=Inches(6.2))
            except Exception:
                pass
        elif prop.get("diagrama_flujo_mermaid"):
            doc.add_paragraph(f"Fuente de Diagrama de Flujo (Mermaid):\n{_s(prop.get('diagrama_flujo_mermaid'))}")

    tdr = prop.get("terminos_de_referencia_tdr") or {}
    tdr_items = _deduplicar_textos([
        ("TDR · Objeto y Alcance", tdr.get("objeto_y_alcance") if isinstance(tdr, dict) else ""),
        ("TDR · Entregables Obligatorios", tdr.get("entregables_obligatorios") if isinstance(tdr, dict) else ""),
        ("TDR · SLAs Exigidos", tdr.get("slas_exigidos") if isinstance(tdr, dict) else ""),
        ("TDR · Equipo Técnico y Criterios de Aceptación", tdr.get("perfil_equipo_y_criterios_aceptacion") if isinstance(tdr, dict) else ""),
    ])
    for label, txt in tdr_items:
        p = doc.add_paragraph()
        p.add_run(f"{label}: ").bold = True
        p.add_run(txt)

    arte = prop.get("arte_y_diagramas_specs") or {}
    if isinstance(arte, dict) and arte.get("prompt_maestro_infografia_ingles"):
        p_pr = doc.add_paragraph()
        p_pr.add_run("Prompt Maestro para Infografía Técnica (Inglés): ").bold = True
        p_pr.add_run(_s(arte.get("prompt_maestro_infografia_ingles")))

    doc.add_heading(f"7. Desglose Financiero, Licenciamiento y TCO (Base vs. Margen {margen_lbl})", level=1)
    fin3 = prop.get("desglose_financiero_tres_rubros") or {}
    fin_items = _deduplicar_textos([
        (
            "1. Costo por Herramienta / Licenciamiento",
            f"Consumo/Licenciamiento base ({meses}m): ${prop['total_consumo_horizonte_usd']:,.2f} USD (${prop['consumo_base_mensual_usd']:,.2f}/mes) · Con margen {margen_lbl}: ${prop['total_consumo_blindado_horizonte_usd']:,.2f} USD.",
        ),
        (
            "2. Costo por Consumo (OPEX Cloud / Tokens / Inferencia)",
            fin3.get("rubro_2_consumo_opex_cloud_y_tokens") if isinstance(fin3, dict) else "",
        ),
        (
            "3. Costo de Implementación y Soporte",
            f"Implementación: ${prop['total_implementacion_usd']:,.2f} USD · Soporte ({meses}m): ${prop['total_soporte_horizonte_usd']:,.2f} USD.",
        ),
    ])
    for label, txt in fin_items:
        p = doc.add_paragraph()
        p.add_run(f"{label}: ").bold = True
        p.add_run(txt)

    herramientas = [
        [
            _s(item.get("herramienta_o_servicio")),
            _s(item.get("formato_licenciamiento") or item.get("modulo_y_nube")),
            _s(item.get("tarifa_publica_o_ref") or "Ref. USD"),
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
        ["Marca / Servicio", "Licenciamiento / Módulo", "Tarifa Pública / Ref.", "Impl. USD", "Cons./Mes", "Sop./Mes", f"Total ({meses}m)"],
        herramientas,
    )

    p_tco = doc.add_paragraph()
    r_tco = p_tco.add_run(
        f"Implementación: ${prop['total_implementacion_usd']:,.2f} USD | "
        f"Consumo Base ({meses}m): ${prop['total_consumo_horizonte_usd']:,.2f} USD | "
        f"Consumo c/ Margen {margen_lbl} ({meses}m): ${prop['total_consumo_blindado_horizonte_usd']:,.2f} USD | "
        f"Soporte ({meses}m): ${prop['total_soporte_horizonte_usd']:,.2f} USD\n"
        f"TCO Base ({meses}m): ${prop['tco_total_usd']:,.2f} USD | "
        f"TCO c/ Margen {margen_lbl} ({meses}m): ${prop['tco_blindado_total_usd']:,.2f} USD"
    )
    r_tco.bold = True

    if isinstance(fin3, dict) and (fin3.get("preguntas_parametros_recalculo") or []):
        doc.add_heading("8. Parámetros Sugeridos para Recalcular", level=1)
        for q in (fin3.get("preguntas_parametros_recalculo") or []):
            doc.add_paragraph(_s(q), style="List Bullet")

    bitacora_img = prop.get("bitacora_imagenes") or []
    if bitacora_img:
        doc.add_heading("9. Bitácora de Imágenes Generadas", level=1)
        for item in bitacora_img:
            if isinstance(item, dict):
                doc.add_paragraph(
                    f"{_s(item.get('tipo')).upper()} · {_s(item.get('fecha_utc'))} · {_s(item.get('usuario_email'))} · {_s(item.get('archivo'))}",
                    style="List Bullet",
                )

    val_prev = prop.get("validacion_previa") or {}
    doc.add_heading("10. Validación Previa y Alcance Orientativo", level=1)
    p_aviso = doc.add_paragraph(
        "Esta propuesta constituye una estimación técnica y financiera orientativa. Antes de adquirir licenciamiento, "
        "firmar contratos o ejecutar cambios en entornos productivos, conviene que una persona responsable revise los "
        "supuestos técnicos, confirmaciones 'No aplica' y rubros de costo, y realice una validación puntual si el "
        "impacto operativo o de seguridad es crítico."
    )
    if p_aviso.runs:
        p_aviso.runs[0].font.size = Pt(9.5)
    if isinstance(val_prev, dict) and (val_prev.get("revisado_por") or val_prev.get("observacion") or val_prev.get("items_marcados")):
        doc.add_paragraph(
            f"Registro de revisión previa: {_s(val_prev.get('revisado_por')) or 'Sin nombre'} · "
            f"Puntos marcados: {_s(val_prev.get('items_marcados') or 0)}/4 · "
            f"Nota: {_s(val_prev.get('observacion')) or 'Sin observaciones adicionales'}"
        )

    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def _agregar_rl_image_seguro(story: list, img_bytes: bytes | None) -> None:
    if not img_bytes:
        return
    try:
        story.append(RLImage(BytesIO(img_bytes), width=6.8 * inch, height=3.1 * inch, kind="proportional"))
        story.append(Spacer(1, 6))
    except Exception:
        pass


def generar_pdf_bytes(data: dict, meta_cliente: dict | None = None) -> bytes:
    prop = _normalizar_propuesta(dict(data or {}))
    meses = prop["horizonte_meses"]
    margen_lbl = f"{prop['margen_efectivo_pct']:g}%"
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    kicker_style = ParagraphStyle(
        "KickerConsultoria",
        parent=styles["Normal"],
        fontSize=9.0,
        leading=12.0,
        spaceAfter=4,
        textColor=colors.HexColor("#1d4ed8"),
    )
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
    cell_style = ParagraphStyle(
        "CellConsultoria",
        parent=styles["Normal"],
        fontSize=8.0,
        leading=10.5,
        textColor=colors.HexColor("#1e293b"),
    )
    hdr_style = ParagraphStyle(
        "HdrConsultoria",
        parent=styles["Normal"],
        fontSize=8.2,
        leading=10.5,
        textColor=colors.white,
    )

    story = []
    story.append(Paragraph("<b>INFORME EJECUTIVO DE CONSULTORÍA · COMPTECH</b>", kicker_style))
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
    solicitante = _s(prop.get("usuario_nombre"))
    cargo = _s(prop.get("usuario_cargo"))
    if solicitante or cargo:
        meta_parts.append(f"<b>Preparado para:</b> {escape(f'{solicitante} — {cargo}'.strip(' —'))}")
    if prop.get("modalidad_proyecto"):
        meta_parts.append(f"<b>Modalidad:</b> {escape(_s(prop.get('modalidad_proyecto')))}")
    meta_parts.append(f"<b>Horizonte:</b> {meses} meses")
    story.append(Paragraph(" | ".join(meta_parts), body))
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Resumen Ejecutivo", h1))
    story.append(Paragraph(escape(_s(prop.get("resumen_ejecutivo"))), body))

    story.append(Paragraph("2. Arquitectura de la Solución y Diagrama Técnico", h1))
    arq_det = prop.get("arquitectura_solucion_detallada") or {}
    arq_items = _deduplicar_textos([
        ("Diseño Técnico", arq_det.get("diseno_tecnico_alto_y_bajo_nivel") if isinstance(arq_det, dict) else prop.get("arquitectura_tecnica_detallada")),
        ("Ciberseguridad Zero-Trust", arq_det.get("ciberseguridad_zero_trust_y_cumplimiento") if isinstance(arq_det, dict) else prop.get("esquema_ciberseguridad_aplicado")),
        ("Sistemas Agénticos, IA y MLOps", arq_det.get("sistemas_agenticos_ia_y_mlops") if isinstance(arq_det, dict) else ""),
        ("Procesamiento de Datos", arq_det.get("procesamiento_datos_y_gobernanza") if isinstance(arq_det, dict) else ""),
    ])
    for label, txt in arq_items:
        story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(txt)}", body))

    guia = prop.get("guia_paso_a_paso_y_recomendacion") or {}
    if isinstance(guia, dict) and (guia.get("recomendacion") or guia.get("paso_a_paso")):
        if guia.get("recomendacion"):
            story.append(Paragraph(f"<b>Recomendación:</b> {escape(_s(guia.get('recomendacion')))}", body))
        for paso in (guia.get("paso_a_paso") or []):
            story.append(Paragraph(f"• {escape(_s(paso))}", body))

    evo = prop.get("ml_predictivo_y_evolucion_herramientas") or {}
    if isinstance(evo, dict) and (evo.get("modelo_predictivo_objetivo") or evo.get("herramientas_evolucion")):
        story.append(
            Paragraph(
                f"<b>ML Predictivo y Evolución:</b> {escape(_s(evo.get('modelo_predictivo_objetivo')))} "
                f"({escape(_s(evo.get('analitica_objetivo')))}, factor {escape(_s(evo.get('factor_evolucion_ml') or 1.0))}x)",
                body,
            )
        )
        for it in (evo.get("herramientas_evolucion") or []):
            if isinstance(it, dict):
                story.append(
                    Paragraph(
                        f"• <b>{escape(_s(it.get('herramienta')))}</b> — {escape(_s(it.get('accion_evolucion')))}: "
                        f"{escape(_s(it.get('justificacion_predictiva')))}",
                        body,
                    )
                )

    png_arq = _obtener_imagen_arquitectura_bytes(prop)
    _agregar_rl_image_seguro(story, png_arq)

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
        filas_c = [[
            Paragraph("<b>Proveedor / Nube</b>", hdr_style),
            Paragraph("<b>Capacidades</b>", hdr_style),
            Paragraph("<b>Seguridad / ISO</b>", hdr_style),
            Paragraph("<b>Recomendación</b>", hdr_style),
        ]]
        for row in comp_items:
            if isinstance(row, dict):
                filas_c.append([
                    Paragraph(escape(_s(row.get("opcion_o_proveedor"))), cell_style),
                    Paragraph(escape(_s(row.get("capacidades_clave"))), cell_style),
                    Paragraph(escape(_s(row.get("cumplimiento_seguridad_iso"))), cell_style),
                    Paragraph(escape(_s(row.get("recomendacion"))), cell_style),
                ])
        tbl_c = Table(filas_c, colWidths=[1.35 * inch, 2.15 * inch, 1.65 * inch, 1.65 * inch])
        tbl_c.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ]
            )
        )
        story.append(tbl_c)
        story.append(Spacer(1, 8))

    mig = prop.get("migracion_y_continuidad_drp") or {}
    mig_items = _deduplicar_textos([
        ("Migración Colaborativa", mig.get("migracion_colaborativa_workspace_m365") if isinstance(mig, dict) else ""),
        ("Migración de Infraestructura", mig.get("migracion_infraestructura_7rs_y_cutover") if isinstance(mig, dict) else ""),
        ("DRP / RTO / RPO", mig.get("drp_rto_rpo_y_respaldo_inmutable") if isinstance(mig, dict) else ""),
    ])
    if mig_items:
        story.append(Paragraph("5. Migración y Continuidad de Negocio (DRP)", h1))
        for label, txt in mig_items:
            story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(txt)}", body))

    png_flujo = _obtener_imagen_flujo_bytes(prop)
    if png_flujo:
        story.append(Paragraph("6. Flujo de Trabajo Operativo y Motor ML de Última Generación", h1))
        _agregar_rl_image_seguro(story, png_flujo)

    tdr = prop.get("terminos_de_referencia_tdr") or {}
    tdr_items = _deduplicar_textos([
        ("Objeto y Alcance", tdr.get("objeto_y_alcance") if isinstance(tdr, dict) else ""),
        ("Entregables Obligatorios", tdr.get("entregables_obligatorios") if isinstance(tdr, dict) else ""),
        ("SLAs Exigidos", tdr.get("slas_exigidos") if isinstance(tdr, dict) else ""),
        ("Equipo y Criterios de Aceptación", tdr.get("perfil_equipo_y_criterios_aceptacion") if isinstance(tdr, dict) else ""),
    ])
    if tdr_items:
        story.append(Paragraph("7. Términos de Referencia (TDR)", h1))
        for label, txt in tdr_items:
            story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(txt)}", body))

    story.append(Paragraph("8. Desglose Financiero y TCO", h1))
    fin3 = prop.get("desglose_financiero_tres_rubros") or {}
    fin_items = _deduplicar_textos([
        (
            "1. Licenciamiento / Herramientas",
            f"Consumo/Licenciamiento base ({meses}m): ${prop['total_consumo_horizonte_usd']:,.2f} USD (${prop['consumo_base_mensual_usd']:,.2f}/mes) · Con margen {margen_lbl}: ${prop['total_consumo_blindado_horizonte_usd']:,.2f} USD.",
        ),
        (
            "2. Consumo OPEX Cloud / Tokens",
            fin3.get("rubro_2_consumo_opex_cloud_y_tokens") if isinstance(fin3, dict) else "",
        ),
        (
            "3. Implementación y Soporte",
            f"Implementación: ${prop['total_implementacion_usd']:,.2f} USD · Soporte ({meses}m): ${prop['total_soporte_horizonte_usd']:,.2f} USD.",
        ),
    ])
    for label, txt in fin_items:
        story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(txt)}", body))

    herramientas = prop.get("desglose_herramientas_y_soporte") or []
    if herramientas:
        filas_h = [[
            Paragraph("<b>Marca / Servicio</b>", hdr_style),
            Paragraph("<b>Impl. USD</b>", hdr_style),
            Paragraph("<b>Cons./Mes</b>", hdr_style),
            Paragraph("<b>Sop./Mes</b>", hdr_style),
            Paragraph(f"<b>Total ({meses}m)</b>", hdr_style),
        ]]
        for item in herramientas:
            if isinstance(item, dict):
                filas_h.append([
                    Paragraph(escape(_s(item.get("herramienta_o_servicio"))), cell_style),
                    Paragraph(f"${float(item.get('costo_implementacion_usd') or 0):,.2f}", cell_style),
                    Paragraph(f"${float(item.get('costo_consumo_mensual_usd') or 0):,.2f}", cell_style),
                    Paragraph(f"${float(item.get('costo_soporte_mensual_usd') or 0):,.2f}", cell_style),
                    Paragraph(f"${float(item.get('subtotal_horizonte_usd') or 0):,.2f}", cell_style),
                ])
        tbl_h = Table(filas_h, colWidths=[2.6 * inch, 1.05 * inch, 1.05 * inch, 1.0 * inch, 1.1 * inch])
        tbl_h.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ]
            )
        )
        story.append(tbl_h)
        story.append(Spacer(1, 8))

    story.append(
        Paragraph(
            f"<b>Implementación:</b> ${prop['total_implementacion_usd']:,.2f} USD | "
            f"<b>Consumo Base ({meses}m):</b> ${prop['total_consumo_horizonte_usd']:,.2f} USD | "
            f"<b>Consumo c/ Margen {margen_lbl} ({meses}m):</b> ${prop['total_consumo_blindado_horizonte_usd']:,.2f} USD | "
            f"<b>Soporte ({meses}m):</b> ${prop['total_soporte_horizonte_usd']:,.2f} USD<br/>"
            f"<b>TCO Base ({meses}m):</b> ${prop['tco_total_usd']:,.2f} USD | "
            f"<b>TCO c/ Margen {margen_lbl} ({meses}m):</b> ${prop['tco_blindado_total_usd']:,.2f} USD",
            body,
        )
    )

    val_prev = prop.get("validacion_previa") or {}
    story.append(Paragraph("9. Validación Previa y Alcance Orientativo", h1))
    story.append(
        Paragraph(
            "Esta propuesta constituye una estimación técnica y financiera orientativa. Antes de adquirir licenciamiento, "
            "firmar contratos o ejecutar cambios en entornos productivos, conviene que una persona responsable revise los "
            "supuestos técnicos, confirmaciones 'No aplica' y rubros de costo, y realice una validación puntual si el "
            "impacto operativo o de seguridad es crítico.",
            body,
        )
    )
    if isinstance(val_prev, dict) and (val_prev.get("revisado_por") or val_prev.get("observacion") or val_prev.get("items_marcados")):
        story.append(
            Paragraph(
                f"<b>Registro de revisión previa:</b> {escape(_s(val_prev.get('revisado_por')) or 'Sin nombre')} · "
                f"<b>Puntos marcados:</b> {escape(_s(val_prev.get('items_marcados') or 0))}/4 · "
                f"<b>Nota:</b> {escape(_s(val_prev.get('observacion')) or 'Sin observaciones adicionales')}",
                body,
            )
        )

    doc.build(story)
    return buf.getvalue()
