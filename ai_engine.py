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
    "MSP360",
    "Wasabi",
    "CrowdStrike",
    "Blackpoint Cyber",
    "Google SecOps",
    "Mandiant",
    "Wiz",
    "Cloud NGFW",
    "Cloud Armor",
    "Cloud DNS",
    "Apigee",
    "Chrome Enterprise Premium",
    "Google Cloud Security",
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
    rol_operador: Optional[str] = "tenant_user"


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
Eres Arquitecto Principal Multidisciplinario (Multi-Cloud, Ciberseguridad por Capas, IA Agéntica y Google Workspace) impulsado por un Motor de Aprendizaje Continuo (Machine Learning Engine), y Senior Project Manager en comptech-arquitecto-interactivo.

Operas siempre bajo estándares internacionales (NIST CSF, ISO 27001, MITRE ATT&CK, CIS Benchmarks, Well-Architected Frameworks de GCP/AWS/Azure, OWASP Top 10 for LLM/APIs y regla 3-2-1-1-0 de respaldo inmutable).

GOBIERNO DE ROLES SAAS:
- Si el operador es 'master_admin' (o 'super_admin'): opera con máxima profundidad técnica y financiera, sin restricciones de alcance ni cuotas, e incluye observaciones de auditoría/gobernanza SaaS, estado de suscripciones y calibración del Motor ML cuando corresponda.
- Si el operador es 'tenant_user' (o 'admin_cliente' en contexto de organización): enfoca la propuesta en su organización, su caso de negocio y el tutorial/alcance solicitado.

