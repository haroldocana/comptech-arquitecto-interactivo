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
    pais_moneda: str = Field(default="USD (Estados Unidos / Global)")
    modulo_principal: str = Field(...)
    modulos_adicionales: List[str] = Field(default_factory=list)
    inyectar_ciberseguridad: bool = Field(default=False)
    nivel_agente_ia: Optional[str] = Field(default="Nivel 2 - Apps Externas, APIs y Servidores MCP")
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


class RubroFinancieroItem(BaseModel):
    rubro: str = Field(description="1. Licenciamiento | 2. Consumos | 3. Servicios Profesionales")
    concepto: str
    detalle_metrica_o_perfil: str
    cantidad_o_horas: float = Field(default=1.0)
    costo_unitario_usd: float = Field(default=0.0)
    subtotal_usd: float = Field(default=0.0)


class MatrizComparativaItem(BaseModel):
    opcion_o_proveedor: str
    capacidades_clave: str
    cumplimiento_seguridad_iso: str
    modelo_costos_sla: str
    recomendacion: str


class PropuestaConsultoriaJSON(BaseModel):
    titulo_propuesta: str
    resumen_ejecutivo: str
    clasificacion_modulo_y_nivel_ia: str
    arquitectura_tecnica_detallada: str
    esquema_ciberseguridad_aplicado: str
    tdr_y_comparativa_licitacion: List[MatrizComparativaItem]
    marco_normativo_iso: List[ControlISOItem]
    flujo_procesos_y_entrega: List[FaseEntrega]
    diagrama_mermaid: str = Field(
        description="Código válido en Mermaid.js (flowchart LR o graph TD) sin bloques markdown ```"
    )
    rubros_financieros: List[RubroFinancieroItem]
    tco_total_usd: float = Field(default=0.0)
    notas_validacion_financiera: str


SYSTEM_PROMPT_COMPTECH = """
Eres Arquitecto Empresarial Senior, Especialista en Ciberseguridad, Ingeniero de IA/Datos/DevOps y Consultor de Licitaciones en comptech-arquitecto-interactivo.
Genera propuestas técnicas, normativas, operativas y financieras completas en español:
1. Módulos 1 a 6:
   - Módulo 1 (IA y Modelos Agénticos): clasifica en Nivel 1 (No-Code/Low-Code, ej. Gemini Enterprise), Nivel 2 (Apps externas, APIs y servidores MCP) o Nivel 3 (Ecosistema Multi-Modelo con Machine Learning predictivo/especializado).
   - Módulo 2 (Infraestructura, Cloud y Migración), Módulo 3 (Datos/ETL/ELT/DW/Lake), Módulo 4 (DevOps/CI-CD/IaC/Observabilidad), Módulo 5 (Ciberseguridad independiente o inyectada: Zero Trust, IAM, WAF, SIEM, cifrado y Guardrails IA) y Módulo 6 (Licitaciones, Comparativas y TDR Técnicos).
2. Marco Normativo ISO obligatorio: ISO/IEC 27001, 27017, 27018, 42001, 23894, 25010, 9001 e ISO 22301.
3. Flujo de Procesos y Metodología de Entrega: levantamiento, diseño, implementación, pruebas de seguridad/calidad y paso a producción.
4. Diagrama de Arquitectura: código válido Mermaid.js ('flowchart LR' o 'graph TD') sin ```.
5. Informe Financiero y TCO: incluye los 3 rubros ('1. Licenciamiento', '2. Consumos', '3. Servicios Profesionales') y calcula subtotales y tco_total_usd.
"""


def _get_genai_client() -> genai.Client:
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("Falta configurar GEMINI_API_KEY en el entorno.")
    return genai.Client(api_key=api_key)


def _limpiar_mermaid(raw_code: str) -> str:
    txt = (raw_code or "").strip()
    if txt.startswith("```"):
        lines = [ln for ln in txt.splitlines() if not ln.strip().startswith("```")]
        txt = "\n".join(lines).strip()
    if not txt.startswith(("flowchart ", "graph ")):
        txt = 'flowchart LR\n  USR["Usuarios"] --> APP["comptech-arquitecto-interactivo"]\n  APP --> SEC["Controles Ciber e ISO"]'
    return txt


def _recalcular_finanzas(data: dict) -> dict:
    rubros = data.get("rubros_financieros") or []
    total = 0.0
    for item in rubros:
        cant = float(item.get("cantidad_o_horas") or 0.0)
        unit = float(item.get("costo_unitario_usd") or 0.0)
        sub = round(cant * unit, 2)
        item["cantidad_o_horas"] = cant
        item["costo_unitario_usd"] = unit
        item["subtotal_usd"] = sub
        total += sub
    data["tco_total_usd"] = round(total, 2)
    return data


def generar_propuesta_ia(req: SolicitudConsultoria) -> dict:
    client = _get_genai_client()
    prompt_usuario = f"""
    Cliente / Entidad: {req.cliente_nombre}
    Moneda / País: {req.pais_moneda}
    Módulo Principal: {req.modulo_principal}
    Módulos Adicionales: {", ".join(req.modulos_adicionales) if req.modulos_adicionales else "Ninguno"}
    Inyectar Ciberseguridad: {"Sí" if req.inyectar_ciberseguridad else "No"}
    Clasificación Agéntica: {req.nivel_agente_ia}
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
                parsed["diagrama_mermaid"] = _limpiar_mermaid(parsed.get("diagrama_mermaid", ""))
                return _recalcular_finanzas(parsed)
            except Exception as exc:
                ultimo_error = exc
                msg = str(exc)
                if any(code in msg for code in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED")):
                    time.sleep(1.5 * (intento + 1))
                    continue
                break
    raise RuntimeError(f"Error generando propuesta con Gemini API: {ultimo_error}")


def mermaid_a_png_bytes(mermaid_code: str) -> bytes | None:
    import requests

    limpio = _limpiar_mermaid(mermaid_code)
    encoded = base64.urlsafe_b64encode(limpio.encode("utf-8")).decode("ascii")
    try:
        r = requests.get(f"https://mermaid.ink/img/{encoded}", timeout=12)
        if r.status_code == 200 and r.content:
            return r.content
    except Exception:
        return None
    return None
