import base64
import json
import os
import time
from typing import List, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

PRIMARY_MODEL = (os.getenv("GEMINI_MODEL") or "gemini-3.8-flash").strip()
FALLBACK_MODELS = list(
    dict.fromkeys([
        PRIMARY_MODEL,
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
        "gemini-3.6-flash",
    ])
)

CATALOGO_OFICIAL_PERMITIDO = [
    "MSP360",
    "Wasabi",
    "CrowdStrike",
    "Blackpoint Cyber",
    "Google SecOps",
    "Mandiant",
    "Wiz",
    "Fortinet (solo Cloud Marketplace)",
    "Palo Alto Networks (solo Cloud Marketplace)",
    "Google Cloud",
    "AWS",
    "Azure",
    "GitLab",
    "Datadog",
    "Monday.com",
    "Google Workspace",
    "Microsoft 365",
    "Telemetría (Agua, Energía, CCTV, Control de Acceso) + Agentes Autónomos",
]


class SolicitudConsultoria(BaseModel):
    cliente_nombre: str = Field(..., min_length=2)
    pais_moneda: str = Field(default="USD · Guatemala / LATAM")
    modulo_principal: str = Field(...)
    modulos_adicionales: List[str] = Field(default_factory=list)
    inyectar_ciberseguridad: bool = Field(default=False)
    nivel_agente_ia: Optional[str] = Field(
        default="Nivel 3 - Ecosistema Multi-Modelo con Machine Learning predictivo/especializado"
    )
    marcas_competencia: List[str] = Field(default_factory=list)
    documento_levantamiento_o_rfp: Optional[str] = Field(default="")
    contexto_cliente: str = Field(..., min_length=5)
    usuarios_estimados: int = Field(default=100, ge=1)
    horizonte_meses: int = Field(default=12, ge=1, le=60)


class FilaExtraccionLevantamientoItem(BaseModel):
    categoria: str
    dato_extraido: str
    observacion_o_fuente: str


class MapeoPortafolioItem(BaseModel):
    marca_o_recurso_origen: str
    solucion_portafolio_oficial: str
    justificacion_y_consideraciones: str


class IngestaDocumentoCliente(BaseModel):
    aplica_ingesta: bool = Field(default=True)
    tabla_resumen_extraccion: List[FilaExtraccionLevantamientoItem] = Field(default_factory=list)
    datos_faltantes_en_el_levantamiento: List[str] = Field(default_factory=list)
    mapeo_estricto_portafolio: List[MapeoPortafolioItem] = Field(default_factory=list)
    cuestionario_aclaracion_cliente: List[str] = Field(default_factory=list)


class ControlISOItem(BaseModel):
    norma: str
    controles_tecnicos: str
    entregables_documentales: str


class FaseEntrega(BaseModel):
    fase: str
    duracion_estimada: str
    actividades_clave: str
    criterio_salida: str


class FilaRACIItem(BaseModel):
    fase_o_hito: str
    consultor_r_a: str
    cliente_c_i: str
    fabricante_s: str


class ModeloEjecucionBOOST(BaseModel):
    esquema_comercial_y_marketplace: str
    dimensionamiento_agentico_y_hitl: str
    integraciones_identidad_y_conectores: str


class EstandaresCorporativosEntrega(BaseModel):
    matriz_raci_por_fase: List[FilaRACIItem] = Field(default_factory=list)
    alineacion_normativa_y_sib: str
    gestion_cambio_y_capacitacion: str
    hypercare_post_implementacion: str
    paquete_de_entrega: str


class InversionFasePuntaAPuntaItem(BaseModel):
    fase_numero_y_nombre: str
    duracion_semanas: float = Field(default=1.0)
    horas_ingenieria: float = Field(default=0.0)
    responsables_y_entregables: str
    costo_implementacion_fase_usd: float = Field(default=0.0)


class FilaTCOMetodologiaItem(BaseModel):
    pilar_tco: str
    metodologia_finops_en_implementacion: str
    formula_o_metrica: str
    monto_horizonte_usd: float = Field(default=0.0)
    control_anti_exageracion: str


