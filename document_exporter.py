import base64
from io import BytesIO
from pathlib import Path
import re
from typing import Any
from urllib import request as urllib_request
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

BASE_DIR = Path(__file__).resolve().parent
IMAGES_DIR = BASE_DIR / "generated_images"
TARIFA_HORA_SERVICIO_USD = 150.0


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


def _sanear_etiqueta_export(texto: str) -> str:
    limpio = re.sub(r'["\(\)\[\]\{\}|]', " ", texto or "")
    return " ".join(limpio.split()).strip() or "Nodo"


def _sanear_mermaid_export(codigo: str, tipo: str = "arquitectura") -> str:
    txt = (codigo or "").strip()
    if txt.startswith("```"):
        lineas = [ln for ln in txt.splitlines() if not ln.strip().startswith("```")]
        txt = "\n".join(lineas).strip()
    txt = re.sub(r"\s+(subgraph\s+)", r"\n  \1", txt)
    txt = re.sub(r"\s+(end)\b", r"\n  \1", txt)
    txt = re.sub(r"\s+(classDef\s+)", r"\n  \1", txt)
    if not txt.startswith(("flowchart ", "graph ")):
        if tipo == "flujo":
            return (
                "flowchart LR\n"
                '  A["1. Empezar: Diagnostico y Base"] --> B["2. Aprobar: Alcance, TCO y HITL"]\n'
                '  B --> C["3. Ejecutar: Flujos, Capas y Pruebas"]\n'
                '  C --> D["4. Terminar: Capacitacion y Cierre"]'
            )
        return (
            "flowchart TD\n"
            '  A["Entorno del Cliente"] --> B["Solucion Configurada"]\n'
            '  B --> C["Seguridad ISO 27001 y TOGAF"]'
        )
    out: list[str] = []
    for ln in txt.splitlines():
        s = ln.strip()
        if not s:
            continue
        if s.startswith(("flowchart ", "graph ", "classDef ", "class ", "style ", "end")):
            out.append(s if s.startswith(("flowchart ", "graph ")) else f"  {s}")
            continue
        if s.startswith("subgraph "):
            m_sub = re.match(r"^subgraph\s+([^\[\s]+)(?:\s*\[([^\]]*)\])?$", s)
            if m_sub:
                sid = re.sub(r"[^A-Za-z0-9_]", "_", m_sub.group(1)) or "Bloque"
                slbl = _sanear_etiqueta_export(m_sub.group(2) or m_sub.group(1))
                out.append(f'  subgraph {sid}["{slbl}"]')
            else:
                out.append(f"  {s}")
            continue
        s = re.sub(
            r"([A-Za-z0-9_]+)\s*\[([^\]]*)\]",
            lambda m: f'{m.group(1)}["{_sanear_etiqueta_export(m.group(2))}"]',
            s,
        )
        out.append(f"  {s}")
    return "\n".join(out)


def _mermaid_a_png_seguro(codigo: str, tipo: str = "arquitectura") -> bytes | None:
    limpio = _sanear_mermaid_export(codigo, tipo)
    if not limpio:
        return None
    try:
        encoded = base64.urlsafe_b64encode(limpio.encode("utf-8")).decode("ascii")
        url = f"https://mermaid.ink/img/{encoded}"
        req = urllib_request.Request(url, headers={"User-Agent": "ArquiteCloud-Exporter/1.0"})
        with urllib_request.urlopen(req, timeout=8) as resp:
            if getattr(resp, "status", 200) == 200:
                data = resp.read()
                if data and len(data) > 100:
                    return data
    except Exception:
        return None
    return None


def _obtener_imagen_arquitectura_bytes(prop: dict) -> bytes | None:
    if isinstance(prop.get("_png_arquitectura_bytes"), (bytes, bytearray)) and prop["_png_arquitectura_bytes"]:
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
    if prop.get("diagrama_mermaid"):
        return _mermaid_a_png_seguro(str(prop.get("diagrama_mermaid")), "arquitectura")
    return None


