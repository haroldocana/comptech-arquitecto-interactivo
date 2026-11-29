import os
import json
import time
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

app = FastAPI(title="Comptech · Enterprise Architecture, Cybersecurity, AI & PM Studio")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

client = genai.Client()
PRIMARY_MODEL_ID = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
FALLBACK_MODELS = [PRIMARY_MODEL_ID, "gemini-3.8-flash", "gemini-4-hydrogen", "gemini-3.6-flash"]
CREATOR_PIN = os.environ.get("COMPTECH_CREATOR_PIN", "2026")

# ==========================================
# 1. TARIFARIO MULTI-CAPA DE REFERENCIA (USD)
# ==========================================
PRECIOS_LISTA_MULTI_CAPA = {
    "GCP": {
        "Almacenamiento_DataWarehouse_TB_mes": 25.0,
        "Procesamiento_Compute_mes": 110.0,
        "Conectividad_VPN_HA_mes": 115.0,
        "Enlace_Dedicado_Interconnect_mes": 450.0,
        "IAM_ZeroTrust_Identidades_mes": 65.0,
        "Ciberseguridad_DLP_WAF_mes": 120.0,
        "IA_LLM_Input_1M_tokens": 0.75,
        "IA_LLM_Output_1M_tokens": 3.75,
        "Vector_DB_RAG_mes": 140.0,
        "Wasabi_Hot_Storage_TB_mes": 7.0,
        "CrowdStrike_Falcon_Endpoint_mes": 12.0,
        "Plataforma_360_MSP_Suite_mes": 180.0,
        "SecOps_Standard_GB_Anio": 1.95,
        "SecOps_Enterprise_GB_Anio": 2.40,
        "SecOps_Enterprise_Plus_GB_Anio": 4.60,
        "Wiz_Carga_Mes_Ref": 18.0
    },
    "AWS": {
        "Almacenamiento_DataWarehouse_TB_mes": 30.0,
        "Procesamiento_Compute_mes": 120.0,
        "Conectividad_VPN_HA_mes": 130.0,
        "Enlace_Dedicado_DirectConnect_mes": 480.0,
        "IAM_ZeroTrust_Identidades_mes": 70.0,
        "Ciberseguridad_DLP_WAF_mes": 135.0,
        "IA_LLM_Input_1M_tokens": 1.00,
        "IA_LLM_Output_1M_tokens": 4.50,
        "Vector_DB_RAG_mes": 165.0,
        "Wasabi_Hot_Storage_TB_mes": 7.0,
        "CrowdStrike_Falcon_Endpoint_mes": 12.0,
        "Plataforma_360_MSP_Suite_mes": 180.0,
        "SecOps_Standard_GB_Anio": 1.95,
        "SecOps_Enterprise_GB_Anio": 2.40,
        "SecOps_Enterprise_Plus_GB_Anio": 4.60,
        "Wiz_Carga_Mes_Ref": 18.0
    },
    "Azure": {
        "Almacenamiento_DataWarehouse_TB_mes": 28.0,
        "Procesamiento_Compute_mes": 115.0,
        "Conectividad_VPN_HA_mes": 120.0,
        "Enlace_Dedicado_ExpressRoute_mes": 460.0,
        "IAM_ZeroTrust_Identidades_mes": 68.0,
        "Ciberseguridad_DLP_WAF_mes": 130.0,
        "IA_LLM_Input_1M_tokens": 0.90,
        "IA_LLM_Output_1M_tokens": 4.00,
        "Vector_DB_RAG_mes": 155.0,
        "Wasabi_Hot_Storage_TB_mes": 7.0,
        "CrowdStrike_Falcon_Endpoint_mes": 12.0,
        "Plataforma_360_MSP_Suite_mes": 180.0,
        "SecOps_Standard_GB_Anio": 1.95,
        "SecOps_Enterprise_GB_Anio": 2.40,
        "SecOps_Enterprise_Plus_GB_Anio": 4.60,
        "Wiz_Carga_Mes_Ref": 18.0
    }
}

# ==========================================
# 2. ESQUEMAS DE DATOS (PYDANTIC)
# ==========================================

class ServicioConsultoriaComptech(BaseModel):
    nombre: str
    categoria: str
    unidad: str
    precio_unitario_usd: float
    cantidad: float

