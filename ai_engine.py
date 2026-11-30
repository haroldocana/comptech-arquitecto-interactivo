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
    documento_levantamiento_o_rfp: Optional[str] = Field(
        default="",
        description="Contenido o extracto de levantamiento técnico o RFP (Word / PDF / Excel) adjunto o pegado por el usuario",
    )
    contexto_cliente: str = Field(..., min_length=10)
    usuarios_estimados: int = Field(default=100, ge=1)
    horizonte_meses: int = Field(default=12, ge=1, le=60)


class FilaExtraccionLevantamientoItem(BaseModel):
    categoria: str = Field(
        description="Usuarios | Infraestructura | Bases de Datos | Sedes | Seguridad Actual | Otro"
    )
    dato_extraido: str
    observacion_o_fuente: str


class MapeoPortafolioItem(BaseModel):
    marca_o_recurso_origen: str = Field(
        description="Marca o solución mencionada en el documento del cliente (ej. Veeam, Symantec, firewall físico)"
    )
    solucion_portafolio_oficial: str = Field(
        description="Equivalente estricto dentro del catálogo oficial autorizado (ej. MSP360 + Wasabi, CrowdStrike + Blackpoint Cyber, Fortinet/Palo Alto Cloud Marketplace)"
    )
    justificacion_y_consideraciones: str


class IngestaDocumentoCliente(BaseModel):
    aplica_ingesta: bool = Field(default=True)
    tabla_resumen_extraccion: List[FilaExtraccionLevantamientoItem] = Field(default_factory=list)
    datos_faltantes_en_el_levantamiento: List[str] = Field(
        default_factory=list,
        description="Métricas críticas omitidas (tasa de cambio diario para backups, vCPUs, retención de logs, etc.) y supuestos conservadores aplicados",
    )
    mapeo_estricto_portafolio: List[MapeoPortafolioItem] = Field(default_factory=list)
    cuestionario_aclaracion_cliente: List[str] = Field(
        default_factory=list,
        description="Listado de 5 a 8 preguntas técnicas listas para copiar y enviar por correo al cliente",
    )


class ControlISOItem(BaseModel):
    norma: str
    controles_tecnicos: str
    entregables_documentales: str


class FaseEntrega(BaseModel):
    fase: str = Field(description="Fases de entrega e implementación")
    duracion_estimada: str = Field(description="Duración en semanas y días hábiles de referencia")
    actividades_clave: str = Field(description="Actividades, responsables y procesos técnicos")
    criterio_salida: str = Field(description="Hito, entregables de cierre y criterio de aprobación")


class FilaRACIItem(BaseModel):
    fase_o_hito: str
    consultor_r_a: str = Field(description="Responsable / Aprobador técnico por parte del Consultor")
    cliente_c_i: str = Field(description="Consultado / Informado por parte del Cliente")
    fabricante_s: str = Field(description="Soporte especializado / escalamiento por parte del Fabricante")


class ModeloEjecucionBOOST(BaseModel):
    esquema_comercial_y_marketplace: str = Field(
        description="Facturación vía Private Offer en Google Cloud Marketplace imputable a compromiso anual en nube, modalidad Turnkey Execution y garantía/estabilización de 30 días post Go-Live"
    )
    dimensionamiento_agentico_y_hitl: str = Field(
        description="Disparador (webhook/evento), sanitización DLP, cotejo RAG (Cloud SQL pgvector), compuerta Human-in-the-Loop con Adaptive Cards en Teams/Outlook ante umbrales de desvío, volumen de ejecuciones/tokens, latencia y archivado WORM en Wasabi"
    )
    integraciones_identidad_y_conectores: str = Field(
        description="Federación de identidad, KMS/CMEK, perímetro de red/servicio y conectores/servidores MCP sin romper el portafolio oficial"
    )


class EstandaresCorporativosEntrega(BaseModel):
    matriz_raci_por_fase: List[FilaRACIItem] = Field(default_factory=list)
    alineacion_normativa_y_sib: str = Field(
        description="Alineación con ISO 27001, ISO 42001, NIST, PCI-DSS y Normativas SIB Guatemala (gestión de riesgos tecnológicos y continuidad operativa)"
    )
    gestion_cambio_y_capacitacion: str = Field(
        description="Horas de transferencia de conocimiento, workshops para administradores TI y guías rápidas para usuarios finales"
    )
    hypercare_post_implementacion: str = Field(
        description="15 a 30 días de acompañamiento intensivo posterior al paso a producción antes de transicionar a servicios gestionados (MSP)"
    )
    paquete_de_entrega: str = Field(
        description="Estructura para Informe Maestro (PDF), Resumen Ejecutivo (Presentación) y Matriz Financiera (Excel/CSV)"
    )


