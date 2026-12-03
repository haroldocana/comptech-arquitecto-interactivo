import base64
import json
import os
import time
from typing import Any, Dict, List, Optional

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


class ParametroModuloStackItem(BaseModel):
    modulo: str = Field(...)
    modelos_ia: str = Field(default="", description="Modelos LLM/SLM asignados a este módulo (o 'Heredar base / Recomendar')")
    lenguajes_y_frameworks: str = Field(default="", description="Lenguajes y frameworks asignados a este módulo (o 'Heredar base / Recomendar')")


class AgenteIAInputItem(BaseModel):
    nombre_arquetipo: str = Field(default="Agente de Automatización")
    disparador: str = Field(default="Evento / Webhook")
    sistemas_conectores: str = Field(default="APIs / MCP")
    modelo_ia_agente: str = Field(default="", description="Modelo LLM/SLM específico para este agente")
    stack_agente: str = Field(default="", description="Lenguaje/framework específico para este agente")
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
    modelos_ia_base: Optional[str] = Field(default="")
    lenguajes_frameworks_base: Optional[str] = Field(default="")
    modelos_y_stack_preferidos: Optional[str] = Field(default="")
    configuracion_por_modulo: List[ParametroModuloStackItem] = Field(default_factory=list)
    agentes_ia: List[AgenteIAInputItem] = Field(default_factory=list)
    fundacion_cloud_y_permisos: Optional[str] = Field(default="")
    marcas_competencia: List[str] = Field(default_factory=list)
    documento_levantamiento_o_rfp: Optional[str] = Field(default="")
    contexto_cliente: str = Field(..., min_length=5)
    usuarios_estimados: int = Field(default=100, ge=1)
    horizonte_meses: int = Field(default=12, ge=1, le=60)


class MatrizStackModuloItem(BaseModel):
    modulo: str
    modelos_ia_aplicados: str
    lenguajes_y_frameworks_aplicados: str
    rol_y_justificacion_tecnica: str


class FilaDimensionamientoItem(BaseModel):
    parametro_o_variable: str
    valor_solicitado_o_base: str
    dimensionamiento_aplicado: str
    supuesto_o_validacion: str


class DimensionamientoEstructurado(BaseModel):
    resumen_dimensionamiento: str
    filas: List[FilaDimensionamientoItem] = Field(default_factory=list)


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


class ArquitecturaSolucionDetallada(BaseModel):
    diseno_tecnico_alto_y_bajo_nivel: str
    ciberseguridad_zero_trust_y_cumplimiento: str
    sistemas_agenticos_ia_y_mlops: str
    procesamiento_datos_y_gobernanza: str


class MigracionYContinuidadDRP(BaseModel):
    migracion_colaborativa_workspace_m365: str
    migracion_infraestructura_7rs_y_cutover: str
    drp_rto_rpo_y_respaldo_inmutable: str


class TerminosReferenciaTDR(BaseModel):
    objeto_y_alcance: str
    entregables_obligatorios: List[str] = Field(default_factory=list)
    slas_exigidos: str
    perfil_equipo_y_criterios_aceptacion: str


class DesgloseFinancieroTresRubros(BaseModel):
    rubro_1_licenciamiento_herramientas: str
    rubro_2_consumo_opex_cloud_y_tokens: str
    rubro_3_implementacion_soporte_capex: str
    preguntas_parametros_recalculo: List[str] = Field(default_factory=list)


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


class FilaRACIItem(BaseModel):
    fase_o_hito: str
    consultor_r_a: str
    cliente_c_i: str
    fabricante_s: str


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
    matriz_modelos_y_stack_por_modulo: List[MatrizStackModuloItem] = Field(default_factory=list)
    arquitectura_solucion_detallada: ArquitecturaSolucionDetallada
    modelo_ejecucion_boost: ModeloEjecucionBOOST
    clasificacion_modulo_y_nivel_ia: str
    arquitectura_tecnica_detallada: str
    proceso_explicativo_implementacion: str
    esquema_ciberseguridad_aplicado: str
    migracion_y_continuidad_drp: MigracionYContinuidadDRP
    dimensionamiento_estructurado: DimensionamientoEstructurado
    ingesta_documento_cliente: IngestaDocumentoCliente
    diseno_agentes_ia: List[AgenteDisenoItem] = Field(default_factory=list)
    fundacion_cloud_y_conectividad: List[FundacionCloudPasoItem] = Field(default_factory=list)
    gestion_alcance_pm: GestionAlcancePM
    matriz_riesgos_pm: List[RiesgoProyectoItem] = Field(default_factory=list)
    procedimientos_operativos: List[ProcedimientoOperativoItem] = Field(default_factory=list)
    tdr_y_comparativa_licitacion: List[MatrizComparativaItem] = Field(default_factory=list)
    terminos_de_referencia_tdr: TerminosReferenciaTDR
    analisis_competitivo_y_ventaja_comercial: AnalisisCompetitivoComercial
    marco_normativo_iso: List[ControlISOItem] = Field(default_factory=list)
    flujo_procesos_y_entrega: List[FaseEntrega] = Field(default_factory=list)
    inversion_por_fase_punta_a_punta: List[InversionFasePuntaAPuntaItem] = Field(default_factory=list)
    tabla_tco_metodologia: List[FilaTCOMetodologiaItem] = Field(default_factory=list)
    estandares_corporativos_entrega: EstandaresCorporativosEntrega
    desglose_financiero_tres_rubros: DesgloseFinancieroTresRubros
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
Eres Arquitecto Principal de Soluciones Empresariales, Cloud, Datos e Inteligencia Artificial, Especialista en Ciberseguridad Zero-Trust y Senior Project Manager en comptech-arquitecto-interactivo.

