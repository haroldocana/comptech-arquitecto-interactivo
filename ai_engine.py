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

DEFAULT_TEXT_MODEL = "gemini-3.5-flash-lite"
TUTOR_MODEL = (os.getenv("TUTOR_MODEL") or os.getenv("GEMINI_MODEL") or DEFAULT_TEXT_MODEL).strip()
PROPOSAL_MODEL = (os.getenv("PROPOSAL_MODEL") or os.getenv("GEMINI_MODEL") or DEFAULT_TEXT_MODEL).strip()
IMAGE_GEN_MODEL = (os.getenv("IMAGE_GEN_MODEL") or "gemini-3-pro-image").strip()

FALLBACK_PROPOSAL_MODELS = list(
    dict.fromkeys([
        PROPOSAL_MODEL,
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
    ])
)

FALLBACK_TUTOR_MODELS = list(
    dict.fromkeys([
        TUTOR_MODEL,
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
    ])
)

NOMBRES_OFICIALES_EN: dict[str, str] = {
    "gcp": "Google Cloud",
    "google cloud platform": "Google Cloud",
    "google cloud": "Google Cloud",
    "vertex": "Vertex AI",
    "vertex ai": "Vertex AI",
    "gemini": "Gemini",
    "gemini api": "Gemini API",
    "gemini enterprise": "Gemini Enterprise",
    "cloud run": "Cloud Run",
    "cloud functions": "Cloud Functions",
    "dataflow": "Dataflow",
    "bigquery": "BigQuery",
    "cloud storage": "Cloud Storage",
    "cloud sql": "Cloud SQL",
    "cloud spanner": "Cloud Spanner",
    "cloud iam": "Cloud IAM",
    "virtual private cloud": "Virtual Private Cloud",
    "dialogflow": "Dialogflow CX",
    "dialogflow cx": "Dialogflow CX",
    "dialogflow es": "Dialogflow ES",
    "google secops": "Google Security Operations",
    "google security operations": "Google Security Operations",
    "chronicle": "Google Security Operations",
    "mandiant": "Mandiant",
    "cloud armor": "Cloud Armor",
    "cloud ngfw": "Cloud NGFW",
    "apigee": "Apigee",
    "chrome enterprise premium": "Chrome Enterprise Premium",
    "security command center": "Security Command Center",
    "workload identity": "Workload Identity",
    "aws": "AWS",
    "amazon ec2": "Amazon EC2",
    "ec2": "Amazon EC2",
    "amazon eks": "Amazon EKS",
    "eks": "Amazon EKS",
    "aws lambda": "AWS Lambda",
    "lambda": "AWS Lambda",
    "amazon bedrock": "Amazon Bedrock",
    "bedrock": "Amazon Bedrock",
    "aws waf": "AWS WAF",
    "azure": "Azure",
    "azure vms": "Azure Virtual Machines",
    "azure virtual machines": "Azure Virtual Machines",
    "azure aks": "Azure Kubernetes Service",
    "aks": "Azure Kubernetes Service",
    "azure functions": "Azure Functions",
    "azure ai foundry": "Azure AI Foundry",
    "microsoft sentinel": "Microsoft Sentinel",
}