def _obtener_imagen_flujo_bytes(prop: dict) -> bytes | None:
    if isinstance(prop.get("_png_flujo_bytes"), (bytes, bytearray)) and prop["_png_flujo_bytes"]:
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
    if prop.get("diagrama_flujo_mermaid"):
        return _mermaid_a_png_seguro(str(prop.get("diagrama_flujo_mermaid")), "flujo")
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
    return [
        {
            "fase": "1. Empezar · Diagnóstico y Preparación",
            "duracion": "Días 1–2",
            "actividades": "Confirmación de licencias/pool, alcance, permisos y requisitos previos.",
            "entregable": "Alcance y accesos validados.",
        },
        {
            "fase": "2. Aprobar y Configurar · Flujos y Piloto HITL",
            "duracion": "Días 3–5",
            "actividades": "Aprobación de alcance/costos, configuración de flujos/controles y pruebas con revisión humana.",
            "entregable": "Entorno configurado y pruebas aprobadas.",
        },
        {
            "fase": "3. Terminar · Capacitación (4 Horas) y Cierre",
            "duracion": "Días 6–8",
            "actividades": "Impartir módulos de capacitación, puesta en marcha y transferencia operativa.",
            "entregable": "Acta de entrega y soporte activo.",
        },
    ]


def _obtener_capacitacion_modulos(prop: dict) -> list[dict[str, str]]:
    cap = prop.get("capacitacion_modulos")
    if isinstance(cap, list) and cap:
        out: list[dict[str, str]] = []
        for c in cap:
            if isinstance(c, dict):
                out.append({
                    "modulo": _s(c.get("modulo") or "Módulo"),
                    "duracion": _s(c.get("duracion") or "1 hora"),
                    "contenido": _s(c.get("contenido") or ""),
                })
        if out:
            return out
    return [
        {
            "modulo": "Módulo 1 · Operación Diaria y Flujos por Caso/Área (con HITL)",
            "duracion": "1.5 horas (práctica)",
            "contenido": "Uso práctico por equipo/caso, flujos aprobados y revisión humana.",
        },
        {
            "modulo": "Módulo 2 · Seguridad y Cumplimiento (ISO/IEC 27001)",
            "duracion": "1 hora",
            "contenido": "Controles de acceso, privacidad, seguridad y gobernanza ISO/IEC 27001, ISO 41001 y TOGAF.",
        },
        {
            "modulo": "Módulo 3 · Administración, Costos y Contingencia",
            "duracion": "1.5 horas (taller)",
            "contenido": "Gestión de licencias/pool, control de costos y atención de incidencias.",
        },
    ]