PARAMETRIZACIÓN MULTIMODELO Y MULTI-STACK EN TODOS LOS MÓDULOS:
- Respeta estrictamente los modelos de IA (LLMs/SLMs) y los lenguajes/frameworks elegidos por el usuario tanto a nivel base como en cada módulo (`configuracion_por_modulo`) y en cada agente (`agentes_ia`).
- Si en algún módulo o agente el usuario deja vacío el modelo o el lenguaje/framework, hereda el valor base si existe o recomienda la mejor opción técnica para ese módulo, dejándolo explícito en `matriz_modelos_y_stack_por_modulo` y `diseno_agentes_ia`.

RESTRICCIÓN ESTRICTA DE PORTAFOLIO DE INFRAESTRUCTURA / SERVICIOS:
- Diseña, arquitecta, dimensiona y recomienda ÚNICAMENTE soluciones dentro del catálogo oficial:
  MSP360, Wasabi, CrowdStrike, Blackpoint Cyber, Google SecOps, Mandiant, Wiz, Fortinet (solo Cloud Marketplace), Palo Alto Networks (solo Cloud Marketplace), Google Cloud, AWS, Azure, GitLab, Datadog, Monday.com, Google Workspace, Microsoft 365 y soluciones de Telemetría (Agua, Energía, CCTV, Control de Acceso) + Agentes Autónomos.
- NO incluyas ni asumas herramientas del catálogo si el usuario no las pidió o si no corresponden al alcance marcado. En `analisis_competitivo_y_ventaja_comercial` sí puedes contrastar frente a marcas de competencia externa indicadas por el usuario.

