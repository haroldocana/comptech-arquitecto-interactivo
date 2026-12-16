import base64
from io import BytesIO
import json
import logging
import os
import re
import time
from typing import Any, List, Optional

from docx import Document
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

logger = logging.getLogger("comptech.ai_engine")

TARIFA_HORA_SERVICIO_USD = 150.0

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
        "precio_publico_o_ref": f"Tarifa pública cloud; hora de servicio profesional ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr; dimensionar según pool/licencias o consumo variable real",
    },
    "Vertex AI": {
        "licenciamiento": "Pay-as-you-go por hora de predicción, batch, pipeline o tokens/API",
        "precio_publico_o_ref": f"Tarifa pública; hora de servicio profesional ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr; predicción online ref. ~$1.38/hr",
    },
    "Gemini": {
        "licenciamiento": "Por asiento/pool de licencias o pay-as-you-go por 1M tokens / API",
        "precio_publico_o_ref": f"Tarifa pública por 1M tokens o suscripción/pool; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "Gemini Enterprise": {
        "licenciamiento": "Suscripción por usuario/mes, pool de licencias o Flexible Savings Plan",
        "precio_publico_o_ref": f"Planes empresariales por asiento/mes o pool; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "Cloud Run": {
        "licenciamiento": "Pay-as-you-go por vCPU-segundo, GiB-segundo y solicitudes",
        "precio_publico_o_ref": "Tarifa pública serverless; escala a cero cuando está inactivo",
    },
    "Cloud Functions": {
        "licenciamiento": "Pay-as-you-go por invocación, vCPU-segundo y GiB-segundo",
        "precio_publico_o_ref": "Tarifa pública serverless por ejecuciones y tiempo activo",
    },
    "Dataflow": {
        "licenciamiento": "Pay-as-you-go por vCPU, memoria y almacenamiento de shuffle/streaming",
        "precio_publico_o_ref": "Tarifa pública de procesamiento batch/streaming según workers y duración",
    },
    "BigQuery": {
        "licenciamiento": "On-demand por TB consultado + almacenamiento por GiB/mes (o slots)",
        "precio_publico_o_ref": "Tarifa pública de analítica; facturada por almacenamiento y TB consultados o slots",
    },
    "Cloud Storage": {
        "licenciamiento": "Almacenamiento objeto por GiB/mes según clase + operaciones",
        "precio_publico_o_ref": "Tarifa pública de almacenamiento objeto (~$0.018-$0.023/GB/mes ref.)",
    },
    "Cloud SQL": {
        "licenciamiento": "Base de datos relacional gestionada por vCPU, memoria, almacenamiento y HA",
        "precio_publico_o_ref": "Tarifa pública según instancia, almacenamiento y alta disponibilidad",
    },
    "Cloud Spanner": {
        "licenciamiento": "Base de datos relacional distribuida por unidad de procesamiento/nodo + almacenamiento",
        "precio_publico_o_ref": "Tarifa pública según unidades de procesamiento/nodos y almacenamiento",
    },
    "Google Security Operations": {
        "licenciamiento": "Ingesta GB/día (Standard / Enterprise / Enterprise Plus) + SOAR + UEBA",
        "precio_publico_o_ref": f"Cotización empresarial; ref. ~$1.95-$4.60/GB/año; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "Mandiant": {
        "licenciamiento": "Suscripción / consultoría / respuesta a incidentes / validación de seguridad",
        "precio_publico_o_ref": f"Hora de servicio / consultoría ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr o paquete según alcance",
    },
    "Security Command Center": {
        "licenciamiento": "Standard (incluido) / Enterprise por activo/carga de trabajo/volumen de logs",
        "precio_publico_o_ref": "Standard incluido; Enterprise según escala de activos y módulos",
    },
    "Cloud Armor": {
        "licenciamiento": "WAF y protección DDoS por política, regla y solicitudes/datos inspeccionados",
        "precio_publico_o_ref": "Tarifa pública por políticas, reglas y volumen de solicitudes/GB",
    },
    "Cloud NGFW": {
        "licenciamiento": "Firewall de próxima generación gestionado por endpoint/throughput",
        "precio_publico_o_ref": "Tarifa pública o Marketplace según capacidad de throughput",
    },
    "Apigee": {
        "licenciamiento": "Gestión de APIs por entorno/nodo/unidad de analítica o paquetes de llamadas",
        "precio_publico_o_ref": "Tarifa empresarial según volumen de llamadas API y regiones",
    },
    "Chrome Enterprise Premium": {
        "licenciamiento": "Suscripción por usuario/mes (acceso Zero Trust, DLP y protección en navegador)",
        "precio_publico_o_ref": "Referencia de mercado ~$6/usuario/mes según edición y volumen",
    },
    "Dialogflow CX": {
        "licenciamiento": "Pay-as-you-go por sesión, minuto de audio o minuto de telefonía",
        "precio_publico_o_ref": "Tarifa pública de agentes conversacionales y de voz por sesión/minuto",
    },
    "Dialogflow ES": {
        "licenciamiento": "Pay-as-you-go por solicitud o minuto de audio",
        "precio_publico_o_ref": "Tarifa pública estándar por solicitud o minuto de audio",
    },
    "AWS": {
        "licenciamiento": "Pay-as-you-go / Savings Plans / Reserved Instances",
        "precio_publico_o_ref": f"Tarifa pública AWS; 4 vCPU/16 GB VM ref. ~$60.74-$140.16/mes; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "Amazon EC2": {
        "licenciamiento": "Pay-as-you-go por hora/segundo, Savings Plans o Reserved Instances",
        "precio_publico_o_ref": "Tarifa pública EC2; ref. ~$60.74-$140.16/mes para propósito general",
    },
    "Amazon EKS": {
        "licenciamiento": "Por clúster/hora control plane + cómputo EC2 o AWS Fargate",
        "precio_publico_o_ref": "Tarifa pública EKS; ~$0.10/hr control plane + nodos",
    },
    "AWS Lambda": {
        "licenciamiento": "Pay-as-you-go por solicitud y GB-segundo de cómputo",
        "precio_publico_o_ref": "Tarifa pública Lambda; $0.20 por 1M solicitudes + GB-seg",
    },
    "Amazon Bedrock": {
        "licenciamiento": "Pay-as-you-go por 1M tokens de entrada/salida o Provisioned Throughput",
        "precio_publico_o_ref": "Tarifa pública Bedrock; ref. ~$0.06-$0.80/1M tokens según modelo",
    },
    "AWS WAF": {
        "licenciamiento": "Por web ACL, regla y 1M solicitudes inspeccionadas",
        "precio_publico_o_ref": "Tarifa pública AWS WAF; ref. ~$0.60 por 1M solicitudes + reglas",
    },
    "Azure": {
        "licenciamiento": "Pay-as-you-go / Reservations / Azure Hybrid Benefit",
        "precio_publico_o_ref": f"Tarifa pública Azure; 4 vCPU/16 GB VM ref. ~$70.08-$140.16/mes; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "Azure Virtual Machines": {
        "licenciamiento": "Pay-as-you-go por hora/segundo, Azure Reservations o Hybrid Benefit",
        "precio_publico_o_ref": "Tarifa pública Azure VM; ref. ~$70.08-$140.16/mes para propósito general",
    },
    "Azure Kubernetes Service": {
        "licenciamiento": "Control plane estándar sin costo + cómputo de nodos",
        "precio_publico_o_ref": "Tarifa pública AKS; control plane estándar sin costo + cómputo",
    },
    "Azure Functions": {
        "licenciamiento": "Pay-as-you-go por ejecución y GB-segundo",
        "precio_publico_o_ref": "Tarifa pública Azure Functions; ref. $0.20 por 1M ejecuciones + GB-seg",
    },
    "Azure AI Foundry": {
        "licenciamiento": "Pay-as-you-go por 1M tokens o Provisioned Throughput Units (PTU)",
        "precio_publico_o_ref": "Tarifa pública Azure AI Foundry según tokens o PTU",
    },
    "Microsoft Sentinel": {
        "licenciamiento": "Pay-as-you-go por GB ingerido o niveles de compromiso",
        "precio_publico_o_ref": "Tarifa pública Azure Sentinel según GB ingeridos",
    },
    "Google Workspace": {
        "licenciamiento": "Suscripción por usuario/mes (Business Starter/Standard/Plus, Enterprise, Gemini)",
        "precio_publico_o_ref": f"Planes públicos por usuario/mes (Business Starter ref. ~$7/usuario/mes; Business Standard ref. ~$14/usuario/mes); hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "Microsoft 365": {
        "licenciamiento": "Suscripción por usuario/mes (Business Basic/Standard/Premium, E3/E5, Copilot)",
        "precio_publico_o_ref": f"Planes públicos por usuario/mes; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "GitLab": {
        "licenciamiento": "Suscripción por usuario/mes (Free / Premium / Ultimate · DevSecOps / CI-CD / SAST)",
        "precio_publico_o_ref": f"Planes públicos por usuario/mes (Premium ref. ~$29/usuario/mes); hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "GitHub": {
        "licenciamiento": "Suscripción por usuario/mes (Free / Team / Enterprise · Actions / Advanced Security)",
        "precio_publico_o_ref": f"Planes públicos por usuario/mes (Team ref. ~$4/usuario/mes; Enterprise ref. ~$21/usuario/mes); hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "Checkmarx": {
        "licenciamiento": "Suscripción por usuario/contribuidor o aplicación/proyecto",
        "precio_publico_o_ref": f"Cotización empresarial según alcance; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "Snyk": {
        "licenciamiento": "Suscripción por desarrollador/commit o consumo",
        "precio_publico_o_ref": f"Planes por desarrollador/mes o empresarial; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "SonarQube": {
        "licenciamiento": "Suscripción por líneas de código (LoC) o edición",
        "precio_publico_o_ref": f"Según volumen de líneas de código y edición; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "PostgreSQL": {
        "licenciamiento": "Motor open-source / gestionado en nube o servidor",
        "precio_publico_o_ref": "Instancia gestionada ref. ~$132-$138/mes hasta clústeres HA según carga",
    },
    "MySQL": {
        "licenciamiento": "Ediciones Community / Enterprise o motor gestionado",
        "precio_publico_o_ref": "Instancia gestionada ref. ~$132-$138/mes hasta clústeres HA según carga",
    },
    "SQL Server": {
        "licenciamiento": "Por core o Server + CAL o servicio gestionado",
        "precio_publico_o_ref": "Según cores/edición o instancia gestionada",
    },
    "Wiz": {
        "licenciamiento": "Suscripción anual CNAPP por volumen de recursos/cargas cloud y contenedores",
        "precio_publico_o_ref": f"Cotización anual empresarial según volumen; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "CrowdStrike": {
        "licenciamiento": "Suscripción por endpoint/host/mes según módulos Falcon",
        "precio_publico_o_ref": f"Ref. ~$8-$18/endpoint/mes; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    },
    "Wasabi": {
        "licenciamiento": "Almacenamiento objeto S3 ($/TB/mes, mín. 1 TB / 90d) y Cloud NAS",
        "precio_publico_o_ref": "Tarifa pública PAYG desde $7.99/TB/mes; $0 egresos dentro del volumen almacenado",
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


class AsignacionManualUsuarioItem(BaseModel):
    usuario_o_equipo: str = ""
    plan_workspace: str = "Business Standard"
    licencias_workspace: int = 1
    licencia_gemini: bool = False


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
    modo_asignacion_licencias: Optional[str] = "ml_proporcional"
    asignaciones_manuales_licencias: List[AsignacionManualUsuarioItem] = Field(default_factory=list)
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


SYSTEM_PROMPT_COMPTECH = f"""
Eres un equipo consultor multidisciplinario en ArquiteCloud.
La tarifa de referencia para horas de servicio profesional (implementación, configuración, asesoría y soporte) es de ${TARIFA_HORA_SERVICIO_USD:,.2f} USD/hora.
Actúa como un consultor completo de inicio a cierre (empezar, aprobar y terminar el proyecto en orden):
1. Informe de Consultoría: diagnóstico, arquitectura, licenciamiento/pool vs. consumo GCP, detección de casos de uso y áreas reales del proyecto, reparto de licencias/asientos/Gemini por caso, casos de uso agénticos (si aplican), procesos de capas de migración (si aplica), ciclo de desarrollo/SDLC con GitLab u otras herramientas (si aplica) y ciberseguridad (si aplica), detalle de implementación y soporte a ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr, cumplimiento ISO/IEC 27001, ISO 41001 y TOGAF, costos/TCO y recomendaciones completas al final.
2. Manual de Implementación (aparte y completo): requisitos previos para empezar, pasos para usuarios sin experiencia y configuraciones granulares para especialistas, flujos con revisión humana (HITL), plan de capacitación (módulos, contenido y duración) y cronograma sugerido con tiempos, alineado con el diagrama técnico y el diagrama de flujo.
3. TDR para Licitación: objeto, alcance licitable, requisitos técnicos mínimos, entregables exigidos, SLAs y criterios de aceptación.

Reglas críticas:
1. Responde ÚNICAMENTE con un objeto JSON válido con las claves en el nivel superior (nunca envuelto en "informe_consultoria" ni "cliente").
2. Todos los campos de texto requeridos deben ser strings planos (nunca dicts ni listas), sin notación LaTeX, sin virgulillas (~) ni caracteres de escape como \\$.
3. Usa nombres oficiales en inglés para Google Cloud, AWS y Azure y los estándares "ISO/IEC 27001", "ISO 41001" y "TOGAF".
4. Adapta los casos de uso y áreas al proyecto real: no impongas departamentos de otros casos si no aplican, y dimensiona automáticamente las licencias, casos agénticos y complementos solicitados.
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
        if k in parsed:
            parsed[k] = _a_string_seguro(parsed.get(k), default_v)

    if "preguntas_recalculo" in parsed:
        pregs = parsed.get("preguntas_recalculo")
        if pregs is None:
            parsed["preguntas_recalculo"] = []
        elif isinstance(pregs, str):
            parsed["preguntas_recalculo"] = [_limpiar_texto_latex_simple(x) for x in pregs.splitlines() if x.strip()]
        elif isinstance(pregs, list):
            parsed["preguntas_recalculo"] = [_a_string_seguro(x) for x in pregs if _a_string_seguro(x)]
        else:
            parsed["preguntas_recalculo"] = []

    if "dimensionamiento_filas" in parsed:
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

    if "comparativa_nubes" in parsed:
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

    if "herramientas_costos" in parsed:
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
                '  A["1. Empezar: Diagnostico y Base"]:::azul --> B["2. Aprobar: Alcance, TCO y HITL"]:::ambar\n'
                '  B --> C["3. Ejecutar: Flujos, Capas y Pruebas"]:::indigos\n'
                '  C --> D["4. Terminar: Capacitacion y Cierre"]:::verde'
            )
        else:
            txt = (
                "flowchart TD\n"
                '  subgraph Inicio["1. Inicio y Requisitos"]\n'
                '    USR["Equipos y Alcance"]:::azul\n'
                '  end\n'
                '  subgraph Solucion["2. Solucion y Flujo"]\n'
                '    LIC["Licencias / Pool y Servicios"]:::ambar\n'
                '    SEG["ISO 27001 · ISO 41001 · TOGAF"]:::verde\n'
                '  end\n'
                '  USR -->|"Operacion y HITL"| LIC\n'
                '  LIC -->|"Gobierno y Control"| SEG'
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
                m_sub = re.match(r'^subgraph\s+([^\[\s]+)(?:\s*\[([^\]]*)\])?$', s_ln)
                if m_sub:
                    sub_id = re.sub(r"[^A-Za-z0-9_]", "_", m_sub.group(1)) or "Bloque"
                    sub_lbl = _sanear_etiqueta_mermaid(m_sub.group(2) or m_sub.group(1))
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
    """Devuelve True solo cuando se solicitan predicciones/inferencias ML o un objetivo predictivo explícito."""
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    ml_p = req.parametros_mlops or ParametrosMLOpsInput()
    if (mlp.volumen_predicciones_mes and mlp.volumen_predicciones_mes > 0) or (
        ml_p.volumen_inferencias_mes and ml_p.volumen_inferencias_mes > 0
    ):
        return True
    obj_ml = (mlp.variable_o_evento_objetivo or "").strip().lower()
    if obj_ml and obj_ml != "no aplica":
        return True
    for cfg in (req.configuracion_por_modulo or []):
        if (cfg.lenguajes_frameworks_y_mlops or "").strip():
            return True
    campos = [
        req.modelos_ml_base or "",
        req.lenguajes_frameworks_base or "",
        req.modelos_y_stack_preferidos or "",
    ]
    blob = " ".join(campos).lower()
    return any(k in blob for k in ("vertex ai", "mlops", "predictivo", "data drift"))


def analizar_casos_uso_agenticos(req: SolicitudConsultoria) -> dict[str, Any]:
    """Analiza de forma estructurada los casos de uso agénticos solicitados en el proyecto."""
    agentes_in = req.agentes_ia or []
    nivel_txt = (req.nivel_agente_ia or "").strip()
    voz_canal_txt = (req.acoplamientos_voz_y_canales or "").strip()

    blob = " ".join([
        req.modulo_principal or "",
        " ".join(req.modulos_adicionales or []),
        req.nivel_agente_ia or "",
        req.modelos_ia_base or "",
        req.acoplamientos_voz_y_canales or "",
        req.contexto_cliente or "",
        req.documento_levantamiento_o_rfp or "",
        json.dumps(req.parametros_paso2 or {}, ensure_ascii=False),
        " ".join(
            f"{a.nombre_arquetipo} {a.objetivo_automatizacion} {a.disparador} "
            f"{a.sistemas_conectores} {a.acoplamiento_voz_o_canal} {a.nivel_hitl}"
            for a in agentes_in
        ),
    ]).lower()

    palabras_agenticas = (
        "agente", "agentes", "agéntic", "agentic", "langgraph", "crewai",
        "mcp", "model context protocol", "orquest", "flujo autónomo",
        "flujo autonomo", "hitl", "revisión humana", "revision humana",
        "dialogflow", "vapi", "voz", "automatización", "automatizacion",
    )

    tiene_agentes = bool(agentes_in) or any(k in blob for k in palabras_agenticas)
    casos_detectados: list[dict[str, Any]] = []

    for idx, ag in enumerate(agentes_in, start=1):
        conectores = list(ag.multiples_conectores or [])
        if not conectores and (ag.sistemas_conectores or "").strip():
            conectores = [
                c.strip() for c in re.split(r"[,;/+|]+", ag.sistemas_conectores) if c.strip()
            ]
        canal_o_voz = (ag.acoplamiento_voz_o_canal or voz_canal_txt or "Canal digital / API").strip()
        casos_detectados.append({
            "id": f"AG-{idx:02d}",
            "arquetipo": ag.nombre_arquetipo or f"Agente #{idx}",
            "objetivo": ag.objetivo_automatizacion or "Automatización operativa medible",
            "disparador": ag.disparador or "Evento / Solicitud",
            "conectores": conectores,
            "canal_o_voz": canal_o_voz,
            "hitl": ag.nivel_hitl or "Revisión humana (HITL) en validaciones y cambios críticos",
            "ejecuciones_mes": int(ag.ejecuciones_mes or 0),
        })

    if not casos_detectados and tiene_agentes:
        conectores_base = [
            c.strip()
            for c in re.split(r"[,;/+|]+", f"{voz_canal_txt}, {req.bases_de_datos_y_sdlc or ''}")
            if c.strip() and "no aplica" not in c.strip().lower()
        ]
        casos_detectados.append({
            "id": "AG-01",
            "arquetipo": "Agente Operativo Asistido",
            "objetivo": "Apoyar tareas repetitivas, consulta y validación de información con control de costos",
            "disparador": "Evento / Solicitud de equipo o usuario",
            "conectores": conectores_base or ["Herramientas y flujos del alcance"],
            "canal_o_voz": voz_canal_txt if voz_canal_txt and "no aplica" not in voz_canal_txt.lower() else "Flujo de trabajo / Canal principal",
            "hitl": "Revisión humana (HITL) obligatoria antes de aprobar, publicar o ejecutar acciones críticas",
            "ejecuciones_mes": 0,
        })

    if not tiene_agentes:
        resumen_ag = ""
    else:
        desc_casos = "; ".join(
            f"{c['arquetipo']} ({c['objetivo']} · disparador: {c['disparador']} · canal/voz: {c['canal_o_voz']} · {c['hitl']})"
            for c in casos_detectados
        )
        resumen_ag = (
            f"Casos de Uso Agénticos ({len(casos_detectados)}): {desc_casos}. "
            f"Nivel de referencia: {nivel_txt or 'Configuración ajustada al alcance'}."
        )

    return {
        "tiene_casos_agenticos": tiene_agentes,
        "cantidad_casos_agenticos": len(casos_detectados),
        "nivel_referencia": nivel_txt,
        "casos_agenticos": casos_detectados,
        "resumen_casos_agenticos": resumen_ag,
    }


def extraer_flujos_desde_config_e_informe(
    req: SolicitudConsultoria,
    informe_parcial: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Lee la configuración de la solicitud y el informe para construir flujos por caso reales."""
    inf = informe_parcial or {}
    textos_fuente = [
        req.cliente_nombre or "",
        req.modulo_principal or "",
        " ".join(req.modulos_adicionales or []),
        req.contexto_cliente or "",
        req.documento_levantamiento_o_rfp or "",
        req.modelos_ia_base or "",
        req.acoplamientos_voz_y_canales or "",
        json.dumps(req.parametros_paso2 or {}, ensure_ascii=False),
        str(inf.get("titulo_propuesta") or ""),
        str(inf.get("resumen_ejecutivo") or ""),
        str(inf.get("arquitectura_tecnica_detallada") or ""),
        str(inf.get("procesos_dinamicos_proyecto") or ""),
    ]
    for ag in (req.agentes_ia or []):
        textos_fuente.append(
            f"{ag.nombre_arquetipo} {ag.objetivo_automatizacion} {ag.disparador} "
            f"{ag.sistemas_conectores} {ag.acoplamiento_voz_o_canal} {ag.nivel_hitl}"
        )

    blob = " ".join(textos_fuente).lower()
    flujos_casos: list[dict[str, Any]] = []

    if any(k in blob for k in ("arquitect", "ingenier", "medida", "plano", "especificacion", "especificación", "técnic", "tecnic")):
        flujos_casos.append({
            "caso": "Equipo Técnico (Arquitectura e Ingeniería)",
            "peso": 0.40,
            "capacidades_y_flujo": (
                "Revisión de medidas, consulta de planos/especificaciones y verificación de información técnica "
                "con validación humana (HITL) y control de consumo."
            ),
        })

    if any(k in blob for k in ("legal", "abogad", "ortograf", "gramatic", "gramátic", "jurídic", "juridic", "normativ", "contrato")):
        flujos_casos.append({
            "caso": "Equipo Legal",
            "peso": 0.30,
            "capacidades_y_flujo": (
                "Detección de errores ortográficos y gramaticales, apoyo en redacción y consulta de información "
                "con revisión jurídica humana (HITL) obligatoria."
            ),
        })

    if any(k in blob for k in ("comunicacion", "comunicación", "gestión social", "gestion social", "mercadeo", "marketing", "imagen", "imágenes", "presentacion", "presentación", "redes")):
        flujos_casos.append({
            "caso": "Equipo de Comunicación y Gestión Social",
            "peso": 0.30,
            "capacidades_y_flujo": (
                "Mercadeo, generación de imágenes, presentaciones y comunicaciones con control de presupuesto "
                "y aprobación humana (HITL) antes de publicar."
            ),
        })

    if not flujos_casos:
        for idx, ag in enumerate(req.agentes_ia or [], start=1):
            flujos_casos.append({
                "caso": ag.nombre_arquetipo or f"Caso Operativo #{idx}",
                "peso": 1.0 / max(1, len(req.agentes_ia or [])),
                "capacidades_y_flujo": (
                    f"{ag.objetivo_automatizacion} (disparador: {ag.disparador}; "
                    f"conectores: {ag.sistemas_conectores}; {ag.nivel_hitl})."
                ),
            })

    if not flujos_casos:
        _, herr_txt = _resumir_herramientas_y_nube(req)
        flujos_casos.append({
            "caso": "Operación del Alcance Configurado",
            "peso": 1.0,
            "capacidades_y_flujo": (
                f"Ejecución y automatización sobre {herr_txt or req.modulo_principal} "
                "con revisión humana (HITL) y seguimiento de costos."
            ),
        })

    suma_p = sum(float(f.get("peso") or 0.0) for f in flujos_casos) or 1.0
    for f in flujos_casos:
        f["peso"] = float(f.get("peso") or 0.0) / suma_p

    resumen_flujos = " | ".join(
        f"{f['caso']}: {f['capacidades_y_flujo']}" for f in flujos_casos
    )

    return {
        "flujos_por_caso": flujos_casos,
        "resumen_flujos_por_caso": resumen_flujos,
    }


def _extraer_licencias_gemini_solicitadas(req: SolicitudConsultoria) -> int:
    """Detecta automáticamente cuántas licencias de Gemini se solicitan en el caso."""
    blob = " ".join([
        req.contexto_cliente or "",
        req.documento_levantamiento_o_rfp or "",
        req.modelos_ia_base or "",
        ", ".join(req.herramientas_seleccionadas or []),
        json.dumps(req.parametros_paso2 or {}, ensure_ascii=False),
    ]).lower()

    if "gemini" not in blob:
        return 0

    patrones = [
        r"(\d+)\s*(?:licencias?|asientos?|cupos?|usuarios?)?\s*(?:de\s+)?gemini",
        r"gemini\s*(?:para|de|en)?\s*(\d+)\s*(?:personas?|usuarios?|licencias?|asientos?)?",
    ]
    for pat in patrones:
        m = re.search(pat, blob)
        if m:
            try:
                val = int(m.group(1))
                if val > 0:
                    return val
            except Exception:
                pass
    return 0


def _distribuir_enteros_proporcional(total: int, pesos: list[float]) -> list[int]:
    """Reparte un entero proporcionalmente según pesos conservando el total exacto."""
    if total <= 0 or not pesos:
        return [0 for _ in pesos]
    suma_pesos = sum(max(0.0, float(p)) for p in pesos) or 1.0
    norm = [max(0.0, float(p)) / suma_pesos for p in pesos]

    exactos = [total * w for w in norm]
    base = [int(x) for x in exactos]
    resto = total - sum(base)

    indices_orden = sorted(
        range(len(exactos)),
        key=lambda i: (exactos[i] - base[i], norm[i]),
        reverse=True,
    )
    for idx in indices_orden[:resto]:
        base[idx] += 1
    return base


def _pesos_por_tipo_proyecto(req: SolicitudConsultoria, areas: list[dict[str, Any]]) -> list[float]:
    """Ajusta los pesos proporcionales según el tipo de proyecto y las áreas detectadas."""
    pesos = [float(a.get("peso") or 1.0) for a in areas]
    mod_p = (req.modulo_principal or "").lower()
    ctx = (req.contexto_cliente or "").lower()

    if len(areas) > 1 and max(pesos) - min(pesos) < 1e-6:
        ajustados: list[float] = []
        for a in areas:
            nom = (a.get("departamento") or "").lower()
            w = 1.0
            if "técnic" in nom or "tecnic" in nom or "arquitect" in nom or "ingenier" in nom:
                w = 1.25
            elif "legal" in nom:
                w = 0.90
            elif "comunic" in nom or "mercadeo" in nom or "social" in nom:
                w = 0.85
            if "migrac" in mod_p or "migrac" in ctx:
                w *= 1.10 if ("técnic" in nom or "ti " in nom) else 0.95
            ajustados.append(w)
        return ajustados
    return pesos


def construir_distribucion_licencias_por_caso(
    req: SolicitudConsultoria,
    areas_detectadas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Distribuye licencias de Workspace y Gemini de forma manual por usuario o proporcional por ML."""
    modo_asig = (req.modo_asignacion_licencias or "ml_proporcional").strip().lower()
    manuales = req.asignaciones_manuales_licencias or []

    if modo_asig == "manual_por_usuario" and manuales:
        items_manuales: list[dict[str, Any]] = []
        tot_ws = 0
        tot_gem = 0
        tot_st = 0
        tot_sd = 0
        for idx, m in enumerate(manuales, start=1):
            cant_ws = max(0, int(m.licencias_workspace or 0))
            tiene_gem = 1 if m.licencia_gemini else 0
            plan_low = (m.plan_workspace or "").lower()
            st = cant_ws if "starter" in plan_low else 0
            sd = cant_ws if "standard" in plan_low else 0
            tot_ws += cant_ws
            tot_gem += tiene_gem
            tot_st += st
            tot_sd += sd
            items_manuales.append({
                "caso_o_area": (m.usuario_o_equipo or f"Usuario/Asignación #{idx}").strip(),
                "plan_workspace": m.plan_workspace or "Estándar",
                "licencias_workspace_total": cant_ws,
                "licencias_business_starter": st,
                "licencias_business_standard": sd,
                "licencias_gemini": tiene_gem,
                "proceso_y_automatizacion": f"Asignación manual ({m.plan_workspace})" + (" + Gemini" if tiene_gem else ""),
            })
        resumen = " | ".join(
            f"{x['caso_o_area']}: {x['licencias_workspace_total']} lic. ({x['plan_workspace']})"
            + (", 1 Gemini" if x["licencias_gemini"] else "")
            for x in items_manuales
        )
        return {
            "modo_asignacion": "manual_por_usuario",
            "total_usuarios_o_licencias": tot_ws,
            "total_licencias_business_starter": tot_st,
            "total_licencias_business_standard": tot_sd,
            "total_licencias_gemini": tot_gem,
            "desglose_por_caso": items_manuales,
            "resumen_reparto": resumen,
        }

    areas = areas_detectadas or [
        {"departamento": "Alcance General del Proyecto", "peso": 1.0, "proceso_y_automatizacion": ""}
    ]
    pesos = _pesos_por_tipo_proyecto(req, areas)
    total_usuarios = max(1, int(req.usuarios_estimados or 18))

    blob = " ".join([
        req.contexto_cliente or "",
        req.documento_levantamiento_o_rfp or "",
        json.dumps(req.parametros_paso2 or {}, ensure_ascii=False),
    ]).lower()

    tiene_9_starter_9_standard = (
        ("9" in blob and "starter" in blob and "standard" in blob)
        or (total_usuarios == 18 and "workspace" in blob and ("renovacion" in blob or "renovación" in blob))
    )

    if tiene_9_starter_9_standard:
        starter_por_area = _distribuir_enteros_proporcional(9, pesos)
        standard_por_area = _distribuir_enteros_proporcional(9, pesos)
        workspace_por_area = [starter_por_area[i] + standard_por_area[i] for i in range(len(areas))]
    else:
        starter_por_area = [0 for _ in areas]
        standard_por_area = [0 for _ in areas]
        workspace_por_area = _distribuir_enteros_proporcional(total_usuarios, pesos)

    gemini_total = _extraer_licencias_gemini_solicitadas(req)
    if gemini_total > total_usuarios:
        gemini_total = total_usuarios
    gemini_por_area = _distribuir_enteros_proporcional(gemini_total, pesos) if gemini_total > 0 else [0 for _ in areas]

    items_por_caso: list[dict[str, Any]] = []
    for i, ar in enumerate(areas):
        items_por_caso.append({
            "caso_o_area": ar.get("departamento") or f"Caso {i + 1}",
            "plan_workspace": "Starter / Standard" if tiene_9_starter_9_standard else "Según plan",
            "licencias_workspace_total": workspace_por_area[i],
            "licencias_business_starter": starter_por_area[i],
            "licencias_business_standard": standard_por_area[i],
            "licencias_gemini": gemini_por_area[i],
            "proceso_y_automatizacion": ar.get("proceso_y_automatizacion") or "",
        })

    resumen_partes = []
    for it in items_por_caso:
        detalle_lic = []
        if it["licencias_business_starter"] or it["licencias_business_standard"]:
            detalle_lic.append(
                f"{it['licencias_workspace_total']} Workspace ({it['licencias_business_starter']} Starter, {it['licencias_business_standard']} Standard)"
            )
        elif it["licencias_workspace_total"] > 0:
            detalle_lic.append(f"{it['licencias_workspace_total']} licencias")
        if it["licencias_gemini"] > 0:
            detalle_lic.append(f"{it['licencias_gemini']} Gemini")
        resumen_partes.append(f"{it['caso_o_area']}: {', '.join(detalle_lic)}")

    return {
        "modo_asignacion": "ml_proporcional",
        "total_usuarios_o_licencias": sum(workspace_por_area),
        "total_licencias_business_starter": sum(starter_por_area),
        "total_licencias_business_standard": sum(standard_por_area),
        "total_licencias_gemini": gemini_total,
        "desglose_por_caso": items_por_caso,
        "resumen_reparto": " | ".join(resumen_partes),
    }


def detectar_casos_y_areas_proyecto(
    req: SolicitudConsultoria,
    informe_parcial: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    mig = req.parametros_migracion or ParametrosMigracionInput()
    cs_p = req.parametros_ciberseguridad or ParametrosCiberseguridadInput()
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    ana = req.parametros_analitica_servidores_app or ParametrosAnaliticaServidoresAppInput()
    herramientas = _herramientas_explicitas_usuario(req)
    inf = informe_parcial or {}

    blob = " ".join([
        req.cliente_nombre or "",
        req.modulo_principal or "",
        " ".join(req.modulos_adicionales or []),
        req.tipo_proyecto_gitlab or "",
        req.bases_de_datos_y_sdlc or "",
        req.contexto_cliente or "",
        req.documento_levantamiento_o_rfp or "",
        json.dumps(req.parametros_paso2 or {}, ensure_ascii=False),
        ", ".join(herramientas),
        str(inf.get("titulo_propuesta") or ""),
        str(inf.get("resumen_ejecutivo") or ""),
        str(inf.get("arquitectura_tecnica_detallada") or ""),
    ]).lower()

    es_renov_sin_mig = _es_renovacion_sin_migracion(req)
    tiene_migracion = (
        not es_renov_sin_mig
        and bool(
            (mig.origen_infraestructura and "no aplica" not in mig.origen_infraestructura.lower())
            or (mig.destino_nube and "no aplica" not in mig.destino_nube.lower())
            or (mig.migracion_correo_licencias and "no aplica" not in mig.migracion_correo_licencias.lower())
            or (mig.cantidad_vms_o_nodos and mig.cantidad_vms_o_nodos > 0)
            or (mig.cantidad_buzones_o_licencias and mig.cantidad_buzones_o_licencias > 0)
            or ("migracion" in (req.tipo_proyecto_gitlab or "").lower())
            or any(k in blob for k in ("migrar", "migración", "migracion", "cutover", "lift & shift", "rehost", "replatform"))
        )
    )

    tiene_desarrollo_sdlc = bool(
        (req.tipo_proyecto_gitlab and req.tipo_proyecto_gitlab.strip())
        or ("gitlab" in blob)
        or ("github" in blob)
        or ("sdlc" in (req.modulo_principal or "").lower())
        or any(k in blob for k in ("ci/cd", "ciclo de desarrollo", "repositorio", "repositorios", "pipeline", "appsec", "sast", "sca", "devsecops"))
    )

    tiene_ciberseguridad = bool(
        req.gitlab_incluir_ciberseguridad
        or req.inyectar_ciberseguridad
        or bool(req.soluciones_ciberseguridad_evaluar)
        or (cs_p.endpoints_y_servidores and cs_p.endpoints_y_servidores > 0)
        or (cs_p.ingesta_logs_gb_dia and cs_p.ingesta_logs_gb_dia > 0)
        or any(m in [x.lower() for x in herramientas] for m in ("google security operations", "mandiant", "wiz", "crowdstrike", "microsoft sentinel", "aws waf", "cloud armor", "cloud ngfw"))
    )

    ag_info = analizar_casos_uso_agenticos(req)
    tiene_ml_predictivo = _solicita_ia_o_ml_explicito(req)

    flujos_info = extraer_flujos_desde_config_e_informe(req, inf)
    areas_detectadas: list[dict[str, Any]] = [
        {
            "departamento": f["caso"],
            "peso": f["peso"],
            "proceso_y_automatizacion": f["capacidades_y_flujo"],
        }
        for f in (flujos_info.get("flujos_por_caso") or [])
    ]

    capas_migracion_txt = ""
    if tiene_migracion:
        origen = _normalizar_nombre_herramienta(mig.origen_infraestructura) or ("GitHub" if "github" in blob else "Entorno origen")
        destino = _normalizar_nombre_herramienta(mig.destino_nube) or ("GitLab" if "gitlab" in blob else "Entorno destino")
        capas_migracion_txt = (
            f"Capas de Migración ({origen} → {destino}): "
            "1) Capa de Descubrimiento e Inventario (activos, dependencias, permisos, volúmenes y ventanas); "
            "2) Capa de Preparación y Seguridad (identidad, red/accesos, políticas y controles base); "
            "3) Capa de Replicación / Migración Piloto (pruebas funcionales, validación de integridad y ajustes); "
            "4) Capa de Corte (Cutover) y Reversión (sincronización final, conmutación controlada y plan de rollback); "
            "5) Capa de Estabilización y Optimización (monitoreo post-corte, control de costos y transferencia)."
        )

    ciclo_sdlc_txt = ""
    if tiene_desarrollo_sdlc:
        plat_sdlc = "GitLab" if "gitlab" in blob else (", ".join([h for h in herramientas if h in ("GitLab", "GitHub", "Checkmarx", "Snyk", "SonarQube")]) or "Plataforma SDLC")
        ciclo_sdlc_txt = (
            f"Ciclo de Desarrollo (SDLC con {plat_sdlc}): "
            "1) Planificación y Gestión de Trabajo (issues, épicas, hitos y trazabilidad de cambios); "
            "2) Control de Código y Ramas (repositorios, ramas protegidas, merge/pull requests y revisión por pares); "
            "3) Integración Continua / CI (compilación automatizada, pruebas unitarias/integración y validaciones"
            + (" + escaneos de seguridad/AppSec" if tiene_ciberseguridad else "")
            + "); "
            "4) Despliegue Continuo / CD (entornos de prueba y producción, aprobaciones/HITL y despliegue controlado); "
            "5) Operación y Retroalimentación (observabilidad, registro de incidentes, rollback y mejora continua)."
        )

    proceso_ciber_txt = ""
    if tiene_ciberseguridad:
        proceso_ciber_txt = (
            "Proceso Consultivo y Operativo de Ciberseguridad: "
            "1) Identificación de Activos y Riesgos (inventario de endpoints/servidores, cargas cloud, identidades y logs); "
            "2) Diseño y Aplicación de Controles (mínimo privilegio, MFA, cifrado, segmentación y políticas); "
            "3) Detección, Respuesta y Validación (monitoreo de eventos, contención, pruebas/ejercicios y plan de respuesta); "
            "4) Gobierno y Cumplimiento Continuo (alineación con ISO/IEC 27001, ISO 41001 y TOGAF, auditoría y mejora)."
        )

    proceso_ml_txt = ""
    if tiene_ml_predictivo:
        proceso_ml_txt = (
            f"Proceso del Motor y ML Predictivo: "
            f"1) Ingesta y Preparación de Datos ({ana.tipo_objetivo}, {ana.metricas_y_senales}); "
            f"2) Predicción y Motor ({mlp.variable_o_evento_objetivo}, horizonte {mlp.horizonte_prediccion}, {mlp.volumen_predicciones_mes} pred./mes); "
            f"3) Validación y Revisión Humana (HITL ante desvíos o decisiones críticas); "
            f"4) Monitoreo de Drift y Reentrenamiento ({mlp.estrategia_drift_y_reentrenamiento})."
        )

    return {
        "es_renovacion_sin_migracion": es_renov_sin_mig,
        "tiene_migracion": tiene_migracion,
        "tiene_desarrollo_sdlc": tiene_desarrollo_sdlc,
        "tiene_ciberseguridad": tiene_ciberseguridad,
        "tiene_ml_predictivo": tiene_ml_predictivo,
        "tiene_casos_agenticos": bool(ag_info.get("tiene_casos_agenticos")),
        "casos_agenticos": ag_info.get("casos_agenticos") or [],
        "proceso_agentico_txt": ag_info.get("resumen_casos_agenticos") or "",
        "areas_detectadas": areas_detectadas,
        "resumen_flujos_por_caso": flujos_info.get("resumen_flujos_por_caso") or "",
        "capas_migracion_txt": capas_migracion_txt,
        "ciclo_sdlc_txt": ciclo_sdlc_txt,
        "proceso_ciber_txt": proceso_ciber_txt,
        "proceso_ml_txt": proceso_ml_txt,
    }


def _construir_mermaid_por_caso(
    req: SolicitudConsultoria,
    det: dict[str, Any],
    raw_arq: str,
    raw_flujo: str,
) -> tuple[str, str]:
    nube, herr_txt = _resumir_herramientas_y_nube(req)
    nube_lbl = _sanear_etiqueta_mermaid(nube)
    herr_lbl = _sanear_etiqueta_mermaid(herr_txt)[:45]
    cli_lbl = _sanear_etiqueta_mermaid(req.cliente_nombre)[:30]
    reparto = construir_distribucion_licencias_por_caso(req, det.get("areas_detectadas") or [])

    arq_limpio = _limpiar_mermaid(raw_arq, "arquitectura")
    flujo_limpio = _limpiar_mermaid(raw_flujo, "flujo")

    if "subgraph " not in arq_limpio and not raw_arq.strip():
        reparto_lbl = _sanear_etiqueta_mermaid(reparto.get("resumen_reparto") or f"{req.usuarios_estimados} Usuarios")[:48]
        arq_limpio = (
            "flowchart TD\n"
            f'  subgraph Cliente["{cli_lbl} Alcance"]\n'
            f'    USR["{reparto_lbl}"]:::azul\n'
            '  end\n'
            f'  subgraph Solucion["{nube_lbl} y Solucion"]\n'
            f'    SOL["{herr_lbl}"]:::ambar\n'
            '    GOV["ISO 27001 · ISO 41001 · TOGAF"]:::verde\n'
            '  end\n'
            '  USR -->|"Operacion y HITL"| SOL\n'
            '  SOL -->|"Gobierno y Control"| GOV\n'
            '  classDef azul fill:#EFF6FF,stroke:#3B82F6,stroke-width:2px,color:#0F172A;\n'
            '  classDef ambar fill:#FFFBEB,stroke:#F59E0B,stroke-width:2px,color:#0F172A;\n'
            '  classDef verde fill:#ECFDF5,stroke:#10B981,stroke-width:2px,color:#0F172A;'
        )

    if not raw_flujo.strip() or len(flujo_limpio.splitlines()) > 14:
        if det.get("tiene_migracion"):
            flujo_limpio = (
                "flowchart LR\n"
                '  A["1. Inventario y Capas"]:::azul --> B["2. Entorno y Seguridad"]:::ambar\n'
                '  B --> C["3. Piloto y Cutover HITL"]:::indigos\n'
                '  C --> D["4. Estabilizacion y Cierre"]:::verde\n'
                '  classDef azul fill:#EFF6FF,stroke:#3B82F6,stroke-width:2px,color:#0F172A;\n'
                '  classDef ambar fill:#FFFBEB,stroke:#F59E0B,stroke-width:2px,color:#0F172A;\n'
                '  classDef indigos fill:#EEF2FF,stroke:#6366F1,stroke-width:2px,color:#0F172A;\n'
                '  classDef verde fill:#ECFDF5,stroke:#10B981,stroke-width:2px,color:#0F172A;'
            )
        elif det.get("tiene_desarrollo_sdlc"):
            flujo_limpio = (
                "flowchart LR\n"
                '  A["1. Planificacion y Ramas"]:::azul --> B["2. CI y Validaciones"]:::ambar\n'
                '  B --> C["3. Despliegue y HITL"]:::indigos\n'
                '  C --> D["4. Operacion y Mejora"]:::verde\n'
                '  classDef azul fill:#EFF6FF,stroke:#3B82F6,stroke-width:2px,color:#0F172A;\n'
                '  classDef ambar fill:#FFFBEB,stroke:#F59E0B,stroke-width:2px,color:#0F172A;\n'
                '  classDef indigos fill:#EEF2FF,stroke:#6366F1,stroke-width:2px,color:#0F172A;\n'
                '  classDef verde fill:#ECFDF5,stroke:#10B981,stroke-width:2px,color:#0F172A;'
            )
        elif det.get("tiene_ciberseguridad"):
            flujo_limpio = (
                "flowchart LR\n"
                '  A["1. Activos y Riesgos"]:::azul --> B["2. Controles ISO 27001"]:::ambar\n'
                '  B --> C["3. Respuesta y HITL"]:::indigos\n'
                '  C --> D["4. Auditoria y Cierre"]:::verde\n'
                '  classDef azul fill:#EFF6FF,stroke:#3B82F6,stroke-width:2px,color:#0F172A;\n'
                '  classDef ambar fill:#FFFBEB,stroke:#F59E0B,stroke-width:2px,color:#0F172A;\n'
                '  classDef indigos fill:#EEF2FF,stroke:#6366F1,stroke-width:2px,color:#0F172A;\n'
                '  classDef verde fill:#ECFDF5,stroke:#10B981,stroke-width:2px,color:#0F172A;'
            )
        else:
            flujo_limpio = (
                "flowchart LR\n"
                '  A["1. Empezar y Licencias"]:::azul --> B["2. Aprobar y Configurar"]:::ambar\n'
                '  B --> C["3. Flujos y Revision HITL"]:::indigos\n'
                '  C --> D["4. Capacitacion y Cierre"]:::verde\n'
                '  classDef azul fill:#EFF6FF,stroke:#3B82F6,stroke-width:2px,color:#0F172A;\n'
                '  classDef ambar fill:#FFFBEB,stroke:#F59E0B,stroke-width:2px,color:#0F172A;\n'
                '  classDef indigos fill:#EEF2FF,stroke:#6366F1,stroke-width:2px,color:#0F172A;\n'
                '  classDef verde fill:#ECFDF5,stroke:#10B981,stroke-width:2px,color:#0F172A;'
            )

    return arq_limpio, flujo_limpio


def _construir_prompts_desde_informe(
    req: SolicitudConsultoria,
    titulo: str,
    resumen: str,
    arq_txt: str,
    ciber_txt: str,
) -> tuple[str, str]:
    nube, herr_txt = _resumir_herramientas_y_nube(req)
    base_resumen = _sanear_etiqueta_mermaid((resumen or arq_txt or titulo)[:180])
    inf_ctx = {
        "titulo_propuesta": titulo,
        "resumen_ejecutivo": resumen,
        "arquitectura_tecnica_detallada": arq_txt,
    }
    det = detectar_casos_y_areas_proyecto(req, inf_ctx)
    reparto = construir_distribucion_licencias_por_caso(req, det.get("areas_detectadas") or [])

    ramas_casos = []
    for item in (reparto.get("desglose_por_caso") or []):
        nombre_c = _sanear_etiqueta_mermaid(item.get("caso_o_area") or "Caso")
        proc_c = _sanear_etiqueta_mermaid(item.get("proceso_y_automatizacion") or "Flujo con HITL")
        lic_gem = int(item.get("licencias_gemini") or 0)
        lic_ws = int(item.get("licencias_workspace_total") or 0)
        tag_lic = []
        if lic_ws > 0:
            tag_lic.append(f"{lic_ws} licencias")
        if lic_gem > 0:
            tag_lic.append(f"{lic_gem} Gemini")
        lic_str = f" ({', '.join(tag_lic)})" if tag_lic else ""
        ramas_casos.append(f"{nombre_c}{lic_str}: {proc_c}")

    if det.get("tiene_casos_agenticos") and det.get("proceso_agentico_txt"):
        ramas_casos.append(_sanear_etiqueta_mermaid(det["proceso_agentico_txt"]))

    ramas_txt = " ; ".join(ramas_casos) if ramas_casos else "Flujos por caso con HITL y control de costos"

    if det.get("tiene_migracion"):
        enfoque_flujo = f"1) Descubrimiento y capas, 2) Aprobación y seguridad, 3) Ejecución por caso ({ramas_txt}) con HITL, 4) Cutover, capacitación y cierre"
    elif det.get("tiene_desarrollo_sdlc"):
        enfoque_flujo = f"1) Planificación y ramas, 2) Aprobación y CI, 3) Ejecución por caso ({ramas_txt}) con HITL, 4) Despliegue, capacitación y cierre"
    elif det.get("tiene_ciberseguridad"):
        enfoque_flujo = f"1) Activos y riesgos, 2) Aprobación y controles ISO/IEC 27001, 3) Ejecución por caso ({ramas_txt}) con HITL, 4) Auditoría, capacitación y cierre"
    else:
        enfoque_flujo = (
            f"1) Empezar (diagnóstico, requisitos y reparto: {_sanear_etiqueta_mermaid(reparto.get('resumen_reparto') or '')}), "
            f"2) Aprobar (alcance, costos y HITL), "
            f"3) Ejecutar flujos por caso ({ramas_txt}) con revisión humana (HITL) y monitoreo de costos, "
            f"4) Terminar (capacitación y cierre)"
        )

    prompt_arq = (
        f"Diagrama de arquitectura en español sobre fondo blanco (#FFFFFF) para '{_sanear_etiqueta_mermaid(titulo)}' "
        f"de {req.cliente_nombre}. Muestra los componentes reales del proyecto ({herr_txt}, {nube}), "
        f"el reparto de licencias ({_sanear_etiqueta_mermaid(reparto.get('resumen_reparto') or '')}), "
        f"controles de seguridad y gobierno (ISO/IEC 27001, ISO 41001, TOGAF) y relación con los casos de uso. "
        f"Resumen: {base_resumen}."
    )
    prompt_flujo = (
        f"Diagrama de flujo operativo funcional en español sobre fondo blanco (#FFFFFF) para {req.cliente_nombre} ({herr_txt}). "
        f"Muestra en orden: {enfoque_flujo}."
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
        "precio_publico_o_ref": f"Estimación referencial en USD; hora de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr",
    }


def construir_flujos_y_costos_por_departamento(
    req: SolicitudConsultoria,
    tco_base: float,
    tco_blindado: float,
    factor_margen: float,
    areas_base: Optional[list[dict[str, Any]]] = None,
) -> list[dict[str, Any]]:
    areas = areas_base if areas_base is not None else (detectar_casos_y_areas_proyecto(req).get("areas_detectadas") or [])
    reparto = construir_distribucion_licencias_por_caso(req, areas)
    items_reparto = reparto.get("desglose_por_caso") or []
    usuarios_tot = max(1, int(req.usuarios_estimados or 18))

    resultado: list[dict[str, Any]] = []
    acum_base = 0.0
    acum_margen = 0.0

    for idx, ar in enumerate(areas):
        peso = float(ar.get("peso") or 1.0)
        if idx < len(areas) - 1:
            c_base = round(tco_base * peso, 2)
            c_marg = round(tco_blindado * peso, 2)
            acum_base += c_base
            acum_margen += c_marg
        else:
            c_base = round(max(0.0, tco_base - acum_base), 2)
            c_marg = round(max(0.0, tco_blindado - acum_margen), 2)

        horas_eq = round(c_base / TARIFA_HORA_SERVICIO_USD, 2) if TARIFA_HORA_SERVICIO_USD > 0 else 0.0
        item_r = items_reparto[idx] if idx < len(items_reparto) else {}
        usuarios_eq = int(item_r.get("licencias_workspace_total") or 0) or (
            max(1, round(usuarios_tot * peso)) if len(areas) > 1 else usuarios_tot
        )
        lic_gem = int(item_r.get("licencias_gemini") or 0)
        nota_gem = f" · Licencias Gemini asignadas: {lic_gem}" if lic_gem > 0 else ""

        resultado.append({
            "departamento": ar["departamento"],
            "usuarios_estimados": usuarios_eq,
            "licencias_gemini": lic_gem,
            "proceso_y_automatizacion": f"{ar['proceso_y_automatizacion']}{nota_gem}",
            "horas_servicio_equivalentes": horas_eq,
            "tarifa_hora_servicio_usd": TARIFA_HORA_SERVICIO_USD,
            "costo_estimado_base_usd": c_base,
            "costo_estimado_con_margen_usd": c_marg,
            "factor_margen_aplicado": round(factor_margen, 4),
        })

    return resultado


def construir_capacitacion_y_cronograma(req: SolicitudConsultoria) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    seleccionadas = _herramientas_explicitas_usuario(req)
    herr_str = ", ".join(seleccionadas) if seleccionadas else "Solución configurada"
    det = detectar_casos_y_areas_proyecto(req)

    capacitacion = [
        {
            "modulo": "Módulo 1 · Operación Diaria y Flujos por Caso/Área (con HITL)",
            "duracion": "1.5 horas (práctica)",
            "contenido": (
                f"Uso diario sobre {herr_str}, flujos aplicables al caso de uso, "
                "puntos de revisión humana (HITL) y control de consumo/presupuesto."
            ),
        },
        {
            "modulo": "Módulo 2 · Seguridad, Privacidad y Cumplimiento (ISO/IEC 27001)",
            "duracion": "1 hora",
            "contenido": (
                "Controles de acceso, autenticación, protección de información, cumplimiento de ISO/IEC 27001, "
                "ISO 41001 y TOGAF y prevención de exposición de datos sensibles."
            ),
        },
        {
            "modulo": "Módulo 3 · Administración, Costos y Contingencia",
            "duracion": "1.5 horas (taller)",
            "contenido": (
                f"Gestión de licencias/pool vs. consumo, control presupuestario, tarifa de servicio (${TARIFA_HORA_SERVICIO_USD:,.2f}/hr) "
                "y procedimientos de soporte o reversión."
            ),
        },
    ]

    if bool(det.get("es_renovacion_sin_migracion")):
        cronograma = [
            {
                "fase": "1. Empezar · Validación de Licencias, Pool y Alcance",
                "duracion": "Días 1–2",
                "actividades": f"Confirmar {req.usuarios_estimados} licencias/asientos, asignación por equipo/área, permisos y requisitos previos.",
                "entregable": "Matriz de licencias, alcance y accesos aprobada.",
            },
            {
                "fase": "2. Aprobar y Configurar · Flujos Económicos y Piloto HITL",
                "duracion": "Días 3–5",
                "actividades": f"Aprobar alcance y costos, configurar políticas y flujos de bajo costo en {herr_str} y probar con revisión humana.",
                "entregable": "Alcance aprobado, entorno configurado y pilotos validados.",
            },
            {
                "fase": "3. Terminar · Capacitación (4 Horas), Despliegue y Cierre",
                "duracion": "Días 6–8",
                "actividades": "Impartir los 3 módulos de capacitación (4 horas totales), activar operación y validar control de costos.",
                "entregable": "Capacitación completada, acta de entrega y soporte activo.",
            },
        ]
    elif bool(det.get("tiene_migracion")):
        cronograma = [
            {
                "fase": "1. Empezar · Descubrimiento, Capas de Migración y Diseño",
                "duracion": "Semanas 1–2",
                "actividades": f"Relevar inventario, capas de migración y licencias/consumo en {herr_str}; definir arquitectura y plan de corte.",
                "entregable": "Documento de arquitectura, capas de migración y plan de corte.",
            },
            {
                "fase": "2. Aprobar y Preparar · Validación, Seguridad y Piloto",
                "duracion": "Semanas 3–4",
                "actividades": "Aprobar plan y costos, configurar seguridad y entorno, ejecutar migración piloto y validar con HITL.",
                "entregable": "Aprobación formal, piloto validado y plan de reversión.",
            },
            {
                "fase": "3. Terminar · Corte Controlado, Capacitación (4 Horas) y Cierre",
                "duracion": "Semanas 5–6",
                "actividades": "Ejecutar oleadas de corte, impartir módulos de capacitación (4 horas totales), estabilizar y activar soporte.",
                "entregable": "Producción operativa, capacitación completada y acta de cierre.",
            },
        ]
    else:
        cronograma = [
            {
                "fase": "1. Empezar · Diagnóstico, Requisitos Previos y Alcance",
                "duracion": "Semana 1",
                "actividades": f"Validar alcance, licencias/pool vs. consumo, arquitectura y requisitos previos sobre {herr_str}.",
                "entregable": "Diagnóstico y alcance inicial aprobados.",
            },
            {
                "fase": "2. Aprobar y Construir · Implementación, Controles y Pruebas",
                "duracion": "Semanas 2–3",
                "actividades": "Aprobar diseño y costos, implementar solución/flujos/controles y ejecutar pruebas con revisión humana.",
                "entregable": "Solución implementada y pruebas aprobadas.",
            },
            {
                "fase": "3. Terminar · Capacitación (4 Horas), Entrega y Soporte",
                "duracion": "Semana 4 y seguimiento",
                "actividades": "Impartir módulos de capacitación (4 horas totales), entregar operación y activar soporte acordado.",
                "entregable": "Entrega formal, capacitación y soporte activo.",
            },
        ]

    return capacitacion, cronograma


def construir_manual_y_tdr(req: SolicitudConsultoria) -> dict[str, Any]:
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
    det = detectar_casos_y_areas_proyecto(req)
    capacitacion, cronograma = construir_capacitacion_y_cronograma(req)

    requisitos_cliente: list[str] = [
        f"1. Empezar — Accesos y permisos: cuentas administrativas o de servicio con roles necesarios en {herr_str} y designación de un responsable del proyecto por {req.cliente_nombre}.",
        "2. Empezar — Identidad, red y seguridad: confirmación de políticas de acceso/MFA, dominios/DNS o repositorios/endpoints necesarios y canal seguro para credenciales (sin enviar secretos por texto plano).",
        f"3. Aprobar — Licencias/pool, consumo y presupuesto: confirmación de asientos, planes o pool de licencias, {req.usuarios_estimados} usuarios estimados, límites de consumo y aprobación de alcance/costos.",
        "4. Terminar — Validación humana y criterios de aceptación: definición de usuarios piloto, puntos de revisión humana (HITL), criterios de aceptación de entrega y plan de capacitación.",
    ]

    pasos_sin_experiencia = [
        "Paso 1 (Empezar): reúne los datos básicos antes de empezar (usuarios/equipos, licencias o pool y persona que aprobará).",
        "Paso 2 (Aprobar): revisa y aprueba el alcance, los costos/TCO y los puntos de revisión humana antes de activar cambios.",
        "Paso 3 (Probar): prueba primero con un grupo pequeño o piloto antes de extender a todos, verificando resultados con revisión humana.",
        "Paso 4 (Terminar): completa la capacitación (4 horas en 3 módulos) y pide apoyo si hay dudas antes de operar en firme.",
    ]

    pasos_especialista = [
        f"1. Gobernanza, RBAC y políticas: configurar roles/unidades organizacionales, políticas de acceso, MFA y controles alineados con ISO/IEC 27001, ISO 41001 y TOGAF sobre {herr_str}.",
        f"2. Parametrización de licencias/pool, flujos y motor: provisionar/renovar licencias o pool, configurar flujos/capas/pipelines y, si aplica, ajustar motor/ML o seguridad (horas de servicio ref. ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr).",
        "3. Pruebas técnicas, seguridad y HITL: validar permisos, manejo de errores, controles de consumo y puntos de revisión humana antes de pasar a producción.",
        "4. Activación, telemetría y rollback: ejecutar la puesta en marcha controlada, verificar métricas/costos y mantener procedimiento de reversión o ajuste documentado.",
    ]

    if bool(det.get("es_renovacion_sin_migracion")):
        pasos_instalacion = [
            "1. Revisión de licencias actuales y padrón: verificar cantidades por plan/edición, vigencia, licencias/pool y distribución por área sin realizar migración de buzones entre suites.",
            f"2. Renovación y ajuste de políticas: confirmar la renovación de {req.usuarios_estimados} licencias, ajustar roles/permisos y configurar las automatizaciones económicas por área sobre {herr_str}.",
            "3. Pruebas con revisión humana (HITL): validar casos reales por área verificando calidad, precisión y bajo consumo.",
            "4. Capacitación (4 horas) y cierre: impartir los módulos de capacitación, confirmar el seguimiento de costos/consumo y entregar la documentación operativa.",
        ]
        recomendacion_instalacion = (
            "Al tratarse de renovación con automatización económica y sin migración de plataforma, prioriza la validación "
            "de licencias/pool, flujos por área con revisión humana (HITL) y control estricto de costos."
        )
    elif bool(det.get("tiene_migracion")):
        origen = _normalizar_nombre_herramienta(mig.origen_infraestructura) or ("GitHub" if tipo_gl == "migracion_github_a_gitlab" else "Entorno origen")
        destino = _normalizar_nombre_herramienta(mig.destino_nube) or ("GitLab" if tipo_gl == "migracion_github_a_gitlab" else "Destino")
        pasos_instalacion = [
            f"1. Descubrimiento y preparación ({origen} → {destino}): inventariar activos/repositorios/buzones, dependencias, permisos y ventanas de corte.",
            f"2. Configuración en {destino} y seguridad: preparar entorno, identidad/accesos, controles y flujos/pipelines sobre {herr_str}.",
            "3. Piloto, pruebas y cutover: ejecutar migración piloto, validar con revisión humana y realizar el corte controlado con plan de reversión.",
            "4. Capacitación (4 horas), estabilización y soporte: capacitar a los equipos, monitorear operación/consumo y activar el soporte.",
        ]
        recomendacion_instalacion = (
            f"Ejecutar la migración de {origen} a {destino} por capas y oleadas (piloto primero y corte controlado después), "
            "manteniendo plan de reversión documentado."
        )
    else:
        pasos_instalacion = [
            f"1. Preparación de entorno, licencias/pool y controles: configurar accesos, permisos, licencias/pool y controles base sobre {herr_str}.",
            "2. Implementación de flujos, ciclo SDLC/motor y/o seguridad: desplegar la configuración solicitada según los casos de uso del proyecto.",
            "3. Pruebas integrales y revisión humana: probar escenarios reales, validar controles y verificar límites de consumo.",
            "4. Capacitación (4 horas), operación y soporte: ejecutar el plan de capacitación, pasar a operación y dar seguimiento con soporte.",
        ]
        recomendacion_instalacion = (
            f"Validar primero en entorno piloto o grupo acotado sobre {herr_str} antes de extender a toda la organización."
        )

    tdr_licitacion = {
        "objeto_y_alcance": (
            f"Contratar la provisión/renovación, implementación, capacitación (4 horas en 3 módulos) y soporte para {req.cliente_nombre} "
            f"bajo modalidad {req.modalidad_proyecto or 'Greenfield (1.0x)'} y horizonte de {req.horizonte_meses} meses, "
            f"cubriendo {req.usuarios_estimados} usuarios/asientos y el alcance solicitado ({herr_str}), con horas de servicio de referencia a ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr."
        ),
        "requisitos_tecnicos_minimos": (
            f"Soporte sobre {herr_str}, separación clara entre licencias/pool y consumo variable"
            + (f", capacidad para {mlp.volumen_predicciones_mes} predicciones/mes y {ana.cantidad_servidores_o_apps} {ana.tipo_objetivo}" if bool(det.get("tiene_ml_predictivo")) else "")
            + (f", cobertura de {cs_p.endpoints_y_servidores} endpoints/servidores y {cs_p.ingesta_logs_gb_dia} GB/día de logs" if bool(det.get("tiene_ciberseguridad")) else "")
            + ", alineación con ISO/IEC 27001, ISO 41001 y TOGAF."
        ),
        "entregables_exigidos": [
            f"Informe de consultoría de inicio a cierre (empezar, aprobar y terminar) con arquitectura, casos de uso/capas/SDLC, implementación y soporte (${TARIFA_HORA_SERVICIO_USD:,.2f}/hr), costos/TCO y recomendaciones.",
            "Manual de implementación (aparte y completo) con requisitos previos, pasos para usuarios sin experiencia y especialistas, capacitación (4 horas) y cronograma.",
            "Evidencias de pruebas, validación humana (HITL) y acta de entrega operativa.",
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
            f"Dimensionada con factor {factor_aprendido:.2f}x según los casos de uso detectados "
            "y el control de presupuesto/consumo configurado."
        )
        recomendaciones_herramientas.append({
            "herramienta": nombre,
            "accion_evolucion": "Adaptar y mantener según uso real",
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
    det = detectar_casos_y_areas_proyecto(req, raw)
    reparto_licencias = construir_distribucion_licencias_por_caso(req, det.get("areas_detectadas") or [])
    es_renov = bool(det.get("es_renovacion_sin_migracion"))
    tiene_mig = bool(det.get("tiene_migracion"))
    tiene_sdlc = bool(det.get("tiene_desarrollo_sdlc"))
    tiene_ciber = bool(det.get("tiene_ciberseguridad"))
    incluye_ml = bool(det.get("tiene_ml_predictivo"))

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
        horas_serv_fila = round((impl + sop_m * meses) / TARIFA_HORA_SERVICIO_USD, 2) if TARIFA_HORA_SERVICIO_USD > 0 else 0.0

        desglose_herramientas.append({
            "herramienta_o_servicio": nombre_h,
            "modulo_y_nube": modulo_h,
            "formato_licenciamiento": info_m["licenciamiento"],
            "tarifa_publica_o_ref": info_m["precio_publico_o_ref"],
            "rol_y_proceso_implementacion": modulo_h,
            "horas_servicio_ref": horas_serv_fila,
            "tarifa_hora_servicio_usd": TARIFA_HORA_SERVICIO_USD,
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
    tco_blindado_todo_margen = round((total_impl + total_cons_h + total_sop_h) * factor_margen, 2)

    horas_impl_tot = round(total_impl / TARIFA_HORA_SERVICIO_USD, 2) if TARIFA_HORA_SERVICIO_USD > 0 else 0.0
    horas_sop_tot = round(total_sop_h / TARIFA_HORA_SERVICIO_USD, 2) if TARIFA_HORA_SERVICIO_USD > 0 else 0.0

    departamentos_detalle = construir_flujos_y_costos_por_departamento(
        req=req,
        tco_base=tco_base,
        tco_blindado=tco_blindado_todo_margen,
        factor_margen=factor_margen,
        areas_base=det.get("areas_detectadas") or [],
    )

    ml_p = req.parametros_mlops or ParametrosMLOpsInput()
    mlp = req.parametros_ml_predictivo or ParametrosMLPredictivoInput()
    ana = req.parametros_analitica_servidores_app or ParametrosAnaliticaServidoresAppInput()
    cs_p = req.parametros_ciberseguridad or ParametrosCiberseguridadInput()

    tiene_ciber_o_sdlc = tiene_ciber or tiene_sdlc

    titulo_limpio = _limpiar_texto_latex_simple(
        str(raw.get("titulo_propuesta") or f"Informe de Consultoría · {req.cliente_nombre}")
    )
    resumen_limpio = _limpiar_texto_latex_simple(str(raw.get("resumen_ejecutivo") or ""))
    arq_limpio = _limpiar_texto_latex_simple(str(raw.get("arquitectura_tecnica_detallada") or ""))

    partes_procesos = []
    if reparto_licencias.get("resumen_reparto"):
        partes_procesos.append(f"Reparto de Licencias: {reparto_licencias['resumen_reparto']}")
    if det.get("resumen_flujos_por_caso"):
        partes_procesos.append(f"Flujos por Caso: {det['resumen_flujos_por_caso']}")
    if det.get("proceso_agentico_txt"):
        partes_procesos.append(str(det["proceso_agentico_txt"]))
    if det.get("capas_migracion_txt"):
        partes_procesos.append(str(det["capas_migracion_txt"]))
    if det.get("ciclo_sdlc_txt"):
        partes_procesos.append(str(det["ciclo_sdlc_txt"]))
    if det.get("proceso_ciber_txt"):
        partes_procesos.append(str(det["proceso_ciber_txt"]))
    if det.get("proceso_ml_txt"):
        partes_procesos.append(str(det["proceso_ml_txt"]))
    procesos_dinamicos_txt = " | ".join(partes_procesos)

    ciber_limpio = (
        _limpiar_texto_latex_simple(str(raw.get("esquema_ciberseguridad_aplicado") or ""))
        if tiene_ciber_o_sdlc
        else "Se aplican controles base de seguridad y gobierno alineados con ISO/IEC 27001, ISO 41001 y TOGAF."
    )
    sistemas_txt = (
        _limpiar_texto_latex_simple(str(raw.get("sistemas_agenticos_mlops_y_datos") or ""))
        if incluye_ml
        else "No se solicitaron componentes de ML predictivo ni MLOps en este alcance."
    )
    mig_raw = _limpiar_texto_latex_simple(str(raw.get("migracion_y_continuidad_drp_resumen") or ""))
    mig_txt = (
        str(det.get("capas_migracion_txt"))
        if tiene_mig
        else (
            "Continuidad y DRP: No aplica migración ni sitio alterno (DRP) adicional para este proyecto."
            if (sin_dr or es_renov) and not mig_raw
            else mig_raw
        )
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
    arq_mermaid_final, flujo_mermaid_final = _construir_mermaid_por_caso(
        req=req,
        det=det,
        raw_arq=str(raw.get("diagrama_mermaid") or ""),
        raw_flujo=str(raw.get("diagrama_flujo_mermaid") or ""),
    )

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
        f"Implementación: ${total_impl:,.2f} USD (~{horas_impl_tot:g} hrs a ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr) · "
        f"Soporte ({meses}m): ${total_sop_h:,.2f} USD (~{horas_sop_tot:g} hrs a ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr) · "
        f"TCO Base: ${tco_base:,.2f} USD · TCO con margen {margen_lbl} (consumo): ${tco_blindado:,.2f} USD · "
        f"TCO con margen {margen_lbl} (todo el proyecto): ${tco_blindado_todo_margen:,.2f} USD."
    )
    resumen_rubros_consistente = f"{rubro_1_limpio} | {rubro_3_limpio}"

    herr_nombres = ", ".join([x["herramienta_o_servicio"] for x in desglose_herramientas]) or "la solución configurada"
    detalle_implementacion_consultoria = (
        f"Implementación ({herr_nombres}, tarifa de referencia ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr, ~{horas_impl_tot:g} hrs equivalentes / "
        f"${total_impl:,.2f} USD): comprende validación de requisitos previos, configuración de licencias/pool, políticas de seguridad, "
        f"flujos/procesos del caso y pruebas de aceptación "
        f"({'en modalidad llave en mano' if req.llave_en_mano else 'por fases/alcance definido'})."
    )
    detalle_soporte_consultoria = (
        f"Soporte y Operación ({herr_nombres}, horizonte {meses} meses, tarifa de referencia ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr, "
        f"~{horas_sop_tot:g} hrs equivalentes / ${total_sop_h:,.2f} USD): cubre seguimiento de operación, resolución de incidencias "
        f"conforme a SLAs, control de licencias/pool y consumo, revisión periódica de políticas y acompañamiento posterior a la capacitación."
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
            "Empezar validando requisitos previos, licencias/pool y límites de consumo antes de ejecutar cambios.",
            "Aprobar formalmente el alcance, los costos/TCO y los puntos de revisión humana (HITL) antes de pasar a operación general.",
            f"Terminar cada etapa con pruebas, capacitación (4 horas en 3 módulos), seguimiento bajo la tarifa de ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr y revisión periódica del margen y consumo.",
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
                "linea_ciberseguridad": "Ciberseguridad / AppSec / SDLC Seleccionada",
                "parametros_caso_negocio": (
                    f"{cs_p.endpoints_y_servidores} endpoints/servidores, "
                    f"{cs_p.cargas_cloud_y_contenedores} cargas cloud, "
                    f"{cs_p.ingesta_logs_gb_dia} GB/día logs ({cs_p.retencion_logs_dias}d)"
                ),
                "estandar_y_metodologia": (
                    f"Marco/Estándar: ISO/IEC 27001, ISO 41001 y TOGAF · Alcance: {cs_p.alcance_pentesting}"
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
        "modo_asignacion_licencias": reparto_licencias.get("modo_asignacion", "ml_proporcional"),
        "es_preset_orientativo": req.es_preset_orientativo,
        "llave_en_mano": bool(req.llave_en_mano),
        "tipo_proyecto_gitlab": tipo_gl or None,
        "gitlab_incluir_ciberseguridad": con_ciber_gl,
        "modalidad_proyecto": req.modalidad_proyecto or f"Factor {factor_mod}x",
        "modulo_principal": req.modulo_principal,
        "usuarios_estimados": req.usuarios_estimados,
        "horizonte_meses": meses,
        "tarifa_hora_servicio_usd": TARIFA_HORA_SERVICIO_USD,
        "casos_detectados": det,
        "distribucion_licencias_por_caso": reparto_licencias,
        "ml_predictivo": ml_predictivo_detalle[0] if ml_predictivo_detalle else {},
        "evolucion_herramientas": evolucion_ml,
        "desglose_costos_por_departamento": departamentos_detalle,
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
        "modo_asignacion_licencias": reparto_licencias.get("modo_asignacion", "ml_proporcional"),
        "es_preset_orientativo": req.es_preset_orientativo,
        "llave_en_mano": bool(req.llave_en_mano),
        "tipo_proyecto_gitlab": tipo_gl or None,
        "gitlab_incluir_ciberseguridad": con_ciber_gl,
        "rol_operador": req.rol_operador or "tenant_user",
        "usuario_nombre": req.usuario_nombre or "",
        "usuario_cargo": req.usuario_cargo or "",
        "modalidad_proyecto": req.modalidad_proyecto or f"Factor {factor_mod}x",
        "tarifa_hora_servicio_usd": TARIFA_HORA_SERVICIO_USD,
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
        "procesos_dinamicos_proyecto": procesos_dinamicos_txt,
        "distribucion_licencias_por_caso": reparto_licencias,
        "esquema_ciberseguridad_aplicado": ciber_limpio,
        "detalle_implementacion_consultoria": detalle_implementacion_consultoria,
        "detalle_soporte_consultoria": detalle_soporte_consultoria,
        "desglose_costos_por_departamento": departamentos_detalle,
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
                f"Modo: {modo} | Licencias: {reparto_licencias.get('modo_asignacion')} | "
                f"Llave en mano: {'Sí' if req.llave_en_mano else 'No'} | "
                f"Usuarios/Asientos: {req.usuarios_estimados} | Horizonte: {meses}m | "
                f"Hora servicio: ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr"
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
        "diagrama_mermaid": arq_mermaid_final,
        "diagrama_flujo_mermaid": flujo_mermaid_final,
        "activos_visuales_patch_v21": {
            "img_flujo_url": "",
            "img_arquitectura_url": "",
        },
        "bitacora_imagenes": [],
        "ml_learning_payload": ml_learning_payload,
        "arte_y_diagramas_specs": {
            "validacion_autocritica": "Prompts en español alineados al proyecto, arquitectura y flujo funcional.",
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
            f"Estimación referencial en USD (tarifa hora servicio ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr; modo {modo}; "
            f"llave en mano {'sí' if req.llave_en_mano else 'no'}; factor modalidad {factor_mod}x; factor ML {multiplicador_ml}x; "
            f"margen sugerido {margen_sugerido}%, margen aplicado {margen_lbl})."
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
    Tarifa de Referencia por Hora de Servicio: ${TARIFA_HORA_SERVICIO_USD:,.2f} USD/hora
    Modo de Generación: {modo} (guiado_por_modulo | un_clic_ecosistema | solo_licencias)
    Modo de Asignación de Licencias: {req.modo_asignacion_licencias or "ml_proporcional"}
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

    Regla de Alcance Estricto: Incluye en herramientas_costos SOLO las marcas, licencias, nubes, hipervisores, herramientas SDLC/repositorios/AppSec, bases de datos, acoplamientos o conectores seleccionados o explícitamente pedidos. Adapta los casos de uso y áreas al proyecto real y dimensiona automáticamente las licencias y complementos solicitados. Usa nombres oficiales en inglés para Google Cloud, AWS y Azure y los estándares ISO/IEC 27001, ISO 41001 y TOGAF.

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


# ==============================================================================
# MÓDULO APARTE: LICITACIONES, TDR, CUMPLIMIENTO, PLIEGO TÉCNICO Y COSTOS
# ==============================================================================

MARCAS_NUBE_CONOCIDAS = {
    "Google Cloud", "Vertex AI", "Gemini", "Gemini API", "Gemini Enterprise",
    "Cloud Run", "Cloud Functions", "Dataflow", "BigQuery", "Cloud Storage",
    "Cloud SQL", "Cloud Spanner", "Google Security Operations", "Mandiant",
    "Cloud Armor", "Cloud NGFW", "Apigee", "Chrome Enterprise Premium",
    "Security Command Center", "AWS", "Amazon EC2", "Amazon EKS",
    "AWS Lambda", "Amazon Bedrock", "AWS WAF", "Azure",
    "Azure Virtual Machines", "Azure Kubernetes Service", "Azure Functions",
    "Azure AI Foundry", "Microsoft Sentinel", "Google Workspace", "Microsoft 365",
}

MARCAS_ON_PREMISE_CONOCIDAS = {
    "VMware", "Nutanix", "Proxmox", "Microsoft Hyper-V", "On-Premise",
    "PostgreSQL", "MySQL", "SQL Server", "Wasabi", "Veeam Data Platform",
    "GitLab", "GitHub", "Checkmarx", "Snyk", "SonarQube", "CrowdStrike", "Wiz",
}


class ItemRequisitoLicitacion(BaseModel):
    codigo_o_id: str = "TDR-01"
    categoria: str = "Técnico"
    requisito_tdr: str = ""
    marcas_detectadas: List[str] = Field(default_factory=list)
    cumple_estado: str = "Cumple"
    marca_adicional_sugerida: str = "Ninguna adicional requerida"
    justificacion_cumplimiento: str = ""
    horas_servicio_estimadas: float = 0.0
    costo_estimado_usd: float = 0.0


class EvaluacionLicitacionTDRJSON(BaseModel):
    titulo_licitacion: str = "Evaluación de Licitación y Cumplimiento TDR"
    resumen_cumplimiento: str = ""
    analisis_evaluacion: str = ""
    marcas_nube_detectadas: List[str] = Field(default_factory=list)
    marcas_on_premise_detectadas: List[str] = Field(default_factory=list)
    requisitos_evaluados: List[ItemRequisitoLicitacion] = Field(default_factory=list)
    pliego_presentacion_tecnico: str = ""
    diagrama_ejecucion_mermaid: str = ""
    notas_costos_licitacion: str = ""


def extraer_texto_archivo_licitacion(filename: str, raw_bytes: bytes) -> str:
    nombre = (filename or "").lower()
    if not raw_bytes:
        return ""

    if nombre.endswith(".docx"):
        try:
            doc = Document(BytesIO(raw_bytes))
            partes = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
            for tbl in doc.tables:
                for row in tbl.rows:
                    celdas = [" ".join(c.text.split()) for c in row.cells]
                    if any(celdas):
                        partes.append(" | ".join(celdas))
            return "\n".join(partes)
        except Exception as exc:
            logger.warning("No se pudo leer DOCX de licitación: %s", exc)

    if nombre.endswith(".pdf"):
        try:
            from pypdf import PdfReader  # type: ignore

            reader = PdfReader(BytesIO(raw_bytes))
            paginas = [(pg.extract_text() or "").strip() for pg in reader.pages]
            texto_pdf = "\n".join([p for p in paginas if p])
            if texto_pdf.strip():
                return texto_pdf
        except Exception:
            pass

    for enc in ("utf-8", "latin-1", "cp1252"):
        try:
            return raw_bytes.decode(enc)
        except Exception:
            continue
    return raw_bytes.decode("utf-8", errors="ignore")


def _detectar_mime_imagen(filename: str, raw_bytes: bytes) -> str:
    nombre = (filename or "").lower().strip()
    if nombre.endswith(".png") or raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if nombre.endswith((".jpg", ".jpeg")) or raw_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if nombre.endswith(".webp") or raw_bytes[:4] == b"RIFF":
        return "image/webp"
    return "image/jpeg"


def extraer_texto_imagen_licitacion(filename: str, raw_bytes: bytes) -> str:
    """Extrae texto, tablas, requisitos y TDR desde una imagen (.jpg, .jpeg, .png, .webp) usando Gemini."""
    if not raw_bytes:
        return ""
    mime = _detectar_mime_imagen(filename, raw_bytes)
    try:
        client = _get_genai_client()
        prompt_ocr = (
            "Transcribe y extrae de forma fiel y completa todo el texto visible, tablas, "
            "requerimientos técnicos, legales, financieros, términos de referencia (TDR) y marcas "
            "mencionadas en esta imagen de licitación. Conserva códigos, números, viñetas y "
            "columnas tal como aparecen, sin inventar datos."
        )
        for modelo in FALLBACK_PROPOSAL_MODELS:
            try:
                resp = client.models.generate_content(
                    model=modelo,
                    contents=[
                        types.Part.from_bytes(data=raw_bytes, mime_type=mime),
                        prompt_ocr,
                    ],
                    config=types.GenerateContentConfig(temperature=0.1),
                )
                txt = (getattr(resp, "text", None) or "").strip()
                if txt:
                    return txt
            except Exception as exc:
                logger.warning("Fallo OCR de imagen de licitación con modelo %s: %s", modelo, exc)
                continue
    except Exception as exc:
        logger.warning("No se pudo inicializar cliente para OCR de imagen: %s", exc)
    return ""


def detectar_marcas_nube_y_onprem(
    texto_licitacion: str,
    marcas_extra: Optional[List[str]] = None,
) -> tuple[list[str], list[str]]:
    blob = (texto_licitacion or "").lower()
    nube_halladas: list[str] = []
    onprem_halladas: list[str] = []

    candidatos = list(NOMBRES_OFICIALES_EN.keys()) + [
        "vmware", "nutanix", "proxmox", "hyper-v", "on-premise", "on premise",
        "postgresql", "mysql", "sql server", "wasabi", "veeam", "gitlab",
        "github", "checkmarx", "snyk", "sonarqube", "crowdstrike", "wiz",
        "google workspace", "microsoft 365", "office 365",
    ]
    for m in (marcas_extra or []):
        if m and m.strip():
            candidatos.append(m.strip().lower())

    for alias in candidatos:
        if re.search(rf"\b{re.escape(alias)}\b", blob):
            oficial = _normalizar_nombre_herramienta(alias) or alias.title()
            if oficial in MARCAS_NUBE_CONOCIDAS or any(
                k in oficial.lower() for k in ("cloud", "aws", "azure", "workspace", "365", "gemini", "vertex")
            ):
                if oficial not in nube_halladas:
                    nube_halladas.append(oficial)
            elif oficial in MARCAS_ON_PREMISE_CONOCIDAS or any(
                k in oficial.lower() for k in ("vmware", "nutanix", "proxmox", "hyper-v", "premise", "sql", "veeam", "wasabi")
            ):
                if oficial not in onprem_halladas:
                    onprem_halladas.append(oficial)

    return nube_halladas, onprem_halladas


def _resumir_cumplimiento_requisitos(
    requisitos_out: List[dict[str, Any]],
    cliente_nombre: str,
    base_marca: str,
    total_hrs: float,
    subtotal_base: float,
    subtotal_margen: float,
    margen_pct: float,
) -> dict[str, Any]:
    si_cumplen: list[dict[str, Any]] = []
    cumplen_parcial: list[dict[str, Any]] = []
    no_cumplen: list[dict[str, Any]] = []

    for r in requisitos_out:
        estado = (r.get("cumple_estado") or "").strip().lower()
        if "no cumple" in estado and "parcial" not in estado:
            no_cumplen.append(r)
        elif "parcial" in estado:
            cumplen_parcial.append(r)
        else:
            si_cumplen.append(r)

    analisis_eval = (
        f"Análisis de Evaluación para {cliente_nombre} sobre {base_marca}: "
        f"De {len(requisitos_out)} requisitos revisados, {len(si_cumplen)} SÍ cumplen directamente, "
        f"{len(cumplen_parcial)} cumplen parcialmente (requieren ajuste o marca adicional) "
        f"y {len(no_cumplen)} NO cumplen con la base actual sin complemento o ajuste de alcance. "
        f"Esfuerzo estimado: {total_hrs:g} horas de servicio a ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr "
        f"(${subtotal_base:,.2f} USD base · ${subtotal_margen:,.2f} USD con margen {margen_pct:g}%), "
        "bajo lineamientos ISO/IEC 27001, ISO 41001 y TOGAF."
    )

    return {
        "total_evaluados": len(requisitos_out),
        "cantidad_si_cumplen": len(si_cumplen),
        "cantidad_cumplen_parcial": len(cumplen_parcial),
        "cantidad_no_cumplen": len(no_cumplen),
        "requisitos_si_cumplen": si_cumplen,
        "requisitos_cumplen_parcial": cumplen_parcial,
        "requisitos_no_cumplen": no_cumplen,
        "analisis_evaluacion": analisis_eval,
    }


def _construir_evaluacion_fallback_licitacion(
    texto_tdr: str,
    cliente_nombre: str,
    marcas_base: List[str],
    margen_pct: float,
    horizonte_meses: int,
) -> dict[str, Any]:
    nube_det, onprem_det = detectar_marcas_nube_y_onprem(texto_tdr, marcas_base)
    marcas_combinadas = list(dict.fromkeys(marcas_base + nube_det + onprem_det))
    base_marca = ", ".join(marcas_combinadas) if marcas_combinadas else "Arquitectura Cloud / Híbrida"

    lineas = [ln.strip("•-* \t") for ln in (texto_tdr or "").splitlines() if len(ln.strip("•-* \t")) > 12]
    if not lineas:
        lineas = [
            "Cumplimiento técnico de arquitectura, disponibilidad, integración y operación.",
            "Cumplimiento legal de privacidad, protección de datos, propiedad intelectual y normativas.",
            "Cumplimiento financiero de presupuesto, licenciamiento/consumo y horas de servicio.",
        ]

    requisitos_out: list[dict[str, Any]] = []
    for idx, ln in enumerate(lineas[:12], start=1):
        low = ln.lower()
        if any(k in low for k in ("legal", "contrato", "ley", "norma", "privacidad", "datos", "compliance", "licencia legal", "confidencial")):
            cat = "Legal"
            hrs = 4.0
            estado = "Cumple Parcial" if any(k in low for k in ("certific", "auditor", "residencia")) else "Cumple"
            extra_m = "Asesoría Legal / Gobernanza ISO/IEC 27001" if estado != "Cumple" else "Ninguna adicional requerida"
        elif any(k in low for k in ("financ", "presupuesto", "costo", "precio", "garant", "fianza", "pago", "tco", "hora")):
            cat = "Financiero"
            hrs = 3.0
            estado = "Cumple"
            extra_m = "Ninguna adicional requerida"
        else:
            cat = "Técnico"
            hrs = 6.0
            if any(k in low for k in ("siem", "soar", "waf", "dlp", "drp", "respaldo", "backup", "sast", "pentest")):
                estado = "Cumple Parcial"
                extra_m = "Google Security Operations / Wiz / Veeam Data Platform"
            else:
                estado = "Cumple"
                extra_m = "Ninguna adicional requerida"

        costo_hrs = round(hrs * TARIFA_HORA_SERVICIO_USD, 2)
        requisitos_out.append({
            "codigo_o_id": f"TDR-{idx:02d}",
            "categoria": cat,
            "requisito_tdr": _limpiar_texto_latex_simple(ln)[:240],
            "marcas_detectadas": marcas_combinadas[:4],
            "cumple_estado": estado,
            "marca_adicional_sugerida": extra_m,
            "justificacion_cumplimiento": (
                f"Evaluado frente a {base_marca} bajo ISO/IEC 27001, ISO 41001 y TOGAF; "
                f"estimación de {hrs:g} hrs a ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr."
            ),
            "horas_servicio_estimadas": hrs,
            "costo_estimado_usd": costo_hrs,
        })

    total_hrs = round(sum(float(r["horas_servicio_estimadas"]) for r in requisitos_out), 2)
    subtotal_base = round(sum(float(r["costo_estimado_usd"]) for r in requisitos_out), 2)
    factor_margen = 1.0 + (max(0.0, margen_pct) / 100.0)
    subtotal_margen = round(subtotal_base * factor_margen, 2)

    resumen_cumpl = _resumir_cumplimiento_requisitos(
        requisitos_out=requisitos_out,
        cliente_nombre=cliente_nombre,
        base_marca=base_marca,
        total_hrs=total_hrs,
        subtotal_base=subtotal_base,
        subtotal_margen=subtotal_margen,
        margen_pct=margen_pct,
    )

    diagrama_ej = (
        "flowchart LR\n"
        '  L1["1. Ingesta TDR y Marcas"]:::azul --> L2["2. Auditoria Tec Legal Fin"]:::ambar\n'
        '  L2 --> L3["3. Brechas y Marca Adicional"]:::coral\n'
        '  L3 --> L4["4. Pliego Tecnico y Costos"]:::indigos\n'
        '  L4 --> L5["5. Ejecucion y Cierre"]:::verde\n'
        '  classDef azul fill:#EFF6FF,stroke:#0284C7,stroke-width:2px,color:#0F172A;\n'
        '  classDef ambar fill:#FFFBEB,stroke:#D97706,stroke-width:2px,color:#0F172A;\n'
        '  classDef coral fill:#FFF1F2,stroke:#E11D48,stroke-width:2px,color:#0F172A;\n'
        '  classDef indigos fill:#EEF2FF,stroke:#4F46E5,stroke-width:2px,color:#0F172A;\n'
        '  classDef verde fill:#ECFDF5,stroke:#059669,stroke-width:2px,color:#0F172A;'
    )

    pliego_txt = (
        f"PLIEGO TÉCNICO DE PRESENTACIÓN (DOCUMENTO DE LICITACIÓN) · {cliente_nombre}\n"
        f"1. Alcance y Marcas: Evaluación de requisitos técnicos, legales y financieros sobre {base_marca} "
        f"(Nube: {', '.join(nube_det) or 'No especificada'}; On-Premise: {', '.join(onprem_det) or 'No especificada'}).\n"
        f"2. Cumplimiento TDR: {resumen_cumpl['cantidad_si_cumplen']} sí cumplen, "
        f"{resumen_cumpl['cantidad_cumplen_parcial']} cumplen parcialmente y {resumen_cumpl['cantidad_no_cumplen']} no cumplen.\n"
        f"3. Costos y Ejecución: {total_hrs:g} horas de servicio a ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr "
        f"(${subtotal_base:,.2f} USD base · ${subtotal_margen:,.2f} USD con margen {margen_pct:g}% en horizonte {horizonte_meses}m), "
        "bajo ISO/IEC 27001, ISO 41001 y TOGAF."
    )

    return {
        "titulo_licitacion": f"Documento de Licitación y Cumplimiento TDR · {cliente_nombre}",
        "resumen_cumplimiento": resumen_cumpl["analisis_evaluacion"],
        "analisis_evaluacion": resumen_cumpl["analisis_evaluacion"],
        "cumplimiento_resumen": resumen_cumpl,
        "marcas_nube_detectadas": nube_det,
        "marcas_on_premise_detectadas": onprem_det,
        "requisitos_evaluados": requisitos_out,
        "pliego_presentacion_tecnico": pliego_txt,
        "diagrama_ejecucion_mermaid": _limpiar_mermaid(diagrama_ej, "flujo"),
        "horas_servicio_totales": total_hrs,
        "tarifa_hora_servicio_usd": TARIFA_HORA_SERVICIO_USD,
        "costo_base_licitacion_usd": subtotal_base,
        "costo_con_margen_licitacion_usd": subtotal_margen,
        "margen_aplicado_pct": margen_pct,
        "horizonte_meses": horizonte_meses,
    }


def evaluar_licitacion_y_tdr_ia(
    texto_licitacion: str,
    cliente_nombre: str = "Cliente Licitación",
    marcas_base: Optional[List[str]] = None,
    margen_pct: float = 15.0,
    horizonte_meses: int = 12,
) -> dict[str, Any]:
    limpio_txt = (texto_licitacion or "").strip()
    if not limpio_txt:
        raise ValueError("El documento o texto de licitación está vacío.")

    marcas_in = [_normalizar_nombre_herramienta(m) for m in (marcas_base or []) if _normalizar_nombre_herramienta(m)]
    nube_det, onprem_det = detectar_marcas_nube_y_onprem(limpio_txt, marcas_in)

    try:
        client = _get_genai_client()
        prompt = f"""
        Analiza EXCLUSIVAMENTE este documento de licitación para "{cliente_nombre}" (documento independiente del informe de consultoría).
        Tarifa de servicio profesional: ${TARIFA_HORA_SERVICIO_USD:,.2f} USD/hora.
        Margen configurado: {margen_pct:g}% · Horizonte: {horizonte_meses} meses.
        Marcas nube detectadas inicialmente: {", ".join(nube_det) or "Ninguna"}.
        Marcas on-premise detectadas inicialmente: {", ".join(onprem_det) or "Ninguna"}.

        Documento de Licitación:
        {limpio_txt[:35000]}

        Instrucciones:
        1. Evalúa los requerimientos Técnicos, Legales y Financieros y los ítems de TDR.
        2. Redacta "analisis_evaluacion" y clasifica cada ítem en "Cumple", "Cumple Parcial" o "No Cumple", indicando qué marca adicional se sugiere si hay brecha, las horas de servicio estimadas (a ${TARIFA_HORA_SERVICIO_USD:,.2f}/hr) y el costo estimado en USD.
        3. Redacta el "pliego_presentacion_tecnico" formal y estructurado.
        4. Genera "diagrama_ejecucion_mermaid" en formato flowchart LR limpio con el flujo que se ejecutará.
        5. Usa nombres oficiales en inglés para Google Cloud, AWS y Azure y los estándares ISO/IEC 27001, ISO 41001 y TOGAF.
        """
        cfg = types.GenerateContentConfig(
            system_instruction=(
                "Eres un consultor especialista en licitaciones, auditoría técnica, legal y financiera, "
                "arquitectura cloud/on-premise y cumplimiento de TDR bajo ISO/IEC 27001, ISO 41001 y TOGAF. "
                "Responde ÚNICAMENTE con JSON válido."
            ),
            temperature=0.2,
            response_mime_type="application/json",
            response_schema=EvaluacionLicitacionTDRJSON,
        )
        resp = client.models.generate_content(model=PROPOSAL_MODEL, contents=prompt, config=cfg)
        raw_text = getattr(resp, "text", None) if resp else None
        if raw_text:
            parsed = _extraer_json_de_texto(raw_text)
            valid = EvaluacionLicitacionTDRJSON.model_validate(parsed).model_dump()
            reqs_norm: list[dict[str, Any]] = []
            tot_hrs = 0.0
            tot_base = 0.0
            for idx, r_item in enumerate(valid.get("requisitos_evaluados") or [], start=1):
                if not isinstance(r_item, dict):
                    continue
                hrs = max(0.0, _a_numero_seguro(r_item.get("horas_servicio_estimadas"), 2.0))
                costo_raw = _a_numero_seguro(r_item.get("costo_estimado_usd"), 0.0)
                costo = round(costo_raw if costo_raw > 0 else hrs * TARIFA_HORA_SERVICIO_USD, 2)
                tot_hrs += hrs
                tot_base += costo
                reqs_norm.append({
                    "codigo_o_id": _a_string_seguro(r_item.get("codigo_o_id"), f"TDR-{idx:02d}"),
                    "categoria": _a_string_seguro(r_item.get("categoria"), "Técnico"),
                    "requisito_tdr": _a_string_seguro(r_item.get("requisito_tdr"), ""),
                    "marcas_detectadas": [_normalizar_nombre_herramienta(x) or _a_string_seguro(x) for x in (r_item.get("marcas_detectadas") or []) if _a_string_seguro(x)],
                    "cumple_estado": _a_string_seguro(r_item.get("cumple_estado"), "Cumple"),
                    "marca_adicional_sugerida": _a_string_seguro(r_item.get("marca_adicional_sugerida"), "Ninguna adicional requerida"),
                    "justificacion_cumplimiento": _a_string_seguro(r_item.get("justificacion_cumplimiento"), ""),
                    "horas_servicio_estimadas": round(hrs, 2),
                    "costo_estimado_usd": costo,
                })

            if reqs_norm:
                factor_m = 1.0 + (max(0.0, margen_pct) / 100.0)
                tot_base_r = round(tot_base, 2)
                tot_marg_r = round(tot_base_r * factor_m, 2)
                nube_final = list(dict.fromkeys(nube_det + [_normalizar_nombre_herramienta(x) or _a_string_seguro(x) for x in (valid.get("marcas_nube_detectadas") or []) if _a_string_seguro(x)]))
                onprem_final = list(dict.fromkeys(onprem_det + [_normalizar_nombre_herramienta(x) or _a_string_seguro(x) for x in (valid.get("marcas_on_premise_detectadas") or []) if _a_string_seguro(x)]))
                base_marca = ", ".join(list(dict.fromkeys(marcas_in + nube_final + onprem_final))) or "Arquitectura Configurada"
                resumen_cumpl = _resumir_cumplimiento_requisitos(
                    requisitos_out=reqs_norm,
                    cliente_nombre=cliente_nombre,
                    base_marca=base_marca,
                    total_hrs=round(tot_hrs, 2),
                    subtotal_base=tot_base_r,
                    subtotal_margen=tot_marg_r,
                    margen_pct=margen_pct,
                )
                analisis_final = _a_string_seguro(valid.get("analisis_evaluacion"), "") or resumen_cumpl["analisis_evaluacion"]
                return {
                    "titulo_licitacion": _a_string_seguro(valid.get("titulo_licitacion"), f"Documento de Licitación · {cliente_nombre}"),
                    "resumen_cumplimiento": _a_string_seguro(valid.get("resumen_cumplimiento"), resumen_cumpl["analisis_evaluacion"]),
                    "analisis_evaluacion": analisis_final,
                    "cumplimiento_resumen": resumen_cumpl,
                    "marcas_nube_detectadas": nube_final,
                    "marcas_on_premise_detectadas": onprem_final,
                    "requisitos_evaluados": reqs_norm,
                    "pliego_presentacion_tecnico": _a_string_seguro(valid.get("pliego_presentacion_tecnico"), ""),
                    "diagrama_ejecucion_mermaid": _limpiar_mermaid(_a_string_seguro(valid.get("diagrama_ejecucion_mermaid"), ""), "flujo"),
                    "horas_servicio_totales": round(tot_hrs, 2),
                    "tarifa_hora_servicio_usd": TARIFA_HORA_SERVICIO_USD,
                    "costo_base_licitacion_usd": tot_base_r,
                    "costo_con_margen_licitacion_usd": tot_marg_r,
                    "margen_aplicado_pct": margen_pct,
                    "horizonte_meses": horizonte_meses,
                }
    except Exception as exc:
        logger.warning("Fallo evaluación IA de licitación, usando respaldo estructurado: %s", exc)

    return _construir_evaluacion_fallback_licitacion(
        texto_tdr=limpio_txt,
        cliente_nombre=cliente_nombre,
        marcas_base=marcas_in,
        margen_pct=margen_pct,
        horizonte_meses=horizonte_meses,
    )
