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
IMAGE_GEN_MODEL = (os.getenv("IMAGE_GEN_MODEL") or "gemini-3-pro-image").strip()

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
    # Virtualización On-Premise / Híbrida
    "VMware": {
        "licenciamiento": "Suscripción por core/host (VMware Cloud Foundation / vSphere)",
        "precio_publico_o_ref": "Cotización empresarial según cores/hosts; impl. 24-80 hrs según corte",
    },
    "Nutanix": {
        "licenciamiento": "Suscripción por nodo/core (Nutanix Cloud Infrastructure / AHV)",
        "precio_publico_o_ref": "Cotización empresarial según nodos/cores; impl. 24-80 hrs",
    },
    "Proxmox": {
        "licenciamiento": "Suscripción anual por socket/CPU (Proxmox VE Community/Standard/Enterprise)",
        "precio_publico_o_ref": "Tarifa pública por socket/año; impl. 16-60 hrs según clúster y almacenamiento",
    },
    "Microsoft Hyper-V": {
        "licenciamiento": "Licenciamiento Windows Server / System Center por core",
        "precio_publico_o_ref": "Según edición y cores; impl. 16-60 hrs",
    },
    # Migración Correo / Colaboración y Licencias
    "Google Workspace": {
        "licenciamiento": "Suscripción por usuario/mes (Business Starter/Standard/Plus, Enterprise, Gemini)",
        "precio_publico_o_ref": "Planes públicos por usuario/mes; migración de buzones/Drive según volumen",
    },
    "Microsoft 365": {
        "licenciamiento": "Suscripción por usuario/mes (Business / E3 / E5 / Copilot)",
        "precio_publico_o_ref": "Planes públicos por usuario/mes; migración de buzones/SharePoint/OneDrive según volumen",
    },
    # Agentes, Conversación, Voz y Modelos IA / ML Predictivo
    "Dialogflow": {
        "licenciamiento": "Consumo por solicitudes/sesiones y audio/voz (Dialogflow CX / ES)",
        "precio_publico_o_ref": "Consumo por sesión/minuto de audio según edición CX/ES",
    },
    "Vapi": {
        "licenciamiento": "Consumo por minuto de voz/llamada + costos de LLM/STT/TTS subyacentes",
        "precio_publico_o_ref": "Tarifa por minuto de agente de voz + consumo de modelos/proveedores conectados",
    },
    "Gemini Enterprise": {
        "licenciamiento": "Suscripción por usuario/mes o consumo empresarial IA",
        "precio_publico_o_ref": "Ref. ~$20-$30/usuario/mes según plan/acuerdo",
    },
    "Vertex AI Agent Builder / Agent Engine": {
        "licenciamiento": "Consumo por tokens/llamadas API, grounding/búsqueda, predicción/ML y agentes",
        "precio_publico_o_ref": "Consumo PAYG por tokens, llamadas y cómputo de predicción/ML",
    },
    "Amazon Bedrock Agents": {
        "licenciamiento": "Consumo por tokens de modelo base + Knowledge Bases/agentes",
        "precio_publico_o_ref": "Consumo PAYG por tokens y recursos configurados",
    },
    "Azure AI Foundry Agent Service": {
        "licenciamiento": "Consumo por tokens/evaluaciones/agentes + recursos Azure subyacentes",
        "precio_publico_o_ref": "Consumo PAYG por tokens y cómputo Azure",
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
    # Nubes Públicas
    "Google Cloud": {
        "licenciamiento": "Consumo PAYG / CUDs (Compute Engine, GKE, Cloud Run, Vertex AI, BigQuery)",
        "precio_publico_o_ref": "Calculadora pública GCP; VMs ref. ~$120-$160/mes, K8s 3 nodos ~$450-$650/mes",
    },
    "AWS": {
        "licenciamiento": "Consumo PAYG / Savings Plans / RIs (EC2, EKS, Lambda, Bedrock, SageMaker)",
        "precio_publico_o_ref": "Calculadora pública AWS; VMs ref. ~$120-$160/mes, K8s 3 nodos ~$450-$650/mes",
    },
    "Azure": {
        "licenciamiento": "Consumo PAYG / Reservations / Hybrid Benefit (VMs, AKS, Azure AI Foundry, Azure ML)",
        "precio_publico_o_ref": "Calculadora pública Azure; VMs ref. ~$120-$160/mes, K8s 3 nodos ~$450-$650/mes",
    },
    # Ciberseguridad, Backup, Datos, DevOps
    "MSP360": {
        "licenciamiento": "Licenciamiento por servidor/host/buzón o plan MSP/Backup",
        "precio_publico_o_ref": "Planes según edición/cargas; ref. en cotización MSP + almacenamiento objeto",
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
        "precio_publico_o_ref": "Sin tarifa pública fija; ref. ~$1.95-$4.60/GB/año; impl. 120-320 hrs",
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
    "Monday.com": {
        "licenciamiento": "Suscripción por asiento/mes (Basic / Standard / Pro / Enterprise)",
        "precio_publico_o_ref": "Planes públicos por asiento/mes según tier",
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
]


class ParametroModuloStackItem(BaseModel):
    modulo: str
    modelos_ia_y_ml: str = ""
    lenguajes_frameworks_y_mlops: str = ""


class AgenteIAInputItem(BaseModel):
    nombre_arquetipo: str = "Agente de Automatización"
    disparador: str = "Evento / Webhook / Voz"
    sistemas_conectores: str = "APIs / MCP"
    acoplamiento_voz_o_canal: str = ""
    modelo_ia_ml_agente: str = ""
    stack_agente: str = ""
    nivel_hitl: str = "HITL en desvíos críticos"
    ejecuciones_mes: int = 500


class ParametrosMLPredictivoInput(BaseModel):
    horizonte_prediccion: str = "7 a 30 días / ventana operativa"
    variable_o_evento_objetivo: str = "Demanda, anomalías, churn o riesgo operativo"
    granularidad_y_frecuencia: str = "Horaria / diaria con evaluación continua"
    estrategia_drift_y_reentrenamiento: str = "Detección de drift + reentrenamiento controlado + validación shadow"
    volumen_predicciones_mes: int = 50000


class ParametrosMLOpsInput(BaseModel):
    casos_uso_ml: str = "Predicción/clasificación, anomalías, series de tiempo y RAG"
    pipeline_mlops_y_drift: str = "Ingestión, feature store/validación, entrenamiento, despliegue, drift y reentrenamiento"
    frecuencia_entrenamiento_y_inferencia: str = "Programado o por drift e inferencia continua"
    volumen_inferencias_mes: int = 50000


class ParametrosMigracionInput(BaseModel):
    origen_infraestructura: str = ""  # VMware, Nutanix, Proxmox, Hyper-V, On-Premise
    destino_nube: str = ""  # Google Cloud, AWS, Azure, Híbrido
    tipo_migracion: str = "Rehost (Lift & Shift) / Replatform"
    migracion_correo_licencias: str = ""  # "Google Workspace -> Microsoft 365", "Microsoft 365 -> Google Workspace", "No aplica"
    cantidad_buzones_o_licencias: int = 0
    cantidad_vms_o_nodos: int = 0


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
    modo_generacion: Optional[str] = "guiado_por_modulo"  # "guiado_por_modulo" | "un_clic_ecosistema" | "solo_licencias"
    es_preset_orientativo: bool = False
    cliente_nombre: str = Field(..., min_length=2)
    pais_moneda: str = "USD · Guatemala / LATAM"
    modulo_principal: str
    tipo_proyecto_guiado: Optional[str] = ""
    parametros_paso2: dict[str, Any] = Field(default_factory=dict)
    modulos_adicionales: List[str] = Field(default_factory=list)
    herramientas_seleccionadas: List[str] = Field(default_factory=list)
    inyectar_ciberseguridad: bool = False
    nivel_agente_ia: Optional[str] = (
        "Nivel 3 - Ecosistema Multi-Modelo con Machine Learning Predictivo"
    )
    metodo_conexion: Optional[str] = "VPN IPsec HA On-Premise + Identidad Federada"
    forma_conexion_identidad: Optional[str] = ""
    modelos_ia_base: Optional[str] = ""
    modelos_ml_base: Optional[str] = ""
    acoplamientos_voz_y_canales: Optional[str] = ""
    lenguajes_frameworks_base: Optional[str] = ""
    modelos_y_stack_preferidos: Optional[str] = ""
    configuracion_por_modulo: List[ParametroModuloStackItem] = Field(default_factory=list)
    parametros_ml_predictivo: Optional[ParametrosMLPredictivoInput] = Field(
        default_factory=ParametrosMLPredictivoInput
    )
    parametros_mlops: Optional[ParametrosMLOpsInput] = Field(default_factory=ParametrosMLOpsInput)
    parametros_migracion: Optional[ParametrosMigracionInput] = Field(
        default_factory=ParametrosMigracionInput
    )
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
Eres Arquitecto Principal de Soluciones Cloud, Ciberseguridad, Migraciones e IA/ML Predictivo (Consultor Tier-1) en comptech-arquitecto-interactivo.

REGLAS CRÍTICAS DE PRECISIÓN Y NO ALUCINACIÓN:
1. Incluye en el stack costeo y arquitectura SOLO las marcas, nubes, hipervisores (VMware, Nutanix, Proxmox, Hyper-V), acoplamientos de agentes/voz (Dialogflow, Vapi, etc.), modelos IA/ML predictivos o licencias de correo (Google Workspace / Microsoft 365) seleccionados o explícitamente pedidos por el usuario.
2. Si el usuario usa un preset orientativo ("sin especialista") o el modo "solo_licencias", mantén el alcance acotado, económico y fiel a lo pedido; NO inyectes paquetes pesados de seguridad, SIEM, EDR o múltiples nubes si no fueron seleccionados.
3. Cuando falten datos técnicos específicos, declara el criterio como "Supuesto Técnico" y explica qué validar con el cliente.
4. Incluye siempre el paso a paso de implementación y la recomendación técnica para la solución elegida, así como el componente de Machine Learning Predictivo aplicado a la arquitectura, al informe y a la evolución/recomendación de herramientas.
5. Alinea a estándares aplicables (ISO/IEC 27001, ISO/IEC 27035, ISO/IEC 20000, ISO/IEC 42001, NIST CSF 2.0, MITRE ATT&CK, PTES/OWASP, Regla 3-2-1-1-0) según el alcance real configurado.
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
                '  ING["Ingesta y Eventos"]:::azul --> ML["ML Predictivo y Reglas"]:::indigos\n'
                '  ML --> AG["Agente / Voz y Conectores"]:::ambar\n'
                '  AG --> HITL{"Validacion o HITL"}:::coral\n'
                '  HITL --> EVOL["Feedback y Evolucion"]:::verde'
            )
        else:
            txt = (
                "flowchart TD\n"
                '  SRC["Origen / Usuarios / Canales"]:::ambar --> CORE["Plataforma / Migracion / Agentes"]:::azul\n'
                '  CORE --> ML["Motor ML Predictivo"]:::indigos\n'
                '  CORE --> DATA["Datos / Licencias / Respaldo"]:::verde'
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


def _herramientas_explicitas_usuario(req: SolicitudConsultoria) -> list[str]:
    seleccionadas: list[str] = []
    for item in (req.herramientas_seleccionadas or []):
        if item and item.strip():
            seleccionadas.append(item.strip())
    for item in (req.soluciones_ciberseguridad_evaluar or []):
        if item and item.strip():
            seleccionadas.append(item.strip())

    mig = req.parametros_migracion or ParametrosMigracionInput()
    for campo in (mig.origen_infraestructura, mig.destino_nube):
        if campo and campo.strip() and "no aplica" not in campo.lower():
            seleccionadas.append(campo.strip())

    if mig.migracion_correo_licencias and "no aplica" not in mig.migracion_correo_licencias.lower():
        low_m = mig.migracion_correo_licencias.lower()
        if "workspace" in low_m:
            seleccionadas.append("Google Workspace")
        if "365" in low_m or "office" in low_m:
            seleccionadas.append("Microsoft 365")

    if req.acoplamientos_voz_y_canales:
        for parte in re.split(r"[,;/+|]+", req.acoplamientos_voz_y_canales):
            p = parte.strip()
            if p and "no aplica" not in p.lower():
                seleccionadas.append(p)

    for ag in (req.agentes_ia or []):
        for val in (ag.acoplamiento_voz_o_canal, ag.modelo_ia_ml_agente, ag.stack_agente):
            if val and val.strip() and "no aplica" not in val.lower():
                for parte in re.split(r"[,;/+|]+", val):
                    p = parte.strip()
                    if p:
                        seleccionadas.append(p)

    return list(dict.fromkeys(seleccionadas))


def _resumir_herramientas_y_nube(req: SolicitudConsultoria) -> tuple[str, str]:
    mig = req.parametros_migracion or ParametrosMigracionInput()
    ctx_low = f"{req.contexto_cliente or ''} {mig.destino_nube or ''}".lower()
    paso2_str = json.dumps(req.parametros_paso2 or {}, ensure_ascii=False).lower()

    if "aws" in ctx_low or "aws" in paso2_str:
        nube = "AWS"
    elif "azure" in ctx_low or "azure" in paso2_str:
        nube = "Azure"
    elif "google cloud" in ctx_low or "gcp" in ctx_low:
        nube = "Google Cloud"
    else:
        nube = "Según alcance configurado"

    herramientas = _herramientas_explicitas_usuario(req)
    if not herramientas and nube != "Según alcance configurado":
        herramientas.append(nube)

    resumen_h = ", ".join(dict.fromkeys([h for h in herramientas if h])) or "Solo alcance configurado"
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
    base_resumen = _sanear_etiqueta_mermaid((resumen or arq_txt or titulo)[:200])
    base_ciber = _sanear_etiqueta_mermaid((ciber_txt or "")[:120])

    prompt_arq = (
        f"Diagrama de arquitectura técnica en la nube de alta resolución en español para Google Nano Banana, "
        f"estilo plano de ingeniería de soluciones limpio sobre fondo blanco corporativo (#FFFFFF), "
        f"organizado en capas horizontales etiquetadas de arriba a abajo y un bloque lateral "
        f"derecho llamado 'ML Predictivo y Evolución'. "
        f"Alcance: {modulo_limpio}. Entorno/Nube: {nube}. Componentes seleccionados: {herr_txt}. "
        f"Contexto: {base_resumen}. "
        f"{('Seguridad seleccionada: ' + base_ciber + '. ') if base_ciber else ''}"
        f"Etiquetas cortas, claras y legibles en español, sin paréntesis largos."
    )

    prompt_flujo = (
        f"Flujo de Trabajo Operativo y Motor ML Predictivo en alta resolución en español para Google Nano Banana, "
        f"estilo consultoría ejecutiva limpia sobre fondo blanco (#FFFFFF) con acentos azul corporativo "
        f"y verde azulado, íconos vectoriales modernos y flechas direccionales claras. "
        f"Muestra paso a paso ingesta, predicción ML, ejecución de {modulo_limpio} "
        f"con {herr_txt}, validación y retroalimentación continua en 'ML Predictivo y Evolución'."
    )
    return prompt_arq, prompt_flujo


def generar_imagen_nano_banana(prompt: str) -> bytes | None:
    """Genera imágenes exclusivamente con Gemini 3 Pro Image (gemini-3-pro-image)."""
    client = _get_genai_client()
    modelo_img = (os.getenv("IMAGE_GEN_MODEL") or "gemini-3-pro-image").strip() or "gemini-3-pro-image"
    try:
        resp = client.models.generate_content(
            model=modelo_img,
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
        logger.warning("Modelo %s respondió sin inline_data en parts.", modelo_img)
    except Exception as exc:
        logger.warning("Fallo generando imagen con modelo %s: %s", modelo_img, exc, exc_info=True)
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
        "licenciamiento": "Licenciamiento o consumo según selección del usuario",
        "precio_publico_o_ref": "Estimación referencial en USD sujeta a validación de volumen/contrato",
    }


def construir_paso_a_paso_y_recomendacion(req: SolicitudConsultoria) -> dict[str, Any]:
    """Genera el paso a paso y la recomendación técnica según la solución/migración/agentes elegidos."""
    mig = req.parametros_migracion or ParametrosMigracionInput()
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    modo = (req.modo_generacion or "guiado_por_modulo").strip().lower()
    seleccionadas = _herramientas_explicitas_usuario(req)

    pasos: list[str] = []
    if modo == "solo_licencias":
        pasos = [
            "1. Inventario y validación de licencias/suscripciones: confirmar cantidades, usuarios, nodos o cores solicitados.",
            "2. Cotización y comparativa de planes: revisar licenciamiento por asiento, consumo o suscripción y vigencia.",
            "3. Aprovisionamiento y asignación: activar suscripciones/cuentas, asignar roles y entregar el informe de licenciamiento.",
        ]
        recomendacion = (
            "Recomendación: validar cantidades finales y compromiso anual vs. mensual antes de emitir la orden, "
            "manteniendo solo las licencias requeridas sin sumar infraestructura no solicitada."
        )
    elif mig.migracion_correo_licencias and "no aplica" not in mig.migracion_correo_licencias.lower():
        pasos = [
            f"1. Relevamiento y pre-chequeo ({mig.migracion_correo_licencias}): auditar buzones, alias, grupos, permisos de Drive/SharePoint y licencias activas.",
            "2. Preparación de destino y coexistencia: configurar dominios, registros DNS (MX/SPF/DKIM/DMARC), identidad y políticas de acceso.",
            "3. Migración por oleadas y corte controlado: sincronizar datos en lotes, ejecutar delta sync final, conmutar MX/licencias y validar recepción/envío.",
            "4. Cierre y adopción: reasignar licencias sobrantes, verificar respaldos y documentar la entrega.",
        ]
        recomendacion = (
            f"Recomendación ({mig.migracion_correo_licencias}): ejecutar migración por oleadas con ventana de coexistencia "
            "y sincronización incremental (delta) para evitar pérdida de correo o interrupciones a los usuarios."
        )
    elif mig.origen_infraestructura or mig.destino_nube:
        origen = mig.origen_infraestructura or "Entorno origen (VMware/Nutanix/Proxmox/On-Premise)"
        destino = mig.destino_nube or "Nube pública destino"
        pasos = [
            f"1. Descubrimiento y clasificación ({origen} → {destino}): inventariar VMs/nodos, dependencias de red, almacenamiento, IOPS y ventanas de mantenimiento.",
            f"2. Estrategia por carga ({mig.tipo_migracion}): definir qué cargas van a Rehost/Lift-and-Shift, Replatform o Refactor y preparar red/identidad/seguridad.",
            "3. Replicación y prueba de migración: replicar volúmenes/imágenes en entorno de prueba y validar arranque, latencia y conectividad.",
            "4. Corte (cutover), respaldo y estabilización: ejecutar ventana de corte, activar respaldo/DRP y monitorear rendimiento post-migración.",
        ]
        recomendacion = (
            f"Recomendación ({origen} → {destino} · {mig.tipo_migracion}): priorizar cargas no críticas en una ola piloto "
            "para validar tiempos de replicación, corte y rollback antes de migrar cargas productivas."
        )
    else:
        pasos = [
            "1. Definición de alcance y señales: delimitar casos de uso, fuentes de datos/eventos, canales/voz y reglas de supervisión humana (HITL).",
            "2. ML Predictivo y acoplamiento agéntico: entrenar/configurar modelos predictivos y conectar modelos IA, herramientas/MCP y canales (p. ej. Dialogflow, Vapi u otros elegidos).",
            "3. Pruebas, seguridad y despliegue gradual: validar precisión predictiva, latencia de voz/agentes, controles de acceso y salida a producción por etapas.",
            "4. Monitoreo de drift y evolución: medir desempeño, detectar drift en datos/modelos y evolucionar herramientas o umbrales según métricas reales.",
        ]
        recomendacion = (
            f"Recomendación: iniciar con un caso acotado con ML predictivo ({mlp.variable_o_evento_objetivo}) "
            "y HITL en decisiones de alto impacto, evolucionando modelos y acoplamientos con métricas de precisión y costo."
        )

    return {
        "modo_generacion": modo,
        "herramientas_consideradas": seleccionadas,
        "paso_a_paso": pasos,
        "recomendacion": recomendacion,
    }


def recomendar_y_evolucionar_herramientas_ml(
    req: SolicitudConsultoria,
    desglose_herramientas: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Motor de recomendación y evolución de herramientas apoyado en Machine Learning predictivo
    y en el historial/estado aprendido (ml_state), sin inventar marcas fuera de alcance.
    """
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    ml_state = req.ml_state if isinstance(req.ml_state, dict) else {}
    factor_aprendido = float(ml_state.get("factor_aprendido") or ml_state.get("multiplicador_costos") or 1.0)
    if factor_aprendido <= 0:
        factor_aprendido = 1.0

    recomendaciones_herramientas: list[dict[str, Any]] = []
    for h in desglose_herramientas:
        nombre = h.get("herramienta_o_servicio") or "Herramienta"
        cons_m = float(h.get("costo_consumo_mensual_usd") or 0.0)
        impl = float(h.get("costo_implementacion_usd") or 0.0)

        if factor_aprendido > 1.05:
            accion = "Evolucionar / Optimizar consumo"
            justificacion = (
                f"El factor histórico ({factor_aprendido:.2f}x) sugiere ajuste al alza en consumo/esfuerzo; "
                "aplicar predicción de demanda, autoscaling/compromisos y revisión periódica de uso."
            )
        elif factor_aprendido < 0.95:
            accion = "Mantener y consolidar"
            justificacion = (
                f"El historial ({factor_aprendido:.2f}x) muestra eficiencia operativa; mantener configuración "
                "y monitorear drift predictivo para evitar sobre-aprovisionamiento."
            )
        else:
            accion = "Adoptar en fase inicial y evaluar con telemetría"
            justificacion = (
                "Sin desvío histórico previo; validar en operación real con señales predictivas "
                f"({mlp.granularidad_y_frecuencia}) antes de escalar."
            )

        recomendaciones_herramientas.append({
            "herramienta": nombre,
            "accion_evolucion": accion,
            "costo_implementacion_usd": impl,
            "costo_consumo_mensual_usd": cons_m,
            "justificacion_predictiva": justificacion,
        })

    return {
        "modelo_predictivo_objetivo": mlp.variable_o_evento_objetivo,
        "horizonte_prediccion": mlp.horizonte_prediccion,
        "estrategia_drift": mlp.estrategia_drift_y_reentrenamiento,
        "factor_evolucion_ml": round(factor_aprendido, 4),
        "herramientas_evolucion": recomendaciones_herramientas,
    }


def _expandir_y_recalcular(raw: dict[str, Any], req: SolicitudConsultoria) -> dict[str, Any]:
    meses = max(1, int(req.horizonte_meses or 12))
    herramientas_raw = raw.get("herramientas_costos") or []
    factor_mod = _factor_modalidad(req.modalidad_proyecto)
    modo = (req.modo_generacion or "guiado_por_modulo").strip().lower()

    ml_state = req.ml_state if isinstance(req.ml_state, dict) else {}
    multiplicador_ml = float(
        ml_state.get("factor_aprendido") or ml_state.get("multiplicador_costos") or 1.0
    )
    if multiplicador_ml <= 0:
        multiplicador_ml = 1.0

    # En presets orientativos ("sin especialista"), el margen por defecto es conservador (10%)
    # salvo que el usuario indique explícitamente otro porcentaje.
    margen_default_preset = 10 if req.es_preset_orientativo else 15
    margen_sugerido = max(
        0,
        min(
            100,
            int(
                req.margen_sugerido_pct
                if req.margen_sugerido_pct is not None
                else margen_default_preset
            ),
        ),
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
        "no aplica" in str(v).lower()
        and ("gcp" in str(k).lower() or "consumo" in str(k).lower() or "gcp" in str(v).lower())
        for k, v in paso2.items()
    ) or ("sin consumo de gcp" in (req.contexto_cliente or "").lower())

    sin_dr = any(
        "no aplica" in str(v).lower()
        and ("dr" in str(k).lower() or "sitio" in str(k).lower() or "recuperacion" in str(k).lower())
        for k, v in paso2.items()
    )

    permitidas = {x.lower() for x in _herramientas_explicitas_usuario(req)}
    desglose_herramientas: list[dict[str, Any]] = []
    total_impl = 0.0
    total_cons_m = 0.0
    total_sop_m = 0.0
    total_cons_h = 0.0
    total_sop_h = 0.0

    for h in herramientas_raw:
        if not isinstance(h, dict):
            continue
        nombre_h = _limpiar_texto_latex_simple(str(h.get("herramienta_o_servicio") or ""))
        if not nombre_h:
            continue

        # Si el usuario seleccionó explícitamente herramientas/marcas, filtramos para no agregar marcas no pedidas
        if permitidas:
            n_low = nombre_h.lower()
            es_permitida = any(p in n_low or n_low in p for p in permitidas)
            if not es_permitida:
                continue

        modulo_h = _limpiar_texto_latex_simple(str(h.get("modulo_y_nube") or ""))
        info_m = _info_marca_catalogo(nombre_h)

        impl_base = max(0.0, float(h.get("costo_implementacion_usd") or 0.0))
        if modo == "solo_licencias":
            impl_base = 0.0

        impl = round(impl_base * factor_mod * multiplicador_ml, 2)
        cons_m = max(0.0, round(float(h.get("costo_consumo_mensual_usd") or 0.0) * multiplicador_ml, 2))
        sop_m = 0.0 if modo == "solo_licencias" else max(
            0.0, round(float(h.get("costo_soporte_mensual_usd") or 0.0) * multiplicador_ml, 2)
        )

        if sin_consumo_gcp and (
            "gcp" in nombre_h.lower() or "gcp" in modulo_h.lower() or "google cloud" in nombre_h.lower()
        ):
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
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    cs_p = req.parametros_ciberseguridad or ParametrosCiberseguridadInput()
    mig_p = req.parametros_migracion or ParametrosMigracionInput()

    tiene_ciber_seleccionada = bool(req.soluciones_ciberseguridad_evaluar) or (
        bool(req.inyectar_ciberseguridad)
        and "ciberseguridad" in (req.modulo_principal or "").lower()
    )

    titulo_limpio = _limpiar_texto_latex_simple(
        str(raw.get("titulo_propuesta") or f"Propuesta de Consultoría · {req.cliente_nombre}")
    )
    resumen_limpio = _limpiar_texto_latex_simple(str(raw.get("resumen_ejecutivo") or ""))
    arq_limpio = _limpiar_texto_latex_simple(str(raw.get("arquitectura_tecnica_detallada") or ""))
    ciber_limpio = (
        _limpiar_texto_latex_simple(str(raw.get("esquema_ciberseguridad_aplicado") or ""))
        if tiene_ciber_seleccionada
        else "No se seleccionaron soluciones adicionales de ciberseguridad; se aplican controles base del alcance configurado."
    )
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
            f"{proc_raw} — Flujo de Trabajo Operativo y Motor ML Predictivo ({{IMG_FLUJO}})."
            if proc_raw
            else "Flujo de Trabajo Operativo y Motor ML Predictivo ({{IMG_FLUJO}})."
        )
    else:
        proc_txt = proc_raw

    tdr_txt = _limpiar_texto_latex_simple(str(raw.get("terminos_de_referencia_resumen") or ""))
    fin3_txt = _limpiar_texto_latex_simple(str(raw.get("desglose_tres_rubros_resumen") or ""))

    guia_paso_a_paso = construir_paso_a_paso_y_recomendacion(req)
    evolucion_ml = recomendar_y_evolucionar_herramientas_ml(req, desglose_herramientas)

    ml_predictivo_detalle = [
        {
            "componente_predictivo": "Motor de Machine Learning Predictivo y Evolución de Herramientas",
            "variable_objetivo": mlp.variable_o_evento_objetivo,
            "horizonte_y_frecuencia": f"{mlp.horizonte_prediccion} · {mlp.granularidad_y_frecuencia}",
            "volumen_estimado_mes": mlp.volumen_predicciones_mes,
            "drift_y_reentrenamiento": mlp.estrategia_drift_y_reentrenamiento,
            "factor_evolucion_ml": evolucion_ml["factor_evolucion_ml"],
        }
    ]

    mlops_detalle = [
        {
            "componente_mlops": "Pipeline ML Predictivo, Agentes y Feedback Loop",
            "parametro_entrada": f"Objetivo: {mlp.variable_o_evento_objetivo} · Predicciones/mes: {mlp.volumen_predicciones_mes}",
            "dimensionamiento_y_flujo": f"{ml_p.pipeline_mlops_y_drift} | {mlp.estrategia_drift_y_reentrenamiento}",
            "consumo_y_esfuerzo_estimado": ml_p.frecuencia_entrenamiento_y_inferencia,
        }
    ]

    ciber_detalle = (
        [
            {
                "linea_ciberseguridad": "Ciberseguridad Seleccionada",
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
        if tiene_ciber_seleccionada
        else []
    )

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

    if mig_p.origen_infraestructura or mig_p.destino_nube or mig_p.migracion_correo_licencias:
        filas_limpias.append({
            "parametro_o_variable": "Migración / Licenciamiento configurado",
            "valor_solicitado_o_base": (
                f"Origen: {mig_p.origen_infraestructura or 'N/A'} | Destino: {mig_p.destino_nube or 'N/A'} | "
                f"Correo/Licencias: {mig_p.migracion_correo_licencias or 'N/A'}"
            ),
            "dimensionamiento_aplicado": (
                f"Tipo: {mig_p.tipo_migracion} · VMs/Nodos: {mig_p.cantidad_vms_o_nodos} · "
                f"Buzones/Licencias: {mig_p.cantidad_buzones_o_licencias}"
            ),
            "supuesto_o_validacion": "Configurado / Supuesto Técnico",
        })

    prompt_arq_auto, prompt_flujo_auto = _construir_prompts_desde_informe(
        req=req,
        titulo=titulo_limpio,
        resumen=resumen_limpio,
        arq_txt=arq_limpio,
        ciber_txt=ciber_limpio if tiene_ciber_seleccionada else "",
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
        "modo_generacion": modo,
        "es_preset_orientativo": req.es_preset_orientativo,
        "modalidad_proyecto": req.modalidad_proyecto or f"Factor {factor_mod}x",
        "modulo_principal": req.modulo_principal,
        "usuarios_estimados": req.usuarios_estimados,
        "horizonte_meses": meses,
        "ml_predictivo": ml_predictivo_detalle[0],
        "evolucion_herramientas": evolucion_ml,
        "total_implementacion_usd": round(total_impl, 2),
        "consumo_base_mensual_usd": round(total_cons_m, 2),
        "total_soporte_horizonte_usd": round(total_sop_h, 2),
        "margen_sugerido_pct": margen_sugerido,
        "margen_efectivo_pct": round(margen_efectivo_pct, 2),
        "factor_aprendido": round(multiplicador_ml, 4),
        "tco_total_usd": tco_base,
        "tco_blindado_total_usd": tco_blindado,
    }

    return {
        "horizonte_meses": meses,
        "modo_generacion": modo,
        "es_preset_orientativo": req.es_preset_orientativo,
        "rol_operador": req.rol_operador or "tenant_user",
        "usuario_nombre": req.usuario_nombre or "",
        "usuario_cargo": req.usuario_cargo or "",
        "modalidad_proyecto": req.modalidad_proyecto or f"Factor {factor_mod}x",
        "margen_sugerido_pct": margen_sugerido,
        "margen_efectivo_pct": round(margen_efectivo_pct, 2),
        "titulo_propuesta": titulo_limpio,
        "resumen_ejecutivo": resumen_limpio,
        "clasificacion_modulo_y_nivel_ia": _limpiar_texto_latex_simple(
            str(raw.get("clasificacion_modulo_y_nivel_ia") or req.nivel_agente_ia or "")
        ),
        "tarifario_fase0_diagnostico": _limpiar_texto_latex_simple(
            str(raw.get("tarifario_fase0_diagnostico") or "")
        ),
        "arquitectura_tecnica_detallada": arq_limpio,
        "esquema_ciberseguridad_aplicado": ciber_limpio,
        "proceso_explicativo_implementacion": proc_txt,
        "guia_paso_a_paso_y_recomendacion": guia_paso_a_paso,
        "ml_predictivo_y_evolucion_herramientas": evolucion_ml,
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
                f"Modo: {modo} | Usuarios: {req.usuarios_estimados} | Horizonte: {meses}m | "
                f"Predicciones ML/mes: {mlp.volumen_predicciones_mes}"
            ),
            "filas": filas_limpias,
            "ml_predictivo_detalle": ml_predictivo_detalle,
            "mlops_detalle": mlops_detalle,
            "ciberseguridad_y_pentesting_detalle": ciber_detalle,
        },
        "tdr_y_comparativa_licitacion": [
            c.model_dump() if hasattr(c, "model_dump") else c for c in (raw.get("comparativa_nubes") or [])
        ],
        "terminos_de_referencia_tdr": {
            "objeto_y_alcance": tdr_txt,
            "entregables_obligatorios": guia_paso_a_paso["paso_a_paso"],
            "slas_exigidos": guia_paso_a_paso["recomendacion"],
            "perfil_equipo_y_criterios_aceptacion": "Según alcance configurado y validación técnica del cliente.",
        },
        "desglose_financiero_tres_rubros": {
            "rubro_1_licenciamiento_herramientas": resumen_rubros_consistente,
            "rubro_2_consumo_opex_cloud_y_tokens": (
                f"Rubro A (Consumo/Licenciamiento): {nota_gcp} · Mensual base: ${total_cons_m:,.2f} USD · "
                f"Con margen ({margen_lbl}, {meses}m): ${cons_blindado_h:,.2f} USD."
            ),
            "rubro_3_implementacion_soporte_capex": (
                f"Rubro B (Implementación): ${total_impl:,.2f} USD · "
                f"Rubro C (Soporte/Optimización {meses}m): ${total_sop_h:,.2f} USD."
            ),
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
            "validacion_autocritica": "Prompts generados desde el alcance configurado para Google Nano Banana.",
            "prompt_maestro_infografia_ingles": str(raw.get("prompt_maestro_infografia_ingles") or ""),
            "prompt_arquitectura_espanol": prompt_arq_auto,
            "prompt_flujo_espanol": prompt_flujo_auto,
            "regla_mejora_sugerida": "Ajusta selección de herramientas, modo de generación o margen para recalcular.",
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
            f"Estimación referencial en USD (modo {modo}; factor modalidad {factor_mod}x; "
            f"factor ML {multiplicador_ml}x; margen sugerido {margen_sugerido}%, margen aplicado {margen_lbl})."
        ),
    }


def generar_propuesta_ia(req: SolicitudConsultoria, incluir_imagenes: bool = False) -> dict[str, Any]:
    client = _get_genai_client()
    modo = (req.modo_generacion or "guiado_por_modulo").strip().lower()
    conexion_txt = (req.forma_conexion_identidad or req.metodo_conexion or "").strip() or "No especificada"
    seleccionadas = _herramientas_explicitas_usuario(req)
    seleccionadas_txt = ", ".join(seleccionadas) if seleccionadas else "Ninguna herramienta extra seleccionada"
    competencia_txt = ", ".join(req.marcas_competencia) if req.marcas_competencia else "Ninguna indicada"
    doc_txt = (req.documento_levantamiento_o_rfp or "").strip() or "No se adjuntó RFP/levantamiento."
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    ml_p = req.parametros_mlops or ParametrosMLOpsInput()
    cs_p = req.parametros_ciberseguridad or ParametrosCiberseguridadInput()
    mig_p = req.parametros_migracion or ParametrosMigracionInput()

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
        f"- {m.modulo}: Modelos IA/ML='{m.modelos_ia_y_ml or 'Según selección'}' | Stack/MLOps='{m.lenguajes_frameworks_y_mlops or 'Según selección'}'"
        for m in (req.configuracion_por_modulo or [])
    ) or "Aplicar únicamente lo indicado en la solicitud."

    agentes_txt = "\n".join(
        f"- {ag.nombre_arquetipo} | Disparador: {ag.disparador} | Voz/Canal: {ag.acoplamiento_voz_o_canal or 'No especificado'} | Conectores: {ag.sistemas_conectores} | Modelo IA/ML: {ag.modelo_ia_ml_agente or 'Según selección'} | Stack: {ag.stack_agente or 'Según selección'} | HITL: {ag.nivel_hitl} | Ejec./mes: {ag.ejecuciones_mes}"
        for ag in (req.agentes_ia or [])
    ) or "Sin agentes específicos listados."

    prompt_usuario = f"""
    Modo de Generación: {modo} (guiado_por_modulo | un_clic_ecosistema | solo_licencias)
    Es Preset Orientativo (sin especialista): {"Sí (mantener alcance acotado y costo contenido)" if req.es_preset_orientativo else "No"}
    Preparado para: {req.usuario_nombre or "No especificado"} — Cargo: {req.usuario_cargo or "No especificado"}
    Modalidad del Proyecto: {req.modalidad_proyecto or "Greenfield (1.0x)"}
    Cliente / Entidad: {req.cliente_nombre}
    Moneda / País: {req.pais_moneda}
    Módulo Principal: {req.modulo_principal}
    Módulos Adicionales: {", ".join(req.modulos_adicionales) if req.modulos_adicionales else "Ninguno"}
    Herramientas / Marcas / Plataformas Seleccionadas: {seleccionadas_txt}
    Acoplamientos de Voz / Canales: {req.acoplamientos_voz_y_canales or "No especificado"}
    Marcas a Comparar / Competencia: {competencia_txt}
    Conexión e Identidad: {conexion_txt}
    Nivel Agéntico / ML: {req.nivel_agente_ia}
    Modelos IA Base: {req.modelos_ia_base or "No especificado"}
    Modelos ML Predictivo Base: {req.modelos_ml_base or "No especificado"}
    ML Predictivo: objetivo='{mlp.variable_o_evento_objetivo}', horizonte='{mlp.horizonte_prediccion}', granularidad='{mlp.granularidad_y_frecuencia}', drift/reentrenamiento='{mlp.estrategia_drift_y_reentrenamiento}', predicciones/mes={mlp.volumen_predicciones_mes}
    Lenguajes y Frameworks Base: {req.lenguajes_frameworks_base or req.modelos_y_stack_preferidos or "No especificado"}
    Migración y Licencias: origen='{mig_p.origen_infraestructura}', destino='{mig_p.destino_nube}', tipo='{mig_p.tipo_migracion}', correo/licencias='{mig_p.migracion_correo_licencias}', buzones/licencias={mig_p.cantidad_buzones_o_licencias}, VMs/nodos={mig_p.cantidad_vms_o_nodos}
    Parametrización por Módulo:
    {modulos_stack_txt}
    MLOps: casos='{ml_p.casos_uso_ml}', pipeline/drift='{ml_p.pipeline_mlops_y_drift}', frecuencia='{ml_p.frecuencia_entrenamiento_y_inferencia}', inferencias/mes={ml_p.volumen_inferencias_mes}
    Ciberseguridad: inyectar={"Sí" if req.inyectar_ciberseguridad else "No"}, soluciones={", ".join(req.soluciones_ciberseguridad_evaluar) if req.soluciones_ciberseguridad_evaluar else "Ninguna"}, endpoints/servidores={cs_p.endpoints_y_servidores}, cargas cloud={cs_p.cargas_cloud_y_contenedores}, logs GB/día={cs_p.ingesta_logs_gb_dia}
    Agentes IA:
    {agentes_txt}
    Parámetros Guiados (Paso 2): {paso2_txt}
    Estado Aprendizaje Continuo (ml_state): {ml_state_txt}
    Usuarios Estimados: {req.usuarios_estimados}
    Horizonte (Meses): {req.horizonte_meses}
    Levantamiento / RFP: {doc_txt}
    Caso del Cliente: {req.contexto_cliente}

    Regla de Alcance Estricto: Incluye en herramientas_costos SOLO las marcas, licencias, nubes, hipervisores, acoplamientos o herramientas seleccionados o explícitamente pedidos. No agregues herramientas de ciberseguridad, SIEM, EDR o nube adicionales si no fueron seleccionadas.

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
                    if any(
                        code in msg
                        for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "504")
                    ):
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
Eres un Tutor Técnico de Arquitectura Cloud, Ciberseguridad, Migraciones e IA/ML Predictivo dentro de comptech-arquitecto-interactivo.
Haz preguntas directas según el módulo elegido, respeta "No aplica", declara "Supuesto Técnico" cuando falte un dato y no agregues herramientas caras si el usuario busca un preset orientativo o solo licencias.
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
                    if any(
                        code in msg
                        for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "504")
                    ):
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