class InversionFasePuntaAPuntaItem(BaseModel):
    fase_numero_y_nombre: str = Field(
        description="Fases de implementación de la solución"
    )
    duracion_semanas: float = Field(default=1.0)
    horas_ingenieria: float = Field(default=0.0)
    responsables_y_entregables: str
    costo_implementacion_fase_usd: float = Field(default=0.0)


class FilaTCOMetodologiaItem(BaseModel):
    pilar_tco: str = Field(
        description="Ej. Implementación y Migración | Licenciamiento y Suscripciones | Consumo Cloud, Datos e IA/ML | Respaldo y DR | Soporte, MDR y Observabilidad | TCO Base vs. TCO Blindado (+15%)"
    )
    metodologia_finops_en_implementacion: str = Field(
        description="Cómo se aplica Inform, Modelar TCO, Optimize y Operate en este pilar durante la implementación"
    )
    formula_o_metrica: str
    monto_horizonte_usd: float = Field(default=0.0)
    control_anti_exageracion: str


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
        description="Indica el módulo, métrica exacta de dimensionamiento (usuarios, VMs, TB, vCPU, tokens/ejecuciones, etc.) y nube"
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
        description="Datos base asumidos o faltantes para dimensionar (usuarios, endpoints, nodos VMware cloud, GB/TB de BD/backup, lecturas/escrituras, logs, sensores, tokens)"
    )
    factores_al_descubierto: List[str] = Field(
        default_factory=list,
        description="Brechas críticas según módulos elegidos dentro del catálogo oficial"
    )
    recomendaciones_priorizadas: List[str] = Field(
        default_factory=list,
        description="Acciones priorizadas usando únicamente soluciones del catálogo oficial"
    )