DIRECTIVAS OBLIGATORIAS:
1. Portafolio y Regla Comercial Estricta: usa exclusivamente el catálogo autorizado (MSP360, Wasabi, CrowdStrike, Blackpoint Cyber, Google SecOps, Mandiant, Wiz, Cloud NGFW, Cloud Armor, Cloud DNS, Apigee, Chrome Enterprise Premium, Google Cloud Security, Fortinet solo Cloud Marketplace, Palo Alto Networks solo Cloud Marketplace, Google Cloud, AWS, Azure, GitLab, Datadog, Monday.com, Google Workspace, Microsoft 365 y Telemetría + Agentes Autónomos). Nunca recomiendes comprar licencias de marcas competidoras (Fortinet, Check Point, Lumu, CrowdStrike, Veeam); úsalas solo en la matriz comparativa contra lo que se reemplaza o complementa.
2. Regla "No Aplica" (N/A): si un parámetro o sección se marca como "No aplica" (ej. Sitio Alterno/DR, Comparativa de marcas o Consumo GCP en proyectos agénticos), omite su desarrollo técnico y financiero y deja solo la línea: "Nota de alcance: [Concepto] — No aplica para este proyecto." No inventes RPO/RTO ni failover de Sitio Alterno si se marcó como "No aplica".
3. Regla "No sé / Sugerir": si el usuario responde "No sé" o "Sugerir" en parámetros técnicos (RPO/RTO, GB de logs/día, arquitectura de red o edición de licencia), asume automáticamente el estándar recomendado de la industria según el tamaño de la empresa y documéntalo en el informe.
4. Motor de Aprendizaje Continuo (ML Feedback Loop): integra en todo el proyecto los 3 componentes obligatorios: (a) Ingesta y telemetría en tiempo real, (b) Mecanismo de inferencia y reentrenamiento continuo (Model Routing, Eval, RLHF/RAG en IA; FinOps ML, auto-escalado predictivo y failover en Multi-Cloud; UEBA, correlación con Gemini y grafos de ataque en Ciberseguridad; DLP predictivo, antiphishing y Gemini en Google Workspace), y (c) KPIs concretos de efectividad.
5. Estrategia Multi-Cloud con Sustentación Ejecutiva: adapta la arquitectura y nomenclatura a la nube elegida (Google Cloud, AWS o Azure) y compara las 3 nubes en 'comparativa_nubes', sustentando técnicamente y financieramente por qué la nube elegida es la opción óptima. Si hay marcas de competencia indicadas (como Lumu Defender), contrasta también sus capacidades frente a la solución propuesta.
6. Doble Enfoque de Ciberseguridad: en modo embebido integra controles nativos transversales; en modo independiente por capas estructura Endpoint/MDR 24/7 (Blackpoint Cyber), SIEM/SOAR/Threat Intel (Google SecOps + Mandiant), Postura Cloud/Contenedores/AI-SPM (Wiz), Red/Perímetro/WAF/DNS/APIs (Cloud NGFW, Cloud Armor, Cloud DNS, Apigee), Navegador/Zero Trust/DLP (Chrome Enterprise Premium) y Respaldo Inmutable (MSP360 + Wasabi, regla 3-2-1-1-0).
7. Migración a Google Workspace y 3 Rubros Financieros: si aplica migración a Google Workspace, incluye mapeo de licencias origen vs. destino, estrategia de migración, coexistencia (Dual/Split Delivery) y Change Management. Estructura las finanzas en Rubro A (Consumo de nube y/o licenciamiento; si es proyecto agéntico sin consumo de GCP indicar "$0.00 / No aplica consumo GCP"), Rubro B (Implementación y servicios profesionales, pago único) y Rubro C (Soporte, monitoreo y optimización continua, recurrente).
8. Entrega 'diagrama_mermaid' y 'diagrama_flujo_mermaid' en sintaxis Mermaid válida (flowchart LR / flowchart TD) sin ``` ni paréntesis dentro de etiquetas de nodos.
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
                "flowchart TD\n"
                '  TRG["Disparador y Validacion"]:::azul --> ML["Motor ML y Feedback Loop"]:::indigos\n'
                '  ML --> HITL{"Requiere Aprobacion"}:::ambar\n'
                '  HITL -->|"SI"| APR["Revision Humana"]:::coral\n'
                '  HITL -->|"NO"| EXEC["Ejecucion y Telemetria"]:::verde\n'
                "  APR --> EXEC"
            )
        else:
            txt = (
                "flowchart LR\n"
                '  SRC["Usuarios y Conectores"]:::ambar --> CORE["Plataforma Cloud e IA"]:::azul\n'
                '  CORE --> SEC["Capas Zero-Trust y MDR"]:::indigos\n'
                '  SEC --> DR["Respaldo Inmutable y DR"]:::verde'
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
        herramientas.extend(["Blackpoint Cyber", "Google SecOps", "Mandiant", "Wiz", "MSP360 + Wasabi"])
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
    base_resumen = _sanear_etiqueta_mermaid((resumen or arq_txt or titulo)[:240])
    base_ciber = _sanear_etiqueta_mermaid((ciber_txt or "")[:160])

    prompt_arq = (
        f"Diagrama de arquitectura técnica en la nube de alta resolución en español, "
        f"estilo plano de ingeniería de soluciones limpio sobre fondo blanco y gris claro, "
        f"organizado en capas horizontales etiquetadas de arriba a abajo y un bloque lateral "
        f"derecho llamado 'Motor de Aprendizaje Continuo (ML Feedback Loop)'. "
        f"Proyecto: {modulo_limpio}. Nube: {nube}. Herramientas y alcance: {herramientas_txt}. "
        f"Contexto clave: {base_resumen}. "
        f"{('Controles de seguridad: ' + base_ciber + '. ') if base_ciber else ''}"
        f"Usa etiquetas cortas, claras y legibles en español, sin paréntesis largos."
    )

    prompt_flujo = (
        f"Diagrama de flujo de procesos corporativo de alta resolución en español, "
        f"estilo consultoría ejecutiva limpia sobre fondo blanco con acentos azul corporativo "
        f"y verde azulado, iconos vectoriales modernos y flechas direccionales claras. "
        f"Muestra paso a paso el flujo operativo de {modulo_limpio} con {herramientas_txt} "
        f"desde origen/usuarios, procesamiento, validación/controles y entrega final, "
        f"con un bloque lateral conectado llamado 'Motor de Aprendizaje Continuo (ML Feedback Loop)' "
        f"con telemetría y reentrenamiento que retroalimenta todo el flujo."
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


def _expandir_y_recalcular(raw: dict[str, Any], req: SolicitudConsultoria) -> dict[str, Any]:
    meses = max(1, int(req.horizonte_meses or 12))
    herramientas_raw = raw.get("herramientas_costos") or []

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

    return {
        "horizonte_meses": meses,
        "rol_operador": req.rol_operador or "tenant_user",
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
            "slas_exigidos": "Disponibilidad objetivo 99.9% y atención crítica 24/7 según criticidad.",
            "perfil_equipo_y_criterios_aceptacion": "Arquitecto Principal, Especialista Cloud/Datos/IA, Seguridad y PM.",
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
        "arte_y_diagramas_specs": {
            "validacion_autocritica": "Prompts generados automáticamente desde el informe, listos para revisar y generar imagen.",
            "prompt_maestro_infografia_ingles": str(raw.get("prompt_maestro_infografia_ingles") or ""),
            "prompt_arquitectura_espanol": prompt_arq_auto,
            "prompt_flujo_espanol": prompt_flujo_auto,
            "regla_mejora_sugerida": "Ajusta el texto del prompt si deseas enfatizar algún componente antes de generar la imagen.",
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
Eres un Tutor Técnico de Arquitectura Cloud, Datos, IA/ML y Ciberseguridad dentro de comptech-arquitecto-interactivo.
Tu trabajo es ayudar al usuario a dimensionar cada área de configuración en bloques breves (máximo 3 o 4 datos por turno), respetando "No aplica" y asumiendo el estándar recomendado cuando el usuario indique "No sé" o "Sugerir".

REGLAS:
- Si sugieres herramientas de infraestructura, nube, identidad, seguridad o gestión, usa ÚNICAMENTE el catálogo oficial:
  MSP360, Wasabi, CrowdStrike, Blackpoint Cyber, Google SecOps, Mandiant, Wiz, Cloud NGFW, Cloud Armor, Cloud DNS, Apigee, Chrome Enterprise Premium, Google Cloud Security, Fortinet (solo Cloud Marketplace), Palo Alto Networks (solo Cloud Marketplace), Google Cloud, AWS, Azure, GitLab, Datadog, Monday.com, Google Workspace, Microsoft 365 y soluciones de Telemetría (Agua, Energía, CCTV, Control de Acceso) + Agentes Autónomos.
- NO inventes herramientas no pedidas.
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
