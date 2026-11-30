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

PRECIOS_LISTA_POR_MARCA_Y_LICENCIA = {
    "Suites_y_Migracion": {
        "Google_Workspace_Business_Standard_Usr_Mes": 14.0,
        "Google_Workspace_Business_Plus_Usr_Mes": 22.0,
        "Microsoft_365_Business_Standard_Usr_Mes": 12.5,
        "Microsoft_365_E3_Usr_Mes": 36.0,
        "Migracion_Suite_Por_Usuario_Ref": 18.0
    },
    "Ciberseguridad_y_SecOps": {
        "SecOps_Standard_GB_Anio": 1.95,
        "SecOps_Enterprise_GB_Anio": 2.40,
        "SecOps_Enterprise_Plus_GB_Anio": 4.60,
        "Wiz_Carga_Mes_Ref": 18.0,
        "CrowdStrike_Endpoint_Mes_Ref": 12.0,
        "Datadog_Host_Mes_Ref": 15.0,
        "Fortinet_Nube_Mes_Ref": 140.0,
        "PaloAlto_Nube_Mes_Ref": 165.0,
        "CheckPoint_Nube_Mes_Ref": 160.0,
        "CyberArk_Usr_Mes_Ref": 25.0,
        "Checkmarx_Dev_Mes_Ref": 45.0,
        "Barracuda_Mes_Ref": 110.0,
        "Chrome_Enterprise_Premium_Usr_Mes_Ref": 6.0
    },
    "Agentes_CRM_ERP_DB_y_Nube": {
        "LLM_Input_1M_Tokens": 0.75,
        "LLM_Output_1M_Tokens": 3.75,
        "Conector_MCP_CRM_ERP_DB_Mes_Ref": 140.0,
        "Compute_y_VectorDB_Mes_Ref": 250.0,
        "GitLab_GitHub_Usr_Mes_Ref": 25.0
    }
}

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
    metodo_conexion_principal: str = "APIs / MCP + Identidad Federada"
    escenario_competitivo: str = "Licitación Pública / Comparativa de Marcas"
    modalidad_comptech: str = "Híbrido Comptech + VTO Cliente"
    horizonte_boost: str = "Versión Acelerada BOOST (~4 meses: M1-M4)"
    servicios_comptech: List[ServicioConsultoriaComptech]
    cliente_auth_provider: Optional[str] = "Google"
    cliente_email: Optional[str] = ""

class DisenoAgenteIA(BaseModel):
    nombre_agente: str
    proposito_negocio: str
    modelo_ia_y_herramientas: str
    flujo_automatizacion_proceso: str
    consumo_estimado_mes: str
    nivel_riesgo_ia: str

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

