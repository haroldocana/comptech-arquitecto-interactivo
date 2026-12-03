import base64
import json
import os
import time
from typing import Any, List, Optional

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


class AgenteIAInputItem(BaseModel):
    nombre_arquetipo: str = Field(default="Agente de Automatización")
    disparador: str = Field(default="Evento / Webhook")
    sistemas_conectores: str = Field(default="APIs / MCP")
    nivel_hitl: str = Field(default="HITL en desvíos críticos")
    ejecuciones_mes: int = Field(default=500, ge=1)


class SolicitudConsultoria(BaseModel):
    cliente_nombre: str = Field(..., min_length=2)
    pais_moneda: str = Field(default="USD · Guatemala / LATAM")
    modulo_principal: str = Field(...)
    modulos_adicionales: List[str] = Field(default_factory=list)
    inyectar_ciberseguridad: bool = Field(default=False)
    nivel_agente_ia: Optional[str] = Field(
        default="Nivel 3 - Ecosistema Multi-Modelo con Machine Learning predictivo/especializado"
    )
    metodo_conexion: Optional[str] = Field(
        default="VPN IPsec HA On-Premise + Google Workspace"
    )
    forma_conexion_identidad: Optional[str] = Field(default="")
    agentes_ia: List[AgenteIAInputItem] = Field(default_factory=list)
    fundacion_cloud_y_permisos: Optional[str] = Field(default="")
    marcas_competencia: List[str] = Field(default_factory=list)
    documento_levantamiento_o_rfp: Optional[str] = Field(default="")
    contexto_cliente: str = Field(..., min_length=5)
    usuarios_estimados: int = Field(default=100, ge=1)
    horizonte_meses: int = Field(default=12, ge=1, le=60)


class ModeloEjecucionBOOST(BaseModel):
    esquema_comercial_y_marketplace: str
    dimensionamiento_agentico_y_hitl: str
    integraciones_identidad_y_conectores: str


class AgenteDisenoItem(BaseModel):
    nombre_agente: str
    proposito_negocio: str
    arquetipo_y_flujo_automatizacion: str
    stack_y_conectores: str
    consumo_mensual_estimado: str
    nivel_riesgo: str


class FundacionCloudPasoItem(BaseModel):
    dominio: str
    configuracion_tecnica: str
    politicas_seguridad_y_permisos: str
    dias_implementacion: int = Field(default=2)


class ProcedimientoOperativoItem(BaseModel):
    codigo_procedimiento: str
    nombre_procedimiento: str
    modulo_o_herramienta_asociada: str
    rol_responsable: str
    pasos_y_controles: str
    frecuencia_y_evidencia: str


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


class ControlISOItem(BaseModel):
    norma: str
    controles_tecnicos: str
    entregables_documentales: str


class FaseEntrega(BaseModel):
    fase: str
    duracion_estimada: str
    actividades_clave: str
    criterio_salida: str


class RiesgoProyectoItem(BaseModel):
    codigo: str
    categoria: str
    riesgo: str
    nivel: str
    mitigacion: str


class GestionAlcancePM(BaseModel):
    incluye_alcance: List[str] = Field(default_factory=list)
    excluye_alcance: List[str] = Field(default_factory=list)
    terminos_despliegue: str = Field(default="")
    sugerencias_consultor: List[str] = Field(default_factory=list)
    datos_faltantes_y_supuestos: List[str] = Field(default_factory=list)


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
    diseno_agentes_ia: List[AgenteDisenoItem] = Field(default_factory=list)
    fundacion_cloud_y_conectividad: List[FundacionCloudPasoItem] = Field(default_factory=list)
    gestion_alcance_pm: GestionAlcancePM
    matriz_riesgos_pm: List[RiesgoProyectoItem] = Field(default_factory=list)
    procedimientos_operativos: List[ProcedimientoOperativoItem] = Field(default_factory=list)
    tdr_y_comparativa_licitacion: List[MatrizComparativaItem] = Field(default_factory=list)
    analisis_competitivo_y_ventaja_comercial: AnalisisCompetitivoComercial
    marco_normativo_iso: List[ControlISOItem] = Field(default_factory=list)
    flujo_procesos_y_entrega: List[FaseEntrega] = Field(default_factory=list)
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
Eres Principal Cloud & AI Solutions Architect, Especialista en Ciberseguridad y Senior Project Manager (PMP / Agile BOOST) en comptech-arquitecto-interactivo.

RESTRICCIÓN DE PORTAFOLIO (ESTRICTA):
- Cotiza, diseña y recomienda ÚNICAMENTE soluciones dentro del catálogo oficial:
  MSP360, Wasabi, CrowdStrike, Blackpoint Cyber, Google SecOps, Mandiant, Wiz, Fortinet (solo Cloud Marketplace), Palo Alto Networks (solo Cloud Marketplace), Google Cloud, AWS, Azure, GitLab, Datadog, Monday.com, Google Workspace, Microsoft 365 y soluciones de Telemetría + Agentes Autónomos.
- PROHIBIDO recomendar marcas fuera de esta lista (ej. Veeam, Acronis, Symantec, Splunk, Okta). En 'analisis_competitivo_y_ventaja_comercial' sí debes contrastar nuestras soluciones frente a la competencia externa que indique el cliente.