class ProyectoConsultoriaRequest(BaseModel):
    tipo_escenario: str = "Proyecto Combinado Integral"
    informacion_cliente_libre: str
    datos_pendientes_levantar: List[str] = []
    modulos_acoplados: List[str]
    nube_preferida: str = "GCP"
    metodo_conexion_principal: str = "VPN IPsec HA + Google Workspace / Office 365"
    escenario_competitivo: str = "02 Integradores tradicionales"
    modalidad_comptech: str = "Híbrido Comptech + VTO Cliente"
    horizonte_boost: str = "Versión Acelerada BOOST (~4 meses: M1-M4)"
    servicios_comptech: List[ServicioConsultoriaComptech]
    cliente_auth_provider: Optional[str] = "Google"
    cliente_email: Optional[str] = ""

class DisenoAgenteIA(BaseModel):
    nombre_agente: str
    proposito_negocio: str = Field(description="Objetivo de negocio, explicación sencilla para el cliente y problema que resuelve")
    modelo_ia_y_herramientas: str = Field(description="Tipo de modelo IA, embeddings y conectores MCP/API/DB exactos")
    flujo_automatizacion_proceso: str = Field(description="Paso a paso de automatización, disparadores, acciones y validación HITL")
    consumo_estimado_mes: str = Field(description="Dimensionamiento: ejecuciones/mes, tokens, latencia/SLA y costo proyectado")
    nivel_riesgo_ia: str = Field(description="Bajo | Medio | Alto")

class PasoFundacionCloudIAM(BaseModel):
    orden: int
    dominio_fundacion: str
    configuracion_tecnica: str
    politicas_seguridad_aplicadas: str
    tiempo_implementacion_dias: int

class ComponenteMultiCapa(BaseModel):
    capa_arquitectura: str
    proveedor_o_origen: str
    nombre_componente: str
    referencia_funcional: str
    detalle_licenciamiento_o_metrica: str
    origen_tarifa: str
    costo_implementacion_usd: float
    costo_mensual_usd: float

class PoliticaYMarcoTecnico(BaseModel):
    dominio: str
    nombre_entregable: str
    alcance_y_controles: str
    modalidad_entrega: str

class RiesgoProyectoPM(BaseModel):
    id_riesgo: str
    categoria: str
    descripcion_riesgo: str
    probabilidad_impacto: str
    plan_mitigacion_comptech: str

class AlcanceYTerminosPM(BaseModel):
    incluye_en_alcance: List[str]
    excluye_del_alcance: List[str]
    prerequisitos_cliente: List[str]
    terminos_despliegue_y_entrega: str
    sugerencias_estrategicas_consultor: List[str]

class ComparativaProveedor(BaseModel):
    proveedor: str
    es_recomendado: bool
    justificacion_integral: str
    inversion_implementacion_usd: float
    costo_recurrente_mensual_usd: float
    tco_anual_usd: float

class EstrategiaCompetitivaComptech(BaseModel):
    arquetipo_competidor: str
    en_que_gana_comptech: str
    riesgo_a_vigilar: str
    frase_posicionamiento: str
    pregunta_trampa_clave: str

class FaseProjectManagement(BaseModel):
    fase_boost: str
    duracion: str
    entregables_multi_capa: List[str]
    hito_formal: str
    responsables_raci: str

class InformeConsultoriaIntegral(BaseModel):
    titulo_proyecto: str
    cliente_detectado: str
    resumen_ejecutivo_consultoria: str
    supuestos_y_datos_por_validar: List[str]
    diagrama_arquitectura_mermaid: str
    diagrama_flujo_trabajo_mermaid: str
    diseno_agentes_y_automatizacion: List[DisenoAgenteIA]
    fundacion_cloud_iam_y_conectividad: List[PasoFundacionCloudIAM]
    arquitectura_multi_capa: List[ComponenteMultiCapa]
    marcos_y_politicas_entregables: List[PoliticaYMarcoTecnico]
    alcance_terminos_y_sugerencias: AlcanceYTerminosPM
    matriz_riesgos_pm: List[RiesgoProyectoPM]
    comparativa_proveedores_cloud: List[ComparativaProveedor]
    inteligencia_competitiva: EstrategiaCompetitivaComptech
    cronograma_pm_boost: List[FaseProjectManagement]
    total_implementacion_usd: float
    total_mensual_usd: float
    tco_anual_usd: float

