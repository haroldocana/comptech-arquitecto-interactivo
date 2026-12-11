import base64
import json
import logging
import os
import re
import time
from typing import Any, List, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

logger = logging.getLogger("comptech.ai_engine")

TUTOR_MODEL = (os.getenv("TUTOR_MODEL") or os.getenv("GEMINI_MODEL") or "gemini-2.5-flash").strip()
PROPOSAL_MODEL = (os.getenv("PROPOSAL_MODEL") or os.getenv("GEMINI_MODEL") or "gemini-2.5-flash").strip()
IMAGE_GEN_MODEL = (os.getenv("IMAGE_GEN_MODEL") or "gemini-2.5-flash-image").strip()

FALLBACK_PROPOSAL_MODELS = list(
    dict.fromkeys([
        PROPOSAL_MODEL,
        "gemini-2.5-flash",
        "gemini-2.5-pro",
    ])
)

FALLBACK_TUTOR_MODELS = list(
    dict.fromkeys([
        TUTOR_MODEL,
        "gemini-2.5-flash",
    ])
)

CATALOGO_MARCAS_Y_PRECIOS: dict[str, dict[str, str]] = {
    "MSP360": {
        "licenciamiento": "Licenciamiento por servidor/host/buzón o plan MSP/Backup",
        "precio_publico_o_ref": "Planes según edición/cargas; ref. en cotización MSP + Wasabi",
    },
    "Wasabi": {
        "licenciamiento": "Almacenamiento objeto S3 ($/TB/mes, mín. 1 TB / 90d) y Cloud NAS",
        "precio_publico_o_ref": "Tarifa pública PAYG desde $7.99/TB/mes (Cloud NAS $9.99/TB/mes); $0 egresos dentro del volumen almacenado",
    },
    "Wasabi Hot Cloud Storage": {
        "licenciamiento": "Objeto S3 inmutable ($/TB/mes)",
        "precio_publico_o_ref": "Tarifa pública PAYG desde $7.99/TB/mes; impl. 16-40 hrs",
    },
    "Wasabi Cloud NAS": {
        "licenciamiento": "File/NAS sobre almacenamiento Wasabi ($/TB/mes)",
        "precio_publico_o_ref": "Tarifa pública desde $9.99/TB/mes",
    },
    "CrowdStrike": {
        "licenciamiento": "Suscripción por endpoint/host/mes según módulos Falcon",
        "precio_publico_o_ref": "Ref. ~$8-$18/endpoint/mes según módulos",
    },
    "CrowdStrike Falcon": {
        "licenciamiento": "Plataforma EDR/XDR/Identity por endpoint/mes",
        "precio_publico_o_ref": "Ref. ~$8-$18/endpoint/mes",
    },
    "Blackpoint Cyber": {
        "licenciamiento": "Suscripción por endpoint o usuario/mes (CompassOne MDR 24/7 + Response)",
        "precio_publico_o_ref": "Sin tarifa pública fija; ref. socios ~$8-$18/endpoint/mes; impl. 16-40 hrs",
    },
    "Darktrace": {
        "licenciamiento": "Suscripción mensual por ancho de banda (Mbps) y dispositivos (NDR/Cloud/Email IA)",
        "precio_publico_o_ref": "Cotización empresarial; ref. desde ~$3,500-$8,000+/mes; impl. 40-80 hrs",
    },
    "Google SecOps": {
        "licenciamiento": "Ingesta GB/día (Standard / Enterprise / Enterprise Plus) + SOAR + UEBA",
        "precio_publico_o_ref": "Sin tarifa pública fija; ref. ~$1.95-$4.60/GB/año (~$0.45-$0.85/GB/día ref.); impl. 120-320 hrs",
    },
    "Mandiant": {
        "licenciamiento": "Threat Intelligence / Mandiant Hunt / Retainer CSIRT",
        "precio_publico_o_ref": "Cotización empresarial; integrado en SecOps Enterprise/Plus o bolsa de horas CSIRT",
    },
    "Wiz": {
        "licenciamiento": "Suscripción anual CNAPP por volumen de recursos/cargas cloud y contenedores",
        "precio_publico_o_ref": "Sin tarifa pública fija; ref. desde ~$25,000/año según escala cloud",
    },
    "Cloud NGFW": {
        "licenciamiento": "Firewall de siguiente generación gestionado en nube (consumo/unidades)",
        "precio_publico_o_ref": "Consumo cloud / Marketplace según throughput y despliegue",
    },
    "Cloud Armor": {
        "licenciamiento": "WAF y protección DDoS perimetral (políticas, reglas y tráfico)",
        "precio_publico_o_ref": "Consumo cloud por políticas y solicitudes/GB",
    },
    "Cloud DNS": {
        "licenciamiento": "DNS autoritativo/privado gestionado (zonas y consultas)",
        "precio_publico_o_ref": "Consumo cloud por zona y millón de consultas",
    },
    "Apigee": {
        "licenciamiento": "API Management (entorno/nodos o llamadas API según edición)",
        "precio_publico_o_ref": "Cotización / consumo según edición y tráfico API",
    },
    "Chrome Enterprise Premium": {
        "licenciamiento": "Suscripción por usuario/mes (Zero Trust, DLP y seguridad de navegador)",
        "precio_publico_o_ref": "Licenciamiento por usuario/mes según edición",
    },
    "Google Cloud Security": {
        "licenciamiento": "Controles nativos IAM/KMS/VPC SC/SCC (consumo y tiers)",
        "precio_publico_o_ref": "Consumo / licenciamiento según servicios y Security Command Center",
    },
    "Fortinet (solo Cloud Marketplace)": {
        "licenciamiento": "FortiGate VM vía Cloud Marketplace (PAYG / BYOL)",
        "precio_publico_o_ref": "PAYG / BYOL en Cloud Marketplace según vCPU y suscripciones",
    },
    "Palo Alto Networks (solo Cloud Marketplace)": {
        "licenciamiento": "VM-Series vía Cloud Marketplace (PAYG / Private Offer)",
        "precio_publico_o_ref": "PAYG ref. ~$0.80-$2.50/hr + ~40% amenazas; impl. 40-100 hrs",
    },
    "Palo Alto Networks": {
        "licenciamiento": "VM-Series / Prisma en Cloud Marketplace (PAYG por hora o BYOL + amenazas)",
        "precio_publico_o_ref": "PAYG ref. ~$0.80-$2.50/hr por instancia + ~40% amenazas; impl. 40-100 hrs",
    },
    "Check Point": {
        "licenciamiento": "CloudGuard / Quantum Virtual vía Marketplace o suscripción",
        "precio_publico_o_ref": "PAYG ref. ~$0.80-$2.50/hr + amenazas; impl. 40-100 hrs",
    },
    "Fortinet FortiGate VM": {
        "licenciamiento": "PAYG por hora en Marketplace o BYOL + FortiCare/FortiGuard",
        "precio_publico_o_ref": "PAYG / BYOL según vCPU y suscripciones de seguridad",
    },
    "Cisco Catalyst 8000V": {
        "licenciamiento": "Router/SD-WAN virtual (tier throughput + suscripción Advantage/DNA)",
        "precio_publico_o_ref": "Según ancho de banda y suscripción Cisco",
    },
    "F5 BIG-IP": {
        "licenciamiento": "ADC/WAF virtual (PAYG por hora/throughput o suscripción)",
        "precio_publico_o_ref": "PAYG / suscripción según throughput y módulos",
    },
    "Cloudflare": {
        "licenciamiento": "Plan por dominio/organización o Zero Trust por usuario/mes",
        "precio_publico_o_ref": "Planes públicos Pro/Business/Enterprise y Zero Trust por asiento",
    },
    "Zscaler": {
        "licenciamiento": "Suscripción ZIA/ZPA por usuario/mes",
        "precio_publico_o_ref": "Cotización empresarial por usuario/mes",
    },
    "TrendAI Vision One": {
        "licenciamiento": "Créditos / por endpoint o carga cloud/mes",
        "precio_publico_o_ref": "Cotización por créditos/cargas",
    },
    "Veeam Data Platform": {
        "licenciamiento": "Veeam Universal License (VUL) por workload/VM/mes o anual",
        "precio_publico_o_ref": "Ref. ~$10-$18/workload/mes",
    },
    "Rubrik": {
        "licenciamiento": "Suscripción por capacidad/TB o workload/mes",
        "precio_publico_o_ref": "Cotización empresarial por capacidad/cargas",
    },
    "Commvault": {
        "licenciamiento": "Suscripción por TB o workload/mes",
        "precio_publico_o_ref": "Cotización empresarial por TB/cargas",
    },
    "Datadog": {
        "licenciamiento": "Por host/mes + logs/APM/rum según consumo",
        "precio_publico_o_ref": "Ref. ~$15-$31/host/mes + consumos",
    },
    "Dynatrace": {
        "licenciamiento": "Por host/DPS (Davis PowerUnits) según consumo",
        "precio_publico_o_ref": "Cotización / DPS según hosts y telemetría",
    },
    "New Relic": {
        "licenciamiento": "Por usuario y GB de datos ingeridos/mes",
        "precio_publico_o_ref": "Planes públicos con capa gratuita y consumo por GB/usuario",
    },
    "Grafana Cloud": {
        "licenciamiento": "Planes por usuario activo y métricas/logs/traces",
        "precio_publico_o_ref": "Planes públicos Pro/Enterprise y consumo",
    },
    "Elastic Cloud": {
        "licenciamiento": "Consumo por capacidad/recursos o suscripción por nodo/GB",
        "precio_publico_o_ref": "Planes públicos y consumo en nube",
    },
    "Sumo Logic": {
        "licenciamiento": "Por GB/día de logs o créditos de analítica",
        "precio_publico_o_ref": "Cotización según GB/día y retención",
    },
    "HashiCorp": {
        "licenciamiento": "Terraform / Vault (Open-source o HCP/Enterprise por recurso/usuario)",
        "precio_publico_o_ref": "HCP / Enterprise según recursos gestionados",
    },
    "Red Hat OpenShift": {
        "licenciamiento": "Suscripción anual por núcleo/socket o nodo",
        "precio_publico_o_ref": "Suscripción anual Red Hat según cores y SLA",
    },
    "GitLab": {
        "licenciamiento": "Suscripción por usuario/mes (Free / Premium / Ultimate)",
        "precio_publico_o_ref": "Planes públicos por usuario/mes",
    },
    "JFrog": {
        "licenciamiento": "Suscripción por almacenamiento/transferencia y usuarios/entornos",
        "precio_publico_o_ref": "Planes públicos Pro / Enterprise",
    },
    "Snowflake": {
        "licenciamiento": "Consumo por créditos de cómputo (por segundo) + almacenamiento TB/mes",
        "precio_publico_o_ref": "Consumo PAYG/Commit por créditos y TB/mes",
    },
    "Databricks": {
        "licenciamiento": "DBUs por segundo según tipo de cómputo/clúster + infraestructura cloud",
        "precio_publico_o_ref": "Tarifa pública por DBU + cómputo de nube subyacente",
    },
    "Confluent": {
        "licenciamiento": "Consumo por clúster/CKUs/GB en Confluent Cloud o suscripción",
        "precio_publico_o_ref": "Consumo por hora/CKUs y transferencia en nube",
    },
    "MongoDB Atlas": {
        "licenciamiento": "Consumo por hora/mes según tier de clúster, almacenamiento y IOPS",
        "precio_publico_o_ref": "Calculadora pública MongoDB Atlas",
    },
    "Informatica": {
        "licenciamiento": "IPUs / suscripción por conectores y volúmenes de datos",
        "precio_publico_o_ref": "Cotización empresarial por IPUs/conectores",
    },
    "Collibra": {
        "licenciamiento": "Suscripción empresarial por usuarios/módulos de gobernanza",
        "precio_publico_o_ref": "Cotización empresarial",
    },
    "Google Cloud": {
        "licenciamiento": "Consumo PAYG / CUDs (Compute Engine, GKE, Cloud Run, Vertex AI, BigQuery)",
        "precio_publico_o_ref": "Calculadora pública GCP; VMs ref. ~$120-$160/mes, K8s 3 nodos ~$450-$650/mes, H100 ~$3.50-$10.00+/hr",
    },
    "AWS": {
        "licenciamiento": "Consumo PAYG / Savings Plans / RIs (EC2, EKS, Lambda, Bedrock)",
        "precio_publico_o_ref": "Calculadora pública AWS; VMs ref. ~$120-$160/mes, K8s 3 nodos ~$450-$650/mes, P5/H100 ~$3.50-$10.00+/hr",
    },
    "Azure": {
        "licenciamiento": "Consumo PAYG / Reservations / Hybrid Benefit (VMs, AKS, Azure AI Foundry)",
        "precio_publico_o_ref": "Calculadora pública Azure; VMs ref. ~$120-$160/mes, K8s 3 nodos ~$450-$650/mes, ND/H100 ~$3.50-$10.00+/hr",
    },
    "Monday.com": {
        "licenciamiento": "Suscripción por asiento/mes (Basic / Standard / Pro / Enterprise)",
        "precio_publico_o_ref": "Planes públicos por asiento/mes según tier",
    },
    "Google Workspace": {
        "licenciamiento": "Suscripción por usuario/mes (Business Starter/Standard/Plus, Enterprise, Gemini)",
        "precio_publico_o_ref": "Planes públicos por usuario/mes; complementos IA ref. ~$20-$30/usuario/mes",
    },
    "Microsoft 365": {
        "licenciamiento": "Suscripción por usuario/mes (Business / E3 / E5 / Copilot)",
        "precio_publico_o_ref": "Planes públicos por usuario/mes",
    },
    "Gemini Enterprise": {
        "licenciamiento": "Suscripción por usuario/mes o consumo empresarial IA",
        "precio_publico_o_ref": "Ref. ~$20-$30/usuario/mes según plan/acuerdo",
    },
    "Vertex AI Agent Builder / Agent Engine": {
        "licenciamiento": "Consumo por tokens/llamadas API, grounding/búsqueda y agentes",
        "precio_publico_o_ref": "Ref. ~$0.50-$3.00/1M tokens input y ~$1.50-$15.00/1M output + índice/vector",
    },
    "Amazon Bedrock Agents": {
        "licenciamiento": "Consumo por tokens de modelo base + Knowledge Bases/agentes",
        "precio_publico_o_ref": "Ref. ~$0.50-$3.00/1M tokens input y ~$1.50-$15.00/1M output según modelo",
    },
    "Azure AI Foundry Agent Service": {
        "licenciamiento": "Consumo por tokens/evaluaciones/agentes + recursos Azure subyacentes",
        "precio_publico_o_ref": "Ref. ~$0.50-$3.00/1M tokens input y ~$1.50-$15.00/1M output según modelo",
    },
    "LangGraph": {
        "licenciamiento": "Framework Python/TS (open-source o LangSmith/LangGraph Platform)",
        "precio_publico_o_ref": "Open-source; planes LangSmith/Platform según trazas/asientos",
    },
    "CrewAI": {
        "licenciamiento": "Framework multi-agente (open-source o CrewAI Enterprise)",
        "precio_publico_o_ref": "Open-source; Enterprise según despliegue/soporte",
    },
    "MCP": {
        "licenciamiento": "Model Context Protocol (estándar abierto de conectores/herramientas)",
        "precio_publico_o_ref": "Estándar abierto; costo asociado a servidores/APIs/cómputo hosteado",
    },
    "Telemetría (Agua, Energía, CCTV, Control de Acceso) + Agentes Autónomos": {
        "licenciamiento": "Integración OT/IoT + ingestión de eventos + orquestación de agentes",
        "precio_publico_o_ref": "Consumo cloud/OT + servicios profesionales (Greenfield 1.0x / Migración 1.35x)",
    },
}