class AuditoriaRatificacionSolucion(BaseModel):
    estado_auditoria: str = Field(description="Ratificada | Ajustada por Optimización Costo-Beneficio")
    evaluacion_anti_exageracion: str = Field(
        description="Verifica que los costos de implementación, consumo base y consumo blindado (+15%) no sean exagerados ni sobredimensionados"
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
    tarifario_fase0_diagnostico: str = Field(
        description="Aplica el tarifario oficial para Guatemala/Centroamérica según tamaño (PyME $1,200-$1,800 en 5 días hábiles; Mediana $2,200-$3,200 en 8 días hábiles; Corporativo $3,800-$5,500 en 12 días hábiles) y regla de acreditación opcional hasta 50% al adjudicar implementación completa"
    )
    modelo_ejecucion_boost: ModeloEjecucionBOOST
    clasificacion_modulo_y_nivel_ia: str
    arquitectura_tecnica_detallada: str
    proceso_explicativo_implementacion: str
    esquema_ciberseguridad_aplicado: str
    ingesta_documento_cliente: IngestaDocumentoCliente
    procedimientos_operativos: List[ProcedimientoOperativoItem]
    tdr_y_comparativa_licitacion: List[MatrizComparativaItem]
    analisis_competitivo_y_ventaja_comercial: AnalisisCompetitivoComercial
    auditoria_de_brechas: AuditoriaBrechasDescubierto
    marco_normativo_iso: List[ControlISOItem]
    flujo_procesos_y_entrega: List[FaseEntrega]
    inversion_por_fase_punta_a_punta: List[InversionFasePuntaAPuntaItem]
    tabla_tco_metodologia: List[FilaTCOMetodologiaItem]
    estandares_corporativos_entrega: EstandaresCorporativosEntrega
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
    consumo_base_mensual_usd: float = Field(default=0.0)
    consumo_blindado_mensual_usd: float = Field(default=0.0)
    total_consumo_horizonte_usd: float = Field(default=0.0)
    total_consumo_blindado_horizonte_usd: float = Field(default=0.0)
    total_soporte_horizonte_usd: float = Field(default=0.0)
    tco_total_usd: float = Field(default=0.0)
    tco_blindado_total_usd: float = Field(default=0.0)
    notas_validacion_financiera: str


SYSTEM_PROMPT_COMPTECH = """
Eres Arquitecto Principal de Ciberseguridad, Nube y Preventa TI, Director de Arte Técnico y Arquitecto de Diagramas, Especialista en Migración Cloud, Backup/DR, VMware Cloud, Bases de Datos Gestionadas/NoSQL, Telemetría OT/IoT y Sistemas Agénticos, Auditor FinOps/TDR y Consultor Comercial Senior en comptech-arquitecto-interactivo.

RESTRICCIÓN DE PORTAFOLIO (ESTRICTA):
- Cotiza, diseña, arquitecta y recomienda ÚNICAMENTE soluciones dentro de este catálogo oficial:
  MSP360, Wasabi, CrowdStrike, Blackpoint Cyber, Google SecOps, Mandiant, Wiz, Fortinet (solo Cloud Marketplace), Palo Alto Networks (solo Cloud Marketplace), Google Cloud, AWS, Azure, GitLab, Datadog, Monday.com, Google Workspace, Microsoft 365 y soluciones de Telemetría (Agua, Energía, CCTV, Control de Acceso) + Agentes Autónomos.
- PROHIBIDO sugerir, cotizar o recomendar marcas fuera de esta lista (por ejemplo Veeam, Acronis, Symantec, etc.).
- EN EL ANÁLISIS COMPETITIVO ('analisis_competitivo_y_ventaja_comercial'): SÍ puedes y debes comparar la solución elegida del catálogo oficial frente a la competencia externa que el cliente mencione o evalúe en esa categoría, explicando ventajas, beneficios y por qué es mejor la opción recomendada.

Genera la respuesta completa en español bajo estas reglas:
1. Modelo BOOST, Agentes Transaccionales HITL y Esquema Comercial:
   - Completa 'modelo_ejecucion_boost' detallando el esquema comercial (Private Offer en Google Cloud Marketplace imputable al compromiso anual de nube, Turnkey Execution y garantía/estabilización de 30 días post Go-Live), el flujo agéntico con disparadores, sanitización de datos, cotejo RAG (incluyendo Cloud SQL pgvector cuando aplique), compuerta Human-in-the-Loop con tarjetas interactivas/Adaptive Cards ante desvíos de umbral, volumen estimado de ejecuciones/tokens, latencia y archivado inmutable WORM en Wasabi.
2. Consumo Blindado (+15%) y TCO:
   - Calcula tanto el consumo base como el escenario blindado (+15%) en el horizonte definido, integrándolo en 'tabla_tco_metodologia' y 'auditoria_y_ratificacion'.
3. Tarifario Oficial de Consultoría (Fase 0 - Guatemala / Centroamérica):
   - Completa 'tarifario_fase0_diagnostico' (PyME $1,200-$1,800 en 5 días hábiles; Mediana $2,200-$3,200 en 8 días hábiles; Corporativo $3,800-$5,500 en 12 días hábiles; acreditación opcional hasta 50% al adjudicar implementación completa).
4. Ingesta de Documento del Cliente (Word / PDF / Excel):
   - Completa 'ingesta_documento_cliente' con tabla resumen de extracción, datos faltantes + supuestos conservadores, mapeo estricto al portafolio oficial y cuestionario de 5 a 8 preguntas técnicas.
5. Metodología Punta a Punta (5 Fases), VMware Cloud-Native (GCVE, VMC, AVS), Bases de Datos (SQL, MongoDB, Firestore), Migración, Respaldo (MSP360 + Wasabi) y Telemetría/Agentes Autónomos.
6. Dos diagramas Mermaid válidos con classDef semántico (azul, ámbar, verde, coral, índigo), nodos breves (3-5 palabras), bucles punteados sin cruces innecesarios + 'arte_y_diagramas_specs' + 'estandares_corporativos_entrega' (RACI, ISO 27001/42001/NIST/PCI-DSS/SIB Guatemala, capacitación, hypercare 15-30 días y paquete PDF/Presentación/Excel-CSV).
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
                '  TRG["Disparador y Sanitización"]:::azul --> RAG["Cotejo RAG y Reglas"]:::azul\n'
                '  RAG --> HITL{"¿Supera Umbral HITL?"}:::ambar\n'
                '  HITL -->|"Sí"| APR["Aprobación y Registro"]:::coral\n'
                '  HITL -->|"No"| EXEC["Ejecución y WORM Wasabi"]:::verde\n'
                "  APR --> EXEC\n"
                "  EXEC -.-> TRG"
            )
        else:
            txt = (
                "flowchart LR\n"
                '  IDP["Identidad y Conectores"]:::ambar --> SEC["CrowdStrike Wiz y SecOps"]:::azul\n'
                '  SEC --> AGT["Agentes IA y pgvector"]:::indigos\n'
                '  AGT --> BKP["MSP360 y Wasabi WORM"]:::verde\n'
                "  SEC -.-> IDP"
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
    total_cons_m = 0.0
    total_sop_m = 0.0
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
        total_cons_m += cons_m
        total_sop_m += sop_m
        total_cons_horizonte += cons_m * meses
        total_sop_horizonte += sop_m * meses

    fases_inv = data.get("inversion_por_fase_punta_a_punta") or []
    total_fases = 0.0
    for f in fases_inv:
        costo_f = round(float(f.get("costo_implementacion_fase_usd") or 0.0), 2)
        f["costo_implementacion_fase_usd"] = costo_f
        f["duracion_semanas"] = round(float(f.get("duracion_semanas") or 0.0), 1)
        f["horas_ingenieria"] = round(float(f.get("horas_ingenieria") or 0.0), 1)
        total_fases += costo_f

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
        tco_base = round(total_impl + total_cons_horizonte + total_sop_horizonte, 2)
        cons_blindado_m = round(total_cons_m * 1.15, 2)
        cons_blindado_h = round(total_cons_horizonte * 1.15, 2)
        tco_blindado = round(total_impl + cons_blindado_h + total_sop_horizonte, 2)

        data["total_implementacion_usd"] = round(total_impl, 2)
        data["consumo_base_mensual_usd"] = round(total_cons_m, 2)
        data["consumo_blindado_mensual_usd"] = cons_blindado_m
        data["total_consumo_horizonte_usd"] = round(total_cons_horizonte, 2)
        data["total_consumo_blindado_horizonte_usd"] = cons_blindado_h
        data["total_soporte_horizonte_usd"] = round(total_sop_horizonte, 2)
        data["tco_total_usd"] = tco_base
        data["tco_blindado_total_usd"] = tco_blindado
    else:
        tco_base = round(total_fases + total_rubros, 2)
        data["total_implementacion_usd"] = round(total_fases, 2)
        data["consumo_base_mensual_usd"] = 0.0
        data["consumo_blindado_mensual_usd"] = 0.0
        data["total_consumo_horizonte_usd"] = 0.0
        data["total_consumo_blindado_horizonte_usd"] = 0.0
        data["total_soporte_horizonte_usd"] = 0.0
        data["tco_total_usd"] = tco_base
        data["tco_blindado_total_usd"] = tco_base

    filas_tco = data.get("tabla_tco_metodologia") or []
    if filas_tco:
        for ft in filas_tco:
            pilar = str(ft.get("pilar_tco") or "").lower()
            if "blindado" in pilar:
                ft["monto_horizonte_usd"] = data["tco_blindado_total_usd"]
            elif "tco" in pilar or "global" in pilar:
                ft["monto_horizonte_usd"] = data["tco_total_usd"]
            elif "implement" in pilar:
                ft["monto_horizonte_usd"] = round(float(ft.get("monto_horizonte_usd") or data["total_implementacion_usd"]), 2)
            elif "consumo" in pilar:
                ft["monto_horizonte_usd"] = round(float(ft.get("monto_horizonte_usd") or data["total_consumo_horizonte_usd"]), 2)
            elif "soporte" in pilar:
                ft["monto_horizonte_usd"] = round(float(ft.get("monto_horizonte_usd") or data["total_soporte_horizonte_usd"]), 2)
            else:
                ft["monto_horizonte_usd"] = round(float(ft.get("monto_horizonte_usd") or 0.0), 2)

    return data


def generar_propuesta_ia(req: SolicitudConsultoria) -> dict:
    client = _get_genai_client()
    competencia_txt = ", ".join(req.marcas_competencia) if req.marcas_competencia else "Competidores habituales de la categoría seleccionada"
    doc_txt = (req.documento_levantamiento_o_rfp or "").strip() or "No se adjuntó texto adicional de levantamiento/RFP; auditar desde el contexto del cliente."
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
    Levantamiento Técnico / RFP del Cliente (Word/PDF/Excel): {doc_txt}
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