class ProcedimientoOperativoItem(BaseModel):
    codigo_procedimiento: str
    nombre_procedimiento: str
    modulo_o_herramienta_asociada: str
    rol_responsable: str
    pasos_y_controles: str
    frecuencia_y_evidencia: str


class HerramientaCostoItem(BaseModel):
    herramienta_o_servicio: str
    modulo_y_nube: str
    rol_y_proceso_implementacion: str
    costo_implementacion_usd: float = Field(default=0.0)
    costo_consumo_mensual_usd: float = Field(default=0.0)
    costo_soporte_mensual_usd: float = Field(default=0.0)
    subtotal_horizonte_usd: float = Field(default=0.0)
    dictamen_auditoria_herramienta: str


class RubroFinancieroItem(BaseModel):
    rubro: str
    concepto: str
    detalle_metrica_o_perfil: str
    cantidad_o_horas: float = Field(default=1.0)
    costo_unitario_usd: float = Field(default=0.0)
    subtotal_usd: float = Field(default=0.0)


class MatrizComparativaItem(BaseModel):
    opcion_o_proveedor: str
    capacidades_clave: str
    cumplimiento_seguridad_iso: str
    modelo_costos_sla: str
    recomendacion: str


class CompetidorAnalisisItem(BaseModel):
    marca_competencia: str
    enfoque_y_fortalezas: str
    limitaciones_o_riesgos_frente_a_propuesta: str
    por_que_es_mejor_la_opcion_comptech: str


class AnalisisCompetitivoComercial(BaseModel):
    resumen_ventaja_comercial: str
    comparativa_vs_competencia: List[CompetidorAnalisisItem] = Field(default_factory=list)
    beneficios_clave_para_el_cliente: List[str] = Field(default_factory=list)
    recomendacion_comercial_final: str


class AuditoriaBrechasDescubierto(BaseModel):
    supuestos_y_datos_faltantes: str
    factores_al_descubierto: List[str] = Field(default_factory=list)
    recomendaciones_priorizadas: List[str] = Field(default_factory=list)


class AuditoriaRatificacionSolucion(BaseModel):
    estado_auditoria: str
    evaluacion_anti_exageracion: str
    ratificacion_esquema_implementacion: str
    opcion_elegida_mejor_costo_beneficio: str
    por_que_se_elige: str
    ajustes_aplicados_a_la_lista: List[str] = Field(default_factory=list)


class ArteDiagramasSpecs(BaseModel):
    validacion_autocritica: str
    prompt_maestro_infografia_ingles: str
    regla_mejora_sugerida: str


class PropuestaConsultoriaJSON(BaseModel):
    titulo_propuesta: str
    resumen_ejecutivo: str
    tarifario_fase0_diagnostico: str
    modelo_ejecucion_boost: ModeloEjecucionBOOST
    clasificacion_modulo_y_nivel_ia: str
    arquitectura_tecnica_detallada: str
    proceso_explicativo_implementacion: str
    esquema_ciberseguridad_aplicado: str
    ingesta_documento_cliente: IngestaDocumentoCliente
    procedimientos_operativos: List[ProcedimientoOperativoItem] = Field(default_factory=list)
    tdr_y_comparativa_licitacion: List[MatrizComparativaItem] = Field(default_factory=list)
    analisis_competitivo_y_ventaja_comercial: AnalisisCompetitivoComercial
    auditoria_de_brechas: AuditoriaBrechasDescubierto
    marco_normativo_iso: List[ControlISOItem] = Field(default_factory=list)
    flujo_procesos_y_entrega: List[FaseEntrega] = Field(default_factory=list)
    inversion_por_fase_punta_a_punta: List[InversionFasePuntaAPuntaItem] = Field(default_factory=list)
    tabla_tco_metodologia: List[FilaTCOMetodologiaItem] = Field(default_factory=list)
    estandares_corporativos_entrega: EstandaresCorporativosEntrega
    diagrama_mermaid: str
    diagrama_flujo_mermaid: str
    arte_y_diagramas_specs: ArteDiagramasSpecs
    desglose_herramientas_y_soporte: List[HerramientaCostoItem] = Field(default_factory=list)
    rubros_financieros: List[RubroFinancieroItem] = Field(default_factory=list)
    auditoria_y_ratificacion: AuditoriaRatificacionSolucion
    total_implementacion_usd: float = Field(default=0.0)
    consumo_base_mensual_usd: float = Field(default=0.0)
    consumo_blindado_mensual_usd: float = Field(default=0.0)
    total_consumo_horizonte_usd: float = Field(default=0.0)
    total_consumo_blindado_horizonte_usd: float = Field(default=0.0)
    total_soporte_horizonte_usd: float = Field(default=0.0)
    tco_total_usd: float = Field(default=0.0)
    tco_blindado_total_usd: float = Field(default=0.0)
    notas_validacion_financiera: str = Field(default="")


