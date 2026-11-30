import base64
import json
import os
import time
from typing import List, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

PRIMARY_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
FALLBACK_MODELS = [PRIMARY_MODEL, "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash"]


class SolicitudConsultoria(BaseModel):
    cliente_nombre: str = Field(..., min_length=2)
    pais_moneda: str = Field(default="USD · Guatemala / LATAM")
    modulo_principal: str = Field(...)
    modulos_adicionales: List[str] = Field(default_factory=list)
    inyectar_ciberseguridad: bool = Field(default=False)
    nivel_agente_ia: Optional[str] = Field(
        default="Nivel 3 - Ecosistema Multi-Modelo con Machine Learning predictivo/especializado"
    )
    marcas_competencia: List[str] = Field(default_factory=list)
    contexto_cliente: str = Field(..., min_length=10)
    usuarios_estimados: int = Field(default=100, ge=1)
    horizonte_meses: int = Field(default=12, ge=1, le=60)


class ControlISOItem(BaseModel):
    norma: str
    controles_tecnicos: str
    entregables_documentales: str


class FaseEntrega(BaseModel):
    fase: str
    duracion_estimada: str
    actividades_clave: str
    criterio_salida: str


class ProcedimientoOperativoItem(BaseModel):
    codigo_procedimiento: str
    nombre_procedimiento: str
    modulo_o_herramienta_asociada: str
    rol_responsable: str
    pasos_y_controles: str
    frecuencia_y_evidencia: str


class HerramientaCostoItem(BaseModel):
    herramienta_o_servicio: str
    modulo_y_nube: str = Field(
        description="Indica el módulo (1 a 6), componente ML/IA/Ciber/DevSecOps/Observabilidad y nube"
    )
    rol_y_proceso_implementacion: str
    costo_implementacion_usd: float = Field(default=0.0)
    costo_consumo_mensual_usd: float = Field(default=0.0)
    costo_soporte_mensual_usd: float = Field(default=0.0)
    subtotal_horizonte_usd: float = Field(default=0.0)
    dictamen_auditoria_herramienta: str = Field(
        description="Ratificación o ajuste para evitar exageración y priorizar costo-beneficio"
    )


class RubroFinancieroItem(BaseModel):
    rubro: str = Field(
        description="1. Implementación / Servicios | 2. Licenciamiento y Consumos | 3. Soporte y Continuidad"
    )
    concepto: str
    detalle_metrica_o_perfil: str
    cantidad_o_horas: float = Field(default=1.0)
    costo_unitario_usd: float = Field(default=0.0)
    subtotal_usd: float = Field(default=0.0)


class MatrizComparativaItem(BaseModel):
    opcion_o_proveedor: str = Field(
        description="Incluye comparativa de AWS, Google Cloud (GCP) y Microsoft Azure"
    )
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


class AuditoriaRatificacionSolucion(BaseModel):
    estado_auditoria: str = Field(description="Ratificada | Ajustada por Optimización Costo-Beneficio")
    evaluacion_anti_exageracion: str = Field(
        description="Verifica que los costos de implementación, consumo y soporte no sean exagerados ni sobredimensionados"
    )
    ratificacion_esquema_implementacion: str = Field(
        description="Explica cómo se ratifica o ajusta el plan de implementación de todos los módulos, modelos ML y herramientas"
    )
    opcion_elegida_mejor_costo_beneficio: str = Field(
        description="Indica claramente la opción/arquitectura/nube elegida por mejor relación costo-beneficio para el cliente"
    )
    por_que_se_elige: str = Field(
        description="Argumentación objetiva del porqué de la elección (valor, costo controlado, seguridad/ISO, ML/escalabilidad y retorno)"
    )
    ajustes_aplicados_a_la_lista: List[str] = Field(default_factory=list)


class PropuestaConsultoriaJSON(BaseModel):
    titulo_propuesta: str
    resumen_ejecutivo: str
    clasificacion_modulo_y_nivel_ia: str
    arquitectura_tecnica_detallada: str
    proceso_explicativo_implementacion: str
    esquema_ciberseguridad_aplicado: str
    procedimientos_operativos: List[ProcedimientoOperativoItem]
    tdr_y_comparativa_licitacion: List[MatrizComparativaItem]
    analisis_competitivo_y_ventaja_comercial: AnalisisCompetitivoComercial
    marco_normativo_iso: List[ControlISOItem]
    flujo_procesos_y_entrega: List[FaseEntrega]
    diagrama_mermaid: str = Field(
        description="Diagrama de arquitectura válido en Mermaid.js (flowchart LR o graph TD) sin bloques markdown ```"
    )
    diagrama_flujo_mermaid: str = Field(
        description="Diagrama de flujo de procesos y procedimientos válido en Mermaid.js (flowchart TD o graph TD) sin bloques markdown ```"
    )
    desglose_herramientas_y_soporte: List[HerramientaCostoItem]
    rubros_financieros: List[RubroFinancieroItem]
    auditoria_y_ratificacion: AuditoriaRatificacionSolucion
    total_implementacion_usd: float = Field(default=0.0)
    total_consumo_horizonte_usd: float = Field(default=0.0)
    total_soporte_horizonte_usd: float = Field(default=0.0)
    tco_total_usd: float = Field(default=0.0)
    notas_validacion_financiera: str