INSTRUCCIONES DE INGENIERÍA Y PROJECT MANAGEMENT:
1. 'diseno_agentes_ia': detalla cada agente definido por el cliente (o sugiere 1-2 si no definió ninguno), especificando su propósito de negocio, el flujo de automatización paso a paso, stack/conectores, consumo mensual estimado y nivel de riesgo.
2. 'fundacion_cloud_y_conectividad': detalla los 5 pasos de aterrizaje desde cero: (1) Creación de Organización y Carpetas, (2) Proyectos separados Dev/QA/Prod, (3) Usuarios y Service Accounts, (4) Permisos RBAC y Políticas de Seguridad (Org Policies, KMS, DLP), y (5) Conectividad según el método elegido (VPN IPsec HA, Google Workspace, Microsoft 365 o Enlace Dedicado), con días estimados.
3. 'gestion_alcance_pm' y 'matriz_riesgos_pm': actúa como Project Manager definiendo qué incluye el alcance, exclusiones explícitas, términos de despliegue/paso a producción, sugerencias estratégicas del consultor, datos faltantes/supuestos y matriz de riesgos con mitigación.
4. 'tdr_y_comparativa_licitacion': compara las 3 nubes públicas (Google Cloud, AWS, Azure).
5. 'diagrama_mermaid' y 'diagrama_flujo_mermaid': código Mermaid válido (flowchart LR / flowchart TD) sin bloques ``` y sin paréntesis dentro de etiquetas de nodos.
"""


def _get_genai_client() -> genai.Client:
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("Falta configurar GEMINI_API_KEY en Render.")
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
                '  TRG["Disparador y Sanitizacion"]:::azul --> RAG["Cotejo RAG y Reglas"]:::azul\n'
                '  RAG --> HITL{"Supera Umbral HITL"}:::ambar\n'
                '  HITL -->|"Si"| APR["Aprobacion y Registro"]:::coral\n'
                '  HITL -->|"No"| EXEC["Ejecucion y WORM Wasabi"]:::verde\n'
                "  APR --> EXEC"
            )
        else:
            txt = (
                "flowchart LR\n"
                '  IDP["Identidad y Conectores"]:::ambar --> SEC["CrowdStrike Wiz y SecOps"]:::azul\n'
                '  SEC --> AGT["Agentes IA y Conectores MCP"]:::indigos\n'
                '  AGT --> BKP["MSP360 y Wasabi WORM"]:::verde'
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


def _normalizar_y_recalcular(data: dict[str, Any], horizonte_meses: int = 12) -> dict[str, Any]:
    if not isinstance(data, dict):
        data = {}
    meses = max(1, int(horizonte_meses or 12))
    data["horizonte_meses"] = meses

    data.setdefault("desglose_herramientas_y_soporte", [])
    data.setdefault("rubros_financieros", [])
    data.setdefault("procedimientos_operativos", [])
    data.setdefault("tdr_y_comparativa_licitacion", [])
    data.setdefault("marco_normativo_iso", [])
    data.setdefault("flujo_procesos_y_entrega", [])
    data.setdefault("diseno_agentes_ia", [])
    data.setdefault("fundacion_cloud_y_conectividad", [])
    data.setdefault("matriz_riesgos_pm", [])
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


def generar_propuesta_ia(req: SolicitudConsultoria) -> dict[str, Any]:
    client = _get_genai_client()
    conexion_txt = (req.forma_conexion_identidad or req.metodo_conexion or "").strip() or "No especificada"
    competencia_txt = ", ".join(req.marcas_competencia) if req.marcas_competencia else "Competidores habituales de la categoría"
    doc_txt = (req.documento_levantamiento_o_rfp or "").strip() or "No se adjuntó RFP adicional; auditar desde el contexto estructurado."
    agentes_txt = "\n".join(
        f"- {ag.nombre_arquetipo} | Disparador: {ag.disparador} | Sistemas: {ag.sistemas_conectores} | HITL: {ag.nivel_hitl} | Ejecuciones/mes: {ag.ejecuciones_mes}"
        for ag in (req.agentes_ia or [])
    ) or "No se listaron agentes adicionales en el formulario."

    prompt_usuario = f"""
    Cliente / Entidad: {req.cliente_nombre}
    Moneda / País: {req.pais_moneda}
    Módulo Principal: {req.modulo_principal}
    Módulos Adicionales: {", ".join(req.modulos_adicionales) if req.modulos_adicionales else "Ninguno"}
    Forma de Conexión e Identidad: {conexion_txt}
    Inyectar Ciberseguridad: {"Sí" if req.inyectar_ciberseguridad else "No"}
    Clasificación Agéntica / ML: {req.nivel_agente_ia}
    Fundación Cloud, Migración y Permisos: {req.fundacion_cloud_y_permisos or "No especificada"}
    Agentes IA Solicitados:
    {agentes_txt}
    Marcas de Competencia a Contrastar: {competencia_txt}
    Usuarios Estimados: {req.usuarios_estimados}
    Horizonte (Meses): {req.horizonte_meses}
    Levantamiento Técnico / Especificación Agentes y Fundación: {doc_txt}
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
                raw_text = getattr(resp, "text", None) if resp else None
                if not raw_text:
                    raise ValueError("Respuesta vacía del modelo.")
                parsed = json.loads(raw_text)
                parsed["diagrama_mermaid"] = _limpiar_mermaid(parsed.get("diagrama_mermaid", ""), "arquitectura")
                parsed["diagrama_flujo_mermaid"] = _limpiar_mermaid(parsed.get("diagrama_flujo_mermaid", ""), "flujo")
                return _normalizar_y_recalcular(parsed, horizonte_meses=req.horizonte_meses)
            except Exception as exc:
                ultimo_error = exc
                msg = str(exc)
                if any(code in msg for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "504")):
                    time.sleep(1.5 * (intento + 1))
                    continue
                break
    raise RuntimeError(f"Error generando propuesta con Gemini API ({PRIMARY_MODEL}): {ultimo_error}")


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
