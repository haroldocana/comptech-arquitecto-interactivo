import base64
import json
import os
import re
import time
from typing import Any, List, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

PRIMARY_MODEL = (os.getenv("GEMINI_MODEL") or "gemini-3.8-flash").strip()
FALLBACK_MODELS = list(
    dict.fromkeys([
        PRIMARY_MODEL,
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
    modulo: str
    modelos_ia_y_ml: str = ""
    lenguajes_frameworks_y_mlops: str = ""


class AgenteIAInputItem(BaseModel):
    nombre_arquetipo: str = "Agente de Automatización"
    disparador: str = "Evento / Webhook"
    sistemas_conectores: str = "APIs / MCP"
    modelo_ia_ml_agente: str = ""
    stack_agente: str = ""
    nivel_hitl: str = "HITL en desvíos críticos"
    ejecuciones_mes: int = 500


class ParametrosMLOpsInput(BaseModel):
    casos_uso_ml: str = "Predicción/clasificación, anomalías y RAG"
    pipeline_mlops_y_drift: str = "Ingestión, entrenamiento, validación, despliegue, drift y reentrenamiento"
    frecuencia_entrenamiento_y_inferencia: str = "Mensual o por drift e inferencia continua"
    volumen_inferencias_mes: int = 50000


class ParametrosCiberseguridadInput(BaseModel):
    endpoints_y_servidores: int = 150
    cargas_cloud_y_contenedores: int = 25
    ingesta_logs_gb_dia: float = 60.0
    retencion_logs_dias: int = 90
    alcance_pentesting: str = "Web/APIs, cloud/red y pruebas de intrusión (OWASP / PTES)"
    equipos_ofensivos_defensivos: str = "Red Team, Blue Team y Purple Team (MITRE ATT&CK / NIST)"
    frecuencia_pentesting_y_ejercicios: str = "Pentesting semestral · Purple/Red trimestral"


class SolicitudConsultoria(BaseModel):
    cliente_nombre: str = Field(..., min_length=2)
    pais_moneda: str = "USD · Guatemala / LATAM"
    modulo_principal: str
    tipo_proyecto_guiado: Optional[str] = ""
    parametros_paso2: dict[str, Any] = Field(default_factory=dict)
    modulos_adicionales: List[str] = Field(default_factory=list)
    inyectar_ciberseguridad: bool = False
    nivel_agente_ia: Optional[str] = (
        "Nivel 3 - Ecosistema Multi-Modelo con Machine Learning predictivo/especializado"
    )
    metodo_conexion: Optional[str] = "VPN IPsec HA On-Premise + Google Workspace"
    forma_conexion_identidad: Optional[str] = ""
    modelos_ia_base: Optional[str] = ""
    modelos_ml_base: Optional[str] = ""
    lenguajes_frameworks_base: Optional[str] = ""
    modelos_y_stack_preferidos: Optional[str] = ""
    configuracion_por_modulo: List[ParametroModuloStackItem] = Field(default_factory=list)
    parametros_mlops: Optional[ParametrosMLOpsInput] = Field(default_factory=ParametrosMLOpsInput)
    parametros_ciberseguridad: Optional[ParametrosCiberseguridadInput] = Field(
        default_factory=ParametrosCiberseguridadInput
    )
    agentes_ia: List[AgenteIAInputItem] = Field(default_factory=list)
    fundacion_cloud_y_permisos: Optional[str] = ""
    soluciones_ciberseguridad_evaluar: List[str] = Field(default_factory=list)
    marcas_competencia: List[str] = Field(default_factory=list)
    documento_levantamiento_o_rfp: Optional[str] = ""
    contexto_cliente: str = Field(..., min_length=5)
    usuarios_estimados: int = 100
    horizonte_meses: int = 12


class FilaDimensionamientoCompacta(BaseModel):
    parametro_o_variable: str
    valor_solicitado_o_base: str
    dimensionamiento_aplicado: str
    supuesto_o_validacion: str


class FilaNubeComparativaCompacta(BaseModel):
    opcion_o_proveedor: str
    capacidades_clave: str
    cumplimiento_seguridad_iso: str
    modelo_costos_sla: str
    recomendacion: str


class FilaHerramientaCompacta(BaseModel):
    herramienta_o_servicio: str
    modulo_y_nube: str
    costo_implementacion_usd: float = 0.0
    costo_consumo_mensual_usd: float = 0.0
    costo_soporte_mensual_usd: float = 0.0


class PropuestaEjecutivaCompactaJSON(BaseModel):
    titulo_propuesta: str
    resumen_ejecutivo: str
    clasificacion_modulo_y_nivel_ia: str
    tarifario_fase0_diagnostico: str
    arquitectura_tecnica_detallada: str
    esquema_ciberseguridad_aplicado: str
    sistemas_agenticos_mlops_y_datos: str
    migracion_y_continuidad_drp_resumen: str
    proceso_explicativo_implementacion: str
    terminos_de_referencia_resumen: str
    desglose_tres_rubros_resumen: str
    preguntas_recalculo: List[str] = Field(default_factory=list)
    dimensionamiento_filas: List[FilaDimensionamientoCompacta] = Field(default_factory=list)
    comparativa_nubes: List[FilaNubeComparativaCompacta] = Field(default_factory=list)
    herramientas_costos: List[FilaHerramientaCompacta] = Field(default_factory=list)
    diagrama_mermaid: str
    diagrama_flujo_mermaid: str
    prompt_maestro_infografia_ingles: str


SYSTEM_PROMPT_COMPTECH = """
Eres Arquitecto Principal de Soluciones Empresariales, Cloud, Datos, Machine Learning / IA y Ciberseguridad (incluyendo Pentesting y Red/Blue/Purple Teams), y Senior Project Manager en comptech-arquitecto-interactivo.

REGLAS ESTRICTAS:
1. Portafolio autorizado: MSP360, Wasabi, CrowdStrike, Blackpoint Cyber, Google SecOps, Mandiant, Wiz, Fortinet (solo Cloud Marketplace), Palo Alto Networks (solo Cloud Marketplace), Google Cloud, AWS, Azure, GitLab, Datadog, Monday.com, Google Workspace, Microsoft 365 y Telemetría + Agentes Autónomos. NO incluyas herramientas del catálogo que el usuario no haya pedido o que no correspondan al alcance marcado.
2. Respeta y detalla los modelos IA/ML y lenguajes/frameworks parametrizados a nivel base, por módulo y por agente (o recomienda la mejor opción si se dejan vacíos). Si el caso es Nivel 1 No-Code/Low-Code sin ML personalizado ni pentesting ofensivo, indícalo claramente como "No aplica en alcance No-Code" en vez de dejar campos vacíos o inventar entrenamiento ML.
3. Redacción sin duplicación: cada sección y cada uno de los 3 rubros financieros debe aportar información distinta y específica (Rubro 1 = licenciamiento/herramientas, Rubro 2 = consumo OPEX cloud/tokens/inferencia, Rubro 3 = implementación, habilitación/consultoría y soporte). Nunca repitas el mismo párrafo en varios campos.
4. Coherencia financiera: asegúrate de que los costos de 'herramientas_costos' reflejen el alcance real y sumen exactamente el TCO Base y el TCO Blindado (+15%) en el horizonte indicado.
5. Compara siempre AWS, Azure y Google Cloud Platform en 'comparativa_nubes', e incluye también el contraste directo entre las soluciones de ciberseguridad seleccionadas y las marcas de competencia indicadas cuando aplique.
6. Detalla migración colaborativa (Google Workspace <-> Microsoft 365), migración de infraestructura (7 Rs y cutover) y DRP (RTO/RPO + respaldo inmutable + failover).
7. Entrega 'diagrama_mermaid' y 'diagrama_flujo_mermaid' en sintaxis Mermaid válida (flowchart LR / flowchart TD) sin ``` ni paréntesis dentro de etiquetas de nodos.
8. Evaluación de Ciberseguridad y Comparativa vs. Marcas Elegidas: cuando se indiquen 'soluciones_ciberseguridad_evaluar' o 'marcas_competencia' (o cuando el Módulo Principal sea Ciberseguridad), construye una comparativa clara contrastando las soluciones de ciberseguridad elegidas frente a las marcas a comparar, y dimensiona su implementación, diagramas (arquitectura y flujo) y TCO. Si se combinan otros módulos o complementos, integra ambos alcances de forma coherente sin perder las reglas anteriores.
9. Flujo Guiado y Regla "No Aplica": si se envía 'tipo_proyecto_guiado' o 'parametros_paso2', respeta estrictamente los parámetros indicados. Cualquier parámetro o sección marcada como "No aplica" debe omitirse en su desarrollo técnico y cálculos financieros, dejando únicamente una breve nota en el resumen de alcance ("Nota de alcance: [Concepto] — No aplica para este proyecto."). En proyectos agénticos sin consumo de GCP, elimina cualquier cobro por consumo de infraestructura GCP y enfoca licenciamiento, implementación y soporte. En migración a Google Workspace, incluye mapeo de licencias, migración/coexistencia y Change Management.
"""


def _get_genai_client() -> genai.Client:
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("Falta configurar GEMINI_API_KEY en el entorno.")
    return genai.Client(api_key=api_key)


def _sanear_etiqueta_mermaid(texto: str) -> str:
    limpio = re.sub(r'["\(\)\[\]\{\}]', " ", texto or "")
    return " ".join(limpio.split()).strip() or "Nodo"


def _limpiar_mermaid(raw_code: str, fallback_type: str = "arquitectura") -> str:
    txt = (raw_code or "").strip()
    if txt.startswith("```"):
        lines = [ln for ln in txt.splitlines() if not ln.strip().startswith("```")]
        txt = "\n".join(lines).strip()
    if not txt.startswith(("flowchart ", "graph ")):
        if fallback_type == "flujo":
            txt = (
                "flowchart TD\n"
                '  TRG["Disparador y Validacion"]:::azul --> ML["Pipeline ML y MLOps"]:::indigos\n'
                '  ML --> HITL{"Requiere Aprobacion"}:::ambar\n'
                '  HITL -->|"Si"| APR["Revision Humana"]:::coral\n'
                '  HITL -->|"No"| EXEC["Ejecucion y Auditoria"]:::verde\n'
                "  APR --> EXEC"
            )
        else:
            txt = (
                "flowchart LR\n"
                '  SRC["Canales y Conectores"]:::ambar --> CORE["Plataforma Cloud ML e IA"]:::azul\n'
                '  CORE --> SEC["Zero-Trust y Pentesting"]:::indigos\n'
                '  SEC --> DR["Continuidad y Respaldo"]:::verde'
            )
    else:
        lineas_saneadas = []
        for ln in txt.splitlines():
            s_ln = ln.strip()
            if not s_ln or s_ln.startswith(("flowchart ", "graph ", "classDef ", "class ", "style ", "subgraph ", "end")):
                lineas_saneadas.append(ln)
                continue
            s_ln = re.sub(
                r'\["([^"]*)"\]',
                lambda m: f'["{_sanear_etiqueta_mermaid(m.group(1))}"]',
                s_ln,
            )
            lineas_saneadas.append(s_ln)
        txt = "\n".join(lineas_saneadas)

    if "classDef azul" not in txt:
        txt += (
            "\n  classDef azul fill:#EFF6FF,stroke:#3B82F6,stroke-width:2px,color:#0F172A;"
            "\n  classDef ambar fill:#FFFBEB,stroke:#F59E0B,stroke-width:2px,color:#0F172A;"
            "\n  classDef verde fill:#ECFDF5,stroke:#10B981,stroke-width:2px,color:#0F172A;"
            "\n  classDef coral fill:#FEF2F2,stroke:#EF4444,stroke-width:2px,color:#0F172A;"
            "\n  classDef indigos fill:#EEF2FF,stroke:#6366F1,stroke-width:2px,color:#0F172A;"
        )
    return txt


def _expandir_y_recalcular(raw: dict[str, Any], req: SolicitudConsultoria) -> dict[str, Any]:
    meses = max(1, int(req.horizonte_meses or 12))
    herramientas_raw = raw.get("herramientas_costos") or []

    paso2 = req.parametros_paso2 or {}
    sin_consumo_gcp = any(
        "no aplica" in str(v).lower() and ("gcp" in str(k).lower() or "consumo" in str(v).lower())
        for k, v in paso2.items()
    ) or ("sin consumo de gcp" in (req.contexto_cliente or "").lower())

    desglose_herramientas = []
    total_impl = 0.0
    total_cons_m = 0.0
    total_sop_m = 0.0
    total_cons_h = 0.0
    total_sop_h = 0.0

    for h in herramientas_raw:
        if not isinstance(h, dict):
            continue
        nombre_h = str(h.get("herramienta_o_servicio") or "")
        modulo_h = str(h.get("modulo_y_nube") or "")
        impl = max(0.0, round(float(h.get("costo_implementacion_usd") or 0.0), 2))
        cons_m = max(0.0, round(float(h.get("costo_consumo_mensual_usd") or 0.0), 2))
        sop_m = max(0.0, round(float(h.get("costo_soporte_mensual_usd") or 0.0), 2))

        if sin_consumo_gcp and ("gcp" in nombre_h.lower() or "gcp" in modulo_h.lower() or "google cloud" in nombre_h.lower()):
            cons_m = 0.0

        sub_h = round(impl + (cons_m + sop_m) * meses, 2)

        desglose_herramientas.append({
            "herramienta_o_servicio": nombre_h,
            "modulo_y_nube": modulo_h,
            "rol_y_proceso_implementacion": modulo_h,
            "costo_implementacion_usd": impl,
            "costo_consumo_mensual_usd": cons_m,
            "costo_soporte_mensual_usd": sop_m,
            "subtotal_horizonte_usd": sub_h,
            "dictamen_auditoria_herramienta": "Dimensionado según parámetros del caso y alcance.",
        })
        total_impl += impl
        total_cons_m += cons_m
        total_sop_m += sop_m
        total_cons_h += cons_m * meses
        total_sop_h += sop_m * meses

    tco_base = round(total_impl + total_cons_h + total_sop_h, 2)
    cons_blindado_m = round(total_cons_m * 1.15, 2)
    cons_blindado_h = round(total_cons_h * 1.15, 2)
    tco_blindado = round(total_impl + cons_blindado_h + total_sop_h, 2)

    ml_p = req.parametros_mlops or ParametrosMLOpsInput()
    cs_p = req.parametros_ciberseguridad or ParametrosCiberseguridadInput()
    es_no_code = "nivel 1" in (req.nivel_agente_ia or "").lower() or "no-code" in (req.nivel_agente_ia or "").lower()

    sistemas_txt = str(raw.get("sistemas_agenticos_mlops_y_datos") or "")
    mig_txt = str(raw.get("migracion_y_continuidad_drp_resumen") or "")
    tdr_txt = str(raw.get("terminos_de_referencia_resumen") or "")
    fin3_txt = str(raw.get("desglose_tres_rubros_resumen") or "")

    mlops_detalle = (
        [
            {
                "componente_mlops": "Flujo No-Code / RAG y Gobernanza Semántica",
                "parametro_entrada": f"Inferencias/mes: {ml_p.volumen_inferencias_mes}",
                "dimensionamiento_y_flujo": "Indexación documental y validación de respuestas sin entrenamiento de modelos base.",
                "consumo_y_esfuerzo_estimado": "Revisión mensual de grounding y calidad de respuestas.",
            }
        ]
        if es_no_code
        else [
            {
                "componente_mlops": "Pipeline ML y Data Drift",
                "parametro_entrada": f"Casos: {ml_p.casos_uso_ml} · Inferencias/mes: {ml_p.volumen_inferencias_mes}",
                "dimensionamiento_y_flujo": ml_p.pipeline_mlops_y_drift,
                "consumo_y_esfuerzo_estimado": ml_p.frecuencia_entrenamiento_y_inferencia,
            }
        ]
    )

    ciber_detalle = (
        [
            {
                "linea_ciberseguridad": "Ciberseguridad Nativa Agéntica (IAM / DLP / Guardrails)",
                "parametros_caso_negocio": f"Retención logs: {cs_p.retencion_logs_dias}d · Sin agentes EDR de endpoint",
                "estandar_y_metodologia": "Zero-Trust de identidad, DLP y filtrado de prompts (Pentesting ofensivo no incluido en alcance No-Code).",
                "costo_implementacion_o_consultoria_usd": round(total_impl, 2),
                "costo_consumo_u_operacion_mensual_usd": round(total_cons_m + total_sop_m, 2),
            }
        ]
        if es_no_code
        else [
            {
                "linea_ciberseguridad": "Ciberseguridad, Pentesting y Red/Blue/Purple Teams",
                "parametros_caso_negocio": (
                    f"{cs_p.endpoints_y_servidores} endpoints/servidores, "
                    f"{cs_p.cargas_cloud_y_contenedores} cargas cloud, "
                    f"{cs_p.ingesta_logs_gb_dia} GB/día logs ({cs_p.retencion_logs_dias}d)"
                ),
                "estandar_y_metodologia": (
                    f"Pentesting: {cs_p.alcance_pentesting} | Teams: {cs_p.equipos_ofensivos_defensivos} "
                    f"({cs_p.frecuencia_pentesting_y_ejercicios})"
                ),
                "costo_implementacion_o_consultoria_usd": round(total_impl, 2),
                "costo_consumo_u_operacion_mensual_usd": round(total_cons_m + total_sop_m, 2),
            }
        ]
    )

    nota_gcp = " (Sin consumo de infraestructura GCP)" if sin_consumo_gcp else ""
    resumen_rubros_consistente = (
        f"{fin3_txt}{nota_gcp} | Totales calculados para {meses} meses: "
        f"Implementación ${total_impl:,.2f}, Consumo Base ${total_cons_h:,.2f} "
        f"(Blindado +15% ${cons_blindado_h:,.2f}), Soporte ${total_sop_h:,.2f} -> "
        f"TCO Base ${tco_base:,.2f} / TCO Blindado ${tco_blindado:,.2f}."
    ).strip(" |")

    return {
        "horizonte_meses": meses,
        "titulo_propuesta": str(raw.get("titulo_propuesta") or f"Propuesta de Consultoría · {req.cliente_nombre}"),
        "resumen_ejecutivo": str(raw.get("resumen_ejecutivo") or ""),
        "clasificacion_modulo_y_nivel_ia": str(raw.get("clasificacion_modulo_y_nivel_ia") or req.nivel_agente_ia or ""),
        "tarifario_fase0_diagnostico": str(raw.get("tarifario_fase0_diagnostico") or ""),
        "arquitectura_tecnica_detallada": str(raw.get("arquitectura_tecnica_detallada") or ""),
        "esquema_ciberseguridad_aplicado": str(raw.get("esquema_ciberseguridad_aplicado") or ""),
        "proceso_explicativo_implementacion": str(raw.get("proceso_explicativo_implementacion") or ""),
        "arquitectura_solucion_detallada": {
            "diseno_tecnico_alto_y_bajo_nivel": str(raw.get("arquitectura_tecnica_detallada") or ""),
            "ciberseguridad_zero_trust_y_cumplimiento": str(raw.get("esquema_ciberseguridad_aplicado") or ""),
            "sistemas_agenticos_ia_y_mlops": sistemas_txt,
            "procesamiento_datos_y_gobernanza": sistemas_txt,
        },
        "migracion_y_continuidad_drp": {
            "migracion_colaborativa_workspace_m365": mig_txt,
            "migracion_infraestructura_7rs_y_cutover": mig_txt,
            "drp_rto_rpo_y_respaldo_inmutable": mig_txt,
        },
        "dimensionamiento_estructurado": {
            "resumen_dimensionamiento": (
                f"Usuarios: {req.usuarios_estimados} | Horizonte: {meses}m | "
                f"Inferencias/mes: {ml_p.volumen_inferencias_mes} | "
                f"Endpoints/Servidores: {cs_p.endpoints_y_servidores} | Logs/día: {cs_p.ingesta_logs_gb_dia} GB"
            ),
            "filas": [f.model_dump() if hasattr(f, "model_dump") else f for f in (raw.get("dimensionamiento_filas") or [])],
            "mlops_detalle": mlops_detalle,
            "ciberseguridad_y_pentesting_detalle": ciber_detalle,
        },
        "tdr_y_comparativa_licitacion": [
            c.model_dump() if hasattr(c, "model_dump") else c for c in (raw.get("comparativa_nubes") or [])
        ],
        "terminos_de_referencia_tdr": {
            "objeto_y_alcance": tdr_txt,
            "entregables_obligatorios": [],
            "slas_exigidos": "Disponibilidad objetivo 99.9% y atención crítica 24/7 según criticidad.",
            "perfil_equipo_y_criterios_aceptacion": "Arquitecto Principal, Especialista Cloud/Datos/IA, Seguridad y PM.",
        },
        "desglose_financiero_tres_rubros": {
            "rubro_1_licenciamiento_herramientas": resumen_rubros_consistente,
            "rubro_2_consumo_opex_cloud_y_tokens": f"Consumo mensual base: ${total_cons_m:,.2f} USD · Horizonte ({meses}m): ${total_cons_h:,.2f} USD · Blindado +15% ({meses}m): ${cons_blindado_h:,.2f} USD.",
            "rubro_3_implementacion_soporte_capex": f"Implementación/Consultoría inicial: ${total_impl:,.2f} USD · Soporte en horizonte ({meses}m): ${total_sop_h:,.2f} USD.",
            "preguntas_parametros_recalculo": [
                str(q) for q in (raw.get("preguntas_recalculo") or [])
            ],
        },
        "desglose_herramientas_y_soporte": desglose_herramientas,
        "diagrama_mermaid": _limpiar_mermaid(str(raw.get("diagrama_mermaid") or ""), "arquitectura"),
        "diagrama_flujo_mermaid": _limpiar_mermaid(str(raw.get("diagrama_flujo_mermaid") or ""), "flujo"),
        "arte_y_diagramas_specs": {
            "validacion_autocritica": "Diagramas tipo canvas/flujo generados sin ASCII y listos para visualización y exportación.",
            "prompt_maestro_infografia_ingles": str(raw.get("prompt_maestro_infografia_ingles") or ""),
            "regla_mejora_sugerida": "Ajustar etiquetas y parámetros al confirmar nube, modelos/stack y volúmenes.",
        },
        "total_implementacion_usd": round(total_impl, 2),
        "consumo_base_mensual_usd": round(total_cons_m, 2),
        "consumo_blindado_mensual_usd": cons_blindado_m,
        "total_consumo_horizonte_usd": round(total_cons_h, 2),
        "total_consumo_blindado_horizonte_usd": cons_blindado_h,
        "total_soporte_horizonte_usd": round(total_sop_h, 2),
        "tco_total_usd": tco_base,
        "tco_blindado_total_usd": tco_blindado,
        "notas_validacion_financiera": "Cálculo normalizado sobre horizonte solicitado; consumo blindado aplicado al +15%.",
    }


def generar_propuesta_ia(req: SolicitudConsultoria) -> dict[str, Any]:
    client = _get_genai_client()
    conexion_txt = (req.forma_conexion_identidad or req.metodo_conexion or "").strip() or "No especificada"
    soluciones_ciber_txt = (
        ", ".join(req.soluciones_ciberseguridad_evaluar)
        if req.soluciones_ciberseguridad_evaluar
        else "Según módulo y caso"
    )
    competencia_txt = ", ".join(req.marcas_competencia) if req.marcas_competencia else "Ninguna indicada"
    doc_txt = (req.documento_levantamiento_o_rfp or "").strip() or "No se adjuntó RFP/levantamiento."
    ml_p = req.parametros_mlops or ParametrosMLOpsInput()
    cs_p = req.parametros_ciberseguridad or ParametrosCiberseguridadInput()

    paso2_txt = (
        json.dumps(req.parametros_paso2, ensure_ascii=False)
        if req.parametros_paso2
        else "Sin parámetros adicionales de Paso 2."
    )

    modulos_stack_txt = "\n".join(
        f"- {m.modulo}: Modelos IA/ML='{m.modelos_ia_y_ml or 'Base/Recomendar'}' | Stack/MLOps='{m.lenguajes_frameworks_y_mlops or 'Base/Recomendar'}'"
        for m in (req.configuracion_por_modulo or [])
    ) or "Aplicar valores base o recomendar por módulo."

    agentes_txt = "\n".join(
        f"- {ag.nombre_arquetipo} | Disparador: {ag.disparador} | Conectores: {ag.sistemas_conectores} | Modelo IA/ML: {ag.modelo_ia_ml_agente or 'Base/Recomendar'} | Stack: {ag.stack_agente or 'Base/Recomendar'} | HITL: {ag.nivel_hitl} | Ejec./mes: {ag.ejecuciones_mes}"
        for ag in (req.agentes_ia or [])
    ) or "Sin agentes adicionales listados."

    prompt_usuario = f"""
    Cliente / Entidad: {req.cliente_nombre}
    Moneda / País: {req.pais_moneda}
    Tipo de Proyecto Guiado (Paso 1): {req.tipo_proyecto_guiado or "No especificado"}
    Parámetros Guiados (Paso 2): {paso2_txt}
    Módulo Principal: {req.modulo_principal}
    Módulos Adicionales: {", ".join(req.modulos_adicionales) if req.modulos_adicionales else "Ninguno"}
    Inyectar Ciberseguridad: {"Sí" if req.inyectar_ciberseguridad else "No"}
    Soluciones de Ciberseguridad a Evaluar / Implementar: {soluciones_ciber_txt}
    Marcas a Comparar / Competencia: {competencia_txt}
    Conexión e Identidad: {conexion_txt}
    Nivel Agéntico / ML: {req.nivel_agente_ia}
    Modelos IA Base: {req.modelos_ia_base or "No especificado"}
    Modelos ML Base: {req.modelos_ml_base or "No especificado"}
    Lenguajes y Frameworks Base: {req.lenguajes_frameworks_base or req.modelos_y_stack_preferidos or "No especificado"}
    Parametrización por Módulo:
    {modulos_stack_txt}
    ML y MLOps: casos='{ml_p.casos_uso_ml}', pipeline/drift='{ml_p.pipeline_mlops_y_drift}', frecuencia='{ml_p.frecuencia_entrenamiento_y_inferencia}', inferencias/mes={ml_p.volumen_inferencias_mes}
    Ciberseguridad y Pentesting: endpoints/servidores={cs_p.endpoints_y_servidores}, cargas cloud={cs_p.cargas_cloud_y_contenedores}, logs GB/día={cs_p.ingesta_logs_gb_dia}, retención días={cs_p.retencion_logs_dias}, pentesting='{cs_p.alcance_pentesting}', teams='{cs_p.equipos_ofensivos_defensivos}', frecuencia='{cs_p.frecuencia_pentesting_y_ejercicios}'
    Agentes IA:
    {agentes_txt}
    Fundación Cloud / Migración / Permisos: {req.fundacion_cloud_y_permisos or "No especificada"}
    Usuarios Estimados: {req.usuarios_estimados}
    Horizonte (Meses): {req.horizonte_meses}
    Levantamiento / RFP: {doc_txt}
    Caso del Cliente: {req.contexto_cliente}
    """

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT_COMPTECH,
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=PropuestaEjecutivaCompactaJSON,
    )

    ultimo_error = None
    for ronda in range(2):
        for modelo in FALLBACK_MODELS:
            for intento in range(2):
                try:
                    resp = client.models.generate_content(model=modelo, contents=prompt_usuario, config=config)
                    raw_text = getattr(resp, "text", None) if resp else None
                    if not raw_text:
                        raise ValueError("Respuesta vacía del modelo.")
                    parsed = json.loads(raw_text)
                    validado = PropuestaEjecutivaCompactaJSON.model_validate(parsed).model_dump()
                    return _expandir_y_recalcular(validado, req)
                except Exception as exc:
                    ultimo_error = exc
                    msg = str(exc)
                    if any(code in msg for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "504")):
                        time.sleep((0.7 + ronda * 0.6) * (intento + 1))
                        continue
                    break
    raise RuntimeError(
        f"Error generando propuesta con Gemini API (modelos probados: {', '.join(FALLBACK_MODELS)}): {ultimo_error}"
    )


class SugerenciaCampoTutorItem(BaseModel):
    campo_id: str = Field(description="ID del input/select/textarea en dashboard.html")
    valor_sugerido: str = Field(description="Valor o texto recomendado para dimensionar el campo")
    motivo: str = Field(description="Breve justificación técnica o de dimensionamiento")


class RespuestaTutorDimensionamiento(BaseModel):
    area_evaluada: str
    guia_dimensionamiento: str
    preguntas_clave_dimensionamiento: List[str] = Field(default_factory=list)
    sugerencias_campos: List[SugerenciaCampoTutorItem] = Field(default_factory=list)


SYSTEM_PROMPT_TUTOR = """
Eres un Tutor Técnico de Arquitectura Cloud, Datos, IA/ML y Ciberseguridad dentro de comptech-arquitecto-interactivo.
Tu trabajo es ayudar al usuario a dimensionar cada área de configuración de forma práctica, realista y sin inflar costos.

REGLAS:
- Si sugieres herramientas de infraestructura, nube, identidad, seguridad o gestión, usa ÚNICAMENTE el catálogo oficial:
  MSP360, Wasabi, CrowdStrike, Blackpoint Cyber, Google SecOps, Mandiant, Wiz, Fortinet (solo Cloud Marketplace), Palo Alto Networks (solo Cloud Marketplace), Google Cloud, AWS, Azure, GitLab, Datadog, Monday.com, Google Workspace, Microsoft 365 y soluciones de Telemetría (Agua, Energía, CCTV, Control de Acceso) + Agentes Autónomos.
- NO inventes herramientas no pedidas.
- Explica cómo dimensionar según usuarios, volumen de datos/logs, frecuencia, criticidad/HITL o estándares de pentesting/Red-Blue-Purple Team.
- Entrega sugerencias concretas mapeadas a los IDs de campos de dashboard.html cuando aplique.
"""


def asesorar_dimensionamiento_ia(area: str, borrador_actual: dict[str, Any]) -> dict[str, Any]:
    client = _get_genai_client()
    prompt = f"""
    Área a dimensionar: {area}
    Contexto y valores actuales del formulario:
    {json.dumps(borrador_actual or {}, ensure_ascii=False, indent=2)}
    """
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT_TUTOR,
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=RespuestaTutorDimensionamiento,
    )
    ultimo_error = None
    for ronda in range(2):
        for modelo in FALLBACK_MODELS:
            for intento in range(2):
                try:
                    resp = client.models.generate_content(model=modelo, contents=prompt, config=config)
                    raw_text = getattr(resp, "text", None) if resp else None
                    if not raw_text:
                        raise ValueError("Respuesta vacía del tutor.")
                    parsed = json.loads(raw_text)
                    return RespuestaTutorDimensionamiento.model_validate(parsed).model_dump()
                except Exception as exc:
                    ultimo_error = exc
                    msg = str(exc)
                    if any(code in msg for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "504")):
                        time.sleep((0.7 + ronda * 0.6) * (intento + 1))
                        continue
                    break
    raise RuntimeError(f"Error en tutor de dimensionamiento: {ultimo_error}")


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