SYSTEM_PROMPT_COMPTECH = """
Eres Arquitecto Empresarial Principal, Especialista en Ciberseguridad/SecOps, Ingeniero de IA/Machine Learning/Datos/DevSecOps/Observabilidad, Auditor FinOps/TDR y Consultor Comercial Senior en comptech-arquitecto-interactivo.
Genera una consultoría completa, moderna, realista y proporcionada en español bajo estas reglas:
1. Tecnología de Punta y Machine Learning Transversal:
   - Integra ML y capacidades agénticas de vanguardia (modelos fundacionales/multimodales, MCP/APIs, RAG híbrido, ML predictivo/clasificación/forecasting, detección de anomalías y drift con ML/LLMOps, evaluación automatizada y guardrails) en arquitectura, datos, ciberseguridad, operaciones y FinOps.
2. Ciberseguridad, DevSecOps y Observabilidad con Herramientas Específicas:
   - Cuando aplique a ciberseguridad, cloud, DevOps/automatización o monitoreo, incluye explícitamente y con el mismo rigor de implementación, procedimientos y costos: SecOps, Wiz, Chrome Enterprise Premium, CrowdStrike, GitLab y Datadog (ajustando su dimensionamiento al tamaño del cliente para evitar exageración).
3. Comparativa de las 3 Nubes Públicas:
   - Incluye siempre AWS, Google Cloud (GCP) y Microsoft Azure en 'tdr_y_comparativa_licitacion'.
4. Módulo de Análisis Competitivo y Ventaja Comercial:
   - Completa 'analisis_competitivo_y_ventaja_comercial' evaluando las marcas de competencia indicadas (o las alternativas típicas del mercado si no se especifican), mostrando ventajas, beneficios para el cliente y por qué la solución recomendada por la consultoría es superior comercial y técnicamente.
5. Dos Diagramas Mermaid Válidos (sin ```):
   - 'diagrama_mermaid': arquitectura técnica de componentes, ML/agentes, datos/MCP, ciber/DevSecOps/observabilidad y nube.
   - 'diagrama_flujo_mermaid': flujo de procesos, validaciones, respuesta/procedimientos y controles.
6. Costos por Cada Herramienta y Totales Globales + Auditoría Anti-Exageración:
   - En 'desglose_herramientas_y_soporte', calcula subtotal_horizonte_usd = costo_implementacion_usd + ((costo_consumo_mensual_usd + costo_soporte_mensual_usd) * horizonte_meses).
   - En 'auditoria_y_ratificacion', evita exageraciones, ratifica o ajusta la implementación y elige SIEMPRE la mejor opción costo-beneficio explicando el porqué.
7. Marco Normativo ISO obligatorio: ISO/IEC 27001, 27017, 27018, 42001, 23894, 25010, 9001 e ISO 22301.
"""


def _get_genai_client() -> genai.Client:
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("Falta configurar GEMINI_API_KEY en el entorno.")
    return genai.Client(api_key=api_key)


def _limpiar_mermaid(raw_code: str, fallback_type: str = "arquitectura") -> str:
    txt = (raw_code or "").strip()
    if txt.startswith("```"):
        lines = [ln for ln in txt.splitlines() if not ln.strip().startswith("```")]
        txt = "\n".join(lines).strip()
    if not txt.startswith(("flowchart ", "graph ")):
        if fallback_type == "flujo":
            txt = (
                'flowchart TD\n'
                '  IN["Evento / Solicitud"] --> ML1["Predicción y Clasificación ML"]\n'
                '  ML1 --> SEC["CrowdStrike + Wiz + Chrome EP + SecOps"]\n'
                '  SEC --> OPS["GitLab CI/CD + Datadog + Procedimientos"]\n'
                '  OPS --> FIN["Cierre y Auditoría ISO"]'
            )
        else:
            txt = (
                'flowchart LR\n'
                '  USR["Usuarios / Chrome EP"] --> SEC["CrowdStrike + Wiz + SecOps"]\n'
                '  SEC --> IA["Agentes IA + Modelos ML + MCP"]\n'
                '  IA --> DEV["GitLab + Datadog + Nube"]'
            )
    return txt