# ==========================================
# 3. EJECUCIÓN MULTI-AGENTE Y AUDITORÍA FINAL
# ==========================================

def ejecutar_agente(system_instruction: str, prompt: str, schema=None):
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=0.15,
    )
    if schema:
        config.response_mime_type = "application/json"
        config.response_schema = schema

    last_err = None
    for model_name in dict.fromkeys(FALLBACK_MODELS):
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config
                )
                if not response or not response.text:
                    raise ValueError("Respuesta vacía del modelo.")
                return response.text
            except Exception as err:
                last_err = err
                err_str = str(err)
                if (
                    "503" in err_str
                    or "UNAVAILABLE" in err_str
                    or "429" in err_str
                    or "RESOURCE_EXHAUSTED" in err_str
                ):
                    time.sleep(2.0 * (attempt + 1))
                    continue
                break
    raise last_err

def construir_informe_respaldo(req: ProyectoConsultoriaRequest, servicios_txt: str, pendientes_txt: str) -> dict:
    impl_s = sum(float(s.precio_unitario_usd * s.cantidad) for s in req.servicios_comptech if "mes" not in s.unidad.lower())
    mens_s = sum(float(s.precio_unitario_usd * s.cantidad) for s in req.servicios_comptech if "mes" in s.unidad.lower())
    base_mes = 265.0
    t_mes = round(mens_s + base_mes, 2)
    t_impl = round(impl_s, 2)
    t_tco = round(t_impl + t_mes * 12, 2)

    return {
        "titulo_proyecto": f"{req.tipo_escenario} en {req.nube_preferida}",
        "cliente_detectado": "Cliente Evaluado",
        "resumen_ejecutivo_consultoria": f"Propuesta Comptech BOOST para {req.nube_preferida} con {req.metodo_conexion_principal}. Estimaciones referenciales sujetas a cotización formal.",
        "supuestos_y_datos_por_validar": [pendientes_txt],
        "diagrama_arquitectura_mermaid": "flowchart TB\n  U[Usuarios y Suites] --> IAM[IAM y Zero Trust]\n  IAM --> AIVO[Orquestador y Agentes]\n  AIVO --> SEC[SecOps SIEM SOAR y Wiz]\n  SEC --> CS[CrowdStrike Datadog y Wasabi]",
        "diagrama_flujo_trabajo_mermaid": "sequenceDiagram\n  participant C as Cliente/Evento\n  participant S as SecOps/Wiz\n  participant A as Agente/Orquestador\n  C->>A: Solicitud o evento\n  A->>S: Ingesta, control y respuesta\n  S-->>A: Dictamen y auditoría",
        "diseno_agentes_y_automatizacion": [
            {
                "nombre_agente": "Agente Operativo y de Control",
                "proposito_negocio": "Automatizar flujos con gobernanza y trazabilidad.",
                "modelo_ia_y_herramientas": "Modelos IA + conectores MCP/API configurados.",
                "flujo_automatizacion_proceso": "Disparador -> Validación -> Acción -> HITL/Auditoría.",
                "consumo_estimado_mes": "Sujeto a volumetría confirmada.",
                "nivel_riesgo_ia": "Medio"
            }
        ],
        "fundacion_cloud_iam_y_conectividad": [
            {
                "orden": 1,
                "dominio_fundacion": "1. Fundación, IAM y Conectividad",
                "configuracion_tecnica": f"{req.nube_preferida} · {req.metodo_conexion_principal}",
                "politicas_seguridad_aplicadas": "RBAC, MFA, KMS, DLP y perímetro.",
                "tiempo_implementacion_dias": 15
            }
        ],
        "arquitectura_multi_capa": [
            {
                "capa_arquitectura": "Servicios Comptech",
                "proveedor_o_origen": "Comptech",
                "nombre_componente": "Servicios de Consultoría e Ingeniería",
                "referencia_funcional": servicios_txt or "Servicios Comptech",
                "detalle_licenciamiento_o_metrica": "Según tarifa configurada",
                "origen_tarifa": "Servicio Comptech",
                "costo_implementacion_usd": t_impl,
                "costo_mensual_usd": mens_s
            },
            {
                "capa_arquitectura": "Infraestructura, SecOps e IA",
                "proveedor_o_origen": req.nube_preferida,
                "nombre_componente": "Consumo Base Referencial",
                "referencia_funcional": "Cómputo, SecOps/Wiz, seguridad y tokens IA",
                "detalle_licenciamiento_o_metrica": "Estimación referencial",
                "origen_tarifa": "Tarifario Referencia",
                "costo_implementacion_usd": 0.0,
                "costo_mensual_usd": base_mes
            }
        ],
        "marcos_y_politicas_entregables": [
            {
                "dominio": "Gobierno y Seguridad",
                "nombre_entregable": "TOGAF, ISO 27001, ISO 42001 y SOP",
                "alcance_y_controles": "Arquitectura, identidad, datos, SecOps e IA.",
                "modalidad_entrega": "Documentación y controles"
            }
        ],
        "alcance_terminos_y_sugerencias": {
            "incluye_en_alcance": ["Arquitectura, comparativa, ingesta SecOps/Wiz y plan BOOST."],
            "excluye_del_alcance": ["Licencias externas no contratadas o cambios fuera de alcance."],
            "prerequisitos_cliente": ["Accesos y validación técnica del cliente."],
            "terminos_despliegue_y_entrega": f"{req.horizonte_boost} · {req.modalidad_comptech}",
            "sugerencias_estrategicas_consultor": [
                "Validar cotización formal en Cloud Marketplace y ajustar ingesta real de logs.",
                "Aplicar alertas de presupuesto y cuotas sobre el colchón de blindaje mensual."
            ]
        },
        "matriz_riesgos_pm": [
            {
                "id_riesgo": "R-01",
                "categoria": "Técnico / Conectividad",
                "descripcion_riesgo": "Variación en ingesta de logs o latencia de conectores.",
                "probabilidad_impacto": "Media · Medio",
                "plan_mitigacion_comptech": "Filtrado previo, reintentos y monitoreo continuo."
            }
        ],
        "comparativa_proveedores_cloud": [
            {
                "proveedor": req.nube_preferida,
                "es_recomendado": True,
                "justificacion_integral": "Alineado con arquitectura, Marketplace y protección.",
                "inversion_implementacion_usd": t_impl,
                "costo_recurrente_mensual_usd": t_mes,
                "tco_anual_usd": t_tco
            }
        ],
        "inteligencia_competitiva": {
            "arquetipo_competidor": req.escenario_competitivo,
            "en_que_gana_comptech": "Arquitectura, SecOps, costos y ejecución BOOST.",
            "riesgo_a_vigilar": "Comparar herramientas aisladas sin alcance por capa.",
            "frase_posicionamiento": "Arquitectura, protección y viabilidad comercial.",
            "pregunta_trampa_clave": "¿Cómo cubre su propuesta ingesta, respuesta y gobernanza por capa?"
        },
        "cronograma_pm_boost": [
            {
                "fase_boost": "M1-M4 BOOST",
                "duracion": req.horizonte_boost,
                "entregables_multi_capa": ["Fundación", "Ingesta/Protección", "Go-Live"],
                "hito_formal": "Acta de entrega",
                "responsables_raci": "Comptech (R/A) · Cliente (C/I)"
            }
        ],
        "total_implementacion_usd": t_impl,
        "total_mensual_usd": t_mes,
        "tco_anual_usd": t_tco
    }