def ejecutar_agente(system_instruction: str, prompt: str, schema=None):
    config = types.GenerateContentConfig(system_instruction=system_instruction, temperature=0.15)
    if schema:
        config.response_mime_type = "application/json"
        config.response_schema = schema
    last_err = None
    for model_name in dict.fromkeys(FALLBACK_MODELS):
        for attempt in range(3):
            try:
                response = client.models.generate_content(model=model_name, contents=prompt, config=config)
                if response and response.text:
                    return response.text
                raise ValueError("Respuesta vacía.")
            except Exception as err:
                last_err = err
                s = str(err)
                if any(k in s for k in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")):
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
        "titulo_proyecto": f"{req.tipo_escenario} · {req.nube_preferida}",
        "cliente_detectado": "Entidad / Cliente Evaluado",
        "resumen_ejecutivo_consultoria": f"Propuesta integral Comptech para {req.nube_preferida} con enfoque {req.tipo_escenario}. Costos de referencia según lista por marca y licenciamiento.",
        "supuestos_y_datos_por_validar": [pendientes_txt],
        "diagrama_arquitectura_mermaid": "flowchart TB\n  U[Usuarios y Suites] --> IAM[Identidad y Ciber]\n  IAM --> AG[Agentes IA y Modelos ML]\n  AG --> MCP[Conectores MCP y APIs]\n  MCP --> SYS[CRM ERP y Bases de Datos]",
        "diagrama_flujo_trabajo_mermaid": "sequenceDiagram\n  participant C as Usuario/Sistema\n  participant AG as Agente IA\n  participant ML as Herramientas ML y MCP\n  participant DB as CRM/ERP/BD\n  C->>AG: Solicitud o evento\n  AG->>ML: Invoca modelo ML / herramienta\n  ML->>DB: Consulta o actualiza vía MCP/API\n  DB-->>AG: Respuesta y auditoría",
        "diseno_agentes_y_automatizacion": [
            {
                "nombre_agente": "Agente Empresarial CRM / ERP / BD",
                "proposito_negocio": "Automatizar consultas, validaciones y acciones sobre CRM, ERP y bases de datos con control humano (HITL).",
                "modelo_ia_y_herramientas": "Componentes: LLM orquestador, memoria, políticas y herramientas ML (clasificación, predicción, extracción) vía APIs y servidores MCP.",
                "flujo_automatizacion_proceso": "1. Disparador/evento. 2. Validación de permisos y políticas. 3. Invocación de modelo ML y conector MCP/API sobre CRM/ERP/BD. 4. Aprobación HITL y registro.",
                "consumo_estimado_mes": "Dimensionamiento por ejecuciones/mes, tokens y llamadas MCP/ML.",
                "nivel_riesgo_ia": "Medio"
            }
        ],
        "fundacion_cloud_iam_y_conectividad": [
            {
                "orden": 1,
                "dominio_fundacion": "1. Fundación, Licencias/Migración, Ciber y Conectividad",
                "configuracion_tecnica": f"{req.nube_preferida} · {req.metodo_conexion_principal}",
                "politicas_seguridad_aplicadas": "RBAC, MFA, cifrado, DLP y auditoría.",
                "tiempo_implementacion_dias": 15
            }
        ],
        "arquitectura_multi_capa": [
            {
                "capa_arquitectura": "Servicios Comptech",
                "proveedor_o_origen": "Comptech",
                "nombre_componente": "Servicios de Consultoría e Ingeniería",
                "referencia_funcional": servicios_txt or "Servicios Comptech",
                "detalle_licenciamiento_o_metrica": "Según tarifa y cantidades configuradas",
                "origen_tarifa": "Servicio Comptech",
                "costo_implementacion_usd": t_impl,
                "costo_mensual_usd": mens_s
            },
            {
                "capa_arquitectura": "Infraestructura, Ciber, Licencias e IA",
                "proveedor_o_origen": req.nube_preferida,
                "nombre_componente": "Consumo Base Referencial",
                "referencia_funcional": "Cómputo, conectividad, ciberseguridad y modelos/ML",
                "detalle_licenciamiento_o_metrica": "Lista de referencia por marca y tipo de licencia",
                "origen_tarifa": "Lista de Referencia",
                "costo_implementacion_usd": 0.0,
                "costo_mensual_usd": base_mes
            }
        ],
        "marcos_y_politicas_entregables": [
            {
                "dominio": "Arquitectura, Seguridad y Gobierno IA",
                "nombre_entregable": "TOGAF, ISO 27001, ISO 42001 y TDR Técnico",
                "alcance_y_controles": "Criterios técnicos, trazabilidad, licenciamiento y control de agentes/ML.",
                "modalidad_entrega": "Documento técnico y especificaciones"
            }
        ],
        "alcance_terminos_y_sugerencias": {
            "incluye_en_alcance": ["Diseño de arquitectura, flujo, comparativa por marca/licencia y plan BOOST."],
            "excluye_del_alcance": ["Cambios fuera del TDR o licencias ya poseídas que no requieran renovación."],
            "prerequisitos_cliente": ["Definición de requerimientos, accesos y validación técnica."],
            "terminos_despliegue_y_entrega": f"{req.horizonte_boost} · {req.modalidad_comptech}",
            "sugerencias_estrategicas_consultor": [
                "Descontar licencias de Workspace o Microsoft 365 cuando el cliente ya las posea y centrar el costo en migración o complementos.",
                "Establecer criterios objetivos y ponderables de evaluación técnica y económica en licitaciones públicas."
            ]
        },
        "matriz_riesgos_pm": [
            {
                "id_riesgo": "R-01",
                "categoria": "Técnico / Integración",
                "descripcion_riesgo": "Latencia, permisos o cambios de esquema en CRM, ERP, bases de datos o suites durante migración/integración.",
                "probabilidad_impacto": "Media · Medio",
                "plan_mitigacion_comptech": "Pruebas por fases, conectores MCP/API controlados y validación previa."
            }
        ],
        "comparativa_proveedores_cloud": [
            {
                "proveedor": req.nube_preferida,
                "es_recomendado": True,
                "justificacion_integral": "Alineado con requisitos técnicos, seguridad, licenciamiento y escalabilidad.",
                "inversion_implementacion_usd": t_impl,
                "costo_recurrente_mensual_usd": t_mes,
                "tco_anual_usd": t_tco
            }
        ],
        "inteligencia_competitiva": {
            "arquetipo_competidor": req.escenario_competitivo,
            "en_que_gana_comptech": "Integración clara de teoría y práctica agéntica (APIs/MCP/ML), licencias/migración, ciberseguridad y costos por marca.",
            "riesgo_a_vigilar": "Ofertas con costos ocultos por licenciamiento adicional o falta de cobertura de seguridad.",
            "frase_posicionamiento": "Arquitectura verificable, comparativa transparente y costos trazables por marca y licencia.",
            "pregunta_trampa_clave": "¿Cómo se desglosa el costo por marca y tipo de licencia y qué pasa con las licencias que ya posee la organización?"
        },
        "cronograma_pm_boost": [
            {
                "fase_boost": "M1-M4 BOOST",
                "duracion": req.horizonte_boost,
                "entregables_multi_capa": ["Levantamiento/TDR", "Arquitectura/Agentes/Ciber/Migración", "Pruebas/Entrega"],
                "hito_formal": "Acta de conformidad y cierre",
                "responsables_raci": "Comptech (R/A) · Cliente/Entidad (C/I)"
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
    return PRECIOS_LISTA_POR_MARCA_Y_LICENCIA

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
    ESCENARIO / COMBINACIÓN: {req.tipo_escenario}
    MÓDULOS ACOPLADOS: {', '.join(req.modulos_acoplados)}
    NUBE PRINCIPAL: {req.nube_preferida}
    CONEXIÓN E IDENTIDAD: {req.metodo_conexion_principal}
    CONTEXTO COMPETITIVO / LICITACIÓN: {req.escenario_competitivo}
    MODALIDAD Y HORIZONTE: {req.modalidad_comptech} | {req.horizonte_boost}
    SESIÓN CLIENTE: {req.cliente_auth_provider} ({req.cliente_email})

    DATOS LEVANTADOS:
    {req.informacion_cliente_libre}

    DATOS PENDIENTES POR VALIDAR:
    {pendientes_txt}

    SERVICIOS COMPTECH:
    {servicios_txt}

    PRECIOS DE LISTA POR MARCA Y TIPO DE LICENCIAMIENTO (USD):
    {json.dumps(PRECIOS_LISTA_POR_MARCA_Y_LICENCIA, indent=2)}
    """

    try:
        try:
            ingenieria = ejecutar_agente(
                """Eres Principal Enterprise Architect en Comptech.
                Diseña la solución combinando según necesidad: licencias y migración de Google Workspace o Microsoft 365 (respetando si ya las posee),
                arquitectura de agentes IA para CRM/ERP/BD (componentes teóricos, conexión vía APIs/MCP y modelos de ML como herramientas),
                ciberseguridad/SecOps y comparativa de marcas con precios de lista y licenciamiento.""",
                f"Diseña:\n{contexto}"
            )
        except Exception:
            ingenieria = f"Diseño base para {req.nube_preferida} y {req.metodo_conexion_principal}"

        sys_pm = """Eres Senior PM & Director en Comptech. Consolida el JSON de 7 secciones reflejando exactamente los módulos combinados,
        licencias/migración de Workspace o Microsoft 365, agentes CRM/ERP/BD con APIs/MCP/ML, ciberseguridad y costos por marca y licencia."""

        try:
            data = json.loads(ejecutar_agente(
                sys_pm,
                f"{contexto}\n\nDISEÑO DE INGENIERÍA:\n{ingenieria}",
                schema=InformeConsultoriaIntegral
            ))
        except Exception:
            data = construir_informe_respaldo(req, servicios_txt, pendientes_txt)

        try:
            sys_aud = """Eres Auditor Final de Arquitectura y Coherencia Comptech. Revisa el JSON contra el CONTEXTO:
            valida coherencia de arquitectura, flujos, licencias/migración (Workspace/M365 o ya poseídas), agentes CRM/ERP/BD (APIs/MCP/ML),
            ciberseguridad y costos por marca y licenciamiento. Devuelve JSON válido."""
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