CATALOGO_MARCAS_Y_PRECIOS: dict[str, dict[str, str]] = {
    "Google Cloud": {
        "licenciamiento": "Pay-as-you-go / Committed Use Discounts / Pool o consumo GCP (Compute Engine, Cloud Run, Cloud IAM, Virtual Private Cloud)",
        "precio_publico_o_ref": "Public cloud pricing; 4 vCPU/16 GB VM ref. ~$140/month; dimensionar pool/licencias o consumo variable según uso real",
    },
    "Vertex AI": {
        "licenciamiento": "Pay-as-you-go per prediction hour, batch job hour, pipeline run, or token/API call",
        "precio_publico_o_ref": "Public pricing: online prediction ref. ~$1.38/hr (1-yr plan ~$1.24/hr); batch prediction ref. ~$2.22/hr; custom/GPU machines billed per hour",
    },
    "Gemini": {
        "licenciamiento": "Por asiento/pool de licencias o pay-as-you-go por 1M tokens / API",
        "precio_publico_o_ref": "Tarifa pública por 1M tokens vía Gemini API / Vertex AI o suscripción/pool según alcance y volumen",
    },
    "Gemini Enterprise": {
        "licenciamiento": "Per-user/month subscription, pool de licencias, or Flexible Savings Plan (1-year / 3-year)",
        "precio_publico_o_ref": "Public enterprise AI plans; Flexible Savings Plans offer ~10% (1-yr) to ~20% (3-yr) discount vs. list rate",
    },
    "Cloud Run": {
        "licenciamiento": "Pay-as-you-go per vCPU-second, GiB-second, and requests",
        "precio_publico_o_ref": "Public serverless container pricing; scales to zero when idle, billed by active compute time and requests",
    },
    "Cloud Functions": {
        "licenciamiento": "Pay-as-you-go per invocation, vCPU-second, and GiB-second",
        "precio_publico_o_ref": "Public serverless function pricing; billed by executions and active compute/memory time",
    },
    "Dataflow": {
        "licenciamiento": "Pay-as-you-go per vCPU, memory, and shuffle/streaming storage",
        "precio_publico_o_ref": "Public batch and streaming data processing pricing; billed by worker compute/memory and pipeline duration",
    },
    "BigQuery": {
        "licenciamiento": "On-demand per TB queried + active/long-term storage per GiB/month (or slot capacity)",
        "precio_publico_o_ref": "Public analytics warehouse pricing; billed by storage GiB/month and TB scanned or reserved slots",
    },
    "Cloud Storage": {
        "licenciamiento": "Object storage per GiB/month by class (Standard, Nearline, Coldline, Archive) + operations",
        "precio_publico_o_ref": "Public object storage pricing (~$0.018-$0.023/GB/month benchmark range) plus class operations and egress",
    },
    "Cloud SQL": {
        "licenciamiento": "Managed relational database per vCPU, memory, storage GiB/month, and backup/HA options",
        "precio_publico_o_ref": "Public managed database pricing; billed by instance tier, SSD/HDD storage, and high-availability configuration",
    },
    "Cloud Spanner": {
        "licenciamiento": "Distributed relational database per processing unit / node + storage GiB/month",
        "precio_publico_o_ref": "Public global/regional distributed SQL pricing; billed by processing units/nodes and storage capacity",
    },
    "Google Security Operations": {
        "licenciamiento": "Per-GB/day log ingestion (Standard / Enterprise / Enterprise Plus) + SOAR + UEBA",
        "precio_publico_o_ref": "Enterprise quote; market reference ~$1.95-$4.60/GB/year ingested depending on tier and commitment",
    },
    "Mandiant": {
        "licenciamiento": "Suscripción / consultoría / respuesta a incidentes / validación de seguridad",
        "precio_publico_o_ref": "Cotización empresarial según horas, alcance de respuesta/asesoría o suscripción de inteligencia/validación",
    },
    "Security Command Center": {
        "licenciamiento": "Standard (included) / Enterprise tier per asset/workload/log volume",
        "precio_publico_o_ref": "Standard included; Enterprise tier priced by cloud asset/workload footprint and security modules",
    },
    "Cloud Armor": {
        "licenciamiento": "WAF and DDoS protection per policy, rule, and inspected requests/data",
        "precio_publico_o_ref": "Public Google Cloud pricing; billed per security policy, rules, and request/GB volume",
    },
    "Cloud NGFW": {
        "licenciamiento": "Managed next-generation firewall per endpoint/throughput/deployment unit",
        "precio_publico_o_ref": "Public Google Cloud / Marketplace pricing by throughput and firewall endpoint capacity",
    },
    "Apigee": {
        "licenciamiento": "API management by environment/node/analytics unit or API call packs",
        "precio_publico_o_ref": "Public/enterprise SKU pricing by API calls, analytics units, and regions",
    },
    "Chrome Enterprise Premium": {
        "licenciamiento": "Per-user/month subscription (Zero Trust access, DLP, and browser threat protection)",
        "precio_publico_o_ref": "Public per-user/month subscription (ref. ~$6/user/month list/partner range depending on edition)",
    },
    "Dialogflow CX": {
        "licenciamiento": "Pay-as-you-go per session, audio minute, or telephony minute",
        "precio_publico_o_ref": "Public conversational and voice agent pricing by session/minute",
    },
    "Dialogflow ES": {
        "licenciamiento": "Pay-as-you-go per request or audio minute",
        "precio_publico_o_ref": "Public standard conversational pricing by request/audio minute",
    },
    "AWS": {
        "licenciamiento": "Pay-as-you-go / Savings Plans / Reserved Instances (Amazon EC2, Amazon EKS, AWS Lambda, Amazon Bedrock, AWS WAF)",
        "precio_publico_o_ref": "Public AWS pricing: 4 vCPU/16 GB VM ref. ~$140.16/mo (m5.xlarge) or ~$60.74/mo (t3.large); S3 Standard ref. ~$0.023/GB/mo; Lambda $0.20/1M reqs",
    },
    "Amazon EC2": {
        "licenciamiento": "Pay-as-you-go per hour/second, Savings Plans, or Reserved Instances",
        "precio_publico_o_ref": "Public EC2 pricing: ref. ~$60.74-$140.16/mo for general-purpose instances; 1-3 yr Savings Plans lower cost",
    },
    "Amazon EKS": {
        "licenciamiento": "Per-cluster/hour control plane + EC2 or AWS Fargate compute",
        "precio_publico_o_ref": "Public EKS pricing: ~$0.10/hr (~$73/mo) per cluster control plane + worker/Fargate compute",
    },
    "AWS Lambda": {
        "licenciamiento": "Pay-as-you-go per request and GB-second compute duration",
        "precio_publico_o_ref": "Public Lambda pricing: $0.20 per 1M requests + ~$0.00001667/GB-sec (after free tier)",
    },
    "Amazon Bedrock": {
        "licenciamiento": "Pay-as-you-go per 1M input/output tokens or Provisioned Throughput",
        "precio_publico_o_ref": "Public Bedrock model pricing: ref. ~$0.06-$0.80/1M tokens depending on model family and tier",
    },
    "AWS WAF": {
        "licenciamiento": "Per web ACL, rule, and 1M requests inspected",
        "precio_publico_o_ref": "Public AWS WAF pricing: ref. ~$0.60 per 1M requests + rule/ACL fees",
    },
    "Azure": {
        "licenciamiento": "Pay-as-you-go / Reservations / Azure Hybrid Benefit (Azure Virtual Machines, Azure Kubernetes Service, Azure Functions, Azure AI Foundry, Microsoft Sentinel)",
        "precio_publico_o_ref": "Public Azure pricing: 4 vCPU/16 GB VM ref. ~$140.16/mo (D4s_v5) or ~$70.08/mo (D2s_v5); Blob Hot ref. ~$0.018/GB/mo; Functions $0.20/1M reqs",
    },
    "Azure Virtual Machines": {
        "licenciamiento": "Pay-as-you-go per hour/second, Azure Reservations, or Hybrid Benefit",
        "precio_publico_o_ref": "Public Azure VM pricing: ref. ~$70.08-$140.16/mo for general-purpose VMs; Reservations reduce cost",
    },
    "Azure Kubernetes Service": {
        "licenciamiento": "Standard free control plane (optional Uptime SLA) + node/virtual-node compute",
        "precio_publico_o_ref": "Public AKS pricing: free standard control plane (~$0.10/hr optional Uptime SLA) + node compute",
    },
    "Azure Functions": {
        "licenciamiento": "Pay-as-you-go per execution and GB-second (Flex Consumption / Premium)",
        "precio_publico_o_ref": "Public Azure Functions pricing: ref. $0.20 per 1M executions + GB-sec after free allowance",
    },
    "Azure AI Foundry": {
        "licenciamiento": "Pay-as-you-go per 1M tokens or Provisioned Throughput Units (PTU)",
        "precio_publico_o_ref": "Public Azure AI Foundry pricing: billed by model tokens or PTU reservation",
    },
    "Microsoft Sentinel": {
        "licenciamiento": "Pay-as-you-go per GB of data ingested or commitment tiers",
        "precio_publico_o_ref": "Public Azure Sentinel pricing: billed per GB ingested with commitment tier discounts",
    },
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
    "Google Workspace": {
        "licenciamiento": "Suscripción por usuario/mes (Business Starter/Standard/Plus, Enterprise, Gemini)",
        "precio_publico_o_ref": "Planes públicos por usuario/mes (Business Starter ref. ~$7/usuario/mes; Business Standard ref. ~$14/usuario/mes; soporta combinación por roles)",
    },
    "Microsoft 365": {
        "licenciamiento": "Suscripción por usuario/mes (Business Basic/Standard/Premium, E3/E5, Copilot)",
        "precio_publico_o_ref": "Planes públicos por usuario/mes (ref. ~$6-$36+/usuario/mes según plan); migración según volumen",
    },
    "GitLab": {
        "licenciamiento": "Suscripción por usuario/mes (Free / Premium / Ultimate · DevSecOps / CI-CD / SAST)",
        "precio_publico_o_ref": "Planes públicos por usuario/mes (Premium ref. ~$29/usuario/mes; Ultimate empresarial según alcance)",
    },
    "GitHub": {
        "licenciamiento": "Suscripción por usuario/mes (Free / Team / Enterprise · Actions / Advanced Security)",
        "precio_publico_o_ref": "Planes públicos por usuario/mes (Team ref. ~$4/usuario/mes; Enterprise ref. ~$21/usuario/mes)",
    },
    "Checkmarx": {
        "licenciamiento": "Suscripción por usuario/contribuidor o aplicación/proyecto (Checkmarx One SAST/SCA)",
        "precio_publico_o_ref": "Cotización empresarial según repositorios/escaneos/usuarios; impl. 16-48 hrs",
    },
    "Snyk": {
        "licenciamiento": "Suscripción por desarrollador/commit o consumo (Code / Open Source / Container / IaC)",
        "precio_publico_o_ref": "Planes por desarrollador/mes o empresarial según repositorios/pruebas",
    },
    "SonarQube": {
        "licenciamiento": "Suscripción por líneas de código (LoC) o servidor/edición (Developer / Enterprise / Data Center)",
        "precio_publico_o_ref": "Según volumen de líneas de código y edición",
    },
    "PostgreSQL": {
        "licenciamiento": "Motor open-source / gestionado en nube o servidor (cómputo, almacenamiento e IOPS)",
        "precio_publico_o_ref": "Instancia gestionada ref. ~$132-$138/mes (2 vCPU/100 GB SSD) hasta clústeres HA según carga",
    },
    "MySQL": {
        "licenciamiento": "Ediciones Community / Enterprise o motor gestionado (cómputo, almacenamiento e IOPS)",
        "precio_publico_o_ref": "Instancia gestionada ref. ~$132-$138/mes (2 vCPU/100 GB SSD) hasta clústeres HA según carga",
    },
    "SQL Server": {
        "licenciamiento": "Por core o Server + CAL (Standard / Enterprise) o servicio gestionado",
        "precio_publico_o_ref": "Según cores/edición o instancia gestionada",
    },
    "Vapi": {
        "licenciamiento": "Consumo por minuto de voz/llamada + costos de LLM/STT/TTS subyacentes",
        "precio_publico_o_ref": "Tarifa por minuto de agente de voz (~$0.05+/min plataforma + costos de LLM/STT/TTS)",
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
    "CrowdStrike": {
        "licenciamiento": "Suscripción por endpoint/host/mes según módulos Falcon",
        "precio_publico_o_ref": "Ref. ~$8-$18/endpoint/mes según módulos",
    },
    "Wiz": {
        "licenciamiento": "Suscripción anual CNAPP por volumen de recursos/cargas cloud y contenedores",
        "precio_publico_o_ref": "Cotización anual empresarial según volumen de recursos/cargas cloud",
    },
    "Wasabi": {
        "licenciamiento": "Almacenamiento objeto S3 ($/TB/mes, mín. 1 TB / 90d) y Cloud NAS",
        "precio_publico_o_ref": "Tarifa pública PAYG desde $7.99/TB/mes (Cloud NAS $9.99/TB/mes); $0 egresos dentro del volumen almacenado",
    },
    "Veeam Data Platform": {
        "licenciamiento": "Veeam Universal License (VUL) por workload/VM/mes o anual",
        "precio_publico_o_ref": "Ref. ~$10-$18/workload/mes",
    },
}


class ParametroModuloStackItem(BaseModel):
    modulo: str
    modelos_ia_y_ml: str = ""
    lenguajes_frameworks_y_mlops: str = ""


class AgenteIAInputItem(BaseModel):
    nombre_arquetipo: str = "Agente de Automatización"
    objetivo_automatizacion: str = "Automatización objetiva y medible de flujo operativo"
    disparador: str = "Evento / Webhook / Voz / Analítica"
    multiples_conectores: List[str] = Field(default_factory=list)
    sistemas_conectores: str = "APIs / Bases de Datos / Repositorios / MCP"
    acoplamiento_voz_o_canal: str = ""
    modelo_ia_ml_agente: str = ""
    stack_agente: str = ""
    nivel_hitl: str = "HITL en decisiones o cambios críticos"
    ejecuciones_mes: int = 500


class ParametrosAnaliticaServidoresAppInput(BaseModel):
    objetivo_analitico: str = "Monitoreo, diagnóstico y predicción sobre servidores y aplicaciones"
    tipo_objetivo: str = "Servidores y Aplicaciones"
    cantidad_servidores_o_apps: int = 0
    metricas_y_senales: str = "CPU, RAM, disco, latencia, tasa de error, throughput y logs"
    frecuencia_analisis: str = "Casi en tiempo real / cada 1-5 minutos"


class ParametrosMLPredictivoInput(BaseModel):
    horizonte_prediccion: str = "No aplica"
    variable_o_evento_objetivo: str = "No aplica"
    granularidad_y_frecuencia: str = "No aplica"
    estrategia_drift_y_reentrenamiento: str = "No aplica"
    volumen_predicciones_mes: int = 0


class ParametrosMLOpsInput(BaseModel):
    casos_uso_ml: str = "No aplica"
    pipeline_mlops_y_drift: str = "No aplica"
    frecuencia_entrenamiento_y_inferencia: str = "No aplica"
    volumen_inferencias_mes: int = 0


class ParametrosMigracionInput(BaseModel):
    origen_infraestructura: str = ""
    destino_nube: str = ""
    tipo_migracion: str = "Rehost (Lift & Shift) / Replatform"
    migracion_correo_licencias: str = ""
    cantidad_buzones_o_licencias: int = 0
    cantidad_vms_o_nodos: int = 0


class ParametrosCiberseguridadInput(BaseModel):
    endpoints_y_servidores: int = 0
    cargas_cloud_y_contenedores: int = 0
    ingesta_logs_gb_dia: float = 0.0
    retencion_logs_dias: int = 30
    alcance_pentesting: str = "No aplica"
    equipos_ofensivos_defensivos: str = "No aplica"
    frecuencia_pentesting_y_ejercicios: str = "No aplica"


class SolicitudConsultoria(BaseModel):
    usuario_nombre: Optional[str] = ""
    usuario_cargo: Optional[str] = ""
    modalidad_proyecto: Optional[str] = "Greenfield (1.0x)"
    modo_generacion: Optional[str] = "guiado_por_modulo"
    es_preset_orientativo: bool = False
    llave_en_mano: bool = False
    tipo_proyecto_gitlab: Optional[str] = ""
    gitlab_incluir_ciberseguridad: bool = False
    cliente_nombre: str = Field(..., min_length=2)
    pais_moneda: str = "USD · Guatemala / LATAM"
    modulo_principal: str
    tipo_proyecto_guiado: Optional[str] = ""
    parametros_paso2: dict[str, Any] = Field(default_factory=dict)
    modulos_adicionales: List[str] = Field(default_factory=list)
    herramientas_seleccionadas: List[str] = Field(default_factory=list)
    inyectar_ciberseguridad: bool = False
    nivel_agente_ia: Optional[str] = (
        "Nivel 1 - Configuración estándar No-Code/Low-Code (ej. Gemini Enterprise)"
    )
    metodo_conexion: Optional[str] = "100% Cloud / SaaS sin VPN On-Premise"
    forma_conexion_identidad: Optional[str] = ""
    modelos_ia_base: Optional[str] = ""
    modelos_ml_base: Optional[str] = ""
    acoplamientos_voz_y_canales: Optional[str] = ""
    lenguajes_frameworks_base: Optional[str] = ""
    bases_de_datos_y_sdlc: Optional[str] = ""
    modelos_y_stack_preferidos: Optional[str] = ""
    configuracion_por_modulo: List[ParametroModuloStackItem] = Field(default_factory=list)
    parametros_analitica_servidores_app: Optional[ParametrosAnaliticaServidoresAppInput] = Field(
        default_factory=ParametrosAnaliticaServidoresAppInput
    )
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
    usuarios_estimados: int = 18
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
Eres un equipo consultor multidisciplinario en ArquiteCloud.
Separa claramente:
1. Informe de Consultoría: diagnóstico, arquitectura, licenciamiento/pool vs. consumo GCP, detalle de implementación y soporte según la solución, cumplimiento ISO/IEC 27001, ISO 41001 y TOGAF, costos/TCO y recomendaciones completas al final.
2. Manual de Implementación (aparte y completo): requisitos previos del lado del cliente, guía paso a paso para usuarios sin experiencia y configuraciones granulares para especialistas, plan de capacitación (módulos, contenido y duración) y cronograma sugerido con tiempos, alineado con el diagrama técnico y el diagrama de flujo.
3. TDR para Licitación: objeto, alcance licitable, requisitos técnicos mínimos, entregables exigidos, SLAs y criterios de aceptación.

Reglas críticas:
1. Responde ÚNICAMENTE con un objeto JSON válido con las claves en el nivel superior (nunca envuelto en "informe_consultoria" ni "cliente").
2. Todos los campos de texto requeridos deben ser strings planos (nunca dicts ni listas), sin notación LaTeX, sin virgulillas (~) ni caracteres de escape como \\$.
3. Usa nombres oficiales en inglés para Google Cloud, AWS y Azure y los estándares "ISO/IEC 27001", "ISO 41001" y "TOGAF".
4. Respeta estrictamente el alcance: si el caso es de renovación de licencias sin migración ni clústeres de servidores, no inventes pasos de migración cruzada ni métricas de servidores/CPU/RAM. Si incluye ML predictivo y motor, detalla variable objetivo, horizonte, frecuencia/drift, volumen y motor.
"""


def _get_genai_client() -> genai.Client:
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("Falta configurar GEMINI_API_KEY en el entorno.")
    return genai.Client(api_key=api_key)


def _normalizar_nombre_herramienta(nombre: str) -> str:
    limpio = (nombre or "").strip()
    if not limpio:
        return ""
    low = limpio.lower()
    if low in NOMBRES_OFICIALES_EN:
        return NOMBRES_OFICIALES_EN[low]
    for alias, oficial in NOMBRES_OFICIALES_EN.items():
        if re.search(rf"\b{re.escape(alias)}\b", low):
            if oficial == "Gemini" and "enterprise" in low:
                return "Gemini Enterprise"
            if oficial == "Gemini" and "api" in low:
                return "Gemini API"
            return oficial
    return limpio


def _sanear_etiqueta_mermaid(texto: str) -> str:
    limpio = re.sub(r'["\(\)\[\]\{\}|]', " ", texto or "")
    return " ".join(limpio.split()).strip() or "Nodo"


def _limpiar_texto_latex_simple(texto: str) -> str:
    limpio = (texto or "").replace("\\$", "$")
    limpio = re.sub(r"\$+\s*\\rightarrow\s*\$+", " → ", limpio)
    limpio = limpio.replace("\\rightarrow", "→")
    limpio = re.sub(r"\$([^$\n]{1,60})\$", r"\1", limpio)
    limpio = limpio.replace("~", " ")
    return " ".join(limpio.split()).strip()


def _a_string_seguro(val: Any, por_defecto: str = "") -> str:
    if val is None:
        return por_defecto
    if isinstance(val, str):
        return _limpiar_texto_latex_simple(val)
    if isinstance(val, (int, float, bool)):
        return str(val)
    if isinstance(val, list):
        partes = [_a_string_seguro(x) for x in val if _a_string_seguro(x)]
        return " · ".join(partes) if partes else por_defecto
    if isinstance(val, dict):
        partes = []
        for k, v in val.items():
            v_str = _a_string_seguro(v)
            if v_str:
                partes.append(f"{k}: {v_str}")
        return " | ".join(partes) if partes else por_defecto
    return por_defecto


def _a_numero_seguro(val: Any, por_defecto: float = 0.0) -> float:
    if val is None:
        return por_defecto
    if isinstance(val, (int, float)):
        return float(val)
    txt = re.sub(r"[^0-9.\-]", "", str(val))
    try:
        return float(txt) if txt else por_defecto
    except Exception:
        return por_defecto


def _extraer_json_de_texto(raw_text: str) -> dict[str, Any]:
    txt = (raw_text or "").strip()
    if txt.startswith("```"):
        lines = [ln for ln in txt.splitlines() if not ln.strip().startswith("```")]
        txt = "\n".join(lines).strip()

    parsed: Any = None
    try:
        parsed = json.loads(txt)
    except Exception:
        inicio = txt.find("{")
        fin = txt.rfind("}")
        if inicio != -1 and fin != -1 and fin > inicio:
            parsed = json.loads(txt[inicio : fin + 1])

    if not isinstance(parsed, dict):
        raise ValueError("No se pudo parsear un objeto JSON válido desde la respuesta del modelo.")

    if "titulo_propuesta" not in parsed:
        for wrapper_key in ("informe_consultoria", "propuesta", "propuesta_ejecutiva", "resultado", "data"):
            interno = parsed.get(wrapper_key)
            if isinstance(interno, dict) and any(
                k in interno for k in ("titulo_propuesta", "resumen_ejecutivo", "arquitectura_tecnica_detallada")
            ):
                parsed = interno
                break

    str_defaults = {
        "titulo_propuesta": "Informe de Consultoría",
        "resumen_ejecutivo": "",
        "clasificacion_modulo_y_nivel_ia": "",
        "tarifario_fase0_diagnostico": "",
        "arquitectura_tecnica_detallada": "",
        "esquema_ciberseguridad_aplicado": "",
        "sistemas_agenticos_mlops_y_datos": "",
        "migracion_y_continuidad_drp_resumen": "",
        "proceso_explicativo_implementacion": "",
        "terminos_de_referencia_resumen": "",
        "desglose_tres_rubros_resumen": "",
        "diagrama_mermaid": "",
        "diagrama_flujo_mermaid": "",
        "prompt_maestro_infografia_ingles": "",
    }
    for k, default_v in str_defaults.items():
        parsed[k] = _a_string_seguro(parsed.get(k), default_v)

    pregs = parsed.get("preguntas_recalculo")
    if pregs is None:
        parsed["preguntas_recalculo"] = []
    elif isinstance(pregs, str):
        parsed["preguntas_recalculo"] = [_limpiar_texto_latex_simple(x) for x in pregs.splitlines() if x.strip()]
    elif isinstance(pregs, list):
        parsed["preguntas_recalculo"] = [_a_string_seguro(x) for x in pregs if _a_string_seguro(x)]
    else:
        parsed["preguntas_recalculo"] = []

    dims_in = parsed.get("dimensionamiento_filas")
    dims_out: list[dict[str, str]] = []
    if isinstance(dims_in, list):
        for item in dims_in:
            if isinstance(item, dict):
                dims_out.append({
                    "parametro_o_variable": _a_string_seguro(
                        item.get("parametro_o_variable") or item.get("parametro") or item.get("variable"),
                        "Parámetro",
                    ),
                    "valor_solicitado_o_base": _a_string_seguro(
                        item.get("valor_solicitado_o_base") or item.get("valor_base") or item.get("base"),
                        "Según solicitud",
                    ),
                    "dimensionamiento_aplicado": _a_string_seguro(
                        item.get("dimensionamiento_aplicado") or item.get("dimensionamiento") or item.get("detalle"),
                        "Dimensionado",
                    ),
                    "supuesto_o_validacion": _a_string_seguro(
                        item.get("supuesto_o_validacion") or item.get("supuesto") or item.get("validacion"),
                        "Supuesto Técnico",
                    ),
                })
    parsed["dimensionamiento_filas"] = dims_out

    comps_in = parsed.get("comparativa_nubes")
    comps_out: list[dict[str, str]] = []
    if isinstance(comps_in, list):
        for item in comps_in:
            if isinstance(item, dict):
                comps_out.append({
                    "opcion_o_proveedor": _a_string_seguro(
                        item.get("opcion_o_proveedor") or item.get("proveedor") or item.get("opcion"),
                        "Proveedor",
                    ),
                    "capacidades_clave": _a_string_seguro(item.get("capacidades_clave") or item.get("capacidades"), ""),
                    "cumplimiento_seguridad_iso": _a_string_seguro(
                        item.get("cumplimiento_seguridad_iso") or item.get("seguridad_iso") or item.get("seguridad"),
                        "",
                    ),
                    "modelo_costos_sla": _a_string_seguro(
                        item.get("modelo_costos_sla") or item.get("costos_sla") or item.get("sla"),
                        "",
                    ),
                    "recomendacion": _a_string_seguro(item.get("recomendacion"), ""),
                })
    parsed["comparativa_nubes"] = comps_out

    h_in = parsed.get("herramientas_costos")
    h_out: list[dict[str, Any]] = []
    if isinstance(h_in, list):
        for item in h_in:
            if isinstance(item, dict):
                raw_nombre = _a_string_seguro(
                    item.get("herramienta_o_servicio")
                    or item.get("componente")
                    or item.get("nombre")
                    or item.get("herramienta")
                    or item.get("servicio")
                )
                nombre = _normalizar_nombre_herramienta(raw_nombre)
                if not nombre:
                    continue
                modulo_nube = _a_string_seguro(
                    item.get("modulo_y_nube")
                    or item.get("modulo")
                    or item.get("categoria")
                    or item.get("nube"),
                    "Alcance configurado",
                )
                impl = _a_numero_seguro(
                    item.get("costo_implementacion_usd") or item.get("implementacion_usd"), 0.0
                )
                cons_m = _a_numero_seguro(
                    item.get("costo_consumo_mensual_usd") or item.get("consumo_mensual_usd"), 0.0
                )
                sop_m = _a_numero_seguro(
                    item.get("costo_soporte_mensual_usd") or item.get("soporte_mensual_usd"), 0.0
                )
                if cons_m == 0.0 and item.get("costo_mensual_estimado_usd") is not None:
                    cons_m = _a_numero_seguro(item.get("costo_mensual_estimado_usd"), 0.0)
                if impl == 0.0 and cons_m == 0.0 and item.get("costo_anual_usd") is not None:
                    anual = _a_numero_seguro(item.get("costo_anual_usd"), 0.0)
                    cons_m = round(anual / 12.0, 2)
                h_out.append({
                    "herramienta_o_servicio": nombre,
                    "modulo_y_nube": modulo_nube,
                    "costo_implementacion_usd": impl,
                    "costo_consumo_mensual_usd": cons_m,
                    "costo_soporte_mensual_usd": sop_m,
                })
    parsed["herramientas_costos"] = h_out

    return parsed


def _limpiar_mermaid(raw_code: str, fallback_type: str = "arquitectura") -> str:
    txt = (raw_code or "").strip()
    if txt.startswith("```"):
        lines = [ln for ln in txt.splitlines() if not ln.strip().startswith("```")]
        txt = "\n".join(lines).strip()

    txt = re.sub(r"\s+(subgraph\s+)", r"\n  \1", txt)
    txt = re.sub(r"\s+(end)\b", r"\n  \1", txt)
    txt = re.sub(r"\s+(classDef\s+)", r"\n  \1", txt)

    if not txt.startswith(("flowchart ", "graph ")):
        if fallback_type == "flujo":
            txt = (
                "flowchart LR\n"
                '  A["1. Diagnostico y Alcance"]:::azul --> B["2. Licencias y Configuracion"]:::ambar\n'
                '  B --> C["3. Pruebas y Revision HITL"]:::indigos\n'
                '  C --> D["4. Capacitacion y Entrega"]:::verde'
            )
        else:
            txt = (
                "flowchart TD\n"
                '  subgraph Cliente["Entorno del Cliente"]\n'
                '    USR["Equipos y Usuarios"]:::azul\n'
                '  end\n'
                '  subgraph Solucion["Solucion Configurada"]\n'
                '    LIC["Licencias / Pool y Servicios"]:::ambar\n'
                '    SEG["Controles ISO 27001 / TOGAF"]:::verde\n'
                '  end\n'
                '  USR -->|"Operacion"| LIC\n'
                '  LIC -->|"Gobierno y Seguridad"| SEG'
            )
    else:
        lineas_out: list[str] = []
        for ln in txt.splitlines():
            s_ln = ln.strip()
            if not s_ln:
                continue
            if s_ln.startswith(("flowchart ", "graph ", "classDef ", "class ", "style ", "end")):
                lineas_out.append(f"  {s_ln}" if not s_ln.startswith(("flowchart ", "graph ")) else s_ln)
                continue
            if s_ln.startswith("subgraph "):
                m_sub = re.match(r'^subgraph\s+([A-Za-z0-9_]+)(?:\s*\[([^\]]*)\])?$', s_ln)
                if m_sub:
                    sub_id = re.sub(r"[^A-Za-z0-9_]", "_", m_sub.group(1))
                    sub_lbl = _sanear_etiqueta_mermaid(m_sub.group(2) or sub_id)
                    lineas_out.append(f'  subgraph {sub_id}["{sub_lbl}"]')
                else:
                    sub_limpio = re.sub(r"[^A-Za-z0-9_]", "_", s_ln.replace("subgraph", "").strip()) or "Bloque"
                    lineas_out.append(f'  subgraph {sub_limpio}["{_sanear_etiqueta_mermaid(s_ln)}"]')
                continue

            s_ln = re.sub(
                r'([A-Za-z0-9_]+)\s*\[([^\]]*)\]',
                lambda m: f'{m.group(1)}["{_sanear_etiqueta_mermaid(m.group(2))}"]',
                s_ln,
            )
            s_ln = re.sub(
                r'-->\s*\|([^|]*)\|',
                lambda m: f'-->|"{_sanear_etiqueta_mermaid(m.group(1))}"|',
                s_ln,
            )
            lineas_out.append(f"  {s_ln}")

        txt = "\n".join(lineas_out)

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
        n = _normalizar_nombre_herramienta(item)
        if n:
            seleccionadas.append(n)
    for item in (req.soluciones_ciberseguridad_evaluar or []):
        n = _normalizar_nombre_herramienta(item)
        if n:
            seleccionadas.append(n)

    tipo_gl = (req.tipo_proyecto_gitlab or "").strip().lower()
    if tipo_gl:
        seleccionadas.append("GitLab")
        if "github" in tipo_gl:
            seleccionadas.append("GitHub")

    mig = req.parametros_migracion or ParametrosMigracionInput()
    for campo in (mig.origen_infraestructura, mig.destino_nube):
        if campo and campo.strip() and "no aplica" not in campo.lower():
            n = _normalizar_nombre_herramienta(campo)
            if n:
                seleccionadas.append(n)

    if mig.migracion_correo_licencias and "no aplica" not in mig.migracion_correo_licencias.lower():
        low_m = mig.migracion_correo_licencias.lower()
        if "workspace" in low_m:
            seleccionadas.append("Google Workspace")
        if "365" in low_m or "office" in low_m:
            seleccionadas.append("Microsoft 365")

    for texto_libre in (
        req.acoplamientos_voz_y_canales or "",
        req.bases_de_datos_y_sdlc or "",
        req.lenguajes_frameworks_base or "",
        req.modelos_ia_base or "",
    ):
        if texto_libre.strip():
            for parte in re.split(r"[,;/+|]+", texto_libre):
                p = parte.strip()
                if p and "no aplica" not in p.lower():
                    n = _normalizar_nombre_herramienta(p)
                    if n:
                        seleccionadas.append(n)

    for ag in (req.agentes_ia or []):
        for con in (ag.multiples_conectores or []):
            n = _normalizar_nombre_herramienta(con)
            if n:
                seleccionadas.append(n)
        for val in (ag.acoplamiento_voz_o_canal, ag.modelo_ia_ml_agente, ag.stack_agente, ag.sistemas_conectores):
            if val and val.strip() and "no aplica" not in val.lower():
                for parte in re.split(r"[,;/+|]+", val):
                    p = parte.strip()
                    if p:
                        n = _normalizar_nombre_herramienta(p)
                        if n:
                            seleccionadas.append(n)

    return list(dict.fromkeys(seleccionadas))


def _resumir_herramientas_y_nube(req: SolicitudConsultoria) -> tuple[str, str]:
    mig = req.parametros_migracion or ParametrosMigracionInput()
    ctx_low = f"{req.contexto_cliente or ''} {mig.destino_nube or ''}".lower()
    paso2_str = json.dumps(req.parametros_paso2 or {}, ensure_ascii=False).lower()

    if "aws" in ctx_low or "aws" in paso2_str:
        nube = "AWS"
    elif "azure" in ctx_low or "azure" in paso2_str:
        nube = "Azure"
    else:
        nube = "Google Cloud"

    herramientas = _herramientas_explicitas_usuario(req)
    resumen_h = ", ".join(dict.fromkeys([h for h in herramientas if h])) or nube
    return nube, resumen_h


def _es_renovacion_sin_migracion(req: SolicitudConsultoria) -> bool:
    mig = req.parametros_migracion or ParametrosMigracionInput()
    ctx_low = (req.contexto_cliente or "").lower()
    paso2_str = json.dumps(req.parametros_paso2 or {}, ensure_ascii=False).lower()
    tiene_mig_infra = bool(
        (mig.origen_infraestructura and "no aplica" not in mig.origen_infraestructura.lower())
        or (mig.destino_nube and "no aplica" not in mig.destino_nube.lower())
        or (mig.cantidad_vms_o_nodos and mig.cantidad_vms_o_nodos > 0)
    )
    es_renov = ("renovacion" in ctx_low or "renovación" in ctx_low or "renovacion" in paso2_str)
    sin_mig_correo = ("sin migracion" in ctx_low or "sin migración" in ctx_low or "sin migracion" in paso2_str)
    return (es_renov or sin_mig_correo) and not tiene_mig_infra


def _solicita_ia_o_ml_explicito(req: SolicitudConsultoria) -> bool:
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    ml_p = req.parametros_mlops or ParametrosMLOpsInput()
    if (mlp.volumen_predicciones_mes and mlp.volumen_predicciones_mes > 0) or (
        ml_p.volumen_inferencias_mes and ml_p.volumen_inferencias_mes > 0
    ):
        return True
    if req.agentes_ia:
        return True
    for cfg in (req.configuracion_por_modulo or []):
        if (cfg.modelos_ia_y_ml or "").strip() or (cfg.lenguajes_frameworks_y_mlops or "").strip():
            return True
    campos = [
        req.modelos_ml_base or "",
        req.lenguajes_frameworks_base or "",
        req.modelos_y_stack_preferidos or "",
        req.acoplamientos_voz_y_canales or "",
    ]
    blob = " ".join(campos).lower()
    if "no aplica" in blob and not any(k in blob for k in ("vertex", "langgraph", "crewai", "mcp", "mlops", "predictivo", "dialogflow", "vapi")):
        return False
    return any(
        k in blob
        for k in ("langgraph", "crewai", "mcp", "vertex ai", "mlops", "predictivo", "dialogflow", "vapi")
    )


def _construir_prompts_desde_informe(
    req: SolicitudConsultoria,
    titulo: str,
    resumen: str,
    arq_txt: str,
    ciber_txt: str,
) -> tuple[str, str]:
    nube, herr_txt = _resumir_herramientas_y_nube(req)
    modulo_limpio = _sanear_etiqueta_mermaid(req.modulo_principal or "Consultoría")
    base_resumen = _sanear_etiqueta_mermaid((resumen or arq_txt or titulo)[:180])
    base_ciber = _sanear_etiqueta_mermaid((ciber_txt or "")[:120])
    es_renov = _es_renovacion_sin_migracion(req)

    if es_renov:
        prompt_arq = (
            f"Diagrama de arquitectura en español sobre fondo blanco (#FFFFFF) para '{_sanear_etiqueta_mermaid(titulo)}' "
            f"de {req.cliente_nombre}. Muestra exclusivamente el alcance configurado ({herr_txt}, {req.usuarios_estimados} usuarios/licencias), "
            f"organización por equipos/roles, políticas de seguridad y asistencia acotada sin inventar migraciones de servidores ni bases de datos no solicitadas. "
            f"Resumen: {base_resumen}."
        )
        prompt_flujo = (
            f"Diagrama de flujo operativo en español sobre fondo blanco (#FFFFFF) para '{_sanear_etiqueta_mermaid(titulo)}' "
            f"({herr_txt}). Muestra en español: 1) Validación de licencias/pool y equipos, 2) Configuración de permisos y políticas, "
            f"3) Ejecución de flujos/asistencia con revisión humana (HITL), 4) Capacitación, control de costos y seguimiento."
        )
        return prompt_arq, prompt_flujo

    prompt_arq = (
        f"Diagrama de arquitectura técnica en español sobre fondo blanco (#FFFFFF), "
        f"alineado estrictamente al informe '{_sanear_etiqueta_mermaid(titulo)}' y al alcance '{modulo_limpio}'. "
        f"Componentes del caso: {herr_txt}. Plataforma: {nube}. "
        f"Resumen: {base_resumen}. {('Seguridad: ' + base_ciber + '. ') if base_ciber else ''}"
        f"Todas las etiquetas descriptivas y flechas en español claro."
    )

    prompt_flujo = (
        f"Diagrama de flujo operativo en español sobre fondo blanco (#FFFFFF), "
        f"basado en el informe '{_sanear_etiqueta_mermaid(titulo)}' y los componentes: {herr_txt}. "
        f"Muestra en español el flujo real de entrada de datos/eventos, procesamiento, controles de seguridad/validación "
        f"y salida/operación del alcance '{modulo_limpio}'."
    )
    return prompt_arq, prompt_flujo


def generar_imagen_nano_banana(prompt: str) -> bytes | None:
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
    except Exception as exc:
        logger.warning("Fallo generando imagen con modelo %s: %s", modelo_img, exc)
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
    return {
        "img_flujo_url": f"data:image/png;base64,{base64.b64encode(png_flujo).decode('ascii')}" if png_flujo else "",
        "img_arquitectura_url": f"data:image/png;base64,{base64.b64encode(png_arq).decode('ascii')}" if png_arq else "",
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
    oficial = _normalizar_nombre_herramienta(nombre_marca)
    if oficial in CATALOGO_MARCAS_Y_PRECIOS:
        return CATALOGO_MARCAS_Y_PRECIOS[oficial]
    low = oficial.lower()
    for k, v in CATALOGO_MARCAS_Y_PRECIOS.items():
        if k.lower() in low or low in k.lower():
            return v
    return {
        "licenciamiento": "Licenciamiento / Pool o consumo según marca/plan seleccionado",
        "precio_publico_o_ref": "Estimación referencial en USD sujeta a validación de volumen/contrato",
    }


def construir_capacitacion_y_cronograma(req: SolicitudConsultoria) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Construye plan de capacitación (contenido y tiempo por módulo) y cronograma sugerido con tiempos."""
    seleccionadas = _herramientas_explicitas_usuario(req)
    herr_str = ", ".join(seleccionadas) if seleccionadas else "Solución configurada"
    es_renov = _es_renovacion_sin_migracion(req)
    es_mig = "migr" in (req.modalidad_proyecto or "").lower() and not es_renov

    capacitacion = [
        {
            "modulo": "Módulo 1 · Uso Diario y Buenas Prácticas por Equipo",
            "duracion": "1.5 horas (sesión práctica)",
            "contenido": (
                f"Operación cotidiana sobre {herr_str}, organización por áreas/roles, "
                "uso responsable con revisión humana (HITL) y control de consumo/presupuesto."
            ),
        },
        {
            "modulo": "Módulo 2 · Seguridad, Privacidad y Cumplimiento (ISO/IEC 27001)",
            "duracion": "1 hora",
            "contenido": (
                "Manejo seguro de información, autenticación, permisos/roles, prevención de fugas "
                "y lineamientos de gobernanza (ISO/IEC 27001, ISO 41001 y TOGAF)."
            ),
        },
        {
            "modulo": "Módulo 3 · Administración, Seguimiento y Contingencia",
            "duracion": "1.5 horas (taller técnico/operativo)",
            "contenido": (
                "Administración de licencias/pool, revisión de uso y costos, atención de incidencias "
                "y procedimientos de reversión o escalamiento."
            ),
        },
    ]

    if es_renov:
        cronograma = [
            {
                "fase": "Fase 1 · Validación de Licencias, Pool y Roles",
                "duracion": "Días 1–2",
                "actividades": f"Confirmar {req.usuarios_estimados} licencias/asientos, asignación por equipo, permisos y requisitos previos.",
                "entregable": "Matriz de licencias y asignaciones aprobada.",
            },
            {
                "fase": "Fase 2 · Configuración, Flujos Económicos y Piloto HITL",
                "duracion": "Días 3–5",
                "actividades": f"Configurar políticas, flujos de bajo costo en {herr_str} y pruebas con revisión humana por equipo.",
                "entregable": "Entorno configurado y pruebas piloto validadas.",
            },
            {
                "fase": "Fase 3 · Capacitación, Despliegue y Cierre",
                "duracion": "Días 6–8",
                "actividades": "Impartir módulos de capacitación (4 horas totales), activar operación regular y verificar costos.",
                "entregable": "Equipos capacitados, acta de entrega y seguimiento activo.",
            },
        ]
    elif es_mig:
        cronograma = [
            {
                "fase": "Fase 1 · Levantamiento, Arquitectura y Diseño",
                "duracion": "Semanas 1–2",
                "actividades": f"Relevar inventario, licencias/pool y consumo en {herr_str}; definir arquitectura y plan de corte.",
                "entregable": "Documento de arquitectura, licenciamiento y plan de migración.",
            },
            {
                "fase": "Fase 2 · Implementación Base y Piloto",
                "duracion": "Semanas 3–4",
                "actividades": "Configurar entorno, controles de seguridad, migración piloto y pruebas funcionales/HITL.",
                "entregable": "Piloto validado y checklist de seguridad/reversión.",
            },
            {
                "fase": "Fase 3 · Corte Controlado y Capacitación",
                "duracion": "Semanas 5–6",
                "actividades": "Ejecutar oleadas de corte, capacitar usuarios y administradores y estabilizar operación.",
                "entregable": "Producción operativa y módulos de capacitación completados.",
            },
            {
                "fase": "Fase 4 · Soporte Operativo y Optimización",
                "duracion": "Mes 2 en adelante",
                "actividades": "Monitoreo, optimización de costos/consumo, soporte y mejora continua.",
                "entregable": "Reportes de operación y transferencia consolidada.",
            },
        ]
    else:
        cronograma = [
            {
                "fase": "Fase 1 · Diagnóstico, Alcance y Diseño",
                "duracion": "Semana 1",
                "actividades": f"Validar alcance, licencias/pool vs. consumo, arquitectura y requisitos previos sobre {herr_str}.",
                "entregable": "Diseño aprobado y alcance validado.",
            },
            {
                "fase": "Fase 2 · Implementación y Pruebas",
                "duracion": "Semanas 2–3",
                "actividades": "Implementar componentes, controles de seguridad, flujos/motor y pruebas integrales.",
                "entregable": "Solución implementada y pruebas aprobadas.",
            },
            {
                "fase": "Fase 3 · Capacitación, Puesta en Marcha y Soporte",
                "duracion": "Semana 4 y seguimiento",
                "actividades": "Ejecutar capacitación por módulos, habilitar operación y dar soporte según acuerdo.",
                "entregable": "Entrega formal, capacitación y soporte activo.",
            },
        ]

    return capacitacion, cronograma


def construir_manual_y_tdr(req: SolicitudConsultoria) -> dict[str, Any]:
    """Construye el Manual de Implementación (aparte y completo) y el TDR de Licitación."""
    mig = req.parametros_migracion or ParametrosMigracionInput()
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    ana = req.parametros_analitica_servidores_app or ParametrosAnaliticaServidoresAppInput()
    cs_p = req.parametros_ciberseguridad or ParametrosCiberseguridadInput()
    modo = (req.modo_generacion or "guiado_por_modulo").strip().lower()
    tipo_gl = (req.tipo_proyecto_gitlab or "").strip().lower()
    con_ciber_gl = bool(
        req.gitlab_incluir_ciberseguridad or req.inyectar_ciberseguridad or req.soluciones_ciberseguridad_evaluar
    )
    seleccionadas = _herramientas_explicitas_usuario(req)
    herr_str = ", ".join(seleccionadas) if seleccionadas else "Alcance configurado"
    es_renov = _es_renovacion_sin_migracion(req)
    incluye_ml = _solicita_ia_o_ml_explicito(req)
    capacitacion, cronograma = construir_capacitacion_y_cronograma(req)

    requisitos_cliente: list[str] = [
        f"Accesos y permisos: cuentas administrativas o de servicio con roles necesarios en {herr_str} y designación de un responsable técnico/operativo por {req.cliente_nombre}.",
        "Identidad, red y seguridad: confirmación de políticas de acceso/MFA, dominios/DNS o endpoints necesarios y canal seguro para credenciales (sin enviar secretos por texto plano).",
        f"Licencias/pool y consumo: confirmación de asientos, planes o pool de licencias, detalle de {req.usuarios_estimados} usuarios estimados y topes/límites de consumo.",
        "Validación humana y criterios de aceptación: definición de usuarios piloto, puntos de revisión humana (HITL) donde aplique y criterios de aceptación de entrega.",
    ]

    pasos_sin_experiencia = [
        "1. Reúne los datos básicos antes de empezar: ten a mano la lista de usuarios/equipos, el tipo de licencia o pool y el nombre de la persona que aprobará las pruebas.",
        "2. Confirma el acceso inicial: verifica que la cuenta administradora pueda entrar sin bloqueos y que los usuarios de prueba tengan su correo o acceso activo.",
        "3. Prueba primero con un grupo pequeño: usa un equipo o caso piloto antes de activar todo para todos, revisando que los resultados sean correctos.",
        "4. Completa la capacitación y pide apoyo si hay dudas: sigue las sesiones prácticas por módulo y anota cualquier ajuste antes de pasar a uso diario.",
    ]

    pasos_especialista = [
        f"1. Gobernanza, RBAC y políticas: configurar unidades organizacionales/roles, políticas de acceso, MFA y controles alineados con ISO/IEC 27001 y TOGAF sobre {herr_str}.",
        "2. Parametrización de licencias/pool, flujos y motor: provisionar/renovar licencias o pool, configurar conectores/APIs/flujos y, si aplica, ajustar parámetros del motor y ML (drift, umbrales y cuotas).",
        "3. Pruebas técnicas, seguridad y HITL: validar latencia, permisos, manejo de errores, controles de consumo y puntos de revisión humana antes del paso a producción.",
        "4. Corte/activación, telemetría y rollback: ejecutar la activación controlada, verificar bitácoras y métricas y mantener procedimiento de reversión o ajuste documentado.",
    ]

    if es_renov:
        pasos_instalacion = [
            "1. Revisión de licencias actuales y padrón: verificar cantidades por plan/edición, vigencia, licencias/pool y distribución por equipo sin realizar migración de buzones entre suites.",
            f"2. Renovación y ajuste de políticas: confirmar la renovación de {req.usuarios_estimados} licencias, ajustar roles/permisos y configurar las automatizaciones económicas por equipo sobre {herr_str}.",
            "3. Pruebas con revisión humana (HITL): validar casos reales por equipo (técnico, legal y comunicación) verificando calidad, precisión y bajo consumo.",
            "4. Capacitación y cierre: realizar los módulos de capacitación, confirmar el seguimiento de costos/consumo y entregar la documentación operativa.",
        ]
        recomendacion_instalacion = (
            "Al tratarse de renovación con automatización económica y sin migración de plataforma, prioriza la validación "
            "de licencias/pool, pruebas por equipo con revisión humana (HITL) y control estricto de costos."
        )
    elif modo == "solo_licencias" or tipo_gl == "adquisicion_licencias":
        pasos_instalacion = [
            "1. Verificación de padrón, planes y pool: validar usuarios, asientos, planes/tiers, pool de licencias y datos de facturación/titularidad.",
            "2. Alta, renovación o asignación de licencias: provisionar suscripciones/planes elegidos, asignar licencias o pool a cuentas y configurar roles iniciales.",
            "3. Verificación de acceso y entrega: comprobar inicio de sesión, permisos y disponibilidad de licencias asignadas y emitir acta de entrega.",
            "4. Control operativo y renovaciones: registrar fechas de vigencia, asientos/pool utilizados y procedimiento de ampliación o baja.",
        ]
        recomendacion_instalacion = (
            "Validar cantidades finales, planes/pool y modalidad de suscripción antes de activar o renovar licencias."
        )
    elif mig.origen_infraestructura or mig.destino_nube or mig.migracion_correo_licencias:
        origen = _normalizar_nombre_herramienta(mig.origen_infraestructura) or "Entorno origen"
        destino = _normalizar_nombre_herramienta(mig.destino_nube) or "Nube destino"
        pasos_instalacion = [
            f"1. Inventario y pre-chequeo ({origen} → {destino}): registrar VMs/nodos, buzones/licencias, dependencias, bases de datos y ventanas de mantenimiento.",
            f"2. Configuración base en {destino} ({mig.tipo_migracion}): preparar red, identidad/IAM, controles de seguridad y componentes ({herr_str}).",
            "3. Pruebas piloto, sincronización y cutover: ejecutar pruebas en lote piloto, validar seguridad/flujos y realizar el corte controlado con plan de reversión.",
            "4. Capacitación, estabilización y soporte: capacitar a los equipos, monitorear operación/consumo y activar el esquema de soporte.",
        ]
        recomendacion_instalacion = (
            f"Ejecutar una prueba piloto en {origen} → {destino} antes del corte general, manteniendo plan de reversión documentado."
        )
    else:
        pasos_instalacion = [
            f"1. Preparación de entorno, licencias/pool y controles: configurar accesos, permisos, licencias/pool y controles base sobre {herr_str}.",
            "2. Implementación de flujos, motor y/o seguridad: desplegar la configuración solicitada (y motor/ML o ciberseguridad si aplican).",
            "3. Pruebas integrales y revisión humana: probar escenarios reales, validar controles y verificar límites de consumo.",
            "4. Capacitación, operación y soporte: ejecutar el plan de capacitación, pasar a operación y dar seguimiento con soporte.",
        ]
        recomendacion_instalacion = (
            f"Validar primero en entorno piloto o grupo acotado sobre {herr_str} antes de extender a toda la organización."
        )

    tdr_licitacion = {
        "objeto_y_alcance": (
            f"Contratar la provisión/renovación, implementación, capacitación y soporte para {req.cliente_nombre} "
            f"bajo modalidad {req.modalidad_proyecto or 'Greenfield (1.0x)'} y horizonte de {req.horizonte_meses} meses, "
            f"cubriendo {req.usuarios_estimados} usuarios/asientos y el alcance solicitado ({herr_str})."
        ),
        "requisitos_tecnicos_minimos": (
            f"Soporte sobre {herr_str}, separación clara entre licencias/pool y consumo variable"
            + (f", capacidad para {mlp.volumen_predicciones_mes} predicciones/mes y {ana.cantidad_servidores_o_apps} {ana.tipo_objetivo}" if incluye_ml else "")
            + (f", cobertura de {cs_p.endpoints_y_servidores} endpoints/servidores y {cs_p.ingesta_logs_gb_dia} GB/día de logs" if cs_p.endpoints_y_servidores or cs_p.ingesta_logs_gb_dia else "")
            + ", alineación con ISO/IEC 27001, ISO 41001 y TOGAF."
        ),
        "entregables_exigidos": [
            "Informe de consultoría con arquitectura, licenciamiento/pool vs. consumo, detalle de implementación/soporte, costos/TCO y recomendaciones.",
            "Manual de implementación (aparte y completo) con requisitos previos, pasos para usuarios sin experiencia y especialistas, capacitación y cronograma.",
            "Evidencias de pruebas, validación humana/seguridad y acta de entrega operativa.",
            "Transferencia de conocimiento y soporte según modalidad acordada.",
        ],
        "slas_y_criterios_aceptacion": (
            "Disponibilidad y tiempos de atención acordados según severidad, trazabilidad de incidencias y "
            "aceptación formal tras superar las pruebas pactadas con el cliente."
        ),
    }

    return {
        "modo_generacion": modo,
        "tipo_proyecto_gitlab": tipo_gl or None,
        "gitlab_incluir_ciberseguridad": con_ciber_gl,
        "llave_en_mano": bool(req.llave_en_mano),
        "herramientas_consideradas": seleccionadas,
        "manual_instalacion": {
            "titulo": "Manual de Implementación (Documento / Sección Aparte)",
            "requisitos_lado_cliente": requisitos_cliente,
            "informacion_previa_instalacion": requisitos_cliente,
            "pasos_sin_experiencia": pasos_sin_experiencia,
            "pasos_especialista": pasos_especialista,
            "pasos_instalacion": pasos_instalacion,
            "recomendacion_instalacion": recomendacion_instalacion,
            "capacitacion_modulos": capacitacion,
            "cronograma_implementacion": cronograma,
        },
        "capacitacion_modulos": capacitacion,
        "cronograma_implementacion": cronograma,
        "tdr_licitacion": tdr_licitacion,
        "paso_a_paso": pasos_instalacion,
        "recomendacion": recomendacion_instalacion,
    }


def recomendar_y_evolucionar_herramientas_ml(
    req: SolicitudConsultoria,
    desglose_herramientas: list[dict[str, Any]],
) -> dict[str, Any]:
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    ana = req.parametros_analitica_servidores_app or ParametrosAnaliticaServidoresAppInput()
    ml_state = req.ml_state if isinstance(req.ml_state, dict) else {}
    factor_aprendido = float(ml_state.get("factor_aprendido") or ml_state.get("multiplicador_costos") or 1.0)
    if factor_aprendido <= 0:
        factor_aprendido = 1.0

    recomendaciones_herramientas: list[dict[str, Any]] = []
    for h in desglose_herramientas:
        nombre = _normalizar_nombre_herramienta(h.get("herramienta_o_servicio") or "Herramienta")
        cons_m = float(h.get("costo_consumo_mensual_usd") or 0.0)
        impl = float(h.get("costo_implementacion_usd") or 0.0)
        justificacion = (
            f"Dimensionada con factor {factor_aprendido:.2f}x según el caso solicitado "
            "y el control de presupuesto/consumo configurado."
        )
        recomendaciones_herramientas.append({
            "herramienta": nombre,
            "accion_evolucion": "Mantener y ajustar según uso real",
            "costo_implementacion_usd": impl,
            "costo_consumo_mensual_usd": cons_m,
            "justificacion_predictiva": justificacion,
        })

    return {
        "modelo_predictivo_objetivo": mlp.variable_o_evento_objetivo,
        "horizonte_prediccion": mlp.horizonte_prediccion,
        "analitica_objetivo": f"{ana.tipo_objetivo} · {ana.objetivo_analitico}",
        "estrategia_drift": mlp.estrategia_drift_y_reentrenamiento,
        "factor_evolucion_ml": round(factor_aprendido, 4),
        "herramientas_evolucion": recomendaciones_herramientas,
    }


def _expandir_y_recalcular(raw: dict[str, Any], req: SolicitudConsultoria) -> dict[str, Any]:
    meses = max(1, int(req.horizonte_meses or 12))
    herramientas_raw = raw.get("herramientas_costos") or []
    factor_mod = _factor_modalidad(req.modalidad_proyecto)
    modo = (req.modo_generacion or "guiado_por_modulo").strip().lower()
    tipo_gl = (req.tipo_proyecto_gitlab or "").strip().lower()
    solo_lic = (modo == "solo_licencias") or (tipo_gl == "adquisicion_licencias")
    con_ciber_gl = bool(
        req.gitlab_incluir_ciberseguridad or req.inyectar_ciberseguridad or req.soluciones_ciberseguridad_evaluar
    )
    incluye_ml = _solicita_ia_o_ml_explicito(req)

    ml_state = req.ml_state if isinstance(req.ml_state, dict) else {}
    multiplicador_ml = float(
        ml_state.get("factor_aprendido") or ml_state.get("multiplicador_costos") or 1.0
    )
    if multiplicador_ml <= 0:
        multiplicador_ml = 1.0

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
    ctx_low = (req.contexto_cliente or "").lower()
    sin_consumo_cloud = (
        any(
            "no aplica" in str(v).lower()
            and ("gcp" in str(k).lower() or "cloud" in str(k).lower() or "consumo" in str(k).lower())
            for k, v in paso2.items()
        )
        or ("sin consumo gcp variable" in ctx_low)
        or ("sin consumo de gcp" in ctx_low)
        or ("sin consumo nube" in ctx_low)
    )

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
        raw_nombre_h = _limpiar_texto_latex_simple(str(h.get("herramienta_o_servicio") or ""))
        nombre_h = _normalizar_nombre_herramienta(raw_nombre_h)
        if not nombre_h:
            continue

        if permitidas:
            n_low = nombre_h.lower()
            if not any(p in n_low or n_low in p for p in permitidas):
                continue

        modulo_h = _limpiar_texto_latex_simple(str(h.get("modulo_y_nube") or ""))
        info_m = _info_marca_catalogo(nombre_h)

        impl_base = 0.0 if solo_lic else max(0.0, float(h.get("costo_implementacion_usd") or 0.0))
        impl = round(impl_base * factor_mod * multiplicador_ml, 2)
        cons_m = max(0.0, round(float(h.get("costo_consumo_mensual_usd") or 0.0) * multiplicador_ml, 2))
        sop_m = 0.0 if solo_lic else max(
            0.0, round(float(h.get("costo_soporte_mensual_usd") or 0.0) * multiplicador_ml, 2)
        )

        if sin_consumo_cloud and any(
            token in f"{nombre_h.lower()} {modulo_h.lower()}"
            for token in (
                "google cloud", "gcp", "vertex ai", "cloud run", "bigquery", "cloud storage",
                "google security operations", "cloud armor", "cloud ngfw", "apigee",
                "aws", "amazon ec2", "amazon eks", "aws lambda", "amazon bedrock", "aws waf",
                "azure", "azure virtual machines", "azure kubernetes service", "azure functions",
                "azure ai foundry", "microsoft sentinel",
            )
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
    impl_y_sop_con_margen = round((total_impl + total_sop_h) * factor_margen, 2)
    tco_blindado = round(total_impl + cons_blindado_h + total_sop_h, 2)
    tco_blindado_todo_margen = round((total_impl + total_cons_h + total_sop_h) * factor_margen, 2)

    ml_p = req.parametros_mlops or ParametrosMLOpsInput()
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    ana = req.parametros_analitica_servidores_app or ParametrosAnaliticaServidoresAppInput()
    cs_p = req.parametros_ciberseguridad or ParametrosCiberseguridadInput()
    mig_p = req.parametros_migracion or ParametrosMigracionInput()

    tiene_ciber_o_sdlc = (
        bool(req.gitlab_incluir_ciberseguridad)
        or bool(req.soluciones_ciberseguridad_evaluar)
        or (
            bool(req.inyectar_ciberseguridad)
            and any(k in (req.modulo_principal or "").lower() for k in ("ciberseguridad", "desarrollo", "sdlc"))
        )
        or any(
            m in [x.lower() for x in _herramientas_explicitas_usuario(req)]
            for m in (
                "checkmarx", "snyk", "sonarqube", "crowdstrike", "wiz",
                "google security operations", "mandiant", "cloud armor", "cloud ngfw", "microsoft sentinel", "aws waf",
            )
        )
    )

    titulo_limpio = _limpiar_texto_latex_simple(
        str(raw.get("titulo_propuesta") or f"Informe de Consultoría · {req.cliente_nombre}")
    )
    resumen_limpio = _limpiar_texto_latex_simple(str(raw.get("resumen_ejecutivo") or ""))
    arq_limpio = _limpiar_texto_latex_simple(str(raw.get("arquitectura_tecnica_detallada") or ""))
    ciber_limpio = (
        _limpiar_texto_latex_simple(str(raw.get("esquema_ciberseguridad_aplicado") or ""))
        if tiene_ciber_o_sdlc
        else "No se seleccionaron soluciones adicionales de ciberseguridad o AppSec; se aplican controles base alineados con ISO/IEC 27001."
    )
    sistemas_txt = (
        _limpiar_texto_latex_simple(str(raw.get("sistemas_agenticos_mlops_y_datos") or ""))
        if incluye_ml
        else "No se solicitaron componentes de ML predictivo ni MLOps en este alcance."
    )
    mig_raw = _limpiar_texto_latex_simple(str(raw.get("migracion_y_continuidad_drp_resumen") or ""))
    mig_txt = (
        "Continuidad y DRP: No aplica migración ni sitio alterno (DRP) adicional para este proyecto."
        if (sin_dr or _es_renovacion_sin_migracion(req)) and not mig_raw
        else mig_raw
    )
    proc_raw = _limpiar_texto_latex_simple(str(raw.get("proceso_explicativo_implementacion") or ""))
    proc_txt = (
        proc_raw
        if "{{IMG_FLUJO}}" in proc_raw
        else (
            f"{proc_raw} — Flujo Operativo ({{IMG_FLUJO}})."
            if proc_raw
            else "Flujo Operativo ({{IMG_FLUJO}})."
        )
    )

    tdr_txt = _limpiar_texto_latex_simple(str(raw.get("terminos_de_referencia_resumen") or ""))

    guia_manual_y_tdr = construir_manual_y_tdr(req)
    evolucion_ml = recomendar_y_evolucionar_herramientas_ml(req, desglose_herramientas)

    margen_lbl = f"{margen_efectivo_pct:g}%"
    nota_cloud = "$0.00 (Sin consumo GCP variable)" if sin_consumo_cloud else f"${total_cons_h:,.2f} USD ({meses}m)"

    rubro_1_limpio = (
        f"Licencias / Pool y Consumo Base: {nota_cloud} (${total_cons_m:,.2f} USD/mes) · "
        f"Con margen {margen_lbl} ({meses}m): ${cons_blindado_h:,.2f} USD."
    )
    rubro_2_limpio = (
        f"Consumo / suscripción mensual base: ${total_cons_m:,.2f} USD/mes · "
        f"Con margen {margen_lbl}: ${cons_blindado_m:,.2f} USD/mes · "
        f"Acumulado horizonte ({meses}m) con margen: ${cons_blindado_h:,.2f} USD."
    )
    rubro_3_limpio = (
        f"Implementación: ${total_impl:,.2f} USD · "
        f"Soporte y optimización ({meses}m): ${total_sop_h:,.2f} USD · "
        f"Implementación + Soporte con margen {margen_lbl}: ${impl_y_sop_con_margen:,.2f} USD · "
        f"TCO Base: ${tco_base:,.2f} USD · TCO con margen {margen_lbl} (consumo): ${tco_blindado:,.2f} USD · "
        f"TCO con margen {margen_lbl} (todo el proyecto): ${tco_blindado_todo_margen:,.2f} USD."
    )
    resumen_rubros_consistente = f"{rubro_1_limpio} | {rubro_3_limpio}"

    herr_nombres = ", ".join([x["herramienta_o_servicio"] for x in desglose_herramientas]) or "la solución configurada"
    detalle_implementacion_consultoria = (
        f"Implementación ({herr_nombres}): comprende la validación de requisitos previos, configuración de licencias/pool, "
        f"ajustes de políticas/seguridad, integración o flujos de trabajo según el alcance y pruebas de aceptación "
        f"({'en modalidad llave en mano' if req.llave_en_mano else 'por fases/alcance definido'})."
    )
    detalle_soporte_consultoria = (
        f"Soporte y Operación ({herr_nombres}, horizonte {meses} meses): cubre seguimiento de operación, "
        f"resolución de incidencias conforme a SLAs, control de consumo/licencias, revisión de políticas y "
        f"acompañamiento posterior a la capacitación."
    )

    gobernanza_y_recomendaciones = {
        "iso_27001": (
            "ISO/IEC 27001: gestión de identidad y control de accesos (principio de mínimo privilegio y MFA), "
            "cifrado en tránsito y reposo, protección de credenciales/secretos, registro y auditoría de eventos, "
            "continuidad/respaldos y gestión de incidentes y proveedores."
        ),
        "iso_41001_y_togaf": (
            "ISO 41001 y TOGAF: alineación de la infraestructura, espacios/operación y soporte (Facility Management) "
            "con la arquitectura empresarial (TOGAF), definiendo roles, trazabilidad de activos, SLAs y mejora continua."
        ),
        "recomendaciones_finales": [
            "Confirmar antes de contratar las cantidades exactas de licencias/pool, los límites de consumo y los puntos de revisión humana (HITL).",
            "Ejecutar primero una prueba o piloto acotado con usuarios clave para validar flujos, seguridad y costos reales antes de ampliar.",
            "Mantener los módulos de capacitación y la revisión periódica del margen y consumo para evitar sobrecostos a lo largo del horizonte.",
        ],
    }

    ml_predictivo_detalle = (
        [
            {
                "componente_predictivo": "Motor de Machine Learning Predictivo, Analítica y Evolución de Herramientas",
                "variable_objetivo": mlp.variable_o_evento_objetivo,
                "analitica_servidores_o_apps": f"{ana.tipo_objetivo} ({ana.cantidad_servidores_o_apps}) · {ana.metricas_y_senales}",
                "horizonte_y_frecuencia": f"{mlp.horizonte_prediccion} · {mlp.granularidad_y_frecuencia}",
                "volumen_estimado_mes": mlp.volumen_predicciones_mes,
                "drift_y_reentrenamiento": mlp.estrategia_drift_y_reentrenamiento,
                "factor_evolucion_ml": evolucion_ml["factor_evolucion_ml"],
            }
        ]
        if incluye_ml
        else []
    )

    mlops_detalle = (
        [
            {
                "componente_mlops": "Motor y Pipeline ML Predictivo",
                "parametro_entrada": f"Objetivo: {mlp.variable_o_evento_objetivo} · Predicciones/mes: {mlp.volumen_predicciones_mes}",
                "dimensionamiento_y_flujo": f"{ml_p.pipeline_mlops_y_drift} | {mlp.estrategia_drift_y_reentrenamiento}",
                "consumo_y_esfuerzo_estimado": ml_p.frecuencia_entrenamiento_y_inferencia,
            }
        ]
        if incluye_ml
        else []
    )

    ciber_detalle = (
        [
            {
                "linea_ciberseguridad": "Ciberseguridad / AppSec Seleccionada",
                "parametros_caso_negocio": (
                    f"{cs_p.endpoints_y_servidores} endpoints/servidores, "
                    f"{cs_p.cargas_cloud_y_contenedores} cargas cloud, "
                    f"{cs_p.ingesta_logs_gb_dia} GB/día logs ({cs_p.retencion_logs_dias}d)"
                ),
                "estandar_y_metodologia": (
                    f"Marco/Estándar: ISO/IEC 27001 · Alcance: {cs_p.alcance_pentesting}"
                ),
                "costo_implementacion_o_consultoria_usd": round(total_impl, 2),
                "costo_consumo_u_operacion_mensual_usd": round(total_cons_m + total_sop_m, 2),
            }
        ]
        if tiene_ciber_o_sdlc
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

    prompt_arq_auto, prompt_flujo_auto = _construir_prompts_desde_informe(
        req=req,
        titulo=titulo_limpio,
        resumen=resumen_limpio,
        arq_txt=arq_limpio,
        ciber_txt=ciber_limpio if tiene_ciber_o_sdlc else "",
    )

    tdr_licitacion = guia_manual_y_tdr["tdr_licitacion"]

    ml_learning_payload = {
        "cliente_nombre": req.cliente_nombre,
        "usuario_nombre": req.usuario_nombre or "",
        "usuario_cargo": req.usuario_cargo or "",
        "modo_generacion": modo,
        "es_preset_orientativo": req.es_preset_orientativo,
        "llave_en_mano": bool(req.llave_en_mano),
        "tipo_proyecto_gitlab": tipo_gl or None,
        "gitlab_incluir_ciberseguridad": con_ciber_gl,
        "modalidad_proyecto": req.modalidad_proyecto or f"Factor {factor_mod}x",
        "modulo_principal": req.modulo_principal,
        "usuarios_estimados": req.usuarios_estimados,
        "horizonte_meses": meses,
        "ml_predictivo": ml_predictivo_detalle[0] if ml_predictivo_detalle else {},
        "evolucion_herramientas": evolucion_ml,
        "total_implementacion_usd": round(total_impl, 2),
        "consumo_base_mensual_usd": round(total_cons_m, 2),
        "total_soporte_horizonte_usd": round(total_sop_h, 2),
        "margen_sugerido_pct": margen_sugerido,
        "margen_efectivo_pct": round(margen_efectivo_pct, 2),
        "factor_aprendido": round(multiplicador_ml, 4),
        "tco_total_usd": tco_base,
        "tco_blindado_total_usd": tco_blindado,
        "tco_blindado_todo_margen_usd": tco_blindado_todo_margen,
    }

    return {
        "horizonte_meses": meses,
        "modo_generacion": modo,
        "es_preset_orientativo": req.es_preset_orientativo,
        "llave_en_mano": bool(req.llave_en_mano),
        "tipo_proyecto_gitlab": tipo_gl or None,
        "gitlab_incluir_ciberseguridad": con_ciber_gl,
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
        "detalle_implementacion_consultoria": detalle_implementacion_consultoria,
        "detalle_soporte_consultoria": detalle_soporte_consultoria,
        "gobernanza_y_recomendaciones": gobernanza_y_recomendaciones,
        "proceso_explicativo_implementacion": proc_txt,
        "manual_instalacion": guia_manual_y_tdr["manual_instalacion"],
        "capacitacion_modulos": guia_manual_y_tdr["capacitacion_modulos"],
        "cronograma_implementacion": guia_manual_y_tdr["cronograma_implementacion"],
        "guia_paso_a_paso_y_recomendacion": guia_manual_y_tdr,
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
                f"Modo: {modo} | Llave en mano: {'Sí' if req.llave_en_mano else 'No'} | "
                f"Usuarios/Asientos: {req.usuarios_estimados} | Horizonte: {meses}m"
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
            "objeto_y_alcance": tdr_txt or tdr_licitacion["objeto_y_alcance"],
            "requisitos_tecnicos_minimos": tdr_licitacion["requisitos_tecnicos_minimos"],
            "entregables_obligatorios": tdr_licitacion["entregables_exigidos"],
            "slas_exigidos": tdr_licitacion["slas_y_criterios_aceptacion"],
            "perfil_equipo_y_criterios_aceptacion": (
                "Proveedor con experiencia comprobable en arquitectura, integración, licenciamiento/consumo, seguridad y operación del alcance solicitado."
            ),
        },
        "desglose_financiero_tres_rubros": {
            "rubro_1_licenciamiento_herramientas": rubro_1_limpio,
            "rubro_2_consumo_opex_cloud_y_tokens": rubro_2_limpio,
            "rubro_3_implementacion_soporte_capex": rubro_3_limpio,
            "resumen_consolidado": resumen_rubros_consistente,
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
            "validacion_autocritica": "Prompts en español alineados al proyecto, arquitectura y flujo.",
            "prompt_maestro_infografia_ingles": str(raw.get("prompt_maestro_infografia_ingles") or ""),
            "prompt_arquitectura_espanol": prompt_arq_auto,
            "prompt_flujo_espanol": prompt_flujo_auto,
            "regla_mejora_sugerida": "Ajusta selección de herramientas, licencias/pool, consumo GCP o margen para recalcular.",
        },
        "total_implementacion_usd": round(total_impl, 2),
        "consumo_base_mensual_usd": round(total_cons_m, 2),
        "consumo_blindado_mensual_usd": cons_blindado_m,
        "total_consumo_horizonte_usd": round(total_cons_h, 2),
        "total_consumo_blindado_horizonte_usd": cons_blindado_h,
        "total_soporte_horizonte_usd": round(total_sop_h, 2),
        "tco_total_usd": tco_base,
        "tco_blindado_total_usd": tco_blindado,
        "tco_blindado_todo_margen_usd": tco_blindado_todo_margen,
        "notas_validacion_financiera": (
            f"Estimación referencial en USD (modo {modo}; llave en mano {'sí' if req.llave_en_mano else 'no'}; "
            f"factor modalidad {factor_mod}x; factor ML {multiplicador_ml}x; margen sugerido {margen_sugerido}%, margen aplicado {margen_lbl})."
        ),
    }


def generar_propuesta_ia(req: SolicitudConsultoria, incluir_imagenes: bool = False) -> dict[str, Any]:
    client = _get_genai_client()
    modo = (req.modo_generacion or "guiado_por_modulo").strip().lower()
    tipo_gl = (req.tipo_proyecto_gitlab or "").strip().lower()
    con_ciber_gl = bool(
        req.gitlab_incluir_ciberseguridad or req.inyectar_ciberseguridad or req.soluciones_ciberseguridad_evaluar
    )
    conexion_txt = (req.forma_conexion_identidad or req.metodo_conexion or "").strip() or "No especificada"
    seleccionadas = _herramientas_explicitas_usuario(req)
    seleccionadas_txt = ", ".join(seleccionadas) if seleccionadas else "Ninguna herramienta extra seleccionada"
    competencia_txt = ", ".join(req.marcas_competencia) if req.marcas_competencia else "Ninguna indicada"
    doc_txt = (req.documento_levantamiento_o_rfp or "").strip() or "No se adjuntó RFP/levantamiento."
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    ana = req.parametros_analitica_servidores_app or ParametrosAnaliticaServidoresAppInput()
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
        f"- {ag.nombre_arquetipo} | Objetivo: {ag.objetivo_automatizacion} | Disparador: {ag.disparador} | Múltiples conectores: {', '.join(ag.multiples_conectores) if ag.multiples_conectores else ag.sistemas_conectores} | Voz/Canal: {ag.acoplamiento_voz_o_canal or 'No especificado'} | Modelo IA/ML: {ag.modelo_ia_ml_agente or 'Según selección'} | Stack: {ag.stack_agente or 'Según selección'} | HITL: {ag.nivel_hitl} | Ejec./mes: {ag.ejecuciones_mes}"
        for ag in (req.agentes_ia or [])
    ) or "Sin agentes específicos listados."

    prompt_usuario = f"""
    Modo de Generación: {modo} (guiado_por_modulo | un_clic_ecosistema | solo_licencias)
    Es Preset Orientativo (sin especialista): {"Sí (mantener alcance acotado y costo contenido)" if req.es_preset_orientativo else "No"}
    Solución Llave en Mano (integración completa de lo seleccionado): {"Sí" if req.llave_en_mano else "No"}
    Escenario GitLab / Repositorios: {tipo_gl or "No especificado"} · Incluir ciberseguridad/AppSec en GitLab: {"Sí" if con_ciber_gl else "No"}
    Preparado para: {req.usuario_nombre or "No especificado"} — Cargo: {req.usuario_cargo or "No especificado"}
    Modalidad del Proyecto: {req.modalidad_proyecto or "Greenfield (1.0x)"}
    Cliente / Entidad: {req.cliente_nombre}
    Moneda / País: {req.pais_moneda}
    Módulo Principal: {req.modulo_principal}
    Módulos Adicionales: {", ".join(req.modulos_adicionales) if req.modulos_adicionales else "Ninguno"}
    Herramientas / Marcas / Plataformas / SDLC Seleccionadas: {seleccionadas_txt}
    Bases de Datos y SDLC / AppSec: {req.bases_de_datos_y_sdlc or "No especificado"}
    Acoplamientos de Voz / Canales: {req.acoplamientos_voz_y_canales or "No especificado"}
    Marcas a Comparar / Competencia: {competencia_txt}
    Conexión e Identidad: {conexion_txt}
    Nivel Agéntico / ML: {req.nivel_agente_ia}
    Modelos IA Base: {req.modelos_ia_base or "No especificado"}
    Modelos ML Predictivo Base: {req.modelos_ml_base or "No especificado"}
    Analítica Servidores / Apps: objetivo='{ana.objetivo_analitico}', tipo='{ana.tipo_objetivo}', cantidad={ana.cantidad_servidores_o_apps}, métricas='{ana.metricas_y_senales}', frecuencia='{ana.frecuencia_analisis}'
    ML Predictivo: objetivo='{mlp.variable_o_evento_objetivo}', horizonte='{mlp.horizonte_prediccion}', granularidad='{mlp.granularidad_y_frecuencia}', drift/reentrenamiento='{mlp.estrategia_drift_y_reentrenamiento}', predicciones/mes={mlp.volumen_predicciones_mes}
    Lenguajes y Frameworks Base: {req.lenguajes_frameworks_base or req.modelos_y_stack_preferidos or "No especificado"}
    Migración y Licencias: origen='{mig_p.origen_infraestructura}', destino='{mig_p.destino_nube}', tipo='{mig_p.tipo_migracion}', correo/licencias='{mig_p.migracion_correo_licencias}', buzones/licencias={mig_p.cantidad_buzones_o_licencias}, VMs/nodos={mig_p.cantidad_vms_o_nodos}
    Parametrización por Módulo:
    {modulos_stack_txt}
    MLOps: casos='{ml_p.casos_uso_ml}', pipeline/drift='{ml_p.pipeline_mlops_y_drift}', frecuencia='{ml_p.frecuencia_entrenamiento_y_inferencia}', inferencias/mes={ml_p.volumen_inferencias_mes}
    Ciberseguridad: inyectar={"Sí" if con_ciber_gl else "No"}, soluciones={", ".join(req.soluciones_ciberseguridad_evaluar) if req.soluciones_ciberseguridad_evaluar else "Ninguna"}, endpoints/servidores={cs_p.endpoints_y_servidores}, cargas cloud={cs_p.cargas_cloud_y_contenedores}, logs GB/día={cs_p.ingesta_logs_gb_dia}
    Agentes IA:
    {agentes_txt}
    Parámetros Guiados (Paso 2): {paso2_txt}
    Estado Aprendizaje Continuo (ml_state): {ml_state_txt}
    Usuarios Estimados: {req.usuarios_estimados}
    Horizonte (Meses): {req.horizonte_meses}
    Levantamiento / RFP: {doc_txt}
    Caso del Cliente: {req.contexto_cliente}

    Regla de Alcance Estricto: Incluye en herramientas_costos SOLO las marcas, licencias, nubes, hipervisores, herramientas SDLC/repositorios/AppSec, bases de datos, acoplamientos o conectores seleccionados o explícitamente pedidos. No agregues migraciones ni servicios que no correspondan al caso. Usa nombres oficiales en inglés para Google Cloud, AWS y Azure y los estándares ISO/IEC 27001, ISO 41001 y TOGAF.

    Referencia de Licenciamiento y Precios Públicos / Estimados por Marca:
    {catalogo_txt}
    """

    ultimo_error = None
    for ronda in range(2):
        for modelo in FALLBACK_PROPOSAL_MODELS:
            for usar_schema in (True, False):
                for intento in range(2):
                    try:
                        cfg = types.GenerateContentConfig(
                            system_instruction=SYSTEM_PROMPT_COMPTECH,
                            temperature=0.2,
                            response_mime_type="application/json",
                            response_schema=PropuestaEjecutivaCompactaJSON if usar_schema else None,
                        )
                        resp = client.models.generate_content(model=modelo, contents=prompt_usuario, config=cfg)
                        raw_text = getattr(resp, "text", None) if resp else None
                        if not raw_text:
                            raise ValueError("Respuesta vacía del modelo.")
                        parsed = _extraer_json_de_texto(raw_text)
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
                        logger.warning("Intento fallido en modelo=%s schema=%s: %s", modelo, usar_schema, msg)
                        if any(
                            code in msg
                            for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "504", "400", "404", "INVALID_ARGUMENT")
                        ):
                            time.sleep((0.5 + ronda * 0.5) * (intento + 1))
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
Eres un equipo consultor multidisciplinario dentro de ArquiteCloud.
Usa nombres oficiales en inglés para Google Cloud, AWS y Azure y los estándares ISO/IEC 27001, ISO 41001 y TOGAF.
Responde ÚNICAMENTE con un objeto JSON válido.
"""


def asesorar_dimensionamiento_ia(area: str, borrador_actual: dict[str, Any]) -> dict[str, Any]:
    client = _get_genai_client()
    prompt = f"""
    Área a dimensionar: {area}
    Contexto y valores actuales del formulario:
    {json.dumps(borrador_actual or {}, ensure_ascii=False, indent=2)}
    """
    ultimo_error = None
    for ronda in range(2):
        for modelo in FALLBACK_TUTOR_MODELS:
            for usar_schema in (True, False):
                for intento in range(2):
                    try:
                        cfg = types.GenerateContentConfig(
                            system_instruction=SYSTEM_PROMPT_TUTOR,
                            temperature=0.2,
                            response_mime_type="application/json",
                            response_schema=RespuestaTutorDimensionamiento if usar_schema else None,
                        )
                        resp = client.models.generate_content(model=modelo, contents=prompt, config=cfg)
                        raw_text = getattr(resp, "text", None) if resp else None
                        if not raw_text:
                            raise ValueError("Respuesta vacía del tutor.")
                        parsed = _extraer_json_de_texto(raw_text)
                        return RespuestaTutorDimensionamiento.model_validate(parsed).model_dump()
                    except Exception as exc:
                        ultimo_error = exc
                        msg = str(exc)
                        if any(
                            code in msg
                            for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "504", "400", "404", "INVALID_ARGUMENT")
                        ):
                            time.sleep((0.5 + ronda * 0.5) * (intento + 1))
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
