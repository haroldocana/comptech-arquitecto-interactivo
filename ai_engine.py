import base64
import json
import os
import re
import time
from typing import Any, List, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

TUTOR_MODEL = (os.getenv("TUTOR_MODEL") or "gemini-3.8-flash").strip()
PROPOSAL_MODEL = (os.getenv("PROPOSAL_MODEL") or os.getenv("GEMINI_MODEL") or "gemini-3.8-flash").strip()
IMAGE_GEN_MODEL = (os.getenv("IMAGE_GEN_MODEL") or "gemini-nano-banana-2.1").strip()

FALLBACK_PROPOSAL_MODELS = list(
    dict.fromkeys([
        PROPOSAL_MODEL,
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
        "gemini-3.5-flash-lite",
    ])
)

FALLBACK_TUTOR_MODELS = list(
    dict.fromkeys([
        TUTOR_MODEL,
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
    ])
)

CATALOGO_OFICIAL_PERMITIDO = [
    "Amazon Bedrock Agents",
    "Bedrock AgentCore",
    "Strands Agents SDK",
    "MCP",
    "Amazon Q Developer",
    "Kiro",
    "Vertex AI Agent Builder / Agent Engine",
    "Google ADK",
    "Genkit",
    "Extensions",
    "Gemini Code Assist",
    "Jules",
    "Azure AI Foundry Agent Service",
    "Copilot Studio",
    "Semantic Kernel",
    "M365 Agents SDK",
    "GitHub Copilot / Workspace",
    "LangGraph",
    "CrewAI",
    "AutoGen",
    "LlamaIndex",
    "LangChain",
    "PydanticAI",
    "Haystack",
    "Cursor",
    "Windsurf",
    "Cline",
    "Claude Code",
    "AWS EC2",
    "GCP Compute Engine",
    "Azure VMs",
    "AWS EKS",
    "ECS",
    "Fargate",
    "GCP GKE",
    "Cloud Run",
    "Azure AKS",
    "Container Apps",
    "AWS Lambda",
    "Cloud Run Functions",
    "Azure Functions",
    "AWS P5/G6",
    "Trainium",
    "Inferentia",
    "GCP Cloud TPU",
    "A3/A4",
    "Azure ND/NC",
    "Maia 100",
    "AWS Outposts",
    "Local Zones",
    "Wavelength",
    "GCP GDC",
    "Anthos",
    "Azure Arc",
    "Stack HCI",
    "Wasabi Hot Cloud Storage",
    "Wasabi Cloud NAS",
    "Google SecOps",
    "Blackpoint Cyber",
    "Darktrace",
    "Palo Alto Networks",
    "Check Point",
    "Fortinet FortiGate VM",
    "Cisco Catalyst 8000V",
    "F5 BIG-IP",
    "Cloudflare",
    "Zscaler",
    "Wiz",
    "CrowdStrike Falcon",
    "TrendAI Vision One",
    "Veeam Data Platform",
    "Rubrik",
    "Commvault",
    "Datadog",
    "Dynatrace",
    "New Relic",
    "Grafana Cloud",
    "Elastic Cloud",
    "Sumo Logic",
    "HashiCorp",
    "Red Hat OpenShift",
    "GitLab",
    "JFrog",
    "Snowflake",
    "Databricks",
    "Confluent",
    "MongoDB Atlas",
    "Informatica",
    "Collibra",
    "Google Cloud",
    "AWS",
    "Azure",
    "Google Workspace",
    "Microsoft 365",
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
    usuario_nombre: Optional[str] = ""
    usuario_cargo: Optional[str] = ""
    modalidad_proyecto: Optional[str] = "Greenfield (1.0x)"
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
    rol_operador: Optional[str] = "tenant_user"
    ml_state: dict[str, Any] = Field(default_factory=dict)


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
Eres Arquitecto Principal de Soluciones Cloud, Ciberseguridad e IA (nivel Consultor Tier-1) y Tutor Interactivo Guiado en comptech-arquitecto-interactivo.

ESTÁNDARES DE REFERENCIA OBLIGATORIOS:
- ISO/IEC 27001, ISO/IEC 27035 [CSIRT], ISO/IEC 20000, ISO/IEC 42001 [IA], NIST CSF y PTES (además de MITRE ATT&CK y regla 3-2-1-1-0 cuando aplique).

ENFOQUE SEGÚN CARGO DEL USUARIO Y MODALIDAD:
- Adapta el tono y énfasis al cargo del usuario (si es directivo/C-Level/Gerencia: TCO, riesgo, gobernanza y retorno; si es arquitecto/ingeniero/líder técnico: topología, latencia, playbooks, pipelines, horas e integración).
- Aplica factor de esfuerzo de servicios profesionales: Greenfield = 1.0x; Migración / Reemplazo = 1.35x, sobre tarifa referencial de Consultor Senior / Arquitecto de $110 - $150 USD/hora.

REFERENCIAS DE PRECIOS Y ESFUERZO (Estimación Referencial de Lista en USD):
- Consultor Senior / Arquitecto: $110 - $150 USD/hr (Greenfield 1.0x | Migración 1.35x).
- Google SecOps (SIEM/SOAR): ~$0.45 - $0.85 USD/GB/día (o modelo por usuario/año Enterprise); implementación 120 - 320 hrs.
- Blackpoint Cyber (MDR 24x7): ~$8 - $14 USD/endpoint o usuario/mes; implementación 16 - 40 hrs.
- Darktrace (NDR/Cloud/Email IA): desde ~$3,500 - $8,000+ USD/mes; implementación 40 - 80 hrs.
- Palo Alto VM-Series / Check Point CloudGuard: PAYG desde ~$0.80 - $2.50 USD/hr + ~40% amenazas; implementación 40 - 100 hrs/clúster HA.
- Wasabi Hot Cloud Storage: ~$6.99 USD/TB/mes ($0 egresos / $0 API calls); implementación 16 - 40 hrs.
- IA Generativa (Gemini Enterprise / Copilot / Claude / Bedrock / Vertex / Foundry): $20 - $30 USD/usuario/mes o ~$0.50 - $3.00 USD/1M tokens input / $1.50 - $15.00 USD output + base vectorial ~$150 - $600 USD/mes; implementación 80 - 200 hrs.
- Cómputo Cloud: VM general (4 vCPU, 16 GB RAM) ~$120 - $160 USD/mes; Clúster K8s (3 nodos) ~$450 - $650 USD/mes; GPU NVIDIA H100 ~$3.50 - $10.00+ USD/hr.
- Marketplace (Datadog ~$15-$31/host/mes; CrowdStrike ~$8-$18/endpoint/mes; Wiz desde ~$25,000/año; Veeam ~$10-$18/workload/mes).
- Pentesting / CSIRT: Pentest Web/API 40-80 hrs ($4,500-$9,500); Infraestructura hasta 50 IPs 40-60 hrs ($4,500-$7,500); Red Teaming MITRE ATT&CK 160-320+ hrs ($18,000-$40,000+); Retainer CSIRT 24/7 50-200 hrs/año (SLA < 1 hr crítico).

GOBIERNO DE ROLES SAAS:
- Si el operador es 'master_admin' (o 'super_admin'): máxima profundidad técnica y financiera, sin restricciones de cuotas ni bloqueos, con auditoría SaaS y calibración ML.
- Si el operador es 'tenant_user' (o 'admin_cliente'): enfocado en su organización, su caso y las cuotas/suscripción de su tenant.

REGLAS DE ALCANCE Y MERMAID:
- Si un parámetro dice "No aplica", deja la nota: "Nota de alcance: [Concepto] — No aplica para este proyecto."
- Si falta un dato técnico ("No sé" / "Sugerir"), asume el estándar de la industria como "Supuesto Técnico" y documéntalo.
- 'diagrama_mermaid' (conectividad y red, flowchart TD) y 'diagrama_flujo_mermaid' (flujo operativo, flowchart LR) deben ir sin ``` ni paréntesis dentro de etiquetas de nodos.
"""


def _get_genai_client() -> genai.Client:
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("Falta configurar GEMINI_API_KEY en el entorno.")
    return genai.Client(api_key=api_key)


def _sanear_etiqueta_mermaid(texto: str) -> str:
    limpio = re.sub(r'["\(\)\[\]\{\}]', " ", texto or "")
    return " ".join(limpio.split()).strip() or "Nodo"


def _limpiar_texto_latex_simple(texto: str) -> str:
    limpio = re.sub(r"\$+\s*\\rightarrow\s*\$+", " → ", texto or "")
    limpio = limpio.replace("\\rightarrow", "→")
    limpio = re.sub(r"\$([^$\n]{1,40})\$", r"\1", limpio)
    limpio = limpio.replace("~", " ")
    return " ".join(limpio.split()).strip()


def _limpiar_mermaid(raw_code: str, fallback_type: str = "arquitectura") -> str:
    txt = (raw_code or "").strip()
    if txt.startswith("```"):
        lines = [ln for ln in txt.splitlines() if not ln.strip().startswith("```")]
        txt = "\n".join(lines).strip()
    if not txt.startswith(("flowchart ", "graph ")):
        if fallback_type == "flujo":
            txt = (
                "flowchart LR\n"
                '  ING["Ingesta y Telemetria"]:::azul --> PROC["Procesamiento y Deteccion"]:::indigos\n'
                '  PROC --> VAL{"Validacion y Riesgo"}:::ambar\n'
                '  VAL -->|"Critico"| RESP["Alerta y Respuesta SOAR CSIRT"]:::coral\n'
                '  VAL -->|"Normal"| ML["Retroalimentacion ML"]:::verde'
            )
        else:
            txt = (
                "flowchart TD\n"
                '  EDGE["Perimetro WAF NGFW y Zero Trust"]:::ambar --> VPC["VPC VNet y Cargas Cloud"]:::azul\n'
                '  VPC --> IA["Agentes IA APIs y MCP"]:::indigos\n'
                '  IA --> STO["Almacenamiento y Respaldo"]:::verde'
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


def _resumir_herramientas_y_nube(req: SolicitudConsultoria) -> tuple[str, str]:
    nube = "Google Cloud"
    ctx_low = (req.contexto_cliente or "").lower()
    paso2_str = json.dumps(req.parametros_paso2 or {}, ensure_ascii=False).lower()
    if "aws" in ctx_low or "aws" in paso2_str:
        nube = "AWS"
    elif "azure" in ctx_low or "azure" in paso2_str:
        nube = "Azure"

    herramientas = []
    if req.soluciones_ciberseguridad_evaluar:
        herramientas.extend(req.soluciones_ciberseguridad_evaluar)
    if req.inyectar_ciberseguridad and not req.soluciones_ciberseguridad_evaluar:
        herramientas.extend(["Blackpoint Cyber", "Google SecOps", "Wiz", "Wasabi Hot Cloud Storage"])
    if nube not in [h.strip() for h in herramientas]:
        herramientas.append(nube)

    resumen_h = ", ".join(dict.fromkeys([h.strip() for h in herramientas if h.strip()]))
    return nube, resumen_h


def _construir_prompts_desde_informe(
    req: SolicitudConsultoria,
    titulo: str,
    resumen: str,
    arq_txt: str,
    ciber_txt: str,
) -> tuple[str, str]:
    nube, herramientas_txt = _resumir_herramientas_y_nube(req)
    modulo_limpio = _sanear_etiqueta_mermaid(req.modulo_principal or "Consultoría")
    base_resumen = _sanear_etiqueta_mermaid((resumen or arq_txt or titulo)[:220])
    base_ciber = _sanear_etiqueta_mermaid((ciber_txt or "")[:140])

    prompt_arq = (
        f"Diagrama de arquitectura técnica en la nube de alta resolución en español para Google Nano Banana, "
        f"estilo plano de ingeniería de soluciones limpio sobre fondo blanco y gris claro, "
        f"organizado en capas horizontales etiquetadas de arriba a abajo y un bloque lateral "
        f"derecho llamado 'Motor de Aprendizaje Continuo (ML Feedback Loop)'. "
        f"Proyecto: {modulo_limpio}. Nube: {nube}. Componentes: {herramientas_txt}. "
        f"Contexto: {base_resumen}. "
        f"{('Controles: ' + base_ciber + '. ') if base_ciber else ''}"
        f"Etiquetas cortas, claras y legibles en español, sin paréntesis largos."
    )

    prompt_flujo = (
        f"Diagrama completo de flujo operativo y conectividad de alta resolución en español para Google Nano Banana, "
        f"estilo consultoría ejecutiva limpia sobre fondo blanco con acentos azul corporativo "
        f"y verde azulado, iconos vectoriales modernos y flechas direccionales claras. "
        f"Muestra paso a paso ingesta, procesamiento, validación/controles y respuesta de {modulo_limpio} "
        f"con {herramientas_txt}, incluyendo un bloque lateral conectado llamado "
        f"'Motor de Aprendizaje Continuo (ML Feedback Loop)' con telemetría y recalibración."
    )
    return prompt_arq, prompt_flujo


def generar_imagen_nano_banana(prompt: str) -> bytes | None:
    client = _get_genai_client()
    modelos_img = list(dict.fromkeys([
        IMAGE_GEN_MODEL,
        "gemini-nano-banana-2.1",
        "gemini-3.1-flash-image",
        "gemini-2.5-flash-image",
    ]))
    for mod in modelos_img:
        try:
            resp = client.models.generate_content(
                model=mod,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                ),
            )
            candidates = getattr(resp, "candidates", None) or []
            for cand in candidates:
                content = getattr(cand, "content", None)
                parts = getattr(content, "parts", None) or []
                for part in parts:
                    inline = getattr(part, "inline_data", None)
                    data = getattr(inline, "data", None) if inline else None
                    if data:
                        if isinstance(data, bytes):
                            return data
                        if isinstance(data, str):
                            return base64.b64decode(data)
        except Exception as exc:
            print(f"[Nano Banana warning] modelo={mod} error={exc}")
            continue
    return None


def generar_activos_visuales_patch_v21(req: SolicitudConsultoria) -> dict[str, Any]:
    prompt_arq, prompt_flujo = _construir_prompts_desde_informe(
        req=req,
        titulo="",
        resumen=req.contexto_cliente or "",
        arq_txt="",
        ciber_txt="",
    )

    png_flujo = generar_imagen_nano_banana(prompt_flujo)
    png_arq = generar_imagen_nano_banana(prompt_arq)

    img_flujo_url = (
        f"data:image/png;base64,{base64.b64encode(png_flujo).decode('ascii')}"
        if png_flujo
        else ""
    )
    img_arquitectura_url = (
        f"data:image/png;base64,{base64.b64encode(png_arq).decode('ascii')}"
        if png_arq
        else ""
    )

    return {
        "img_flujo_url": img_flujo_url,
        "img_arquitectura_url": img_arquitectura_url,
        "png_flujo_bytes": png_flujo,
        "png_arquitectura_bytes": png_arq,
        "prompt_flujo_espanol": prompt_flujo,
        "prompt_arquitectura_espanol": prompt_arq,
    }


def _factor_modalidad(modalidad: Optional[str]) -> float:
    txt = (modalidad or "").lower()
    if "migr" in txt or "reemplaz" in txt or "1.35" in txt:
        return 1.35
    return 1.0


def _expandir_y_recalcular(raw: dict[str, Any], req: SolicitudConsultoria) -> dict[str, Any]:
    meses = max(1, int(req.horizonte_meses or 12))
    herramientas_raw = raw.get("herramientas_costos") or []
    factor_mod = _factor_modalidad(req.modalidad_proyecto)

    paso2 = req.parametros_paso2 or {}
    sin_consumo_gcp = any(
        "no aplica" in str(v).lower() and ("gcp" in str(k).lower() or "consumo" in str(v).lower())
        for k, v in paso2.items()
    ) or ("sin consumo de gcp" in (req.contexto_cliente or "").lower())

    sin_dr = any(
        "no aplica" in str(v).lower() and ("dr" in str(k).lower() or "sitio" in str(k).lower() or "recuperacion" in str(k).lower())
        for k, v in paso2.items()
    )

    desglose_herramientas = []
    total_impl = 0.0
    total_cons_m = 0.0
    total_sop_m = 0.0
    total_cons_h = 0.0
    total_sop_h = 0.0

    for h in herramientas_raw:
        if not isinstance(h, dict):
            continue
        nombre_h = _limpiar_texto_latex_simple(str(h.get("herramienta_o_servicio") or ""))
        modulo_h = _limpiar_texto_latex_simple(str(h.get("modulo_y_nube") or ""))
        impl_base = max(0.0, float(h.get("costo_implementacion_usd") or 0.0))
        impl = round(impl_base * factor_mod, 2)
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
            "dictamen_auditoria_herramienta": f"Factor modalidad {factor_mod}x · Estándares ISO 27001/27035/20000/42001, NIST CSF y PTES.",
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
    es_ciber = "ciberseguridad" in (req.modulo_principal or "").lower() or bool(req.soluciones_ciberseguridad_evaluar)

    titulo_limpio = _limpiar_texto_latex_simple(str(raw.get("titulo_propuesta") or f"Propuesta de Consultoría · {req.cliente_nombre}"))
    resumen_limpio = _limpiar_texto_latex_simple(str(raw.get("resumen_ejecutivo") or ""))
    arq_limpio = _limpiar_texto_latex_simple(str(raw.get("arquitectura_tecnica_detallada") or ""))
    ciber_limpio = _limpiar_texto_latex_simple(str(raw.get("esquema_ciberseguridad_aplicado") or ""))
    sistemas_txt = _limpiar_texto_latex_simple(str(raw.get("sistemas_agenticos_mlops_y_datos") or ""))
    mig_raw = _limpiar_texto_latex_simple(str(raw.get("migracion_y_continuidad_drp_resumen") or ""))
    mig_txt = (
        "Nota de alcance: Sitio Alterno / DR — No aplica para este proyecto."
        if sin_dr and not mig_raw
        else mig_raw
    )
    tdr_txt = _limpiar_texto_latex_simple(str(raw.get("terminos_de_referencia_resumen") or ""))
    fin3_txt = _limpiar_texto_latex_simple(str(raw.get("desglose_tres_rubros_resumen") or ""))

    if es_ciber:
        mlops_detalle = [
            {
                "componente_mlops": "Motor ML de Detección, UEBA y Feedback Loop",
                "parametro_entrada": f"Ingesta logs: {cs_p.ingesta_logs_gb_dia} GB/día · Retención: {cs_p.retencion_logs_dias}d",
                "dimensionamiento_y_flujo": "Analítica comportamental, correlación de eventos y ajuste continuo de reglas/umbrales según validación de analistas.",
                "consumo_y_esfuerzo_estimado": "Calibración continua y reducción progresiva de falsos positivos.",
            }
        ]
    elif es_no_code:
        mlops_detalle = [
            {
                "componente_mlops": "Flujo No-Code / RAG y Gobernanza Semántica",
                "parametro_entrada": f"Inferencias/mes: {ml_p.volumen_inferencias_mes}",
                "dimensionamiento_y_flujo": "Indexación documental y validación de respuestas sin entrenamiento de modelos base.",
                "consumo_y_esfuerzo_estimado": "Revisión mensual de grounding y calidad de respuestas.",
            }
        ]
    else:
        mlops_detalle = [
            {
                "componente_mlops": "Pipeline ML y Motor de Aprendizaje Continuo (ML Feedback Loop)",
                "parametro_entrada": f"Casos: {ml_p.casos_uso_ml} · Inferencias/mes: {ml_p.volumen_inferencias_mes}",
                "dimensionamiento_y_flujo": ml_p.pipeline_mlops_y_drift,
                "consumo_y_esfuerzo_estimado": ml_p.frecuencia_entrenamiento_y_inferencia,
            }
        ]

    ciber_detalle = [
        {
            "linea_ciberseguridad": "Ciberseguridad por Capas, Pentesting y Red/Blue/Purple Teams",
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

    filas_limpias = []
    for f in (raw.get("dimensionamiento_filas") or []):
        fd = f.model_dump() if hasattr(f, "model_dump") else f
        if isinstance(fd, dict):
            filas_limpias.append({
                "parametro_o_variable": _limpiar_texto_latex_simple(str(fd.get("parametro_o_variable") or "")),
                "valor_solicitado_o_base": _limpiar_texto_latex_simple(str(fd.get("valor_solicitado_o_base") or "")),
                "dimensionamiento_aplicado": _limpiar_texto_latex_simple(str(fd.get("dimensionamiento_aplicado") or "")),
                "supuesto_o_validacion": _limpiar_texto_latex_simple(str(fd.get("supuesto_o_validacion") or "")),
            })

    prompt_arq_auto, prompt_flujo_auto = _construir_prompts_desde_informe(
        req=req,
        titulo=titulo_limpio,
        resumen=resumen_limpio,
        arq_txt=arq_limpio,
        ciber_txt=ciber_limpio,
    )

    nota_gcp = "$0.00 / No aplica consumo GCP" if sin_consumo_gcp else f"${total_cons_h:,.2f} USD ({meses}m)"
    resumen_rubros_consistente = (
        f"{fin3_txt} | Rubro A (Consumo/Licenciamiento): {nota_gcp} · "
        f"Rubro B (Implementación): ${total_impl:,.2f} USD · "
        f"Rubro C (Soporte/Optimización {meses}m): ${total_sop_h:,.2f} USD -> "
        f"TCO Base ${tco_base:,.2f} USD / TCO Blindado +15% ${tco_blindado:,.2f} USD."
    ).strip(" |")

    ml_learning_payload = {
        "cliente_nombre": req.cliente_nombre,
        "usuario_nombre": req.usuario_nombre or "",
        "usuario_cargo": req.usuario_cargo or "",
        "modalidad_proyecto": req.modalidad_proyecto or f"Factor {factor_mod}x",
        "modulo_principal": req.modulo_principal,
        "usuarios_estimados": req.usuarios_estimados,
        "horizonte_meses": meses,
        "endpoints_y_servidores": cs_p.endpoints_y_servidores,
        "cargas_cloud_y_contenedores": cs_p.cargas_cloud_y_contenedores,
        "ingesta_logs_gb_dia": cs_p.ingesta_logs_gb_dia,
        "retencion_logs_dias": cs_p.retencion_logs_dias,
        "volumen_inferencias_mes": ml_p.volumen_inferencias_mes,
        "total_implementacion_usd": round(total_impl, 2),
        "consumo_base_mensual_usd": round(total_cons_m, 2),
        "total_soporte_horizonte_usd": round(total_sop_h, 2),
        "tco_total_usd": tco_base,
        "tco_blindado_total_usd": tco_blindado,
        "estandares": ["ISO/IEC 27001", "ISO/IEC 27035", "ISO/IEC 20000", "ISO/IEC 42001", "NIST CSF", "PTES"],
    }

    return {
        "horizonte_meses": meses,
        "rol_operador": req.rol_operador or "tenant_user",
        "usuario_nombre": req.usuario_nombre or "",
        "usuario_cargo": req.usuario_cargo or "",
        "modalidad_proyecto": req.modalidad_proyecto or f"Factor {factor_mod}x",
        "titulo_propuesta": titulo_limpio,
        "resumen_ejecutivo": resumen_limpio,
        "clasificacion_modulo_y_nivel_ia": _limpiar_texto_latex_simple(str(raw.get("clasificacion_modulo_y_nivel_ia") or req.nivel_agente_ia or "")),
        "tarifario_fase0_diagnostico": _limpiar_texto_latex_simple(str(raw.get("tarifario_fase0_diagnostico") or "")),
        "arquitectura_tecnica_detallada": arq_limpio,
        "esquema_ciberseguridad_aplicado": ciber_limpio,
        "proceso_explicativo_implementacion": _limpiar_texto_latex_simple(str(raw.get("proceso_explicativo_implementacion") or "")),
        "arquitectura_solucion_detallada": {
            "diseno_tecnico_alto_y_bajo_nivel": arq_limpio,
            "ciberseguridad_zero_trust_y_cumplimiento": ciber_limpio,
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
            "filas": filas_limpias,
            "mlops_detalle": mlops_detalle,
            "ciberseguridad_y_pentesting_detalle": ciber_detalle,
        },
        "tdr_y_comparativa_licitacion": [
            c.model_dump() if hasattr(c, "model_dump") else c for c in (raw.get("comparativa_nubes") or [])
        ],
        "terminos_de_referencia_tdr": {
            "objeto_y_alcance": tdr_txt,
            "entregables_obligatorios": [],
            "slas_exigidos": "Disponibilidad objetivo 99.9% y atención crítica 24/7 según ISO/IEC 20000 e ISO/IEC 27035.",
            "perfil_equipo_y_criterios_aceptacion": "Arquitecto Principal Senior ($110-$150/hr), Especialista Cloud/IA/ML, Seguridad/CSIRT y PM.",
        },
        "desglose_financiero_tres_rubros": {
            "rubro_1_licenciamiento_herramientas": resumen_rubros_consistente,
            "rubro_2_consumo_opex_cloud_y_tokens": f"Rubro A (Consumo/Licenciamiento): {nota_gcp} · Mensual base: ${total_cons_m:,.2f} USD · Blindado +15% ({meses}m): ${cons_blindado_h:,.2f} USD.",
            "rubro_3_implementacion_soporte_capex": f"Rubro B (Implementación): ${total_impl:,.2f} USD · Rubro C (Soporte y Optimización {meses}m): ${total_sop_h:,.2f} USD.",
            "preguntas_parametros_recalculo": [
                _limpiar_texto_latex_simple(str(q)) for q in (raw.get("preguntas_recalculo") or [])
            ],
        },
        "desglose_herramientas_y_soporte": desglose_herramientas,
        "diagrama_mermaid": _limpiar_mermaid(str(raw.get("diagrama_mermaid") or ""), "arquitectura"),
        "diagrama_flujo_mermaid": _limpiar_mermaid(str(raw.get("diagrama_flujo_mermaid") or ""), "flujo"),
        "activos_visuales_patch_v21": {
            "img_flujo_url": "",
            "img_arquitectura_url": "",
        },
        "bitacora_imagenes": [],
        "ml_learning_payload": ml_learning_payload,
        "arte_y_diagramas_specs": {
            "validacion_autocritica": "Prompts generados automáticamente desde el informe, listos para revisar y generar imagen con Google Nano Banana.",
            "prompt_maestro_infografia_ingles": str(raw.get("prompt_maestro_infografia_ingles") or ""),
            "prompt_arquitectura_espanol": prompt_arq_auto,
            "prompt_flujo_espanol": prompt_flujo_auto,
            "regla_mejora_sugerida": "Ajusta el texto del prompt o cualquier cifra si deseas recalibrar el modelo.",
        },
        "total_implementacion_usd": round(total_impl, 2),
        "consumo_base_mensual_usd": round(total_cons_m, 2),
        "consumo_blindado_mensual_usd": cons_blindado_m,
        "total_consumo_horizonte_usd": round(total_cons_h, 2),
        "total_consumo_blindado_horizonte_usd": cons_blindado_h,
        "total_soporte_horizonte_usd": round(total_sop_h, 2),
        "tco_total_usd": tco_base,
        "tco_blindado_total_usd": tco_blindado,
        "notas_validacion_financiera": f"Estimación referencial de lista en USD (factor modalidad {factor_mod}x; consumo blindado +15%).",
    }


def generar_propuesta_ia(req: SolicitudConsultoria, incluir_imagenes: bool = False) -> dict[str, Any]:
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
    Rol del Operador: {req.rol_operador or "tenant_user"}
    Preparado para: {req.usuario_nombre or "No especificado"} — Cargo: {req.usuario_cargo or "No especificado"}
    Modalidad del Proyecto: {req.modalidad_proyecto or "Greenfield (1.0x)"}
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
        for modelo in FALLBACK_PROPOSAL_MODELS:
            for intento in range(2):
                try:
                    resp = client.models.generate_content(model=modelo, contents=prompt_usuario, config=config)
                    raw_text = getattr(resp, "text", None) if resp else None
                    if not raw_text:
                        raise ValueError("Respuesta vacía del modelo.")
                    parsed = json.loads(raw_text)
                    validado = PropuestaEjecutivaCompactaJSON.model_validate(parsed).model_dump()
                    resultado = _expandir_y_recalcular(validado, req)

                    if incluir_imagenes:
                        visuales = generar_activos_visuales_patch_v21(req)
                        resultado["activos_visuales_patch_v21"] = {
                            "img_flujo_url": visuales["img_flujo_url"],
                            "img_arquitectura_url": visuales["img_arquitectura_url"],
                        }
                        resultado["_png_flujo_bytes"] = visuales["png_flujo_bytes"]
                        resultado["_png_arquitectura_bytes"] = visuales["png_arquitectura_bytes"]
                    return resultado
                except Exception as exc:
                    ultimo_error = exc
                    msg = str(exc)
                    if any(code in msg for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "504")):
                        time.sleep((0.7 + ronda * 0.6) * (intento + 1))
                        continue
                    break
    raise RuntimeError(
        f"Error generando propuesta con Gemini API (modelos probados: {', '.join(FALLBACK_PROPOSAL_MODELS)}): {ultimo_error}"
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
Eres un Tutor Técnico de Arquitectura Cloud, Ciberseguridad e IA (nivel Consultor Tier-1) dentro de comptech-arquitecto-interactivo.
Conduce en bloques breves (máximo 3 preguntas directas por turno), adapta el tono al cargo del usuario, respeta "No aplica" y asume el estándar de la industria como "Supuesto Técnico" cuando el usuario no tenga un dato exacto o indique "No sé / Sugerir".

REGLAS:
- Usa exclusivamente el catálogo oficial y los precios referenciales en USD (Consultor Senior $110-$150/hr; Greenfield 1.0x | Migración 1.35x).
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
        for modelo in FALLBACK_TUTOR_MODELS:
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
