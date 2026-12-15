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

BASE_DIR = Path(__file__).resolve().parent
IMAGES_DIR = BASE_DIR / "generated_images"


def _limpiar_texto_exportacion(texto: str) -> str:
    txt = texto or ""
    txt = txt.replace("\\$", "$")
    txt = re.sub(r"\$+\s*\\rightarrow\s*\$+", " → ", txt)
    txt = txt.replace("\\rightarrow", "→")
    txt = re.sub(r"\$([^$\n]{1,60})\$", r"\1", txt)
    txt = txt.replace("~", " ")
    return " ".join(txt.split()).strip()


def _s(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return "; ".join(_s(x) for x in val if _s(x))
    if isinstance(val, dict):
        partes = [f"{k}: {_s(v)}" for k, v in val.items() if _s(v)]
        return " | ".join(partes)
    return _limpiar_texto_exportacion(str(val).strip())


def _obtener_marca_encabezado(prop: dict, meta_cliente: dict | None) -> str:
    if meta_cliente and meta_cliente.get("marca_header"):
        return _s(meta_cliente["marca_header"])
    if prop.get("marca_header"):
        return _s(prop["marca_header"])
    if meta_cliente and meta_cliente.get("es_master_admin"):
        return "COMPTECH · ARQUITECLOUD"
    if meta_cliente and meta_cliente.get("empresa_nombre"):
        return _s(meta_cliente["empresa_nombre"]).upper()
    return "ARQUITECLOUD"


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
    m = re.match(r"^/api/consultoria/consultas/(\d+)/imagen/(arquitectura|flujo)\.png$", txt)
    if m:
        try:
            cid = int(m.group(1))
            tipo = m.group(2)
            ruta = (IMAGES_DIR / f"consulta_{cid}_{tipo}.png").resolve()
            if ruta.parent == IMAGES_DIR.resolve() and ruta.exists():
                return ruta.read_bytes()
        except Exception:
            return None
    return None


def _obtener_imagen_arquitectura_bytes(prop: dict) -> bytes | None:
    if isinstance(prop.get("_png_arquitectura_bytes"), (bytes, bytearray)):
        return bytes(prop["_png_arquitectura_bytes"])
    visuales = prop.get("activos_visuales_patch_v21") or {}
    if isinstance(visuales, dict):
        img_bytes = _data_url_a_bytes(visuales.get("img_arquitectura_url") or "")
        if img_bytes:
            return img_bytes
    for ev in reversed(prop.get("bitacora_imagenes") or []):
        if isinstance(ev, dict) and ev.get("tipo") == "arquitectura":
            img_bytes = _data_url_a_bytes(ev.get("url_descarga") or "")
            if img_bytes:
                return img_bytes
    return None


def _obtener_imagen_flujo_bytes(prop: dict) -> bytes | None:
    if isinstance(prop.get("_png_flujo_bytes"), (bytes, bytearray)):
        return bytes(prop["_png_flujo_bytes"])
    visuales = prop.get("activos_visuales_patch_v21") or {}
    if isinstance(visuales, dict):
        img_bytes = _data_url_a_bytes(visuales.get("img_flujo_url") or "")
        if img_bytes:
            return img_bytes
    for ev in reversed(prop.get("bitacora_imagenes") or []):
        if isinstance(ev, dict) and ev.get("tipo") == "flujo":
            img_bytes = _data_url_a_bytes(ev.get("url_descarga") or "")
            if img_bytes:
                return img_bytes
    return None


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


def _obtener_cronograma_implementacion(prop: dict) -> list[dict[str, str]]:
    cron = prop.get("cronograma_implementacion")
    if isinstance(cron, list) and cron:
        out: list[dict[str, str]] = []
        for f in cron:
            if isinstance(f, dict):
                out.append({
                    "fase": _s(f.get("fase") or "Fase"),
                    "duracion": _s(f.get("duracion") or "Por definir"),
                    "actividades": _s(f.get("actividades") or ""),
                    "entregable": _s(f.get("entregable") or ""),
                })
        if out:
            return out

    es_mig = "migr" in _s(prop.get("modalidad_proyecto")).lower()
    if es_mig:
        return [
            {
                "fase": "Fase 1 · Levantamiento y Diseño",
                "duracion": "Semana 1",
                "actividades": "Inventario, validación de licencias/pool, conectividad y diseño técnico.",
                "entregable": "Documento de alcance y plan de corte.",
            },
            {
                "fase": "Fase 2 · Preparación y Piloto",
                "duracion": "Semanas 2–3",
                "actividades": "Configuración base, asignación de licencias/pool y pruebas piloto controladas.",
                "entregable": "Entorno piloto validado y checklist de seguridad.",
            },
            {
                "fase": "Fase 3 · Corte y Estabilización",
                "duracion": "Semana 4",
                "actividades": "Ejecución por oleadas, validación operativa/HITL y plan de reversión.",
                "entregable": "Operación activa y acta de puesta en marcha.",
            },
            {
                "fase": "Fase 4 · Transferencia y Soporte",
                "duracion": "Mes 2 en adelante",
                "actividades": "Capacitación, control de consumo/licencias y seguimiento continuo.",
                "entregable": "Manual operativo y cierre de fase inicial.",
            },
        ]

    return [
        {
            "fase": "Fase 1 · Validación y Preparación",
            "duracion": "Días 1–3",
            "actividades": "Confirmación de licencias/pool, roles, políticas base y requisitos del cliente.",
            "entregable": "Matriz de licencias/accesos aprobada.",
        },
        {
            "fase": "Fase 2 · Configuración y Piloto",
            "duracion": "Días 4–7",
            "actividades": "Aprovisionamiento/renovación, configuración de flujos y pruebas con revisión humana.",
            "entregable": "Configuración operativa y validación piloto.",
        },
        {
            "fase": "Fase 3 · Despliegue y Entrega",
            "duracion": "Días 8–10",
            "actividades": "Habilitación completa por equipo, verificación de costos/consumo y transferencia.",
            "entregable": "Entrega formal y guía de uso.",
        },
    ]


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

    data["cronograma_implementacion"] = _obtener_cronograma_implementacion(data)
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
    raw = raw.replace("{{IMG_ARQUITECTURA}}", "")
    if not raw:
        return
    segmentos = raw.split("{{IMG_FLUJO}}")
    for i, seg in enumerate(segmentos):
        limpio = re.sub(r"\s+—\s*$", "", seg.strip()).strip()
        if limpio:
            doc.add_paragraph(limpio)
        if i < len(segmentos) - 1 and png_flujo:
            try:
                p_lbl = doc.add_paragraph()
                p_lbl.add_run("Flujo de Trabajo Operativo:").bold = True
                doc.add_picture(BytesIO(png_flujo), width=Inches(6.2))
            except Exception:
                pass


def _tiene_ml_activo(prop: dict) -> bool:
    dim = prop.get("dimensionamiento_estructurado") or {}
    if isinstance(dim, dict):
        if dim.get("ml_predictivo_detalle") or dim.get("mlops_detalle"):
            return True
    return False


def _obtener_texto_rubro_a(prop: dict) -> str:
    meses = prop["horizonte_meses"]
    margen_lbl = f"{prop['margen_efectivo_pct']:g}%"
    rubros_txt = prop.get("desglose_financiero_tres_rubros") or {}
    if isinstance(rubros_txt, dict) and rubros_txt.get("rubro_1_licenciamiento_herramientas"):
        return _s(rubros_txt.get("rubro_1_licenciamiento_herramientas"))
    return (
        f"Base {meses}m: ${prop['total_consumo_horizonte_usd']:,.2f} USD (${prop['consumo_base_mensual_usd']:,.2f}/mes) · "
        f"Con margen {margen_lbl} ({meses}m): ${prop['total_consumo_blindado_horizonte_usd']:,.2f} USD (${prop['consumo_blindado_mensual_usd']:,.2f}/mes)."
    )


def generar_docx_bytes(data: dict, meta_cliente: dict | None = None) -> bytes:
    prop = _normalizar_propuesta(dict(data or {}))
    meses = prop["horizonte_meses"]
    margen_lbl = f"{prop['margen_efectivo_pct']:g}%"
    marca_header = _obtener_marca_encabezado(prop, meta_cliente)
    doc = Document()

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)

    p_kicker = doc.add_paragraph()
    r_k = p_kicker.add_run(f"INFORME EJECUTIVO DE CONSULTORÍA · {marca_header} · ISO/IEC 27001 · ISO 41001 · TOGAF")
    r_k.bold = True
    r_k.font.size = Pt(9.5)
    r_k.font.color.rgb = RGBColor(29, 78, 216)

    p_tit = doc.add_paragraph()
    r_t = p_tit.add_run(_s(prop.get("titulo_propuesta")) or "Informe de Consultoría")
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

    doc.add_heading("1. Informe de Consultoría · Resumen Ejecutivo y Alcance", level=1)
    resumen_items = _deduplicar_textos([
        ("Resumen Ejecutivo", prop.get("resumen_ejecutivo")),
        ("Clasificación del Alcance", prop.get("clasificacion_modulo_y_nivel_ia")),
        ("Diagnóstico Inicial / Fase 0", prop.get("tarifario_fase0_diagnostico")),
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

    arq_det = prop.get("arquitectura_solucion_detallada") or {}
    arq_items = _deduplicar_textos([
        ("Diseño Técnico", arq_det.get("diseno_tecnico_alto_y_bajo_nivel") if isinstance(arq_det, dict) else prop.get("arquitectura_tecnica_detallada")),
        ("Ciberseguridad y Cumplimiento", arq_det.get("ciberseguridad_zero_trust_y_cumplimiento") if isinstance(arq_det, dict) else prop.get("esquema_ciberseguridad_aplicado")),
        ("Sistemas Agénticos, IA y MLOps", arq_det.get("sistemas_agenticos_ia_y_mlops") if isinstance(arq_det, dict) else ""),
        ("Datos y Gobernanza", arq_det.get("procesamiento_datos_y_gobernanza") if isinstance(arq_det, dict) else ""),
    ])
    for label, txt in arq_items:
        p = doc.add_paragraph()
        p.add_run(f"{label}: ").bold = True
        p.add_run(txt)

    evo = prop.get("ml_predictivo_y_evolucion_herramientas") or {}
    if _tiene_ml_activo(prop) and isinstance(evo, dict) and evo.get("herramientas_evolucion"):
        doc.add_heading("3. ML Predictivo y Evolución de Herramientas", level=1)
        if evo.get("modelo_predictivo_objetivo"):
            doc.add_paragraph(
                f"Variable objetivo: {_s(evo.get('modelo_predictivo_objetivo'))} · "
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
    if isinstance(dim, dict) and (dim.get("resumen_dimensionamiento") or dim.get("filas") or dim.get("ciberseguridad_y_pentesting_detalle")):
        doc.add_heading("4. Dimensionamiento y Ciberseguridad / Cumplimiento", level=1)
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
            ["Línea Ciber / Cumplimiento", "Parámetros", "Estándar / Metodología", "Impl./Consultoría", "Consumo/Op. Mes"],
            cs_rows,
        )

    comp_items = prop.get("tdr_y_comparativa_licitacion") or []
    if comp_items:
        doc.add_heading("5. Comparativa y Continuidad (DRP)", level=1)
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
            ["Proveedor / Opción", "Capacidades", "Estándares / Seguridad", "Costos / SLA", "Recomendación"],
            filas_c,
        )

    mig = prop.get("migracion_y_continuidad_drp") or {}
    mig_items = _deduplicar_textos([
        ("Continuidad / DRP", mig.get("drp_rto_rpo_y_respaldo_inmutable") if isinstance(mig, dict) else ""),
    ])
    for label, txt in mig_items:
        p = doc.add_paragraph()
        p.add_run(f"{label}: ").bold = True
        p.add_run(txt)

    manual = prop.get("manual_instalacion") or {}
    guia = prop.get("guia_paso_a_paso_y_recomendacion") or {}
    req_cli = (manual.get("requisitos_lado_cliente") if isinstance(manual, dict) else None) or []
    pasos_inst = (manual.get("pasos_instalacion") if isinstance(manual, dict) else None) or (guia.get("paso_a_paso") if isinstance(guia, dict) else []) or []
    rec_inst = (manual.get("recomendacion_instalacion") if isinstance(manual, dict) else None) or (guia.get("recomendacion") if isinstance(guia, dict) else "")

    doc.add_heading("6. Manual de Instalación a Detalle y Cronograma Sugerido", level=1)
    if req_cli:
        doc.add_heading("6.1 Requisitos del Lado del Cliente e Información Previa para Iniciar la Instalación", level=2)
        for req_item in req_cli:
            doc.add_paragraph(_s(req_item), style="List Bullet")

    if pasos_inst or rec_inst:
        doc.add_heading("6.2 Procedimiento de Instalación, Configuración y Operación", level=2)
        if rec_inst:
            p_rec = doc.add_paragraph()
            p_rec.add_run("Recomendación de instalación: ").bold = True
            p_rec.add_run(_s(rec_inst))
        for paso in pasos_inst:
            doc.add_paragraph(_s(paso), style="List Bullet")

    doc.add_heading("6.3 Cronograma de Implementación Sugerido (Fases y Tiempos)", level=2)
    cron_rows = [
        [f["fase"], f["duracion"], f["actividades"], f["entregable"]]
        for f in prop["cronograma_implementacion"]
    ]
    _add_styled_table(
        doc,
        ["Fase", "Tiempo Estimado", "Actividades Clave", "Entregable"],
        cron_rows,
    )

    if prop.get("proceso_explicativo_implementacion"):
        _agregar_texto_con_marcadores_docx(doc, _s(prop.get("proceso_explicativo_implementacion")), png_flujo, png_arq)
    elif png_flujo:
        try:
            doc.add_picture(BytesIO(png_flujo), width=Inches(6.2))
        except Exception:
            pass

    tdr = prop.get("terminos_de_referencia_tdr") or {}
    tdr_items = _deduplicar_textos([
        ("Objeto y Alcance de la Licitación", tdr.get("objeto_y_alcance") if isinstance(tdr, dict) else ""),
        ("Requisitos Técnicos Mínimos", tdr.get("requisitos_tecnicos_minimos") if isinstance(tdr, dict) else ""),
        ("Entregables Exigidos", tdr.get("entregables_obligatorios") if isinstance(tdr, dict) else ""),
        ("SLAs y Criterios de Aceptación", tdr.get("slas_exigidos") if isinstance(tdr, dict) else ""),
        ("Perfil y Evaluación de Proveedores", tdr.get("perfil_equipo_y_criterios_aceptacion") if isinstance(tdr, dict) else ""),
    ])
    if tdr_items:
        doc.add_heading("7. Términos de Referencia (TDR) para Licitación", level=1)
        for label, txt in tdr_items:
            p = doc.add_paragraph()
            p.add_run(f"{label}: ").bold = True
            p.add_run(txt)

    doc.add_heading(f"8. Desglose Financiero y TCO (Base vs. Margen {margen_lbl})", level=1)
    p_r1 = doc.add_paragraph()
    p_r1.add_run("Rubro A · Licencias / Pool y Consumo: ").bold = True
    p_r1.add_run(_obtener_texto_rubro_a(prop))

    p_r2 = doc.add_paragraph()
    p_r2.add_run("Rubro B · Implementación: ").bold = True
    p_r2.add_run(f"${prop['total_implementacion_usd']:,.2f} USD.")

    p_r3 = doc.add_paragraph()
    p_r3.add_run("Rubro C · Soporte y Optimización: ").bold = True
    p_r3.add_run(f"${prop['total_soporte_horizonte_usd']:,.2f} USD en {meses} meses.")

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
        ["Herramienta / Servicio", "Licenciamiento / Pool / Módulo", "Tarifa Pública / Ref.", "Impl. USD", "Cons./Mes", "Sop./Mes", f"Total ({meses}m)"],
        herramientas,
    )

    p_tco = doc.add_paragraph()
    r_tco = p_tco.add_run(
        f"TCO Base ({meses}m): ${prop['tco_total_usd']:,.2f} USD | "
        f"TCO con Margen {margen_lbl} (Impl. + Consumo c/ margen + Soporte, {meses}m): ${prop['tco_blindado_total_usd']:,.2f} USD"
    )
    r_tco.bold = True

    val_prev = prop.get("validacion_previa") or {}
    doc.add_heading("9. Validación Previa y Alcance Orientativo", level=1)
    p_aviso = doc.add_paragraph(
        "Esta propuesta constituye una estimación técnica y financiera orientativa. Antes de contratar o ejecutar "
        "cambios en producción, conviene que una persona responsable revise los supuestos técnicos, confirmaciones "
        "'No aplica' y rubros de costo, y realice una validación puntual si el impacto es crítico."
    )
    if p_aviso.runs:
        p_aviso.runs[0].font.size = Pt(9.5)
    if isinstance(val_prev, dict) and (val_prev.get("revisado_por") or val_prev.get("observacion") or val_prev.get("items_marcados")):
        doc.add_paragraph(
            f"Revisión previa: {_s(val_prev.get('revisado_por')) or 'Sin nombre'} · "
            f"Puntos marcados: {_s(val_prev.get('items_marcados') or 0)}/4 · "
            f"Nota: {_s(val_prev.get('observacion')) or 'Sin observaciones'}"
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
    marca_header = _obtener_marca_encabezado(prop, meta_cliente)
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
    h2 = ParagraphStyle(
        "H2Consultoria",
        parent=styles["Heading2"],
        fontSize=10.5,
        spaceBefore=8,
        spaceAfter=4,
        textColor=colors.HexColor("#1e3a8a"),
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
    story.append(Paragraph(f"<b>INFORME EJECUTIVO DE CONSULTORÍA · {escape(marca_header)} · ISO/IEC 27001 · ISO 41001 · TOGAF</b>", kicker_style))
    story.append(
        Paragraph(
            f"<b>{escape(_s(prop.get('titulo_propuesta')) or 'Informe de Consultoría')}</b>",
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

    story.append(Paragraph("1. Informe de Consultoría · Resumen Ejecutivo", h1))
    story.append(Paragraph(escape(_s(prop.get("resumen_ejecutivo"))), body))

    story.append(Paragraph("2. Arquitectura de la Solución y Diagrama Técnico", h1))
    arq_det = prop.get("arquitectura_solucion_detallada") or {}
    arq_items = _deduplicar_textos([
        ("Diseño Técnico", arq_det.get("diseno_tecnico_alto_y_bajo_nivel") if isinstance(arq_det, dict) else prop.get("arquitectura_tecnica_detallada")),
        ("Ciberseguridad y Cumplimiento", arq_det.get("ciberseguridad_zero_trust_y_cumplimiento") if isinstance(arq_det, dict) else prop.get("esquema_ciberseguridad_aplicado")),
        ("Sistemas Agénticos, IA y MLOps", arq_det.get("sistemas_agenticos_ia_y_mlops") if isinstance(arq_det, dict) else ""),
        ("Datos y Gobernanza", arq_det.get("procesamiento_datos_y_gobernanza") if isinstance(arq_det, dict) else ""),
    ])
    for label, txt in arq_items:
        story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(txt)}", body))

    png_arq = _obtener_imagen_arquitectura_bytes(prop)
    _agregar_rl_image_seguro(story, png_arq)

    evo = prop.get("ml_predictivo_y_evolucion_herramientas") or {}
    if _tiene_ml_activo(prop) and isinstance(evo, dict) and evo.get("herramientas_evolucion"):
        story.append(Paragraph("3. ML Predictivo y Evolución de Herramientas", h1))
        if evo.get("modelo_predictivo_objetivo"):
            story.append(
                Paragraph(
                    f"<b>Variable objetivo:</b> {escape(_s(evo.get('modelo_predictivo_objetivo')))} · "
                    f"<b>Analítica:</b> {escape(_s(evo.get('analitica_objetivo')))} · "
                    f"<b>Factor ML:</b> {escape(_s(evo.get('factor_evolucion_ml') or 1.0))}x",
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

    dim = prop.get("dimensionamiento_estructurado") or {}
    if isinstance(dim, dict) and (dim.get("resumen_dimensionamiento") or dim.get("filas") or dim.get("ciberseguridad_y_pentesting_detalle")):
        story.append(Paragraph("4. Dimensionamiento y Ciberseguridad / Cumplimiento", h1))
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

    comp_items = prop.get("tdr_y_comparativa_licitacion") or []
    if comp_items:
        story.append(Paragraph("5. Comparativa y Continuidad (DRP)", h1))
        filas_c = [[
            Paragraph("<b>Proveedor / Opción</b>", hdr_style),
            Paragraph("<b>Capacidades</b>", hdr_style),
            Paragraph("<b>Estándares / Seguridad</b>", hdr_style),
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
    if isinstance(mig, dict) and mig.get("drp_rto_rpo_y_respaldo_inmutable"):
        story.append(Paragraph(f"<b>Continuidad / DRP:</b> {escape(_s(mig.get('drp_rto_rpo_y_respaldo_inmutable')))}", body))

    manual = prop.get("manual_instalacion") or {}
    guia = prop.get("guia_paso_a_paso_y_recomendacion") or {}
    req_cli = (manual.get("requisitos_lado_cliente") if isinstance(manual, dict) else None) or []
    pasos_inst = (manual.get("pasos_instalacion") if isinstance(manual, dict) else None) or (guia.get("paso_a_paso") if isinstance(guia, dict) else []) or []
    rec_inst = (manual.get("recomendacion_instalacion") if isinstance(manual, dict) else None) or (guia.get("recomendacion") if isinstance(guia, dict) else "")

    story.append(Paragraph("6. Manual de Instalación a Detalle y Cronograma Sugerido", h1))
    if req_cli:
        story.append(Paragraph("Requisitos del Lado del Cliente e Información Previa para Iniciar la Instalación", h2))
        for req_item in req_cli:
            story.append(Paragraph(f"• {escape(_s(req_item))}", body))

    if pasos_inst or rec_inst:
        story.append(Paragraph("Procedimiento de Instalación, Configuración y Operación", h2))
        if rec_inst:
            story.append(Paragraph(f"<b>Recomendación de instalación:</b> {escape(_s(rec_inst))}", body))
        for paso in pasos_inst:
            story.append(Paragraph(f"• {escape(_s(paso))}", body))

    story.append(Paragraph("Cronograma de Implementación Sugerido (Fases y Tiempos)", h2))
    filas_cron = [[
        Paragraph("<b>Fase</b>", hdr_style),
        Paragraph("<b>Tiempo</b>", hdr_style),
        Paragraph("<b>Actividades</b>", hdr_style),
        Paragraph("<b>Entregable</b>", hdr_style),
    ]]
    for f in prop["cronograma_implementacion"]:
        filas_cron.append([
            Paragraph(escape(f["fase"]), cell_style),
            Paragraph(escape(f["duracion"]), cell_style),
            Paragraph(escape(f["actividades"]), cell_style),
            Paragraph(escape(f["entregable"]), cell_style),
        ])
    tbl_cron = Table(filas_cron, colWidths=[1.55 * inch, 1.05 * inch, 2.55 * inch, 1.65 * inch])
    tbl_cron.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ]
        )
    )
    story.append(tbl_cron)
    story.append(Spacer(1, 8))

    png_flujo = _obtener_imagen_flujo_bytes(prop)
    _agregar_rl_image_seguro(story, png_flujo)

    tdr = prop.get("terminos_de_referencia_tdr") or {}
    tdr_items = _deduplicar_textos([
        ("Objeto y Alcance de la Licitación", tdr.get("objeto_y_alcance") if isinstance(tdr, dict) else ""),
        ("Requisitos Técnicos Mínimos", tdr.get("requisitos_tecnicos_minimos") if isinstance(tdr, dict) else ""),
        ("Entregables Exigidos", tdr.get("entregables_obligatorios") if isinstance(tdr, dict) else ""),
        ("SLAs y Criterios de Aceptación", tdr.get("slas_exigidos") if isinstance(tdr, dict) else ""),
        ("Perfil y Evaluación de Proveedores", tdr.get("perfil_equipo_y_criterios_aceptacion") if isinstance(tdr, dict) else ""),
    ])
    if tdr_items:
        story.append(Paragraph("7. Términos de Referencia (TDR) para Licitación", h1))
        for label, txt in tdr_items:
            story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(txt)}", body))

    story.append(Paragraph(f"8. Desglose Financiero y TCO (Base vs. Margen {margen_lbl})", h1))
    r1_line = escape(_obtener_texto_rubro_a(prop))
    story.append(
        Paragraph(
            f"<b>Rubro A · Licencias / Pool y Consumo:</b> {r1_line}<br/>"
            f"<b>Rubro B · Implementación:</b> ${prop['total_implementacion_usd']:,.2f} USD · "
            f"<b>Rubro C · Soporte ({meses}m):</b> ${prop['total_soporte_horizonte_usd']:,.2f} USD.",
            body,
        )
    )

    herramientas = prop.get("desglose_herramientas_y_soporte") or []
    if herramientas:
        filas_h = [[
            Paragraph("<b>Herramienta / Servicio</b>", hdr_style),
            Paragraph("<b>Licenciamiento / Pool</b>", hdr_style),
            Paragraph("<b>Tarifa / Ref.</b>", hdr_style),
            Paragraph("<b>Impl. USD</b>", hdr_style),
            Paragraph("<b>Cons./Mes</b>", hdr_style),
            Paragraph("<b>Sop./Mes</b>", hdr_style),
            Paragraph(f"<b>Total ({meses}m)</b>", hdr_style),
        ]]
        for item in herramientas:
            if isinstance(item, dict):
                filas_h.append([
                    Paragraph(escape(_s(item.get("herramienta_o_servicio"))), cell_style),
                    Paragraph(escape(_s(item.get("formato_licenciamiento") or item.get("modulo_y_nube"))), cell_style),
                    Paragraph(escape(_s(item.get("tarifa_publica_o_ref") or "Ref. USD")), cell_style),
                    Paragraph(f"${float(item.get('costo_implementacion_usd') or 0):,.2f}", cell_style),
                    Paragraph(f"${float(item.get('costo_consumo_mensual_usd') or 0):,.2f}", cell_style),
                    Paragraph(f"${float(item.get('costo_soporte_mensual_usd') or 0):,.2f}", cell_style),
                    Paragraph(f"${float(item.get('subtotal_horizonte_usd') or 0):,.2f}", cell_style),
                ])
        tbl_h = Table(filas_h, colWidths=[1.45 * inch, 1.45 * inch, 1.25 * inch, 0.65 * inch, 0.65 * inch, 0.6 * inch, 0.75 * inch])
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
            f"<b>TCO Base ({meses}m):</b> ${prop['tco_total_usd']:,.2f} USD | "
            f"<b>TCO con Margen {margen_lbl} (Impl. + Consumo c/ margen + Soporte, {meses}m):</b> ${prop['tco_blindado_total_usd']:,.2f} USD",
            body,
        )
    )

    val_prev = prop.get("validacion_previa") or {}
    story.append(Paragraph("9. Validación Previa y Alcance Orientativo", h1))
    story.append(
        Paragraph(
            "Esta propuesta constituye una estimación técnica y financiera orientativa. Antes de contratar o ejecutar "
            "cambios en producción, conviene que una persona responsable revise los supuestos técnicos, confirmaciones "
            "'No aplica' y rubros de costo, y realice una validación puntual si el impacto es crítico.",
            body,
        )
    )
    if isinstance(val_prev, dict) and (val_prev.get("revisado_por") or val_prev.get("observacion") or val_prev.get("items_marcados")):
        story.append(
            Paragraph(
                f"<b>Revisión previa:</b> {escape(_s(val_prev.get('revisado_por')) or 'Sin nombre')} · "
                f"<b>Puntos marcados:</b> {escape(_s(val_prev.get('items_marcados') or 0))}/4 · "
                f"<b>Nota:</b> {escape(_s(val_prev.get('observacion')) or 'Sin observaciones')}",
                body,
            )
        )

    doc.build(story)
    return buf.getvalue()