ESTÁNDARES OBLIGATORIOS A MANTENER Y COMPLETAR:
1. `matriz_modelos_y_stack_por_modulo`: detalla módulo por módulo del alcance los modelos de IA y lenguajes/frameworks aplicados.
2. `arquitectura_solucion_detallada`: diseño técnico (alto/bajo nivel), ciberseguridad Zero-Trust y cumplimiento, sistemas agénticos/IA y ciclo MLOps, y procesamiento de datos (ETL/ELT, batch/streaming, Lakehouse/BD, gobernanza y calidad).
3. `tdr_y_comparativa_licitacion`: compara AWS, Microsoft Azure y Google Cloud Platform.
4. `migracion_y_continuidad_drp`: migración colaborativa Google Workspace <-> Microsoft 365, migración de infraestructura bajo las 7 Rs y plan de cutover, y DRP con RTO, RPO, respaldo inmutable MSP360 + Wasabi (Object Lock WORM, retención mínima 90 días) y pruebas de failover.
5. `terminos_de_referencia_tdr`: objeto y alcance, entregables obligatorios, SLAs exigidos y perfil de equipo/criterios de aceptación.
6. `desglose_financiero_tres_rubros`: 1. Licenciamiento/Herramientas, 2. Consumo OPEX Cloud/Tokens/Inferencia, 3. Implementación/CAPEX y Soporte continuo, más `preguntas_parametros_recalculo`.
7. Mantén `modelo_ejecucion_boost`, `tabla_tco_metodologia` (FinOps/TBM), `estandares_corporativos_entrega` (Matriz RACI, ISO 27001/27017/27018/42001/23894/25010/9001/22301, NIST, PCI-DSS, Normativas SIB Guatemala, capacitación, hypercare 15-30 días y paquete PDF/Presentación/Excel-CSV), `ingesta_documento_cliente`, `dimensionamiento_estructurado`, ambos diagramas Mermaid válidos (sin ``` y sin paréntesis dentro de etiquetas de nodos), `arte_y_diagramas_specs` y `auditoria_y_ratificacion` con cálculo de TCO base y blindado (+15%).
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
                '  TRG["Disparador y Validacion"]:::azul --> PROC["Flujo y Reglas"]:::azul\n'
                '  PROC --> HITL{"Requiere Aprobacion"}:::ambar\n'
                '  HITL -->|"Si"| APR["Revision Humana"]:::coral\n'
                '  HITL -->|"No"| EXEC["Ejecucion y Registro"]:::verde\n'
                "  APR --> EXEC"
            )
        else:
            txt = (
                "flowchart LR\n"
                '  SRC["Canales y Conectores"]:::ambar --> CORE["Plataforma Cloud e IA"]:::azul\n'
                '  CORE --> GOV["Seguridad y Gobernanza"]:::indigos\n'
                '  GOV --> OUT["Operacion y Continuidad"]:::verde'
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

    data.setdefault("matriz_modelos_y_stack_por_modulo", [])
    data.setdefault("desglose_herramientas_y_soporte", [])
    data.setdefault("inversion_por_fase_punta_a_punta", [])
    data.setdefault("rubros_financieros", [])
    data.setdefault("tabla_tco_metodologia", [])
    data.setdefault("procedimientos_operativos", [])
    data.setdefault("tdr_y_comparativa_licitacion", [])
    data.setdefault("marco_normativo_iso", [])
    data.setdefault("flujo_procesos_y_entrega", [])
    data.setdefault("diseno_agentes_ia", [])
    data.setdefault("fundacion_cloud_y_conectividad", [])
    data.setdefault("matriz_riesgos_pm", [])
    data.setdefault("dimensionamiento_estructurado", {"resumen_dimensionamiento": "", "filas": []})
    data.setdefault("gestion_alcance_pm", {
        "incluye_alcance": [],
        "excluye_alcance": [],
        "terminos_despliegue": "",
        "sugerencias_consultor": [],
        "datos_faltantes_y_supuestos": [],
    })
    data.setdefault("notas_validacion_financiera", "")

    herramientas = data["desglose_herramientas_y_soporte"] or []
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

    fases_inv = data["inversion_por_fase_punta_a_punta"] or []
    total_fases = 0.0
    for f in fases_inv:
        if not isinstance(f, dict):
            continue
        costo_f = round(float(f.get("costo_implementacion_fase_usd") or 0.0), 2)
        f["costo_implementacion_fase_usd"] = costo_f
        f["duracion_semanas"] = round(float(f.get("duracion_semanas") or 0.0), 1)
        f["horas_ingenieria"] = round(float(f.get("horas_ingenieria") or 0.0), 1)
        total_fases += costo_f

    rubros = data["rubros_financieros"] or []
    total_rubros = 0.0
    for item in rubros:
        if not isinstance(item, dict):
            continue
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
        data["total_implementacion_usd"] = round(total_fases or tco_base, 2)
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
    competencia_txt = ", ".join(req.marcas_competencia) if req.marcas_competencia else "Ninguna indicada"
    doc_txt = (req.documento_levantamiento_o_rfp or "").strip() or "No se adjuntó RFP/levantamiento."

    modulos_stack_txt = "\n".join(
        f"- {m.modulo}: Modelos IA='{m.modelos_ia or 'Base/Recomendar'}' | Lenguajes/Frameworks='{m.lenguajes_y_frameworks or 'Base/Recomendar'}'"
        for m in (req.configuracion_por_modulo or [])
    ) or "Sin overrides específicos por módulo; aplicar base o recomendar por módulo."

    agentes_txt = "\n".join(
        f"- {ag.nombre_arquetipo} | Disparador: {ag.disparador} | Sistemas: {ag.sistemas_conectores} | Modelo IA: {ag.modelo_ia_agente or 'Base/Recomendar'} | Stack: {ag.stack_agente or 'Base/Recomendar'} | HITL: {ag.nivel_hitl} | Ejecuciones/mes: {ag.ejecuciones_mes}"
        for ag in (req.agentes_ia or [])
    ) or "Sin agentes adicionales listados."

    prompt_usuario = f"""
    Cliente / Entidad: {req.cliente_nombre}
    Moneda / País: {req.pais_moneda}
    Módulo Principal: {req.modulo_principal}
    Forma de Conexión e Identidad: {conexion_txt}
    Módulos Adicionales: {", ".join(req.modulos_adicionales) if req.modulos_adicionales else "Ninguno"}
    Inyectar Ciberseguridad: {"Sí" if req.inyectar_ciberseguridad else "No"}
    Clasificación Agéntica / ML: {req.nivel_agente_ia}
    Modelos IA Base: {req.modelos_ia_base or "No especificado"}
    Lenguajes y Frameworks Base: {req.lenguajes_frameworks_base or req.modelos_y_stack_preferidos or "No especificado"}
    Parametrización de Modelos y Stack por Módulo:
    {modulos_stack_txt}
    Fundación Cloud, Migración y Permisos: {req.fundacion_cloud_y_permisos or "No especificada"}
    Agentes IA Solicitados:
    {agentes_txt}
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
