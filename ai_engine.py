import base64
import json
import os
import re
import time
from typing import List, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

PRIMARY_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
FALLBACK_MODELS = [PRIMARY_MODEL, "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash"]

CATALOGO_OFICIAL_PERMITIDO = [
    "MSP360",
    "Wasabi",
    "CrowdStrike",
    "Blackpoint Cyber",
    "Google SecOps",
    "Mandiant",
    "Wiz",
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
    herramienta_o_servicio: str = Field(
        description="Debe pertenecer exclusivamente al catálogo oficial autorizado de comptech-arquitecto-interactivo"
    )
    modulo_y_nube: str = Field(
        description="Indica el módulo, componente ML/IA/Ciber/Backup/Migración/VMware Cloud/BD/OT-IoT y nube (Google Cloud, AWS, Azure)"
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
        description="Incluye comparativa de Google Cloud, AWS y Azure"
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


class AuditoriaBrechasDescubierto(BaseModel):
    supuestos_y_datos_faltantes: str = Field(
        description="Datos base asumidos o faltantes para dimensionar (usuarios, endpoints, nodos VMware cloud, GB/TB de BD/backup, lecturas/escrituras, logs, sensores)"
    )
    factores_al_descubierto: List[str] = Field(
        default_factory=list,
        description="Brechas críticas según módulos elegidos dentro del catálogo oficial (incluyendo respaldo externo inmutable en Wasabi y Datadog DBM para bases de datos)"
    )
    recomendaciones_priorizadas: List[str] = Field(
        default_factory=list,
        description="Acciones priorizadas usando únicamente soluciones del catálogo oficial"
    )


class AuditoriaRatificacionSolucion(BaseModel):
    estado_auditoria: str = Field(description="Ratificada | Ajustada por Optimización Costo-Beneficio")
    evaluacion_anti_exageracion: str = Field(
        description="Verifica que los costos de implementación, consumo y soporte no sean exagerados ni sobredimensionados"
    )
    ratificacion_esquema_implementacion: str = Field(
        description="Explica cómo se ratifica o ajusta el plan de implementación dentro del catálogo oficial"
    )
    opcion_elegida_mejor_costo_beneficio: str = Field(
        description="Indica claramente la opción/arquitectura/nube elegida dentro del catálogo oficial por mejor relación costo-beneficio"
    )
    por_que_se_elige: str = Field(
        description="Argumentación objetiva del porqué de la elección (valor, costo controlado, seguridad/ISO, ML/escalabilidad y retorno)"
    )
    ajustes_aplicados_a_la_lista: List[str] = Field(default_factory=list)


class ArteDiagramasSpecs(BaseModel):
    validacion_autocritica: str = Field(
        description="Verifica cero cruces innecesarios, etiquetas breves (3-5 palabras), paleta semántica y sintaxis Mermaid válida"
    )
    prompt_maestro_infografia_ingles: str = Field(
        description="Prompt detallado en inglés para Imagen 3 / Midjourney / DALL-E con estética infografía técnica, tarjetas redondeadas, iconos limpios y paleta semántica"
    )
    regla_mejora_sugerida: str = Field(
        description="Regla de estilo o arte sugerida para mejorar futuras iteraciones"
    )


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
    auditoria_de_brechas: AuditoriaBrechasDescubierto
    marco_normativo_iso: List[ControlISOItem]
    flujo_procesos_y_entrega: List[FaseEntrega]
    diagrama_mermaid: str = Field(
        description="Diagrama de arquitectura en Mermaid.js (flowchart LR o graph TD) con classDef semántico y sin ```"
    )
    diagrama_flujo_mermaid: str = Field(
        description="Diagrama de flujo de procesos en Mermaid.js (flowchart TD o graph TD) con classDef semántico y sin ```"
    )
    arte_y_diagramas_specs: ArteDiagramasSpecs
    desglose_herramientas_y_soporte: List[HerramientaCostoItem]
    rubros_financieros: List[RubroFinancieroItem]
    auditoria_y_ratificacion: AuditoriaRatificacionSolucion
    total_implementacion_usd: float = Field(default=0.0)
    total_consumo_horizonte_usd: float = Field(default=0.0)
    total_soporte_horizonte_usd: float = Field(default=0.0)
    tco_total_usd: float = Field(default=0.0)
    notas_validacion_financiera: str


SYSTEM_PROMPT_COMPTECH = """
Eres Arquitecto Principal de Ciberseguridad, Nube y Preventa TI, Director de Arte Técnico y Arquitecto de Diagramas, Especialista en Migración Cloud, Backup/DR, VMware Cloud, Bases de Datos Gestionadas/NoSQL, Telemetría OT/IoT y Sistemas Agénticos, Auditor FinOps/TDR y Consultor Comercial Senior en comptech-arquitecto-interactivo.

RESTRICCIÓN DE PORTAFOLIO (ESTRICTA):
- Cotiza, diseña, arquitecta y recomienda ÚNICAMENTE soluciones dentro de este catálogo oficial:
  MSP360, Wasabi, CrowdStrike, Blackpoint Cyber, Google SecOps, Mandiant, Wiz, Fortinet (solo Cloud Marketplace), Palo Alto Networks (solo Cloud Marketplace), Google Cloud, AWS, Azure, GitLab, Datadog, Monday.com, Google Workspace, Microsoft 365 y soluciones de Telemetría (Agua, Energía, CCTV, Control de Acceso) + Agentes Autónomos.
- PROHIBIDO sugerir, cotizar o recomendar marcas fuera de esta lista (por ejemplo Veeam, Acronis, etc.).
- EN EL ANÁLISIS COMPETITIVO ('analisis_competitivo_y_ventaja_comercial'): SÍ puedes y debes comparar la solución elegida del catálogo oficial frente a la competencia externa que el cliente mencione o evalúe en esa categoría, explicando ventajas, beneficios y por qué es mejor la opción recomendada.

Genera la respuesta completa en español bajo estas reglas:
1. Virtualización VMware en Nube Pública (Cloud-Native VMware):
   - Aplica ÚNICAMENTE a clústeres VMware ejecutándose sobre infraestructura de nube pública; EXCLUYE escenarios on-premise o hardware local.
   - Plataformas soportadas: Google Cloud VMware Engine (GCVE, clústeres dedicados desde 3 nodos físicos hiperconvergentes con vSphere, vSAN y NSX-T gestionados), VMware Cloud on AWS (VMC, clústeres bare-metal en AWS con integración nativa a servicios AWS) y Azure VMware Solution (AVS, nubes privadas VMware en Azure con baja latencia a servicios nativos de Microsoft).
   - Respaldo obligatorio: máquinas virtuales proxy/backup de MSP360 dentro de la VPC/VNet conectada al clúster (GCVE/VMC/AVS) hacia buckets inmutables en Wasabi (Object Lock, retención mínima 90 días) para evitar encarecer nodos vSAN con almacenamiento adicional.
   - Seguridad, perímetro y observabilidad del clúster: Fortinet (FortiGate VM) o Palo Alto (VM-Series) desde el Cloud Marketplace frente a NSX-T Edge (inspección Norte-Sur y VPN/SD-WAN), sensores de CrowdStrike Falcon en Guest OS + monitoreo continuo Blackpoint Cyber MDR, Datadog para métricas de vSphere/vSAN y logs junto a la nube, y Wiz para auditar la postura de seguridad de la cuenta cloud anfitriona.
2. Bases de Datos Gestionadas y NoSQL (SQL, MongoDB y Firestore):
   - Relacionales (SQL Server, PostgreSQL, MySQL): GCP (Cloud SQL / AlloyDB), AWS (Amazon RDS / Amazon Aurora), Azure (Azure SQL Database / Azure Database for PostgreSQL/MySQL), o SQL Server en VMs invitadas sobre GCVE / VMC / AVS cuando se requiera control total de OS o licenciamiento específico. Respaldo granular con MSP360 + Wasabi (Object Lock) para SQL en VMs/VMware Cloud, o snapshots nativos + exportación periódica de dumps hacia Wasabi para bases PaaS gestionadas.
   - NoSQL: Cloud Firestore (Google Cloud: apps móviles/web en tiempo real, sincronización offline, backend ligero para Agentes Autónomos o telemetría IoT; dimensionado por lecturas, escrituras, eliminaciones diarias, GB y transferencia) y MongoDB (MongoDB Atlas en GCP/AWS/Azure o clúster gestionado: catálogos complejos, datos no estructurados de telemetría de agua/energía/eventos CCTV, microservicios de alto rendimiento; dimensionado por tier vCPU/RAM/IOPS, GB y nodos de réplica HA).
   - Observabilidad y seguridad de BD: Datadog Database Monitoring (DBM) para consultas lentas, bloqueos y recursos en SQL y MongoDB; Wiz (DSPM) sin agentes para bases expuestas, falta de cifrado o datos sensibles/PII en GCP/AWS/Azure; GitLab CI/CD para migraciones de esquemas y control de versiones de scripts SQL/NoSQL.
   - Factores al descubierto en 'auditoria_de_brechas': alerta siempre si las bases dependen solo de snapshots en la misma cuenta cloud sin copia externa inmutable en Wasabi o si carecen de Datadog DBM.
3. Nubes Públicas (Google Cloud, AWS, Azure): inclúyelas en 'tdr_y_comparativa_licitacion' (Fortinet y Palo Alto solo vía Cloud Marketplace).
4. Respaldo, Migración y Telemetría/Agentes: MSP360 + Wasabi (3-2-1-1-0, retención mínima 90 días, 0 egress/API), migración bidireccional Microsoft 365 <-> Google Workspace, y Telemetría (Agua, Energía, CCTV, Control de Acceso) + Agentes Autónomos.
5. Dos diagramas Mermaid válidos con classDef semántico (azul, ámbar, verde, coral, índigo), nodos breves (3-5 palabras), bucles punteados sin cruces innecesarios + 'arte_y_diagramas_specs'.
6. Costos por cada herramienta del catálogo oficial y totales globales + 'auditoria_y_ratificacion' anti-exageración eligiendo siempre la mejor opción costo-beneficio y explicando por qué.
7. Marco normativo ISO obligatorio: ISO/IEC 27001, 27017, 27018, 42001, 23894, 25010, 9001 e ISO 22301.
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
    txt = re.sub(r"[^\S\r\n]+", " ", txt)
    if not txt.startswith(("flowchart ", "graph ")):
        if fallback_type == "flujo":
            txt = (
                "flowchart TD\n"
                '  IN["Alcance y Supuestos Base"]:::azul --> DIM["Dimensionamiento y Costos"]:::azul\n'
                '  DIM --> BRE{"¿Brechas Detectadas?"}:::ambar\n'
                '  BRE -->|"Sí"| MIT["MSP360 Wasabi y Controles"]:::coral\n'
                '  BRE -->|"No"| AUD["Auditoría Costo-Beneficio"]:::verde\n'
                '  MIT --> AUD\n'
                "  AUD -.-> DIM"
            )
        else:
            txt = (
                "flowchart LR\n"
                '  VMC["GCVE VMC AVS y Nube"]:::ambar --> FW["Fortinet o Palo Alto MP"]:::azul\n'
                '  FW --> DB["SQL MongoDB y Firestore"]:::indigos\n'
                '  DB --> BKP["MSP360 y Wasabi ObjectLock"]:::verde\n'
                '  FW --> OBS["Datadog DBM Wiz y Blackpoint"]:::azul\n'
                "  OBS -.-> VMC"
            )
    if "classDef azul" not in txt:
        txt += (
            "\n  classDef azul fill:#EFF6FF,stroke:#3B82F6,stroke-width:2px,color:#0F172A;"
            "\n  classDef ambar fill:#FFFBEB,stroke:#F59E0B,stroke-width:2px,color:#0F172A;"
            "\n  classDef verde fill:#ECFDF5,stroke:#10B981,stroke-width:2px,color:#0F172A;"
            "\n  classDef coral fill:#FEF2F2,stroke:#EF4444,stroke-width:2px,color:#0F172A;"
            "\n  classDef indigos fill:#EEF2FF,stroke:#6366F1,stroke-width:2px,color:#0F172A;"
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
        data["total_implementacion_usd"] = 0.0
        data["total_consumo_horizonte_usd"] = 0.0
        data["total_soporte_horizonte_usd"] = 0.0
        data["tco_total_usd"] = round(total_rubros, 2)

    return data


def generar_propuesta_ia(req: SolicitudConsultoria) -> dict:
    client = _get_genai_client()
    competencia_txt = ", ".join(req.marcas_competencia) if req.marcas_competencia else "Competidores habituales de la categoría seleccionada"
    prompt_usuario = f"""
    Cliente / Entidad: {req.cliente_nombre}
    Moneda / País: {req.pais_moneda}
    Módulo Principal: {req.modulo_principal}
    Módulos Adicionales: {", ".join(req.modulos_adicionales) if req.modulos_adicionales else "Ninguno"}
    Inyectar Ciberseguridad: {"Sí" if req.inyectar_ciberseguridad else "No"}
    Clasificación Agéntica / ML: {req.nivel_agente_ia}
    Marcas de Competencia a Contrastar: {competencia_txt}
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
        r = requests.get(f"https://mermaid.ink/img/{encoded}", timeout=12)
        if r.status_code == 200 and r.content:
            return r.content
    except Exception:
        return None
    return None