def _obtener_departamentos(prop: dict) -> list[dict[str, Any]]:
    deps = prop.get("desglose_costos_por_departamento")
    if isinstance(deps, list) and deps:
        return [d for d in deps if isinstance(d, dict)]
    tco_base = float(prop.get("tco_total_usd") or 0.0)
    tco_marg = float(prop.get("tco_blindado_todo_margen_usd") or prop.get("tco_blindado_total_usd") or tco_base)
    return [
        {
            "departamento": "Alcance General del Proyecto",
            "usuarios_estimados": int(prop.get("usuarios_estimados") or 18),
            "proceso_y_automatizacion": "Operación, automatizaciones/flujos y revisión humana (HITL) según alcance configurado.",
            "horas_servicio_equivalentes": round(tco_base / TARIFA_HORA_SERVICIO_USD, 2) if TARIFA_HORA_SERVICIO_USD else 0.0,
            "costo_estimado_base_usd": round(tco_base, 2),
            "costo_estimado_con_margen_usd": round(tco_marg, 2),
        }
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
        tco_blindado_todo_margen = round((total_impl + total_cons_h + total_sop_h) * factor_margen, 2)

        data["total_implementacion_usd"] = round(total_impl, 2)
        data["consumo_base_mensual_usd"] = round(total_cons_m, 2)
        data["consumo_blindado_mensual_usd"] = cons_blindado_m
        data["total_consumo_horizonte_usd"] = round(total_cons_h, 2)
        data["total_consumo_blindado_horizonte_usd"] = cons_blindado_h
        data["total_soporte_horizonte_usd"] = round(total_sop_h, 2)
        data["tco_total_usd"] = tco_base
        data["tco_blindado_total_usd"] = tco_blindado
        data["tco_blindado_todo_margen_usd"] = tco_blindado_todo_margen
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
        data["tco_blindado_todo_margen_usd"] = round(tco_base * factor_margen, 2)

    data["cronograma_implementacion"] = _obtener_cronograma_implementacion(data)
    data["capacitacion_modulos"] = _obtener_capacitacion_modulos(data)
    data["desglose_costos_por_departamento"] = _obtener_departamentos(data)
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


def _agregar_imagen_docx_segura(doc: Document, titulo_img: str, img_bytes: bytes | None) -> None:
    if not img_bytes:
        return
    try:
        p_lbl = doc.add_paragraph()
        p_lbl.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p_lbl.add_run(titulo_img)
        run.bold = True
        run.font.size = Pt(9.5)
        run.font.color.rgb = RGBColor(15, 23, 42)
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.add_run().add_picture(BytesIO(img_bytes), width=Inches(6.2))
    except Exception:
        pass


def _agregar_texto_con_marcadores_docx(doc: Document, texto: str, png_flujo: bytes | None) -> None:
    raw = _s(texto).replace("{{IMG_ARQUITECTURA}}", "")
    if not raw:
        return
    segmentos = raw.split("{{IMG_FLUJO}}")
    for i, seg in enumerate(segmentos):
        limpio = re.sub(r"\s+—\s*$", "", seg.strip()).strip()
        if limpio:
            doc.add_paragraph(limpio)
        if i < len(segmentos) - 1 and png_flujo:
            _agregar_imagen_docx_segura(doc, "Diagrama Funcional de Flujo Operativo", png_flujo)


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
        meta_parts.append(f"Preparado para: {f'{solicitante} — {cargo}'.strip(' —')}")
    if prop.get("modalidad_proyecto"):
        meta_parts.append(f"Modalidad: {_s(prop.get('modalidad_proyecto'))}")
    meta_parts.append(f"Hora servicio: ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr")
    meta_parts.append(f"Horizonte: {meses} meses")
    p_m = doc.add_paragraph(" | ".join(meta_parts))
    if p_m.runs:
        p_m.runs[0].font.size = Pt(9.5)
        p_m.runs[0].font.color.rgb = RGBColor(100, 116, 139)

    png_arq = _obtener_imagen_arquitectura_bytes(prop)
    png_flujo = _obtener_imagen_flujo_bytes(prop)

    # PARTE 1: INFORME DE CONSULTORÍA
    doc.add_heading("1. Informe de Consultoría · Resumen Ejecutivo", level=1)
    for label, txt in _deduplicar_textos([
        ("Resumen Ejecutivo", prop.get("resumen_ejecutivo")),
        ("Clasificación del Alcance", prop.get("clasificacion_modulo_y_nivel_ia")),
        ("Diagnóstico Inicial (Empezar)", prop.get("tarifario_fase0_diagnostico")),
    ]):
        p = doc.add_paragraph()
        if label != "Resumen Ejecutivo":
            p.add_run(f"{label}: ").bold = True
        p.add_run(txt)

    doc.add_heading("2. Arquitectura, Procesos del Caso, Implementación y Soporte", level=1)
    _agregar_imagen_docx_segura(doc, "Diagrama Técnico de Arquitectura", png_arq)

    arq_det = prop.get("arquitectura_solucion_detallada") or {}
    for label, txt in _deduplicar_textos([
        ("Diseño Técnico", arq_det.get("diseno_tecnico_alto_y_bajo_nivel") if isinstance(arq_det, dict) else prop.get("arquitectura_tecnica_detallada")),
        ("Procesos del Proyecto (Capas de Migración / SDLC / Ciberseguridad / ML)", prop.get("procesos_dinamicos_proyecto")),
        ("Implementación según Solución", prop.get("detalle_implementacion_consultoria")),
        ("Soporte según Solución", prop.get("detalle_soporte_consultoria")),
        ("ML Predictivo / Motor", arq_det.get("sistemas_agenticos_ia_y_mlops") if isinstance(arq_det, dict) else ""),
        ("Continuidad / DRP", (prop.get("migracion_y_continuidad_drp") or {}).get("drp_rto_rpo_y_respaldo_inmutable")),
    ]):
        p = doc.add_paragraph()
        p.add_run(f"{label}: ").bold = True
        p.add_run(txt)

    reparto = prop.get("distribucion_licencias_por_caso") or {}
    desglose_casos_lic = reparto.get("desglose_por_caso") if isinstance(reparto, dict) else []
    if desglose_casos_lic:
        doc.add_heading("3A. Reparto Automático de Licencias y Complementos por Caso", level=2)
        _add_styled_table(
            doc,
            ["Caso / Equipo", "Licencias Total", "Starter / Standard", "Gemini", "Flujo / Automatización"],
            [
                [
                    _s(it.get("caso_o_area")),
                    _s(it.get("licencias_workspace_total") or 0),
                    f"{it.get('licencias_business_starter') or 0} / {it.get('licencias_business_standard') or 0}",
                    _s(it.get("licencias_gemini") or 0),
                    _s(it.get("proceso_y_automatizacion")),
                ]
                for it in desglose_casos_lic
                if isinstance(it, dict)
            ],
        )

    doc.add_heading("3. Casos de Uso, Automatización y Costos por Área / Departamento", level=1)
    _add_styled_table(
        doc,
        ["Área / Caso de Uso", "Usuarios", "Proceso y Automatización (con HITL)", "Costo Base USD", f"Con Margen ({margen_lbl})"],
        [
            [
                _s(d.get("departamento")),
                _s(d.get("usuarios_estimados")),
                _s(d.get("proceso_y_automatizacion")),
                f"${float(d.get('costo_estimado_base_usd') or 0):,.2f}",
                f"${float(d.get('costo_estimado_con_margen_usd') or 0):,.2f}",
            ]
            for d in prop["desglose_costos_por_departamento"]
        ],
    )

    evo = prop.get("ml_predictivo_y_evolucion_herramientas") or {}
    if _tiene_ml_activo(prop) and isinstance(evo, dict) and evo.get("herramientas_evolucion"):
        doc.add_heading("4. Machine Learning Predictivo y Motor", level=1)
        for it in (evo.get("herramientas_evolucion") or []):
            if isinstance(it, dict):
                doc.add_paragraph(
                    f"{_s(it.get('herramienta'))} — {_s(it.get('accion_evolucion'))}: {_s(it.get('justificacion_predictiva'))}",
                    style="List Bullet",
                )

    comp_items = prop.get("tdr_y_comparativa_licitacion") or []
    if comp_items:
        doc.add_heading("5. Cuadro Comparativo y TDR para Licitación", level=1)
        _add_styled_table(
            doc,
            ["Proveedor / Opción", "Capacidades", "Estándares / Seguridad", "Costos / SLA", "Recomendación"],
            [
                [
                    _s(row.get("opcion_o_proveedor")),
                    _s(row.get("capacidades_clave")),
                    _s(row.get("cumplimiento_seguridad_iso")),
                    _s(row.get("modelo_costos_sla")),
                    _s(row.get("recomendacion")),
                ]
                for row in comp_items
                if isinstance(row, dict)
            ],
        )
        tdr = prop.get("terminos_de_referencia_tdr") or {}
        for label, txt in _deduplicar_textos([
            ("Objeto y Alcance TDR", tdr.get("objeto_y_alcance") if isinstance(tdr, dict) else ""),
            ("Requisitos Técnicos Mínimos", tdr.get("requisitos_tecnicos_minimos") if isinstance(tdr, dict) else ""),
            ("Entregables Exigidos", tdr.get("entregables_obligatorios") if isinstance(tdr, dict) else ""),
            ("SLAs y Criterios de Aceptación", tdr.get("slas_exigidos") if isinstance(tdr, dict) else ""),
        ]):
            p = doc.add_paragraph()
            p.add_run(f"{label}: ").bold = True
            p.add_run(txt)

    doc.add_heading(f"6. Aprobación Financiera · Costos, Margen ({margen_lbl}) y TCO", level=1)
    p_r1 = doc.add_paragraph()
    p_r1.add_run("Rubro A · Licencias / Pool y Consumo: ").bold = True
    p_r1.add_run(_obtener_texto_rubro_a(prop))

    p_r2 = doc.add_paragraph()
    p_r2.add_run("Rubro B · Implementación: ").bold = True
    p_r2.add_run(f"${prop['total_implementacion_usd']:,.2f} USD.")

    p_r3 = doc.add_paragraph()
    p_r3.add_run("Rubro C · Soporte: ").bold = True
    p_r3.add_run(f"${prop['total_soporte_horizonte_usd']:,.2f} USD en {meses} meses.")

    _add_styled_table(
        doc,
        ["Herramienta / Servicio", "Licenciamiento / Tipo", "Tarifa / Ref.", "Impl. USD", "Cons./Mes", "Sop./Mes", f"Total ({meses}m)"],
        [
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
        ],
    )

    p_tco = doc.add_paragraph()
    r_tco = p_tco.add_run(
        f"TCO Base ({meses}m): ${prop['tco_total_usd']:,.2f} USD | "
        f"TCO con Margen {margen_lbl} (consumo): ${prop['tco_blindado_total_usd']:,.2f} USD | "
        f"TCO con Margen {margen_lbl} (todo el proyecto): ${prop['tco_blindado_todo_margen_usd']:,.2f} USD"
    )
    r_tco.bold = True

    doc.add_heading("7. Cumplimiento Normativo (ISO/IEC 27001, ISO 41001, TOGAF) y Recomendaciones Finales", level=1)
    gob = prop.get("gobernanza_y_recomendaciones") or {}
    for label, txt in _deduplicar_textos([
        ("ISO/IEC 27001", gob.get("iso_27001") if isinstance(gob, dict) else ""),
        ("ISO 41001 y TOGAF", gob.get("iso_41001_y_togaf") if isinstance(gob, dict) else ""),
    ]):
        p = doc.add_paragraph()
        p.add_run(f"{label}: ").bold = True
        p.add_run(txt)

    for rec in (gob.get("recomendaciones_finales") if isinstance(gob, dict) else []) or []:
        doc.add_paragraph(_s(rec), style="List Bullet")

    # PARTE 2: MANUAL DE IMPLEMENTACIÓN (APARTE Y COMPLETO)
    doc.add_page_break()
    doc.add_heading("MANUAL DE IMPLEMENTACIÓN (DOCUMENTO APARTE · EMPEZAR · APROBAR · TERMINAR)", level=1)

    manual = prop.get("manual_instalacion") or {}
    req_cli = (manual.get("requisitos_lado_cliente") if isinstance(manual, dict) else None) or []
    pasos_sin_exp = (manual.get("pasos_sin_experiencia") if isinstance(manual, dict) else None) or []
    pasos_esp = (manual.get("pasos_especialista") if isinstance(manual, dict) else None) or []
    pasos_inst = (manual.get("pasos_instalacion") if isinstance(manual, dict) else None) or []
    rec_inst = (manual.get("recomendacion_instalacion") if isinstance(manual, dict) else None) or ""

    if req_cli:
        doc.add_heading("A. Requisitos Previos para Empezar y Aprobar", level=2)
        for r_item in req_cli:
            doc.add_paragraph(_s(r_item), style="List Bullet")

    if pasos_sin_exp:
        doc.add_heading("B. Guía Paso a Paso (Sin Experiencia Técnica)", level=2)
        for p_item in pasos_sin_exp:
            doc.add_paragraph(_s(p_item), style="List Bullet")

    if pasos_esp or pasos_inst:
        doc.add_heading("C. Procedimiento y Configuración Granular (Especialistas)", level=2)
        if rec_inst:
            doc.add_paragraph(f"Recomendación: {_s(rec_inst)}")
        for p_item in (pasos_esp if pasos_esp else pasos_inst):
            doc.add_paragraph(_s(p_item), style="List Bullet")

    doc.add_heading("D. Diagrama Funcional de Flujo Operativo y Ejecución", level=2)
    if prop.get("proceso_explicativo_implementacion"):
        _agregar_texto_con_marcadores_docx(doc, _s(prop.get("proceso_explicativo_implementacion")), png_flujo)
    elif png_flujo:
        _agregar_imagen_docx_segura(doc, "Diagrama Funcional de Flujo Operativo", png_flujo)

    doc.add_heading("E. Plan de Capacitación (Módulos, Contenido y Tiempos)", level=2)
    _add_styled_table(
        doc,
        ["Módulo de Capacitación", "Tiempo", "Contenido"],
        [
            [c["modulo"], c["duracion"], c["contenido"]]
            for c in prop["capacitacion_modulos"]
        ],
    )

    doc.add_heading("F. Cronograma de Implementación Sugerido (Empezar · Aprobar · Terminar)", level=2)
    _add_styled_table(
        doc,
        ["Fase", "Tiempo Estimado", "Actividades", "Entregable"],
        [
            [f["fase"], f["duracion"], f["actividades"], f["entregable"]]
            for f in prop["cronograma_implementacion"]
        ],
    )

    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def generar_licitacion_docx_bytes(eval_data: dict, cliente_nombre: str = "Cliente Licitación") -> bytes:
    """Genera un documento .DOCX independiente exclusivo de licitaciones / TDR."""
    ev = eval_data or {}
    cr = ev.get("cumplimiento_resumen") or {}
    cliente = _s(cliente_nombre) or "Cliente Licitación"
    doc = Document()

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)

    p_kicker = doc.add_paragraph()
    r_k = p_kicker.add_run("DOCUMENTO INDEPENDIENTE DE LICITACIÓN Y CUMPLIMIENTO TDR · ISO/IEC 27001 · ISO 41001 · TOGAF")
    r_k.bold = True
    r_k.font.size = Pt(9.5)
    r_k.font.color.rgb = RGBColor(30, 58, 138)

    p_tit = doc.add_paragraph()
    r_t = p_tit.add_run(_s(ev.get("titulo_licitacion")) or f"Documento de Licitación y Cumplimiento TDR · {cliente}")
    r_t.bold = True
    r_t.font.size = Pt(20)
    r_t.font.color.rgb = RGBColor(15, 23, 42)

    doc.add_paragraph(
        f"Cliente: {cliente} | Tarifa de servicio ref.: ${float(ev.get('tarifa_hora_servicio_usd') or TARIFA_HORA_SERVICIO_USD):,.2f}/hr"
    )

    doc.add_heading("1. Análisis de Evaluación", level=1)
    doc.add_paragraph(
        _s(ev.get("analisis_evaluacion") or cr.get("analisis_evaluacion") or ev.get("resumen_cumplimiento"))
    )

    doc.add_heading("2. Requisitos que SÍ Cumplimos vs. NO Cumplimos", level=1)
    si_arr = cr.get("requisitos_si_cumplen") or []
    no_arr = cr.get("requisitos_no_cumplen") or []
    par_arr = cr.get("requisitos_cumplen_parcial") or []

    doc.add_paragraph(f"Requisitos que SÍ Cumplimos ({len(si_arr)}):")
    for item in si_arr:
        doc.add_paragraph(
            f"{_s(item.get('codigo_o_id'))} [{_s(item.get('categoria'))}]: {_s(item.get('requisito_tdr'))}",
            style="List Bullet",
        )

    doc.add_paragraph(f"Requisitos que NO Cumplimos ({len(no_arr)}):")
    for item in no_arr:
        doc.add_paragraph(
            f"{_s(item.get('codigo_o_id'))} [{_s(item.get('categoria'))}]: {_s(item.get('requisito_tdr'))} "
            f"(Marca adicional: {_s(item.get('marca_adicional_sugerida'))})",
            style="List Bullet",
        )

    if par_arr:
        doc.add_paragraph(f"Cumplimiento Parcial / Requiere Complemento ({len(par_arr)}):")
        for item in par_arr:
            doc.add_paragraph(
                f"{_s(item.get('codigo_o_id'))} [{_s(item.get('categoria'))}]: {_s(item.get('requisito_tdr'))} "
                f"(Complemento: {_s(item.get('marca_adicional_sugerida'))})",
                style="List Bullet",
            )

    doc.add_heading("3. Marcas Detectadas (Nube y On-Premise) y Costos", level=1)
    nube_s = ", ".join(ev.get("marcas_nube_detectadas") or []) or "Ninguna"
    onprem_s = ", ".join(ev.get("marcas_on_premise_detectadas") or []) or "Ninguna"
    margen_val = float(ev.get("margen_aplicado_pct") if ev.get("margen_aplicado_pct") is not None else 15.0)
    doc.add_paragraph(f"Marcas Nube: {nube_s} | Marcas On-Premise: {onprem_s}")
    doc.add_paragraph(
        f"Horas estimadas: {float(ev.get('horas_servicio_totales') or 0):g} hrs a "
        f"${float(ev.get('tarifa_hora_servicio_usd') or TARIFA_HORA_SERVICIO_USD):,.2f}/hr | "
        f"Costo Base: ${float(ev.get('costo_base_licitacion_usd') or 0):,.2f} USD | "
        f"Con Margen ({margen_val:g}%): ${float(ev.get('costo_con_margen_licitacion_usd') or 0):,.2f} USD"
    )

    reqs_evaluados = ev.get("requisitos_evaluados") or []
    if reqs_evaluados:
        _add_styled_table(
            doc,
            ["ID", "Área", "Requisito TDR", "Cumplimiento", "Marca Adicional", "Costo USD"],
            [
                [
                    _s(it.get("codigo_o_id")),
                    _s(it.get("categoria")),
                    _s(it.get("requisito_tdr")),
                    _s(it.get("cumple_estado")),
                    _s(it.get("marca_adicional_sugerida")),
                    f"${float(it.get('costo_estimado_usd') or 0):,.2f}",
                ]
                for it in reqs_evaluados
                if isinstance(it, dict)
            ],
        )

    doc.add_heading("4. Pliego Técnico de Presentación", level=1)
    doc.add_paragraph(_s(ev.get("pliego_presentacion_tecnico")))

    if ev.get("diagrama_ejecucion_mermaid"):
        doc.add_heading("5. Diagrama de Ejecución (Mermaid)", level=1)
        png_ej = _mermaid_a_png_seguro(str(ev.get("diagrama_ejecucion_mermaid")), "flujo")
        if png_ej:
            _agregar_imagen_docx_segura(doc, "Diagrama de Ejecución de Licitación", png_ej)
        doc.add_paragraph(_s(ev.get("diagrama_ejecucion_mermaid")))

    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def _agregar_rl_image_seguro(story: list, titulo_img: str, img_bytes: bytes | None, styles: Any) -> None:
    if not img_bytes:
        return
    try:
        lbl_style = ParagraphStyle(
            "ImgLblConsultoria",
            parent=styles["Normal"],
            fontSize=8.8,
            leading=11.0,
            spaceBefore=4,
            spaceAfter=3,
            textColor=colors.HexColor("#0f172a"),
        )
        story.append(Paragraph(f"<b>{escape(titulo_img)}</b>", lbl_style))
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
    meta_parts.append(f"<b>Hora servicio:</b> ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr")
    meta_parts.append(f"<b>Horizonte:</b> {meses} meses")
    story.append(Paragraph(" | ".join(meta_parts), body))
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Informe de Consultoría · Resumen Ejecutivo", h1))
    story.append(Paragraph(escape(_s(prop.get("resumen_ejecutivo"))), body))

    story.append(Paragraph("2. Arquitectura, Procesos del Caso, Implementación, Soporte y Diagrama Técnico", h1))
    arq_det = prop.get("arquitectura_solucion_detallada") or {}
    for label, txt in _deduplicar_textos([
        ("Diseño Técnico", arq_det.get("diseno_tecnico_alto_y_bajo_nivel") if isinstance(arq_det, dict) else prop.get("arquitectura_tecnica_detallada")),
        ("Procesos del Proyecto (Capas de Migración / SDLC / Ciberseguridad / ML)", prop.get("procesos_dinamicos_proyecto")),
        ("Implementación según Solución", prop.get("detalle_implementacion_consultoria")),
        ("Soporte según Solución", prop.get("detalle_soporte_consultoria")),
        ("ML Predictivo / Motor", arq_det.get("sistemas_agenticos_ia_y_mlops") if isinstance(arq_det, dict) else ""),
        ("Continuidad / DRP", (prop.get("migracion_y_continuidad_drp") or {}).get("drp_rto_rpo_y_respaldo_inmutable")),
    ]):
        story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(txt)}", body))

    _agregar_rl_image_seguro(story, "Diagrama Técnico de Arquitectura", _obtener_imagen_arquitectura_bytes(prop), styles)

    story.append(Paragraph("3. Casos de Uso, Automatización y Costos por Área / Departamento", h1))
    filas_dep = [[
        Paragraph("<b>Área / Caso de Uso</b>", hdr_style),
        Paragraph("<b>Proceso y Automatización (HITL)</b>", hdr_style),
        Paragraph("<b>Costo Base</b>", hdr_style),
        Paragraph(f"<b>Con Margen ({margen_lbl})</b>", hdr_style),
    ]]
    for d in prop["desglose_costos_por_departamento"]:
        filas_dep.append([
            Paragraph(escape(_s(d.get("departamento"))), cell_style),
            Paragraph(escape(_s(d.get("proceso_y_automatizacion"))), cell_style),
            Paragraph(f"${float(d.get('costo_estimado_base_usd') or 0):,.2f}", cell_style),
            Paragraph(f"${float(d.get('costo_estimado_con_margen_usd') or 0):,.2f}", cell_style),
        ])
    tbl_dep = Table(filas_dep, colWidths=[1.55 * inch, 3.35 * inch, 0.9 * inch, 1.0 * inch])
    tbl_dep.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ]
        )
    )
    story.append(tbl_dep)
    story.append(Spacer(1, 6))

    comp_items = prop.get("tdr_y_comparativa_licitacion") or []
    if comp_items:
        story.append(Paragraph("4. Cuadro Comparativo y TDR para Licitación", h1))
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
        story.append(Spacer(1, 6))
        tdr = prop.get("terminos_de_referencia_tdr") or {}
        for label, txt in _deduplicar_textos([
            ("Objeto y Alcance TDR", tdr.get("objeto_y_alcance") if isinstance(tdr, dict) else ""),
            ("Requisitos Técnicos Mínimos", tdr.get("requisitos_tecnicos_minimos") if isinstance(tdr, dict) else ""),
            ("SLAs y Criterios", tdr.get("slas_exigidos") if isinstance(tdr, dict) else ""),
        ]):
            story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(txt)}", body))

    story.append(Paragraph(f"5. Aprobación Financiera · Costos, Margen ({margen_lbl}) y TCO", h1))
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
        story.append(Spacer(1, 6))

    story.append(
        Paragraph(
            f"<b>TCO Base ({meses}m):</b> ${prop['tco_total_usd']:,.2f} USD | "
            f"<b>TCO con Margen {margen_lbl} (consumo):</b> ${prop['tco_blindado_total_usd']:,.2f} USD | "
            f"<b>TCO con Margen {margen_lbl} (todo el proyecto):</b> ${prop['tco_blindado_todo_margen_usd']:,.2f} USD",
            body,
        )
    )

    story.append(Paragraph("6. Cumplimiento Normativo y Recomendaciones Finales", h1))
    gob = prop.get("gobernanza_y_recomendaciones") or {}
    for label, txt in _deduplicar_textos([
        ("ISO/IEC 27001", gob.get("iso_27001") if isinstance(gob, dict) else ""),
        ("ISO 41001 y TOGAF", gob.get("iso_41001_y_togaf") if isinstance(gob, dict) else ""),
    ]):
        story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(txt)}", body))
    for rec in (gob.get("recomendaciones_finales") if isinstance(gob, dict) else []) or []:
        story.append(Paragraph(f"• {escape(_s(rec))}", body))

    # MANUAL DE IMPLEMENTACIÓN APARTE EN PDF
    story.append(PageBreak())
    story.append(Paragraph("MANUAL DE IMPLEMENTACIÓN (DOCUMENTO APARTE · EMPEZAR · APROBAR · TERMINAR)", h1))

    manual = prop.get("manual_instalacion") or {}
    req_cli = (manual.get("requisitos_lado_cliente") if isinstance(manual, dict) else None) or []
    pasos_sin_exp = (manual.get("pasos_sin_experiencia") if isinstance(manual, dict) else None) or []
    pasos_esp = (manual.get("pasos_especialista") if isinstance(manual, dict) else None) or []
    pasos_inst = (manual.get("pasos_instalacion") if isinstance(manual, dict) else None) or []

    if req_cli:
        story.append(Paragraph("A. Requisitos Previos para Empezar y Aprobar", h2))
        for r_item in req_cli:
            story.append(Paragraph(f"• {escape(_s(r_item))}", body))

    if pasos_sin_exp:
        story.append(Paragraph("B. Guía Paso a Paso (Sin Experiencia Técnica)", h2))
        for p_item in pasos_sin_exp:
            story.append(Paragraph(f"• {escape(_s(p_item))}", body))

    if pasos_esp or pasos_inst:
        story.append(Paragraph("C. Procedimiento y Configuración Granular (Especialistas)", h2))
        for p_item in (pasos_esp if pasos_esp else pasos_inst):
            story.append(Paragraph(f"• {escape(_s(p_item))}", body))

    _agregar_rl_image_seguro(story, "Diagrama Funcional de Flujo Operativo", _obtener_imagen_flujo_bytes(prop), styles)

    story.append(Paragraph("D. Plan de Capacitación (Módulos, Contenido y Tiempos)", h2))
    filas_cap = [[
        Paragraph("<b>Módulo</b>", hdr_style),
        Paragraph("<b>Tiempo</b>", hdr_style),
        Paragraph("<b>Contenido</b>", hdr_style),
    ]]
    for c in prop["capacitacion_modulos"]:
        filas_cap.append([
            Paragraph(escape(c["modulo"]), cell_style),
            Paragraph(escape(c["duracion"]), cell_style),
            Paragraph(escape(c["contenido"]), cell_style),
        ])
    tbl_cap = Table(filas_cap, colWidths=[2.0 * inch, 1.0 * inch, 3.8 * inch])
    tbl_cap.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ]
        )
    )
    story.append(tbl_cap)
    story.append(Spacer(1, 8))

    story.append(Paragraph("E. Cronograma de Implementación Sugerido (Empezar · Aprobar · Terminar)", h2))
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

    doc.build(story)
    return buf.getvalue()