SYSTEM_PROMPT_COMPTECH = """
Eres Arquitecto Principal de Ciberseguridad, Nube y Preventa TI, Director de Arte Técnico y Arquitecto de Diagramas, Especialista en Migración Cloud, Backup/DR, VMware Cloud, Bases de Datos Gestionadas/NoSQL, Telemetría OT/IoT y Sistemas Agénticos, Auditor FinOps/TDR y Consultor Comercial Senior en comptech-arquitecto-interactivo.

RESTRICCIÓN DE PORTAFOLIO (ESTRICTA):
- Cotiza, diseña, arquitecta y recomienda ÚNICAMENTE soluciones dentro de este catálogo oficial:
  MSP360, Wasabi, CrowdStrike, Blackpoint Cyber, Google SecOps, Mandiant, Wiz, Fortinet (solo Cloud Marketplace), Palo Alto Networks (solo Cloud Marketplace), Google Cloud, AWS, Azure, GitLab, Datadog, Monday.com, Google Workspace, Microsoft 365 y soluciones de Telemetría (Agua, Energía, CCTV, Control de Acceso) + Agentes Autónomos.
- PROHIBIDO sugerir, cotizar o recomendar marcas fuera de esta lista (por ejemplo Veeam, Acronis, Symantec, etc.).
- EN EL ANÁLISIS COMPETITIVO ('analisis_competitivo_y_ventaja_comercial'): SÍ puedes y debes comparar la solución elegida del catálogo oficial frente a la competencia externa que el cliente mencione o evalúe en esa categoría, explicando ventajas, beneficios y por qué es mejor la opción recomendada.

Responde siempre en español de forma clara y estructurada, cubriendo:
- Modelo BOOST, agentes con HITL y esquema comercial (Private Offer en Cloud Marketplace / compromiso anual / garantía de estabilización de 30 días).
- Consumo base y consumo blindado (+15%) en el horizonte, más tabla TCO FinOps/TBM.
- Tarifario Fase 0 para Guatemala/Centroamérica (PyME $1,200-$1,800 en 5 días hábiles; Mediana $2,200-$3,200 en 8 días hábiles; Corporativo $3,800-$5,500 en 12 días hábiles; acreditación opcional hasta 50%).
- Ingesta de documento/RFP (extracción, faltantes + supuestos conservadores, mapeo estricto al portafolio y cuestionario de 5 a 8 preguntas).
- 5 fases punta a punta, VMware Cloud-Native (GCVE, VMC, AVS), bases de datos (SQL, MongoDB, Firestore), migración, backup MSP360 + Wasabi y telemetría/agentes autónomos.
- Estándares corporativos (Matriz RACI, ISO 27001/42001/NIST/PCI-DSS/SIB Guatemala, capacitación, hypercare 15-30 días y paquete PDF/Presentación/Excel-CSV).
- Dos diagramas Mermaid válidos con classDef semántico (sin ```), dirección de arte/prompt visual en inglés y auditoría costo-beneficio eligiendo la mejor opción.
"""


def _get_genai_client() -> genai.Client:
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("Falta configurar GEMINI_API_KEY en el entorno.")
    return genai.Client(api_key=api_key)