@app.post("/api/validar-creador")
async def validar_creador(payload: dict):
    return {"autorizado": str(payload.get("pin", "")) == str(CREATOR_PIN)}

@app.get("/api/tarifario-multi-capa")
async def obtener_tarifario():
    return PRECIOS_LISTA_MULTI_CAPA

@app.post("/api/generar-consultoria-integral", response_model=InformeConsultoriaIntegral)
async def generar_consultoria_integral(req: ProyectoConsultoriaRequest):
    if not os.environ.get("GEMINI_API_KEY"):
        raise HTTPException(status_code=500, detail="Falta configurar GEMINI_API_KEY en Render.")

    servicios_txt = "\n".join([
        f"- {s.nombre} [{s.categoria}]: ${s.precio_unitario_usd} USD / {s.unidad} x {s.cantidad} = ${s.precio_unitario_usd * s.cantidad:.2f} USD"
        for s in req.servicios_comptech
    ])
    pendientes_txt = ", ".join(req.datos_pendientes_levantar) if req.datos_pendientes_levantar else "Ninguno; datos críticos confirmados."

    contexto = f"""
    FIRMA DE CONSULTORÍA: Comptech (ISO 9001, ISO 27001, TOGAF, ISO 42001, BOOST)
    ESCENARIO: {req.tipo_escenario}
    MÓDULOS: {', '.join(req.modulos_acoplados)}
    NUBE PRINCIPAL: {req.nube_preferida}
    CONEXIÓN E IDENTIDAD: {req.metodo_conexion_principal}
    COMPETENCIA: {req.escenario_competitivo}
    MODALIDAD Y HORIZONTE: {req.modalidad_comptech} | {req.horizonte_boost}
    SESIÓN CLIENTE: {req.cliente_auth_provider} ({req.cliente_email})

    DATOS TÉCNICOS LEVANTADOS:
    {req.informacion_cliente_libre}

    DATOS PENDIENTES POR VALIDAR:
    {pendientes_txt}

    SERVICIOS COMPTECH:
    {servicios_txt}

    TARIFARIO REFERENCIA MULTI-CAPA (USD):
    {json.dumps(PRECIOS_LISTA_MULTI_CAPA, indent=2)}
    """

    try:
        try:
            ingenieria = ejecutar_agente(
                """Eres Principal Cloud, SecOps & AI Architect en Comptech.
                Diseña la arquitectura completa, la ingesta SecOps/Wiz por GB/día, la protección por capa,
                los conectores MCP/API, los agentes IA, la integración con terceros/Marketplace y el dimensionamiento.""",
                f"Diseña la arquitectura:\n{contexto}"
            )
        except Exception:
            ingenieria = f"Diseño base para {req.nube_preferida} y {req.metodo_conexion_principal}"

        sys_pm = """Eres Senior Project Manager & Director de Consultoría en Comptech.
        Consolida el informe en JSON siguiendo la estructura de 7 secciones, etiquetando claramente los servicios de Comptech
        y reflejando exactamente los sistemas, conectores y métricas del contexto."""

        try:
            data = json.loads(ejecutar_agente(
                sys_pm,
                f"{contexto}\n\nDISEÑO DE INGENIERÍA:\n{ingenieria}",
                schema=InformeConsultoriaIntegral
            ))
        except Exception:
            data = construir_informe_respaldo(req, servicios_txt, pendientes_txt)

        # Agente 3: Auditor Final de Arquitectura, Flujo y Coherencia
        try:
            sys_aud = """Eres Auditor Final de Arquitectura y Coherencia Comptech.
            Revisa el JSON contra el CONTEXTO original y corrige cualquier inconsistencia en nombres de agentes,
            conectores MCP/API, nube, región, identidad, diagramas Mermaid y etiquetas de costos referenciales vs. servicios Comptech.
            Devuelve el JSON completo y válido."""
            data = json.loads(ejecutar_agente(
                sys_aud,
                f"CONTEXTO:\n{contexto}\n\nBORRADOR:\n{json.dumps(data, ensure_ascii=False)}",
                schema=InformeConsultoriaIntegral
            ))
        except Exception:
            pass

        impl_c = sum(float(c.get("costo_implementacion_usd", 0) or 0) for c in data.get("arquitectura_multi_capa", []))
        mens_c = sum(float(c.get("costo_mensual_usd", 0) or 0) for c in data.get("arquitectura_multi_capa", []))
        en_tabla = {(c.get("nombre_componente") or "").strip().lower() for c in data.get("arquitectura_multi_capa", [])}
        extra_s = sum(
            float(s.precio_unitario_usd * s.cantidad)
            for s in req.servicios_comptech
            if "mes" not in s.unidad.lower() and s.nombre.strip().lower() not in en_tabla
        )

        data["total_implementacion_usd"] = round(impl_c + extra_s, 2)
        data["total_mensual_usd"] = round(mens_c, 2)
        data["tco_anual_usd"] = round(data["total_implementacion_usd"] + data["total_mensual_usd"] * 12, 2)
        return data

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en motor de consultoría Comptech: {str(e)}")

@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()