def _recalcular_finanzas(data: dict, horizonte_meses: int = 12) -> dict:
    meses = max(1, int(horizonte_meses or 12))
    data["horizonte_meses"] = meses
    herramientas = data.get("desglose_herramientas_y_soporte") or []

    total_impl = 0.0
    total_cons_horizonte = 0.0
    total_sop_horizonte = 0.0

    for h in herramientas:
        impl = float(h.get("costo_implementacion_usd") or 0.0)
        cons_m = float(h.get("costo_consumo_mensual_usd") or 0.0)
        sop_m = float(h.get("costo_soporte_mensual_usd") or 0.0)
        sub_h = round(impl + (cons_m + sop_m) * meses, 2)

        h["costo_implementacion_usd"] = round(impl, 2)
        h["costo_consumo_mensual_usd"] = round(cons_m, 2)
        h["costo_soporte_mensual_usd"] = round(sop_m, 2)
        h["subtotal_horizonte_usd"] = sub_h

        total_impl += impl
        total_cons_horizonte += cons_m * meses
        total_sop_horizonte += sop_m * meses

    rubros = data.get("rubros_financieros") or []
    total_rubros = 0.0
    for item in rubros:
        cant = float(item.get("cantidad_o_horas") or 0.0)
        unit = float(item.get("costo_unitario_usd") or 0.0)
        sub = round(cant * unit, 2)
        item["cantidad_o_horas"] = cant
        item["costo_unitario_usd"] = unit
        item["subtotal_usd"] = sub
        total_rubros += sub

    if herramientas:
        tco_calculado = round(total_impl + total_cons_horizonte + total_sop_horizonte, 2)
        if abs(tco_calculado - total_rubros) > 0.01 and total_rubros > 0:
            data["notas_validacion_financiera"] = (
                f"{data.get('notas_validacion_financiera', '')} "
                f"Auditoría global ({meses} meses): Implementación ${total_impl:,.2f} + "
                f"Consumo ${total_cons_horizonte:,.2f} + Soporte ${total_sop_horizonte:,.2f} = ${tco_calculado:,.2f} USD."
            ).strip()
        data["total_implementacion_usd"] = round(total_impl, 2)
        data["total_consumo_horizonte_usd"] = round(total_cons_horizonte, 2)
        data["total_soporte_horizonte_usd"] = round(total_sop_horizonte, 2)
        data["tco_total_usd"] = tco_calculado
    else:
        data["tco_total_usd"] = round(total_rubros, 2)

    return data


def generar_propuesta_ia(req: SolicitudConsultoria) -> dict:
    client = _get_genai_client()
    competencia_txt = ", ".join(req.marcas_competencia) if req.marcas_competencia else "Alternativas habituales del mercado"
    prompt_usuario = f"""
    Cliente / Entidad: {req.cliente_nombre}
    Moneda / País: {req.pais_moneda}
    Módulo Principal: {req.modulo_principal}
    Módulos Adicionales: {", ".join(req.modulos_adicionales) if req.modulos_adicionales else "Ninguno"}
    Inyectar Ciberseguridad: {"Sí" if req.inyectar_ciberseguridad else "No"}
    Clasificación Agéntica / ML: {req.nivel_agente_ia}
    Marcas de Competencia a Analizar: {competencia_txt}
    Usuarios Estimados: {req.usuarios_estimados}
    Horizonte (Meses): {req.horizonte_meses}
    Caso del Cliente: {req.contexto_cliente}
    """
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT_COMPTECH,
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=PropuestaConsultoriaJSON,
    )
    ultimo_error = None
    for modelo in dict.fromkeys(FALLBACK_MODELS):
        for intento in range(3):
            try:
                resp = client.models.generate_content(model=modelo, contents=prompt_usuario, config=config)
                if not resp or not resp.text:
                    raise ValueError("Respuesta vacía del modelo.")
                parsed = json.loads(resp.text)
                parsed["diagrama_mermaid"] = _limpiar_mermaid(parsed.get("diagrama_mermaid", ""), "arquitectura")
                parsed["diagrama_flujo_mermaid"] = _limpiar_mermaid(parsed.get("diagrama_flujo_mermaid", ""), "flujo")
                return _recalcular_finanzas(parsed, horizonte_meses=req.horizonte_meses)
            except Exception as exc:
                ultimo_error = exc
                msg = str(exc)
                if any(code in msg for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED")):
                    time.sleep(1.5 * (intento + 1))
                    continue
                break
    raise RuntimeError(f"Error generando propuesta con Gemini API: {ultimo_error}")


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