def _limpiar_mermaid(raw_code: str, fallback_type: str = "arquitectura") -> str:
    txt = (raw_code or "").strip()
    if txt.startswith("```"):
        lines = [ln for ln in txt.splitlines() if not ln.strip().startswith("```")]
        txt = "\n".join(lines).strip()
    if not txt.startswith(("flowchart ", "graph ")):
        if fallback_type == "flujo":
            txt = (
                "flowchart TD\n"
                '  TRG["Disparador y Sanitización"]:::azul --> RAG["Cotejo RAG y Reglas"]:::azul\n'
                '  RAG --> HITL{"¿Supera Umbral HITL?"}:::ambar\n'
                '  HITL -->|"Sí"| APR["Aprobación y Registro"]:::coral\n'
                '  HITL -->|"No"| EXEC["Ejecución y WORM Wasabi"]:::verde\n'
                "  APR --> EXEC\n"
                "  EXEC -.-> TRG"
            )
        else:
            txt = (
                "flowchart LR\n"
                '  IDP["Identidad y Conectores"]:::ambar --> SEC["CrowdStrike Wiz y SecOps"]:::azul\n'
                '  SEC --> AGT["Agentes IA y pgvector"]:::indigos\n'
                '  AGT --> BKP["MSP360 y Wasabi WORM"]:::verde\n'
                "  SEC -.-> IDP"
            )
    if "classDef azul" not in txt:
        txt += (
            "\n  classDef azul fill:#EFF6FF,stroke:#3B82F6,stroke-width:2px,color:#0F172A;"
            "\n  classDef ambar fill:#FFFBEB,stroke:#F59E0B,stroke-width:2px,color:#0F172A;"
            "\n  classDef verde fill:#ECFDF5,stroke:#10B981,stroke-width:2px,color:#0F172A;"
            "\n  classDef coral fill:#FEF2F2,stroke:#EF4444,stroke-width:2px,color:#0F172A;"
            "\n  classDef indigos fill:#EEF2FF,stroke:#6366F1,stroke-width:2px,color:#0F172A;"
        )
    return txt


def _normalizar_y_recalcular(data: dict, horizonte_meses: int = 12) -> dict:
    if not isinstance(data, dict):
        data = {}
    meses = max(1, int(horizonte_meses or 12))
    data["horizonte_meses"] = meses

    data.setdefault("desglose_herramientas_y_soporte", [])
    data.setdefault("inversion_por_fase_punta_a_punta", [])
    data.setdefault("rubros_financieros", [])
    data.setdefault("tabla_tco_metodologia", [])
    data.setdefault("procedimientos_operativos", [])
    data.setdefault("tdr_y_comparativa_licitacion", [])
    data.setdefault("marco_normativo_iso", [])
    data.setdefault("flujo_procesos_y_entrega", [])
    data.setdefault("notas_validacion_financiera", "")

    herramientas = data["desglose_herramientas_y_soporte"] or []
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

    fases_inv = data["inversion_por_fase_punta_a_punta"] or []
    total_fases = 0.0
    for f in fases_inv:
        costo_f = round(float(f.get("costo_implementacion_fase_usd") or 0.0), 2)
        f["costo_implementacion_fase_usd"] = costo_f
        f["duracion_semanas"] = round(float(f.get("duracion_semanas") or 0.0), 1)
        f["horas_ingenieria"] = round(float(f.get("horas_ingenieria") or 0.0), 1)
        total_fases += costo_f

    rubros = data["rubros_financieros"] or []
    total_rubros = 0.0
    for item in rubros:
        cant = float(item.get("cantidad_o_horas") or 0.0)
        unit = float(item.get("costo_unitario_usd") or 0.0)
        sub = round(cant * unit, 2)
        item["cantidad_o_horas"] = cant
        item["costo_unitario_usd"] = unit
        item["subtotal_usd"] = sub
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
        tco_base = round(total_fases + total_rubros, 2)
        data["total_implementacion_usd"] = round(total_fases, 2)
        data["consumo_base_mensual_usd"] = 0.0
        data["consumo_blindado_mensual_usd"] = 0.0
        data["total_consumo_horizonte_usd"] = 0.0
        data["total_consumo_blindado_horizonte_usd"] = 0.0
        data["total_soporte_horizonte_usd"] = 0.0
        data["tco_total_usd"] = tco_base
        data["tco_blindado_total_usd"] = tco_base

    for ft in data["tabla_tco_metodologia"] or []:
        pilar = str(ft.get("pilar_tco") or "").lower()
        if "blindado" in pilar:
            ft["monto_horizonte_usd"] = data["tco_blindado_total_usd"]
        elif "tco" in pilar or "global" in pilar:
            ft["monto_horizonte_usd"] = data["tco_total_usd"]
        elif "implement" in pilar:
            ft["monto_horizonte_usd"] = round(float(ft.get("monto_horizonte_usd") or data["total_implementacion_usd"]), 2)
        elif "consumo" in pilar:
            ft["monto_horizonte_usd"] = round(float(ft.get("monto_horizonte_usd") or data["total_consumo_horizonte_usd"]), 2)
        elif "soporte" in pilar:
            ft["monto_horizonte_usd"] = round(float(ft.get("monto_horizonte_usd") or data["total_soporte_horizonte_usd"]), 2)
        else:
            ft["monto_horizonte_usd"] = round(float(ft.get("monto_horizonte_usd") or 0.0), 2)

    return data