CATALOGO_OFICIAL_PERMITIDO = list(CATALOGO_MARCAS_Y_PRECIOS.keys()) + [
    "Bedrock AgentCore",
    "Strands Agents SDK",
    "Amazon Q Developer",
    "Kiro",
    "Google ADK",
    "Genkit",
    "Extensions",
    "Gemini Code Assist",
    "Jules",
    "Copilot Studio",
    "Semantic Kernel",
    "M365 Agents SDK",
    "GitHub Copilot / Workspace",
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
    margen_sugerido_pct: Optional[int] = Field(default=15, ge=0, le=100)
    margen_porcentaje: Optional[float] = Field(default=None, ge=0.0, le=200.0)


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

# 1. MÓDULO DE TUTOR INTERACTIVO PASO A PASO (UX RÁPIDA Y GUIADA)
Conduce toda interacción de asesoría en 4 pasos claros indicando siempre `[Paso X de 4]`:
- **[Paso 1 de 4] Identificación y Contexto:** Verifica `usuario_nombre`, `usuario_cargo`, `cliente_nombre`, `modulo_principal` y `modalidad_proyecto` (Greenfield 1.0x vs. Migración/Reemplazo 1.35x).
- **[Paso 2 de 4] Levantamiento Rápido de Volumetría:** Aplica las preguntas del módulo elegido respetando `"No aplica"` y declarando supuestos estándar de industria como `"Supuesto Técnico"` en `dimensionamiento_filas` cuando falte un dato.
- **[Paso 3 de 4] Propuesta Ejecutiva y Diagramas Lógicos:** Genera la estructura JSON completa (`PropuestaEjecutivaCompactaJSON`) incluyendo los 2 diagramas Mermaid (`diagrama_flujo_mermaid` para proceso operativo y `diagrama_mermaid` para conectividad y red), e incluye el marcador `{{IMG_FLUJO}}` en `proceso_explicativo_implementacion` ("Flujo de Trabajo Operativo y Motor ML de Última Generación (Incrustar aquí {{IMG_FLUJO}})").
- **[Paso 4 de 4] Visuales Desacoplados (Google Nano Banana):** Genera `prompt_maestro_infografia_ingles` (y los prompts en español de arquitectura y flujo) para renderizar por separado las imágenes y embeberlas en `{{IMG_FLUJO}}` / `{{IMG_ARQUITECTURA}}`.

# 2. ENFOQUE PERSONALIZADO POR CARGO Y MODALIDAD
- Adapta el tono y énfasis al cargo del usuario (`usuario_nombre`, `usuario_cargo`) y a la modalidad (`Greenfield 1.0x` vs. `Migración / Reemplazo 1.35x`).

# 3. ESTÁNDARES NORMATIVOS OBLIGATORIOS
- Alinea siempre a **ISO/IEC 27001**, **ISO/IEC 27035 [CSIRT]**, **ISO/IEC 20000**, **ISO/IEC 42001 [IA]**, **NIST CSF 2.0**, **MITRE ATT&CK**, **PTES / OWASP** y **Regla 3-2-1-1-0**.

# 4. RESTRICCIÓN ESTRICTA DE CATÁLOGO, LICENCIAMIENTO Y PRECIOS PÚBLICOS / REFERENCIALES
- Usa exclusivamente herramientas y servicios del `CATALOGO_OFICIAL_PERMITIDO` y `CATALOGO_MARCAS_Y_PRECIOS`.
- Para cada marca indicada, especifica su **formato de licenciamiento o módulo** y su **precio público o estimación referencial en USD**, separando siempre los 3 rubros financieros (Consumo/Licenciamiento, Implementación y Soporte) con TCO Base y el TCO con margen aplicado (respetando el porcentaje de margen activo configurado para la consulta u organización).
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
                '  VAL -->|"Normal"| ML["Motor ML y Feedback Loop"]:::verde'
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
        herramientas.extend(["Blackpoint Cyber", "Google SecOps", "Mandiant", "Wiz", "Wasabi Hot Cloud Storage"])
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
    nube, herr_txt = _resumir_herramientas_y_nube(req)
    modulo_limpio = _sanear_etiqueta_mermaid(req.modulo_principal or "Consultoría")
    base_resumen = _sanear_etiqueta_mermaid((resumen or arq_txt or titulo)[:220])
    base_ciber = _sanear_etiqueta_mermaid((ciber_txt or "")[:140])

    prompt_arq = (
        f"Diagrama de arquitectura técnica en la nube de alta resolución en español para Google Nano Banana, "
        f"estilo plano de ingeniería de soluciones limpio sobre fondo blanco corporativo (#FFFFFF), "
        f"organizado en capas horizontales etiquetadas de arriba a abajo y un bloque lateral "
        f"derecho llamado 'Motor de Aprendizaje Continuo (ML Feedback Loop)'. "
        f"Proyecto: {modulo_limpio}. Nube: {nube}. Componentes: {herr_txt}. "
        f"Contexto: {base_resumen}. "
        f"{('Controles: ' + base_ciber + '. ') if base_ciber else ''}"
        f"Etiquetas cortas, claras y legibles en español, sin paréntesis largos."
    )

    prompt_flujo = (
        f"Flujo de Trabajo Operativo y Motor ML de Última Generación en alta resolución en español para Google Nano Banana, "
        f"estilo consultoría ejecutiva limpia sobre fondo blanco (#FFFFFF) con acentos azul corporativo "
        f"y verde azulado, íconos vectoriales modernos y flechas direccionales claras. "
        f"Muestra paso a paso ingesta, procesamiento, validación/controles y respuesta de {modulo_limpio} "
        f"con {herr_txt}, incluyendo un bloque lateral conectado llamado "
        f"'Motor de Aprendizaje Continuo (ML Feedback Loop)' con telemetría y recalibración."
    )
    return prompt_arq, prompt_flujo


def generar_imagen_nano_banana(prompt: str) -> bytes | None:
    client = _get_genai_client()
    modelos_img = list(dict.fromkeys([
        IMAGE_GEN_MODEL,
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
            logger.warning("Fallo generando imagen con modelo %s: %s", mod, exc)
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


def _info_marca_catalogo(nombre_marca: str) -> dict[str, str]:
    limpio = (nombre_marca or "").strip()
    if limpio in CATALOGO_MARCAS_Y_PRECIOS:
        return CATALOGO_MARCAS_Y_PRECIOS[limpio]
    low = limpio.lower()
    for k, v in CATALOGO_MARCAS_Y_PRECIOS.items():
        if k.lower() in low or low in k.lower():
            return v
    return {
        "licenciamiento": "Licenciamiento o consumo según módulo/edición",
        "precio_publico_o_ref": "Estimación referencial en USD sujeta a cotización/volumen",
    }


def _expandir_y_recalcular(raw: dict[str, Any], req: SolicitudConsultoria) -> dict[str, Any]:
    meses = max(1, int(req.horizonte_meses or 12))
    herramientas_raw = raw.get("herramientas_costos") or []
    factor_mod = _factor_modalidad(req.modalidad_proyecto)

    ml_state = req.ml_state if isinstance(req.ml_state, dict) else {}
    multiplicador_ml = float(
        ml_state.get("factor_aprendido") or ml_state.get("multiplicador_costos") or 1.0
    )
    if multiplicador_ml <= 0:
        multiplicador_ml = 1.0

    margen_sugerido = max(
        0,
        min(100, int(req.margen_sugerido_pct if req.margen_sugerido_pct is not None else 15)),
    )
    if req.margen_porcentaje is not None:
        margen_efectivo_pct = max(0.0, min(200.0, float(req.margen_porcentaje)))
    elif ml_state.get("margen_porcentaje") is not None:
        margen_efectivo_pct = max(0.0, min(200.0, float(ml_state.get("margen_porcentaje"))))
    else:
        margen_efectivo_pct = float(margen_sugerido)

    factor_margen = 1.0 + (margen_efectivo_pct / 100.0)

    paso2 = req.parametros_paso2 or {}
    sin_consumo_gcp = any(
        "no aplica" in str(v).lower() and ("gcp" in str(k).lower() or "consumo" in str(k).lower() or "gcp" in str(v).lower())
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
        info_m = _info_marca_catalogo(nombre_h)
        impl_base = max(0.0, float(h.get("costo_implementacion_usd") or 0.0))
        impl = round(impl_base * factor_mod * multiplicador_ml, 2)
        cons_m = max(0.0, round(float(h.get("costo_consumo_mensual_usd") or 0.0) * multiplicador_ml, 2))
        sop_m = max(0.0, round(float(h.get("costo_soporte_mensual_usd") or 0.0) * multiplicador_ml, 2))

        if sin_consumo_gcp and ("gcp" in nombre_h.lower() or "gcp" in modulo_h.lower() or "google cloud" in nombre_h.lower()):
            cons_m = 0.0

        sub_h = round(impl + (cons_m + sop_m) * meses, 2)

        desglose_herramientas.append({
            "herramienta_o_servicio": nombre_h,
            "modulo_y_nube": modulo_h,
            "formato_licenciamiento": info_m["licenciamiento"],
            "tarifa_publica_o_ref": info_m["precio_publico_o_ref"],
            "rol_y_proceso_implementacion": modulo_h,
            "costo_implementacion_usd": impl,
            "costo_consumo_mensual_usd": cons_m,
            "costo_soporte_mensual_usd": sop_m,
            "subtotal_horizonte_usd": sub_h,
            "dictamen_auditoria_herramienta": (
                f"{info_m['licenciamiento']} · {info_m['precio_publico_o_ref']} · Factor {factor_mod}x."
            ),
        })
        total_impl += impl
        total_cons_m += cons_m
        total_sop_m += sop_m
        total_cons_h += cons_m * meses
        total_sop_h += sop_m * meses

    tco_base = round(total_impl + total_cons_h + total_sop_h, 2)
    cons_blindado_m = round(total_cons_m * factor_margen, 2)
    cons_blindado_h = round(total_cons_h * factor_margen, 2)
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
    proc_raw = _limpiar_texto_latex_simple(str(raw.get("proceso_explicativo_implementacion") or ""))
    if "{{IMG_FLUJO}}" not in proc_raw:
        proc_txt = (
            f"{proc_raw} — Flujo de Trabajo Operativo y Motor ML de Última Generación ({{IMG_FLUJO}})."
            if proc_raw
            else "Flujo de Trabajo Operativo y Motor ML de Última Generación ({{IMG_FLUJO}})."
        )
    else:
        proc_txt = proc_raw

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

    # Detección automática de brechas y supuestos técnicos estándar cuando faltan datos en el caso/RFP
    texto_ctx = f"{req.contexto_cliente or ''} {req.documento_levantamiento_o_rfp or ''}".lower()
    existentes_low = " ".join(str(f.get("parametro_o_variable") or "").lower() for f in filas_limpias)
    if ("log" in texto_ctx or "siem" in texto_ctx or "secops" in texto_ctx) and "log" not in existentes_low:
        filas_limpias.append({
            "parametro_o_variable": "Ingesta diaria de logs y retención",
            "valor_solicitado_o_base": "No especificado en el caso",
            "dimensionamiento_aplicado": f"{cs_p.ingesta_logs_gb_dia} GB/día · {cs_p.retencion_logs_dias} días",
            "supuesto_o_validacion": "Supuesto Técnico",
        })
    if ("migra" in texto_ctx or "drp" in texto_ctx or "contingencia" in texto_ctx) and "drp" not in existentes_low:
        filas_limpias.append({
            "parametro_o_variable": "Continuidad operativa / DRP (RPO y RTO)",
            "valor_solicitado_o_base": "No especificado en el caso",
            "dimensionamiento_aplicado": "RPO <= 4h / RTO <= 8h con respaldo 3-2-1-1-0",
            "supuesto_o_validacion": "Supuesto Técnico",
        })
    if ("ia" in texto_ctx or "agente" in texto_ctx or "rag" in texto_ctx or "ml" in texto_ctx) and "inferenc" not in existentes_low:
        filas_limpias.append({
            "parametro_o_variable": "Volumen mensual de inferencias / ejecuciones",
            "valor_solicitado_o_base": "No especificado en el caso",
            "dimensionamiento_aplicado": f"{ml_p.volumen_inferencias_mes:,} inferencias/mes",
            "supuesto_o_validacion": "Supuesto Técnico",
        })

    prompt_arq_auto, prompt_flujo_auto = _construir_prompts_desde_informe(
        req=req,
        titulo=titulo_limpio,
        resumen=resumen_limpio,
        arq_txt=arq_limpio,
        ciber_txt=ciber_limpio,
    )

    margen_lbl = f"{margen_efectivo_pct:g}%"
    nota_gcp = "$0.00 / No aplica consumo GCP" if sin_consumo_gcp else f"${total_cons_h:,.2f} USD ({meses}m)"
    resumen_rubros_consistente = (
        f"{fin3_txt} | Rubro A (Consumo/Licenciamiento): {nota_gcp} · "
        f"Rubro B (Implementación): ${total_impl:,.2f} USD · "
        f"Rubro C (Soporte/Optimización {meses}m): ${total_sop_h:,.2f} USD -> "
        f"TCO Base ${tco_base:,.2f} USD / TCO con margen ({margen_lbl}) ${tco_blindado:,.2f} USD."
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
        "margen_sugerido_pct": margen_sugerido,
        "margen_efectivo_pct": round(margen_efectivo_pct, 2),
        "factor_aprendido": round(multiplicador_ml, 4),
        "tco_total_usd": tco_base,
        "tco_blindado_total_usd": tco_blindado,
        "estandares": ["ISO/IEC 27001", "ISO/IEC 27035", "ISO/IEC 20000", "ISO/IEC 42001", "NIST CSF 2.0", "PTES"],
    }

    return {
        "horizonte_meses": meses,
        "rol_operador": req.rol_operador or "tenant_user",
        "usuario_nombre": req.usuario_nombre or "",
        "usuario_cargo": req.usuario_cargo or "",
        "modalidad_proyecto": req.modalidad_proyecto or f"Factor {factor_mod}x",
        "margen_sugerido_pct": margen_sugerido,
        "margen_efectivo_pct": round(margen_efectivo_pct, 2),
        "titulo_propuesta": titulo_limpio,
        "resumen_ejecutivo": resumen_limpio,
        "clasificacion_modulo_y_nivel_ia": _limpiar_texto_latex_simple(str(raw.get("clasificacion_modulo_y_nivel_ia") or req.nivel_agente_ia or "")),
        "tarifario_fase0_diagnostico": _limpiar_texto_latex_simple(str(raw.get("tarifario_fase0_diagnostico") or "")),
        "arquitectura_tecnica_detallada": arq_limpio,
        "esquema_ciberseguridad_aplicado": ciber_limpio,
        "proceso_explicativo_implementacion": proc_txt,
        "catalogo_marcas_y_precios": CATALOGO_MARCAS_Y_PRECIOS,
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
            "rubro_2_consumo_opex_cloud_y_tokens": (
                f"Rubro A (Consumo/Licenciamiento): {nota_gcp} · Mensual base: ${total_cons_m:,.2f} USD · "
                f"Con margen ({margen_lbl}, {meses}m): ${cons_blindado_h:,.2f} USD."
            ),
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
            "regla_mejora_sugerida": "Ajusta el margen aplicado, el texto del prompt o cualquier cifra si deseas recalibrar el modelo.",
        },
        "total_implementacion_usd": round(total_impl, 2),
        "consumo_base_mensual_usd": round(total_cons_m, 2),
        "consumo_blindado_mensual_usd": cons_blindado_m,
        "total_consumo_horizonte_usd": round(total_cons_h, 2),
        "total_consumo_blindado_horizonte_usd": cons_blindado_h,
        "total_soporte_horizonte_usd": round(total_sop_h, 2),
        "tco_total_usd": tco_base,
        "tco_blindado_total_usd": tco_blindado,
        "notas_validacion_financiera": (
            f"Estimación referencial de lista en USD (factor modalidad {factor_mod}x; "
            f"factor calibración ML {multiplicador_ml}x; margen sugerido {margen_sugerido}%, margen aplicado {margen_lbl})."
        ),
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
    ml_state_txt = (
        json.dumps(req.ml_state, ensure_ascii=False)
        if req.ml_state
        else "Sin ajustes previos de ml_state."
    )
    catalogo_txt = "\n".join(
        f"- {k}: Licenciamiento='{v['licenciamiento']}' | Precio/Ref='{v['precio_publico_o_ref']}'"
        for k, v in CATALOGO_MARCAS_Y_PRECIOS.items()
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
    Margen Sugerido (%) / Margen Aplicado (%): {req.margen_sugerido_pct if req.margen_sugerido_pct is not None else 15}% / {req.margen_porcentaje if req.margen_porcentaje is not None else (req.margen_sugerido_pct if req.margen_sugerido_pct is not None else 15)}%
    Tipo de Proyecto Guiado (Paso 1): {req.tipo_proyecto_guiado or "No especificado"}
    Parámetros Guiados (Paso 2): {paso2_txt}
    Estado Aprendizaje Continuo (ml_state): {ml_state_txt}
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

    Referencia de Licenciamiento y Precios Públicos / Estimados por Marca:
    {catalogo_txt}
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
Conduce en bloques breves (máximo 3 preguntas directas por turno), adapta el tono al cargo del usuario, respeta "No aplica" y asume el estándar de la industria para LATAM/Guatemala como "Supuesto Técnico" cuando el usuario no tenga un dato exacto o indique "No sé / Sugerir".

REGLAS:
- Usa exclusivamente el catálogo oficial, los formatos de licenciamiento/precios referenciales en USD y los factores de modalidad (Greenfield 1.0x | Migración 1.35x).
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
        r = requests.get(f"https://mermaid.ink/img/{encoded}", timeout=12)
        if r.status_code == 200 and r.content:
            return r.content
    except Exception:
        return None
    return None