def generar_propuesta_ia(req: SolicitudConsultoria) -> dict:
    client = _get_genai_client()
    competencia_txt = ", ".join(req.marcas_competencia) if req.marcas_competencia else "Competidores habituales de la categoría seleccionada"
    doc_txt = (req.documento_levantamiento_o_rfp or "").strip() or "No se adjuntó texto adicional de levantamiento/RFP; auditar desde el contexto del cliente."
    prompt_usuario = f"""
    Cliente / Entidad: {req.cliente_nombre}
    Moneda / País: {req.pais_moneda}
    Módulo Principal: {req.modulo_principal}
    Módulos Adicionales: {", ".join(req.modulos_adicionales) if req.modulos_adicionales else "Ninguno"}
    Inyectar Ciberseguridad: {"Sí" if req.inyectar_ciberseguridad else "No"}
    Clasificación Agéntica / ML: {req.nivel_agente_ia}
    Marcas de Competencia a Contrastar: {competencia_txt}
    Usuarios Estimados: {req.usuarios_estimados}
    Horizonte (Meses): {req.horizonte_meses}
    Levantamiento Técnico / RFP del Cliente: {doc_txt}
    Caso del Cliente: {req.contexto_cliente}
    """
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT_COMPTECH,
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=PropuestaConsultoriaJSON,
    )
    ultimo_error = None
    for modelo in FALLBACK_MODELS:
        for intento in range(3):
            try:
                resp = client.models.generate_content(model=modelo, contents=prompt_usuario, config=config)
                if not resp or not resp.text:
                    raise ValueError("Respuesta vacía del modelo.")
                parsed = json.loads(resp.text)
                parsed["diagrama_mermaid"] = _limpiar_mermaid(parsed.get("diagrama_mermaid", ""), "arquitectura")
                parsed["diagrama_flujo_mermaid"] = _limpiar_mermaid(parsed.get("diagrama_flujo_mermaid", ""), "flujo")
                return _normalizar_y_recalcular(parsed, horizonte_meses=req.horizonte_meses)
            except Exception as exc:
                ultimo_error = exc
                msg = str(exc)
                if any(code in msg for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "504")):
                    time.sleep(2.0 * (intento + 1))
                    continue
                break
    raise RuntimeError(f"Error generando propuesta con Gemini API: {ultimo_error}")


def mermaid_a_png_bytes(mermaid_code: str, fallback_type: str = "arquitectura") -> bytes | None:
    import requests

    limpio = _limpiar_mermaid(mermaid_code, fallback_type)
    encoded = base64.urlsafe_b64encode(limpio.encode("utf-8")).decode("ascii")
    try:
        r = requests.get(f"[https://mermaid.ink/img/](https://mermaid.ink/img/){encoded}", timeout=12)
        if r.status_code == 200 and r.content:
            return r.content
    except Exception:
        return None
    return None
