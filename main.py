import base64
import json
import logging
import os
import re
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any, List, Optional

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Body, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

load_dotenv()

logger = logging.getLogger("arquitecloud.app")

APP_NAME = (os.getenv("APP_NAME") or "ArquiteCloud").strip()
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
NOTIFY_EMAIL = (os.getenv("NOTIFY_EMAIL") or "haroldocana@comptech.lat").strip()
MAX_USUARIOS_ADMIN_CLIENTE = 3
MAX_INFORMES_POR_ORGANIZACION = 60

ALLOWED_ORIGINS = [
    o.strip()
    for o in (
        os.getenv("ALLOWED_ORIGINS")
        or "https://arquitecto.comptech.lat,https://comptech-arquitecto-interactivo.onrender.com,http://localhost:8000,http://127.0.0.1:8000"
    ).split(",")
    if o.strip()
]

from ai_engine import (
    NOMBRES_OFICIALES_EN,
    SolicitudConsultoria,
    asesorar_dimensionamiento_ia,
    evaluar_licitacion_y_tdr_ia,
    extraer_texto_archivo_licitacion,
    extraer_texto_imagen_licitacion,
    generar_imagen_nano_banana,
    generar_propuesta_ia,
)
from auth import (
    SESSION_COOKIE_NAME,
    STATE_COOKIE_NAME,
    construir_url_google_auth,
    construir_url_microsoft_auth,
    crear_state_firmado,
    emitir_jwt,
    evaluar_acceso_usuario,
    intercambiar_codigo_google,
    intercambiar_codigo_microsoft,
    obtener_usuario_actual_en_vivo,
    verificar_state_firmado,
)
from document_exporter import (
    generar_docx_bytes,
    generar_licitacion_docx_bytes,
    generar_pdf_bytes,
)
from models import (
    BitacoraSoporte,
    ConsultaGuardada,
    Empresa,
    PerfilCalibracionTenant,
    SessionLocal,
    SuscripcionPago,
    Usuario,
    init_db,
)
from routes.paypal_webhook import router as paypal_webhook_router

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
IMAGES_DIR = BASE_DIR / "generated_images"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title=APP_NAME)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)
app.include_router(paypal_webhook_router)


def _es_master_admin(usuario: dict | None) -> bool:
    if not usuario:
        return False
    return usuario.get("rol") in ("master_admin", "super_admin")


def _rol_normalizado(rol: str | None) -> str:
    if rol in ("master_admin", "super_admin"):
        return "master_admin"
    if rol == "admin_cliente":
        return "admin_cliente"
    return "tenant_user"


def _normalizar_nombre_cloud_en(texto: str) -> str:
    limpio = (texto or "").strip()
    if not limpio:
        return ""
    low = limpio.lower()
    if low in NOMBRES_OFICIALES_EN:
        return NOMBRES_OFICIALES_EN[low]
    for alias, oficial in NOMBRES_OFICIALES_EN.items():
        if re.search(rf"\b{re.escape(alias)}\b", low):
            return oficial
    return limpio


@app.on_event("startup")
def on_startup():
    init_db()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _escapar_html_template(valor: Any) -> str:
    return (
        str(valor if valor is not None else "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def render_template(filename: str, context: dict | None = None) -> HTMLResponse:
    html = (TEMPLATES_DIR / filename).read_text(encoding="utf-8")
    merged = {"APP_NAME": APP_NAME}
    if context:
        merged.update(context)
    for k, v in merged.items():
        html = html.replace(f"{{{{{k}}}}}", _escapar_html_template(v))
    return HTMLResponse(content=html)


def _registrar_bitacora(
    db: Session,
    actor: dict,
    accion: str,
    detalle: str,
    empresa_id: Optional[int] = None,
    usuario_objetivo_id: Optional[int] = None,
) -> BitacoraSoporte:
    evento = BitacoraSoporte(
        empresa_id=empresa_id,
        usuario_objetivo_id=usuario_objetivo_id,
        actor_email=(actor.get("email") or "sistema")[:180],
        actor_rol=(actor.get("rol_efectivo") or actor.get("rol") or "usuario")[:40],
        accion=accion[:80],
        detalle=detalle[:2000],
    )
    db.add(evento)
    db.commit()
    db.refresh(evento)
    return evento


def _obtener_o_crear_perfil_calibracion(
    db: Session,
    empresa_id: Optional[int],
    modulo_principal: str,
) -> Optional[PerfilCalibracionTenant]:
    if not empresa_id:
        return None
    mod = (modulo_principal or "General").strip()[:180] or "General"
    perfil = (
        db.query(PerfilCalibracionTenant)
        .filter(
            PerfilCalibracionTenant.empresa_id == empresa_id,
            PerfilCalibracionTenant.modulo_principal == mod,
        )
        .first()
    )
    if not perfil:
        perfil = PerfilCalibracionTenant(
            empresa_id=empresa_id,
            modulo_principal=mod,
            margen_sugerido_pct=15,
            margen_activo_pct=15,
            factor_aprendido="1.0000",
            muestras_calibracion=0,
        )
        db.add(perfil)
        db.commit()
        db.refresh(perfil)
    return perfil


def _actualizar_aprendizaje_desde_edicion(
    db: Session,
    usuario: dict,
    consulta: ConsultaGuardada,
    propuesta_anterior: dict,
    propuesta_nueva: dict,
) -> Optional[dict]:
    empresa_id = consulta.empresa_id or usuario.get("empresa_id")
    if not empresa_id:
        return None

    tco_prev = float(propuesta_anterior.get("tco_total_usd") or 0.0)
    tco_curr = float(propuesta_nueva.get("tco_total_usd") or 0.0)
    if tco_prev <= 0 or tco_curr <= 0:
        return None

    ratio_observado = tco_curr / tco_prev
    ratio_acotado = max(0.50, min(2.00, ratio_observado))
    if abs(ratio_acotado - 1.0) < 0.005:
        return None

    perfil = _obtener_o_crear_perfil_calibracion(db, empresa_id, consulta.modulo_principal or "General")
    if not perfil:
        return None

    try:
        factor_prev = float(perfil.factor_aprendido or "1.0")
    except ValueError:
        factor_prev = 1.0
    if factor_prev <= 0:
        factor_prev = 1.0

    muestras_prev = max(0, int(perfil.muestras_calibracion or 0))
    peso_nuevo = 0.35 if muestras_prev > 0 else 0.50
    factor_nuevo = round(max(0.50, min(2.00, factor_prev * (1.0 - peso_nuevo) + ratio_acotado * peso_nuevo)), 4)

    perfil.factor_aprendido = f"{factor_nuevo:.4f}"
    perfil.muestras_calibracion = muestras_prev + 1
    db.commit()
    db.refresh(perfil)

    _registrar_bitacora(
        db=db,
        actor=usuario,
        accion="calibracion_ml_aprendida",
        detalle=(
            f"Consulta #{consulta.id} ('{consulta.cliente_nombre}') editada de ${tco_prev:,.2f} a ${tco_curr:,.2f} USD. "
            f"Factor ML actualizado en módulo '{perfil.modulo_principal}' a {perfil.factor_aprendido}x "
            f"(muestras={perfil.muestras_calibracion})."
        ),
        empresa_id=empresa_id,
        usuario_objetivo_id=usuario.get("id"),
    )

    return {
        "modulo_principal": perfil.modulo_principal,
        "factor_aprendido": factor_nuevo,
        "muestras_calibracion": perfil.muestras_calibracion,
    }


def _enviar_correo_notificacion(asunto: str, cuerpo: str) -> None:
    host = (os.getenv("SMTP_HOST") or "").strip()
    puerto = int(os.getenv("SMTP_PORT") or "587")
    usuario = (os.getenv("SMTP_USER") or "").strip()
    clave = (os.getenv("SMTP_PASSWORD") or "").strip()
    destino = NOTIFY_EMAIL or "haroldocana@comptech.lat"

    if not host or not usuario or not clave:
        return

    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = usuario
    msg["To"] = destino
    msg.set_content(cuerpo)

    try:
        with smtplib.SMTP(host, puerto, timeout=15) as server:
            server.starttls()
            server.login(usuario, clave)
            server.send_message(msg)
    except Exception as exc:
        logger.warning("Error enviando correo de notificación: %s", exc)


def _encolar_notificacion_consultoria(
    background_tasks: Optional[BackgroundTasks],
    usuario: dict,
    cliente_nombre: str,
    modulo_principal: str,
    horizonte_meses: int,
    propuesta_dict: dict,
    consulta_id: int,
) -> None:
    if not background_tasks:
        return
    tco_base = float(propuesta_dict.get("tco_total_usd") or 0.0)
    tco_blind = float(propuesta_dict.get("tco_blindado_total_usd") or 0.0)
    cons_mes = float(propuesta_dict.get("consumo_base_mensual_usd") or 0.0)
    titulo = str(propuesta_dict.get("titulo_propuesta") or f"Informe · {cliente_nombre}").strip()
    modo = str(propuesta_dict.get("modo_generacion") or "guiado_por_modulo").strip()

    asunto = f"[{APP_NAME}] Consultoría #{consulta_id} · {cliente_nombre}"
    cuerpo = (
        f"Se generó y guardó una consultoría en {APP_NAME}.\n\n"
        f"ID Consulta: {consulta_id}\n"
        f"Organización (Tenant): {usuario.get('empresa_nombre') or 'N/A'}\n"
        f"Usuario: {usuario.get('email') or 'N/A'}\n"
        f"Cliente de la Consultoría: {cliente_nombre}\n"
        f"Título: {titulo}\n"
        f"Modo de Generación: {modo}\n"
        f"Módulo Principal: {modulo_principal}\n"
        f"Horizonte: {horizonte_meses} meses\n"
        f"Consumo Base / Mes: ${cons_mes:,.2f} USD\n"
        f"TCO Base: ${tco_base:,.2f} USD\n"
        f"TCO con Margen: ${tco_blind:,.2f} USD\n"
    )
    background_tasks.add_task(_enviar_correo_notificacion, asunto, cuerpo)


def _encolar_notificacion_suscripcion(
    background_tasks: Optional[BackgroundTasks],
    usuario: dict,
    subscription_id: str,
    plan_id: str,
    registro_id: int,
    empresa_nombre: Optional[str] = None,
) -> None:
    if not background_tasks:
        return
    emp_txt = empresa_nombre or usuario.get("empresa_nombre") or "Por asignar"
    asunto = f"[{APP_NAME}] Pago/Suscripción #{registro_id} · {emp_txt}"
    cuerpo = (
        f"Se registró un pago/suscripción (pendiente de validación) en {APP_NAME}.\n\n"
        f"Registro ID: {registro_id}\n"
        f"Subscription ID: {subscription_id}\n"
        f"Plan ID: {plan_id}\n"
        f"Empresa: {emp_txt}\n"
        f"Correo comprador/admin: {usuario.get('email') or 'N/A'}\n"
        f"Fecha UTC: {datetime.now(timezone.utc).isoformat()}\n"
    )
    background_tasks.add_task(_enviar_correo_notificacion, asunto, cuerpo)


@app.middleware("http")
async def security_and_tenant_middleware(request: Request, call_next):
    rutas_publicas = (
        "/login",
        "/contratar",
        "/api/publico/registrar-pago",
        "/api/webhooks/paypal",
        "/auth/",
        "/static",
        "/favicon.ico",
        "/health",
    )
    ruta = request.url.path
    if ruta == "/" or not any(ruta.startswith(p) for p in rutas_publicas):
        db = SessionLocal()
        try:
            usuario_vivo = obtener_usuario_actual_en_vivo(request, db)
            if not usuario_vivo:
                if request.cookies.get(SESSION_COOKIE_NAME):
                    if ruta.startswith("/api/") or ruta.startswith("/export/"):
                        resp = JSONResponse(
                            status_code=403,
                            content={"detail": "Servicio suspendido por falta de pago o usuario deshabilitado"},
                        )
                        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
                        resp.headers.setdefault("X-Frame-Options", "DENY")
                        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                        return resp
                    resp = render_template(
                        "login.html",
                        {
                            "MENSAJE_BLOQUEO": "Servicio suspendido por falta de pago o usuario deshabilitado",
                            "TIPO_BLOQUEO": "suspendido",
                        },
                    )
                    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
                    resp.headers.setdefault("X-Frame-Options", "DENY")
                    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                    return resp
                if ruta.startswith("/api/") or ruta.startswith("/export/"):
                    resp = JSONResponse(status_code=401, content={"detail": "Sesión no iniciada"})
                    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
                    resp.headers.setdefault("X-Frame-Options", "DENY")
                    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                    return resp
                return RedirectResponse(url="/login", status_code=302)
            request.state.usuario = usuario_vivo
        finally:
            db.close()

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


def requerir_usuario(request: Request, db: Session = Depends(get_db)) -> dict:
    usuario = getattr(request.state, "usuario", None) or obtener_usuario_actual_en_vivo(request, db)
    if not usuario:
        raise HTTPException(status_code=403, detail="Servicio suspendido por falta de pago o usuario deshabilitado")
    enriquecido = dict(usuario)
    enriquecido["rol_efectivo"] = _rol_normalizado(enriquecido.get("rol"))
    enriquecido["es_master_admin"] = _es_master_admin(enriquecido)
    return enriquecido


def requerir_master_admin(usuario: dict = Depends(requerir_usuario)) -> dict:
    if not _es_master_admin(usuario):
        raise HTTPException(status_code=403, detail="Acceso restringido a Master Admin.")
    return usuario


def requerir_admin_cliente(usuario: dict = Depends(requerir_usuario)) -> dict:
    if usuario["rol"] not in ("admin_cliente", "master_admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Acceso restringido a Admin Cliente o Master Admin.")
    if usuario["rol"] == "admin_cliente" and not usuario.get("empresa_id"):
        raise HTTPException(status_code=403, detail="El usuario no tiene una empresa asignada.")
    return usuario


class EmpresaCrearIn(BaseModel):
    nombre_empresa: str = Field(..., min_length=2, max_length=160)
    dominio_corporativo: Optional[str] = Field(default=None, max_length=120)
    max_usuarios: int = Field(default=MAX_USUARIOS_ADMIN_CLIENTE, ge=1, le=5000)
    max_informes: int = Field(default=MAX_INFORMES_POR_ORGANIZACION, ge=1, le=100000)
    fecha_vencimiento: Optional[str] = None
    admin_email: EmailStr
    admin_nombre: Optional[str] = None


class EmpresaActualizarIn(BaseModel):
    nombre_empresa: Optional[str] = Field(default=None, min_length=2, max_length=160)
    dominio_corporativo: Optional[str] = Field(default=None, max_length=120)
    estado_pago: Optional[bool] = None
    max_usuarios: Optional[int] = Field(default=None, ge=1, le=5000)
    max_informes: Optional[int] = Field(default=None, ge=1, le=100000)
    fecha_vencimiento: Optional[str] = None
    costo_adicional_usd: Optional[float] = Field(default=None, ge=0.0, le=1000000.0)
    nota_adicional: Optional[str] = Field(default=None, max_length=500)


class UsuarioClienteCrearIn(BaseModel):
    email: EmailStr
    nombre: str = Field(..., min_length=2, max_length=160)
    rol: str = Field(default="tenant_user")


class UsuarioClienteActualizarIn(BaseModel):
    is_active: Optional[bool] = None
    rol: Optional[str] = None
    nombre: Optional[str] = None


class ResetAccesoReq(BaseModel):
    motivo: Optional[str] = Field(default="Reseteo de acceso / sesión solicitado", max_length=400)


class ActualizacionSoporteReq(BaseModel):
    titulo: str = Field(..., min_length=2, max_length=160)
    notas: str = Field(..., min_length=2, max_length=1500)


class PoliticaMargenReq(BaseModel):
    modulo_principal: str = Field(default="General", min_length=1, max_length=180)
    margen_sugerido_pct: int = Field(default=15, ge=0, le=100)
    margen_activo_pct: int = Field(default=15, ge=0, le=100)
    reset_aprendizaje: bool = Field(default=False)


class TutorDimensionamientoReq(BaseModel):
    area: str = Field(default="General")
    borrador: dict = Field(default_factory=dict)


class GuardarConsultaManualReq(BaseModel):
    cliente_nombre: str
    pais_moneda: str = "USD"
    modulo_principal: str = "Módulo 1: IA, Agentes, Voz y ML Predictivo"
    horizonte_meses: int = Field(default=12, ge=1, le=60)
    solicitud: dict = Field(default_factory=dict)
    propuesta: dict


class ActualizarConsultaReq(BaseModel):
    cliente_nombre: Optional[str] = None
    pais_moneda: Optional[str] = None
    horizonte_meses: Optional[int] = Field(default=None, ge=1, le=60)
    propuesta: dict


class ExportarDocumentoReq(BaseModel):
    propuesta: dict
    cliente_nombre: Optional[str] = ""
    pais_moneda: Optional[str] = "USD"
    horizonte_meses: Optional[int] = Field(default=None, ge=1, le=60)


class PaypalSuscripcionReq(BaseModel):
    subscription_id: str = Field(..., min_length=6, max_length=160, pattern=r"^[A-Za-z0-9\-_]+$")
    plan_id: str = Field(default="P-3YY47806UU570990YNMKQ3NA", max_length=160, pattern=r"^[A-Za-z0-9\-_]+$")
    nombre_empresa: Optional[str] = Field(default=None, max_length=160)
    admin_nombre: Optional[str] = Field(default=None, max_length=160)


class RegistroPagoPublicoReq(BaseModel):
    empresa_nombre: str = Field(..., min_length=2, max_length=160)
    contacto_nombre: str = Field(..., min_length=2, max_length=160)
    correo_sso: EmailStr
    pais_moneda: str = Field(default="USD · Guatemala / LATAM", min_length=2, max_length=100)
    metodo_pago: str = Field(default="Transferencia bancaria", min_length=2, max_length=100)
    referencia_pago: str = Field(..., min_length=2, max_length=160)
    monto_reportado: Optional[str] = Field(default=None, max_length=80)
    cargo_solicitante: Optional[str] = Field(default=None, max_length=120)
    notas: Optional[str] = Field(default=None, max_length=1000)


class GenerarImagenConsultaReq(BaseModel):
    tipo: str = Field(default="arquitectura", pattern="^(arquitectura|flujo)$")
    prompt_personalizado: Optional[str] = Field(default=None, max_length=2000)


class EvaluarLicitacionReq(BaseModel):
    cliente_nombre: str = Field(default="Cliente Licitación", min_length=1, max_length=180)
    texto_licitacion: str = Field(default="")
    marcas_base: List[str] = Field(default_factory=list)
    margen_porcentaje: float = Field(default=15.0, ge=0.0, le=200.0)
    horizonte_meses: int = Field(default=12, ge=1, le=60)


class ExportarLicitacionDocxReq(BaseModel):
    evaluacion: dict[str, Any]
    cliente_nombre: str = Field(default="Cliente Licitación", max_length=180)


def parsear_fecha(fecha_str: Optional[str]) -> Optional[datetime]:
    if not fecha_str or not fecha_str.strip():
        return None
    dt: Optional[datetime] = None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(fecha_str.strip(), fmt)
            break
        except ValueError:
            continue
    if dt is None:
        dt = datetime.fromisoformat(fecha_str.strip())
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _limite_usuarios_efectivo(empresa: Empresa, actor_rol: str) -> int:
    return empresa.max_usuarios if empresa.max_usuarios is not None else MAX_USUARIOS_ADMIN_CLIENTE


def _limite_informes_efectivo(empresa: Empresa, actor_rol: str) -> int:
    base = getattr(empresa, "max_informes", None)
    return base if base is not None else MAX_INFORMES_POR_ORGANIZACION


def _validar_cuota_informes_o_error(db: Session, usuario: dict) -> None:
    if _es_master_admin(usuario):
        return
    empresa_id = usuario.get("empresa_id")
    if not empresa_id:
        return
    empresa = db.query(Empresa).filter(Empresa.id == empresa_id).first()
    if not empresa:
        return
    if not empresa.estado_pago:
        raise HTTPException(status_code=403, detail="Servicio suspendido por falta de pago.")
    limite_informes = _limite_informes_efectivo(empresa, usuario.get("rol", "tenant_user"))
    usados = db.query(ConsultaGuardada).filter(ConsultaGuardada.empresa_id == empresa.id).count()
    if usados >= limite_informes:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Se alcanzó el límite de informes ({usados} de {limite_informes}). "
                "Solicita o activa un adicional con costo desde Master Admin."
            ),
        )


def _preparar_propuesta_export(req: ExportarDocumentoReq) -> dict:
    prop = {
        k: v for k, v in (req.propuesta or {}).items()
        if k not in ("_png_flujo_bytes", "_png_arquitectura_bytes")
    }
    if req.horizonte_meses is not None:
        prop["horizonte_meses"] = req.horizonte_meses
    elif not prop.get("horizonte_meses"):
        prop["horizonte_meses"] = 12
    return prop


def _construir_meta_export(req: ExportarDocumentoReq, usuario: dict) -> dict:
    return {
        "cliente_nombre": req.cliente_nombre or usuario.get("empresa_nombre", ""),
        "pais_moneda": req.pais_moneda or "USD",
        "usuario_email": usuario.get("email", ""),
        "empresa_nombre": usuario.get("empresa_nombre", ""),
        "es_master_admin": bool(usuario.get("es_master_admin")),
        "horizonte_meses": req.horizonte_meses or (req.propuesta or {}).get("horizonte_meses") or 12,
    }


def _guardar_consulta_en_bd(
    db: Session,
    usuario: dict,
    cliente_nombre: str,
    pais_moneda: str,
    modulo_principal: str,
    horizonte_meses: int,
    solicitud_obj: Any,
    propuesta_dict: dict,
) -> ConsultaGuardada:
    _validar_cuota_informes_o_error(db, usuario)
    sol_dict = solicitud_obj.model_dump() if hasattr(solicitud_obj, "model_dump") else (solicitud_obj or {})
    propuesta_limpia = {
        k: v for k, v in (propuesta_dict or {}).items()
        if k not in ("_png_flujo_bytes", "_png_arquitectura_bytes")
    }
    titulo = str(propuesta_limpia.get("titulo_propuesta") or f"Informe · {cliente_nombre}").strip()[:255]
    tco_base = f"{float(propuesta_limpia.get('tco_total_usd') or 0.0):,.2f}"
    tco_blind = f"{float(propuesta_limpia.get('tco_blindado_total_usd') or 0.0):,.2f}"

    registro = ConsultaGuardada(
        empresa_id=usuario.get("empresa_id"),
        usuario_id=usuario.get("id"),
        usuario_email=usuario.get("email", ""),
        cliente_nombre=cliente_nombre.strip()[:180],
        pais_moneda=(pais_moneda or "USD").strip()[:100],
        modulo_principal=(modulo_principal or "").strip()[:180],
        horizonte_meses=max(1, int(horizonte_meses or 12)),
        titulo_propuesta=titulo,
        tco_total_usd=tco_base,
        tco_blindado_total_usd=tco_blind,
        solicitud_json=json.dumps(sol_dict, ensure_ascii=False),
        propuesta_json=json.dumps(propuesta_limpia, ensure_ascii=False),
    )
    db.add(registro)
    db.commit()
    db.refresh(registro)
    return registro


def _construir_prompt_imagen_desde_consulta(
    consulta: ConsultaGuardada,
    prop_dict: dict,
    tipo: str,
    prompt_custom: Optional[str],
) -> str:
    if prompt_custom and prompt_custom.strip():
        return prompt_custom.strip()

    try:
        sol = json.loads(consulta.solicitud_json or "{}")
    except Exception:
        sol = {}

    titulo_inf = str(prop_dict.get("titulo_propuesta") or consulta.titulo_propuesta or consulta.cliente_nombre).strip()
    resumen_inf = str(prop_dict.get("resumen_ejecutivo") or "").strip()
    arq_inf = str(prop_dict.get("arquitectura_tecnica_detallada") or "").strip()
    procesos_inf = str(prop_dict.get("procesos_dinamicos_proyecto") or "").strip()
    reparto = prop_dict.get("distribucion_licencias_por_caso") or {}
    reparto_txt = str(reparto.get("resumen_reparto") or "").strip()

    componentes: list[str] = []
    for item in (sol.get("herramientas_seleccionadas") or []):
        n = _normalizar_nombre_cloud_en(str(item))
        if n:
            componentes.append(n)
    for item in (sol.get("soluciones_ciberseguridad_evaluar") or []):
        n = _normalizar_nombre_cloud_en(str(item))
        if n:
            componentes.append(n)
    if sol.get("tipo_proyecto_gitlab"):
        componentes.append("GitLab")

    herr_txt = ", ".join(dict.fromkeys(componentes)) or consulta.modulo_principal
    texto_ref = f"{titulo_inf} {resumen_inf} {arq_inf} {procesos_inf} {herr_txt} {sol.get('contexto_cliente') or ''}"
    pide_agentes = any(
        k in texto_ref.lower()
        for k in ("langgraph", "crewai", "mcp", "model context protocol", "agente", "agéntico", "agentico")
    )

    if ("crowdstrike" in texto_ref.lower() or "falcon" in texto_ref.lower()) and not pide_agentes:
        cs_p = sol.get("parametros_ciberseguridad") or {}
        ep = cs_p.get("endpoints_y_servidores", 150)
        cargas = cs_p.get("cargas_cloud_y_contenedores", 25)
        logs = cs_p.get("ingesta_logs_gb_dia", 60.0)
        alcance_cs = f"{ep} endpoints y servidores, {cargas} cargas cloud, {logs} GB/día de telemetría"

        if tipo == "flujo":
            return (
                f"Diagrama de flujo operativo de ciberseguridad en español para Google Nano Banana sobre fondo blanco (#FFFFFF), "
                f"basado en el informe de CrowdStrike Falcon ({alcance_cs}). "
                f"Muestra pasos numerados en español: 1) Captura de eventos y telemetría desde endpoints, servidores y cargas cloud, "
                f"2) Análisis conductual y detección en CrowdStrike Falcon, 3) Contención y respuesta ante amenazas, "
                f"4) Auditoría, alertas y mejora continua de políticas. Todo el texto en español claro."
            )

        return (
            f"Diagrama de arquitectura de ciberseguridad en español para Google Nano Banana sobre fondo blanco (#FFFFFF), "
            f"centrado estrictamente en CrowdStrike Falcon para el informe '{titulo_inf}'. "
            f"Muestra en español: 1) Activos protegidos ({alcance_cs}), 2) Sensor y agente CrowdStrike Falcon "
            f"(EDR/XDR, prevención de ransomware y protección de cargas cloud), 3) Telemetría segura y motor de detección/respuesta "
            f"en la nube Falcon, 4) Consola de gestión, políticas y respuesta. "
            f"No incluyas bloques de LangGraph, CrewAI, MCP ni bases de datos no solicitadas. "
            f"Resumen del informe: {resumen_inf[:200]}"
        )

    arte = prop_dict.get("arte_y_diagramas_specs") or {}
    if tipo == "flujo" and isinstance(arte, dict) and arte.get("prompt_flujo_espanol"):
        return str(arte["prompt_flujo_espanol"]).strip()
    if tipo == "arquitectura" and isinstance(arte, dict) and arte.get("prompt_arquitectura_espanol"):
        return str(arte["prompt_arquitectura_espanol"]).strip()

    mig = sol.get("parametros_migracion") or {}
    nube_raw = str(mig.get("destino_nube") or "").strip()
    nube = _normalizar_nombre_cloud_en(nube_raw) if nube_raw else "Google Cloud"

    if tipo == "flujo":
        return (
            f"Diagrama de flujo operativo en español para Google Nano Banana sobre fondo blanco (#FFFFFF), "
            f"basado en el informe '{titulo_inf}' y los componentes: {herr_txt}. "
            f"Casos y procesos: {procesos_inf or consulta.modulo_principal}. "
            f"Reparto de licencias: {reparto_txt or 'Según alcance'}. "
            f"Muestra en español el flujo real por caso con revisión humana (HITL), control de costos y cierre."
        )

    return (
        f"Diagrama de arquitectura técnica en español para Google Nano Banana sobre fondo blanco (#FFFFFF), "
        f"alineado estrictamente al informe '{titulo_inf}' y al alcance '{consulta.modulo_principal}'. "
        f"Componentes: {herr_txt}. Plataforma: {nube}. "
        f"Reparto de licencias: {reparto_txt or 'Según alcance'}. "
        f"Resumen: {resumen_inf[:200]}"
    )


def _normalizar_solicitud_por_modo(
    req: SolicitudConsultoria,
    usuario: dict,
    margen_sug_bd: int,
    margen_act_bd: float,
    factor_bd: float,
    muestras_bd: int,
) -> SolicitudConsultoria:
    modo = (req.modo_generacion or "guiado_por_modulo").strip().lower()
    if modo not in ("guiado_por_modulo", "un_clic_ecosistema", "solo_licencias"):
        modo = "guiado_por_modulo"

    contexto_actual = (req.contexto_cliente or "").strip()
    if modo == "un_clic_ecosistema" and (not contexto_actual or contexto_actual == "Generación automática"):
        mig = req.parametros_migracion
        partes_ctx = [
            f"Generación automática de ecosistema ideal para {req.cliente_nombre} en {req.modulo_principal}.",
        ]
        if mig and (mig.origen_infraestructura or mig.destino_nube or mig.migracion_correo_licencias):
            partes_ctx.append(
                f"Migración/Licencias: origen={mig.origen_infraestructura or 'N/A'}, "
                f"destino={mig.destino_nube or 'N/A'}, correo/licencias={mig.migracion_correo_licencias or 'N/A'}."
            )
        if req.acoplamientos_voz_y_canales:
            partes_ctx.append(f"Canales/Voz: {req.acoplamientos_voz_y_canales}.")
        if req.herramientas_seleccionadas:
            partes_ctx.append(f"Selección: {', '.join(req.herramientas_seleccionadas)}.")
        contexto_actual = " ".join(partes_ctx)
    elif not contexto_actual:
        contexto_actual = f"Consulta en {req.modulo_principal} para {req.cliente_nombre}."

    inyectar_ciber = False if modo == "solo_licencias" else bool(req.inyectar_ciberseguridad)
    soluciones_ciber = [] if modo == "solo_licencias" else list(req.soluciones_ciberseguridad_evaluar or [])

    ml_state_combinado = dict(req.ml_state or {})
    if "factor_aprendido" not in ml_state_combinado and "multiplicador_costos" not in ml_state_combinado:
        ml_state_combinado["factor_aprendido"] = factor_bd
        ml_state_combinado["multiplicador_costos"] = factor_bd
    ml_state_combinado["muestras_calibracion"] = muestras_bd
    ml_state_combinado["margen_porcentaje"] = (
        req.margen_porcentaje if req.margen_porcentaje is not None else margen_act_bd
    )

    margen_default_preset = 10 if req.es_preset_orientativo else margen_act_bd
    margen_req = req.margen_porcentaje if req.margen_porcentaje is not None else margen_default_preset
    margen_sug_req = req.margen_sugerido_pct if req.margen_sugerido_pct is not None else margen_sug_bd

    return req.model_copy(
        update={
            "modo_generacion": modo,
            "contexto_cliente": contexto_actual,
            "inyectar_ciberseguridad": inyectar_ciber,
            "soluciones_ciberseguridad_evaluar": soluciones_ciber,
            "rol_operador": req.rol_operador or usuario.get("rol_efectivo"),
            "margen_sugerido_pct": margen_sug_req,
            "margen_porcentaje": margen_req,
            "ml_state": ml_state_combinado,
        }
    )


@app.get("/health")
async def health():
    return {"status": "ok", "app": APP_NAME}


@app.get("/login", response_class=HTMLResponse)
async def vista_login():
    return render_template("login.html", {"MENSAJE_BLOQUEO": "", "TIPO_BLOQUEO": ""})


@app.get("/contratar", response_class=HTMLResponse)
async def vista_contratar():
    return render_template(
        "contratar.html",
        {
            "MENSAJE_BLOQUEO": "",
            "TIPO_BLOQUEO": "",
            "DURACION_DIAS": "365",
            "ESTADO_INICIAL": "pendiente_verificacion",
        },
    )


@app.post("/api/publico/registrar-pago", status_code=201)
async def api_registrar_pago_publico(
    payload: RegistroPagoPublicoReq,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    correo_limpio = payload.correo_sso.strip().lower()
    empresa_limpia = payload.empresa_nombre.strip()[:160]
    contacto_limpio = payload.contacto_nombre.strip()[:160]
    pais_limpio = payload.pais_moneda.strip()[:100]
    ref_limpia = payload.referencia_pago.strip()[:200]

    usuario_existente = db.query(Usuario).filter(Usuario.email == correo_limpio).first()
    empresa_existente = None
    if usuario_existente and usuario_existente.empresa_id:
        empresa_existente = db.query(Empresa).filter(Empresa.id == usuario_existente.empresa_id).first()

    if not empresa_existente:
        empresa_existente = Empresa(
            nombre_empresa=empresa_limpia,
            estado_pago=False,
            max_usuarios=MAX_USUARIOS_ADMIN_CLIENTE,
            max_informes=MAX_INFORMES_POR_ORGANIZACION,
            fecha_vencimiento=None,
        )
        db.add(empresa_existente)
        db.flush()

    if not usuario_existente:
        usuario_existente = Usuario(
            email=correo_limpio,
            nombre=contacto_limpio,
            rol="admin_cliente",
            empresa_id=empresa_existente.id,
            is_active=False,
            token_version=1,
        )
        db.add(usuario_existente)
        db.flush()

    resumen_notas = [
        f"Referencia: {ref_limpia}",
        f"Método: {payload.metodo_pago.strip()}",
        f"País/Moneda: {pais_limpio}",
    ]
    if payload.monto_reportado and payload.monto_reportado.strip():
        resumen_notas.append(f"Monto: {payload.monto_reportado.strip()}")
    if payload.cargo_solicitante and payload.cargo_solicitante.strip():
        resumen_notas.append(f"Cargo: {payload.cargo_solicitante.strip()}")
    if payload.notas and payload.notas.strip():
        resumen_notas.append(f"Notas: {payload.notas.strip()}")
    resumen_notas.append("Vigencia prevista al validar: 365 días")

    registro_pago = SuscripcionPago(
        empresa_id=empresa_existente.id,
        usuario_id=usuario_existente.id,
        usuario_email=correo_limpio,
        nombre_empresa=empresa_limpia,
        admin_nombre=contacto_limpio,
        pais_moneda=pais_limpio,
        referencia_pago=ref_limpia,
        proveedor=payload.metodo_pago.strip()[:60] or "publico_web",
        subscription_id=ref_limpia[:160],
        plan_id="ANUAL-365D",
        estado="pendiente_verificacion",
    )
    db.add(registro_pago)
    db.commit()
    db.refresh(registro_pago)

    _registrar_bitacora(
        db=db,
        actor={"email": correo_limpio, "rol": "prospecto_publico"},
        accion="pago_pendiente_validacion",
        detalle=(
            f"Solicitud pública #{registro_pago.id} para '{empresa_limpia}' ({correo_limpio}) "
            f"registrada en estado pendiente_verificacion (365 días). " + " · ".join(resumen_notas)
        ),
        empresa_id=empresa_existente.id,
        usuario_objetivo_id=usuario_existente.id,
    )

    _encolar_notificacion_suscripcion(
        background_tasks=background_tasks,
        usuario={"email": correo_limpio, "empresa_nombre": empresa_limpia},
        subscription_id=ref_limpia,
        plan_id="ANUAL-365D",
        registro_id=registro_pago.id,
        empresa_nombre=empresa_limpia,
    )

    return {
        "registrada": True,
        "id": registro_pago.id,
        "solicitud_id": registro_pago.id,
        "empresa_id": empresa_existente.id,
        "nombre_empresa": empresa_limpia,
        "correo_sso": correo_limpio,
        "pais_moneda": pais_limpio,
        "referencia_pago": ref_limpia,
        "duracion_dias": 365,
        "estado": "pendiente_verificacion",
    }


@app.get("/auth/google/login")
async def google_login():
    state = crear_state_firmado("google")
    resp = RedirectResponse(url=construir_url_google_auth(state), status_code=302)
    resp.set_cookie(
        key=STATE_COOKIE_NAME,
        value=state,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=600,
    )
    return resp


@app.get("/auth/google/callback")
async def google_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    db: Session = Depends(get_db),
):
    if error or not code or not state or request.cookies.get(STATE_COOKIE_NAME) != state:
        return render_template(
            "login.html",
            {
                "MENSAJE_BLOQUEO": "Tu correo no está autorizado. Solicita acceso al administrador de tu empresa",
                "TIPO_BLOQUEO": "no_autorizado",
            },
        )
    try:
        verificar_state_firmado(state)
        perfil = await intercambiar_codigo_google(code)
    except Exception:
        return render_template(
            "login.html",
            {
                "MENSAJE_BLOQUEO": "No se pudo validar la sesión de Google. Intenta iniciar sesión nuevamente.",
                "TIPO_BLOQUEO": "error_oauth",
            },
        )
    permitido, motivo, usuario = evaluar_acceso_usuario(db, perfil["email"], perfil["nombre"])
    if not permitido or not usuario:
        _registrar_bitacora(
            db=db,
            actor={"email": perfil.get("email") or "desconocido", "rol": "sso_rechazado"},
            accion="login_rechazado_google",
            detalle=f"Intento de inicio SSO denegado ({motivo}) para {perfil.get('email')}.",
            empresa_id=getattr(usuario, "empresa_id", None),
            usuario_objetivo_id=getattr(usuario, "id", None),
        )
        mensaje = (
            "Servicio suspendido por falta de pago o usuario deshabilitado"
            if motivo == "suspendido"
            else "Tu correo no está autorizado. Solicita acceso al administrador de tu empresa"
        )
        resp = render_template("login.html", {"MENSAJE_BLOQUEO": mensaje, "TIPO_BLOQUEO": motivo})
        resp.delete_cookie(SESSION_COOKIE_NAME)
        return resp

    _registrar_bitacora(
        db=db,
        actor={"email": usuario.email, "rol": _rol_normalizado(usuario.rol)},
        accion="login_exitoso_google",
        detalle=f"Inicio de sesión SSO exitoso para {usuario.email} (v{getattr(usuario, 'token_version', 1)}).",
        empresa_id=usuario.empresa_id,
        usuario_objetivo_id=usuario.id,
    )
    destino = "/super-admin" if _es_master_admin({"rol": usuario.rol}) else "/dashboard"
    resp = RedirectResponse(url=destino, status_code=302)
    resp.delete_cookie(STATE_COOKIE_NAME)
    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=emitir_jwt(usuario),
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=43200,
    )
    return resp


@app.get("/auth/microsoft/login")
async def microsoft_login():
    state = crear_state_firmado("microsoft")
    resp = RedirectResponse(url=construir_url_microsoft_auth(state), status_code=302)
    resp.set_cookie(
        key=STATE_COOKIE_NAME,
        value=state,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=600,
    )
    return resp


@app.get("/auth/microsoft/callback")
async def microsoft_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    db: Session = Depends(get_db),
):
    if not code or not state or request.cookies.get(STATE_COOKIE_NAME) != state:
        return render_template(
            "login.html",
            {
                "MENSAJE_BLOQUEO": "Tu correo no está autorizado. Solicita acceso al administrador de tu empresa",
                "TIPO_BLOQUEO": "no_autorizado",
            },
        )
    try:
        verificar_state_firmado(state)
        perfil = await intercambiar_codigo_microsoft(code)
    except Exception:
        return render_template(
            "login.html",
            {
                "MENSAJE_BLOQUEO": "No se pudo validar la sesión de Microsoft. Intenta iniciar sesión nuevamente.",
                "TIPO_BLOQUEO": "error_oauth",
            },
        )
    permitido, motivo, usuario = evaluar_acceso_usuario(db, perfil["email"], perfil["nombre"])
    if not permitido or not usuario:
        _registrar_bitacora(
            db=db,
            actor={"email": perfil.get("email") or "desconocido", "rol": "sso_rechazado"},
            accion="login_rechazado_microsoft",
            detalle=f"Intento de inicio SSO denegado ({motivo}) para {perfil.get('email')}.",
            empresa_id=getattr(usuario, "empresa_id", None),
            usuario_objetivo_id=getattr(usuario, "id", None),
        )
        mensaje = (
            "Servicio suspendido por falta de pago o usuario deshabilitado"
            if motivo == "suspendido"
            else "Tu correo no está autorizado. Solicita acceso al administrador de tu empresa"
        )
        return render_template("login.html", {"MENSAJE_BLOQUEO": mensaje, "TIPO_BLOQUEO": motivo})

    _registrar_bitacora(
        db=db,
        actor={"email": usuario.email, "rol": _rol_normalizado(usuario.rol)},
        accion="login_exitoso_microsoft",
        detalle=f"Inicio de sesión SSO exitoso para {usuario.email} (v{getattr(usuario, 'token_version', 1)}).",
        empresa_id=usuario.empresa_id,
        usuario_objetivo_id=usuario.id,
    )
    destino = "/super-admin" if _es_master_admin({"rol": usuario.rol}) else "/dashboard"
    resp = RedirectResponse(url=destino, status_code=302)
    resp.delete_cookie(STATE_COOKIE_NAME)
    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=emitir_jwt(usuario),
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=43200,
    )
    return resp


@app.post("/auth/logout")
@app.get("/auth/logout")
async def logout(request: Request, db: Session = Depends(get_db)):
    usuario_vivo = getattr(request.state, "usuario", None) or obtener_usuario_actual_en_vivo(request, db)
    if usuario_vivo:
        _registrar_bitacora(
            db=db,
            actor=usuario_vivo,
            accion="logout",
            detalle=f"Cierre de sesión de {usuario_vivo.get('email')}.",
            empresa_id=usuario_vivo.get("empresa_id"),
            usuario_objetivo_id=usuario_vivo.get("id"),
        )
    resp = RedirectResponse(url="/login", status_code=302)
    resp.delete_cookie(SESSION_COOKIE_NAME)
    return resp


@app.get("/", response_class=HTMLResponse)
async def ruta_raiz(usuario: dict = Depends(requerir_usuario)):
    return RedirectResponse(url="/super-admin" if _es_master_admin(usuario) else "/dashboard", status_code=302)


@app.get("/super-admin", response_class=HTMLResponse)
async def vista_super_admin(_admin: dict = Depends(requerir_master_admin)):
    return render_template("super_admin.html")


@app.get("/admin-cliente", response_class=HTMLResponse)
async def vista_admin_cliente(_admin: dict = Depends(requerir_admin_cliente)):
    return render_template("admin_cliente.html")


@app.get("/dashboard", response_class=HTMLResponse)
async def vista_dashboard(_usuario: dict = Depends(requerir_usuario)):
    return render_template("dashboard.html")


@app.get("/api/me")
async def api_me(usuario: dict = Depends(requerir_usuario), db: Session = Depends(get_db)):
    info = dict(usuario)
    if not _es_master_admin(usuario) and usuario.get("empresa_id"):
        emp = db.query(Empresa).filter(Empresa.id == usuario["empresa_id"]).first()
        if emp:
            lim_inf = _limite_informes_efectivo(emp, usuario.get("rol", "tenant_user"))
            usados = db.query(ConsultaGuardada).filter(ConsultaGuardada.empresa_id == emp.id).count()
            info["max_informes"] = lim_inf
            info["informes_usados"] = usados
            info["informes_disponibles"] = max(0, lim_inf - usados)
            info["estado_pago"] = emp.estado_pago
            info["fecha_vencimiento"] = emp.fecha_vencimiento.strftime("%Y-%m-%d") if emp.fecha_vencimiento else None
    else:
        info["ilimitado"] = True
    return info


@app.get("/api/calibracion/politica")
async def api_obtener_politica_calibracion(
    modulo_principal: str = "General",
    empresa_id: Optional[int] = None,
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    target_emp_id = empresa_id if (_es_master_admin(usuario) and empresa_id) else usuario.get("empresa_id")
    perfil = _obtener_o_crear_perfil_calibracion(db, target_emp_id, modulo_principal)
    if not perfil:
        return {
            "empresa_id": None,
            "modulo_principal": modulo_principal,
            "margen_sugerido_pct": 15,
            "margen_activo_pct": 15,
            "factor_aprendido": 1.0,
            "muestras_calibracion": 0,
        }
    try:
        factor_flt = float(perfil.factor_aprendido or "1.0")
    except ValueError:
        factor_flt = 1.0
    return {
        "empresa_id": perfil.empresa_id,
        "modulo_principal": perfil.modulo_principal,
        "margen_sugerido_pct": perfil.margen_sugerido_pct,
        "margen_activo_pct": perfil.margen_activo_pct,
        "factor_aprendido": factor_flt,
        "muestras_calibracion": perfil.muestras_calibracion,
    }


@app.put("/api/calibracion/politica")
async def api_actualizar_politica_calibracion(
    payload: PoliticaMargenReq,
    empresa_id: Optional[int] = None,
    usuario: dict = Depends(requerir_admin_cliente),
    db: Session = Depends(get_db),
):
    target_emp_id = empresa_id if (_es_master_admin(usuario) and empresa_id) else usuario.get("empresa_id")
    perfil = _obtener_o_crear_perfil_calibracion(db, target_emp_id, payload.modulo_principal)
    if not perfil:
        raise HTTPException(status_code=400, detail="No se encontró organización para aplicar la política.")

    perfil.margen_sugerido_pct = payload.margen_sugerido_pct
    perfil.margen_activo_pct = payload.margen_activo_pct
    if payload.reset_aprendizaje:
        perfil.factor_aprendido = "1.0000"
        perfil.muestras_calibracion = 0
    db.commit()
    db.refresh(perfil)

    _registrar_bitacora(
        db=db,
        actor=usuario,
        accion="actualizar_politica_margen",
        detalle=(
            f"Política de margen actualizada para '{perfil.modulo_principal}': "
            f"sugerido={perfil.margen_sugerido_pct}%, activo={perfil.margen_activo_pct}%, "
            f"factor={perfil.factor_aprendido}x (reset={payload.reset_aprendizaje})."
        ),
        empresa_id=perfil.empresa_id,
    )
    return {
        "actualizada": True,
        "empresa_id": perfil.empresa_id,
        "modulo_principal": perfil.modulo_principal,
        "margen_sugerido_pct": perfil.margen_sugerido_pct,
        "margen_activo_pct": perfil.margen_activo_pct,
        "factor_aprendido": float(perfil.factor_aprendido or "1.0"),
        "muestras_calibracion": perfil.muestras_calibracion,
    }


@app.get("/api/master-admin/resumen")
async def api_master_admin_resumen(_admin: dict = Depends(requerir_master_admin), db: Session = Depends(get_db)):
    empresas = db.query(Empresa).order_by(Empresa.id.desc()).all()
    pagos = db.query(SuscripcionPago).order_by(SuscripcionPago.id.desc()).limit(200).all()
    total_informes = db.query(ConsultaGuardada).count()
    empresas_morosas = [e.nombre_empresa for e in empresas if not e.estado_pago]
    pendientes_validacion = sum(1 for p in pagos if p.estado != "activa_anual")

    resumen_tenants = []
    for e in empresas:
        inf_emp = db.query(ConsultaGuardada).filter(ConsultaGuardada.empresa_id == e.id).count()
        usr_act = db.query(Usuario).filter(Usuario.empresa_id == e.id, Usuario.is_active == True).count()
        pagos_emp = db.query(SuscripcionPago).filter(SuscripcionPago.empresa_id == e.id).count()
        resumen_tenants.append({
            "id": e.id,
            "nombre_empresa": e.nombre_empresa,
            "estado_pago": e.estado_pago,
            "max_usuarios": e.max_usuarios,
            "usuarios_activos": usr_act,
            "max_informes": getattr(e, "max_informes", MAX_INFORMES_POR_ORGANIZACION),
            "informes_usados": inf_emp,
            "suscripciones_registradas": pagos_emp,
            "fecha_vencimiento": e.fecha_vencimiento.strftime("%Y-%m-%d") if e.fecha_vencimiento else None,
        })

    return {
        "rol": "master_admin",
        "cuota_ilimitada": True,
        "total_organizaciones": len(empresas),
        "total_informes_plataforma": total_informes,
        "total_suscripciones_registradas": len(pagos),
        "pagos_pendientes_validacion": pendientes_validacion,
        "alertas": {
            "organizaciones_suspendidas": empresas_morosas,
            "total_suspendidas": len(empresas_morosas),
        },
        "organizaciones": resumen_tenants,
        "bitacora_pagos": [
            {
                "id": p.id,
                "empresa_id": p.empresa_id,
                "nombre_empresa": p.nombre_empresa,
                "admin_nombre": p.admin_nombre,
                "pais_moneda": p.pais_moneda,
                "referencia_pago": p.referencia_pago,
                "usuario_email": p.usuario_email,
                "proveedor": p.proveedor,
                "subscription_id": p.subscription_id,
                "plan_id": p.plan_id,
                "estado": p.estado,
                "creada_en": p.creada_en.isoformat() if p.creada_en else None,
            }
            for p in pagos
        ],
    }


@app.get("/api/master-admin/bitacora")
async def api_listar_bitacora(
    empresa_id: Optional[int] = None,
    accion: Optional[str] = None,
    _admin: dict = Depends(requerir_master_admin),
    db: Session = Depends(get_db),
):
    q = db.query(BitacoraSoporte)
    if empresa_id is not None:
        q = q.filter(BitacoraSoporte.empresa_id == empresa_id)
    if accion and accion.strip():
        q = q.filter(BitacoraSoporte.accion == accion.strip())
    eventos = q.order_by(BitacoraSoporte.id.desc()).limit(200).all()
    return [
        {
            "id": ev.id,
            "empresa_id": ev.empresa_id,
            "usuario_objetivo_id": ev.usuario_objetivo_id,
            "actor_email": ev.actor_email,
            "actor_rol": ev.actor_rol,
            "accion": ev.accion,
            "detalle": ev.detalle,
            "creada_en": ev.creada_en.isoformat() if ev.creada_en else None,
        }
        for ev in eventos
    ]


@app.get("/api/super-admin/empresas")
async def listar_empresas(_admin: dict = Depends(requerir_master_admin), db: Session = Depends(get_db)):
    empresas = db.query(Empresa).order_by(Empresa.id.desc()).all()
    return [
        {
            "id": e.id,
            "nombre_empresa": e.nombre_empresa,
            "dominio_corporativo": e.dominio_corporativo,
            "estado_pago": e.estado_pago,
            "max_usuarios": e.max_usuarios,
            "max_informes": getattr(e, "max_informes", MAX_INFORMES_POR_ORGANIZACION),
            "informes_usados": db.query(ConsultaGuardada).filter(ConsultaGuardada.empresa_id == e.id).count(),
            "usuarios_activos": db.query(Usuario).filter(Usuario.empresa_id == e.id, Usuario.is_active == True).count(),
            "usuarios_totales": db.query(Usuario).filter(Usuario.empresa_id == e.id).count(),
            "admins": [u.email for u in db.query(Usuario).filter(Usuario.empresa_id == e.id, Usuario.rol == "admin_cliente").all()],
            "fecha_vencimiento": e.fecha_vencimiento.strftime("%Y-%m-%d") if e.fecha_vencimiento else None,
        }
        for e in empresas
    ]


@app.post("/api/super-admin/empresas", status_code=201)
async def crear_empresa(
    payload: EmpresaCrearIn,
    admin: dict = Depends(requerir_master_admin),
    db: Session = Depends(get_db),
):
    admin_email = payload.admin_email.strip().lower()
    if db.query(Usuario).filter(Usuario.email == admin_email).first():
        raise HTTPException(status_code=400, detail="El correo del primer admin_cliente ya está registrado.")
    empresa = Empresa(
        nombre_empresa=payload.nombre_empresa.strip(),
        dominio_corporativo=(payload.dominio_corporativo or "").strip().lower() or None,
        estado_pago=True,
        max_usuarios=payload.max_usuarios,
        max_informes=payload.max_informes,
        fecha_vencimiento=parsear_fecha(payload.fecha_vencimiento),
    )
    db.add(empresa)
    db.flush()
    nuevo_admin = Usuario(
        email=admin_email,
        nombre=(payload.admin_nombre or admin_email.split("@")[0]).strip(),
        rol="admin_cliente",
        empresa_id=empresa.id,
        is_active=True,
        token_version=1,
    )
    db.add(nuevo_admin)
    db.commit()
    db.refresh(empresa)
    db.refresh(nuevo_admin)

    _registrar_bitacora(
        db=db,
        actor=admin,
        accion="crear_empresa",
        detalle=(
            f"Organización '{empresa.nombre_empresa}' creada con admin_cliente {admin_email} "
            f"(cupo base/activo: {empresa.max_usuarios} usuarios, {empresa.max_informes} informes)."
        ),
        empresa_id=empresa.id,
        usuario_objetivo_id=nuevo_admin.id,
    )
    return {
        "id": empresa.id,
        "nombre_empresa": empresa.nombre_empresa,
        "admin_email": admin_email,
        "max_usuarios": empresa.max_usuarios,
        "max_informes": empresa.max_informes,
        "estado_pago": empresa.estado_pago,
    }


@app.patch("/api/super-admin/empresas/{empresa_id}")
async def actualizar_empresa(
    empresa_id: int,
    payload: EmpresaActualizarIn,
    admin: dict = Depends(requerir_master_admin),
    db: Session = Depends(get_db),
):
    empresa = db.query(Empresa).filter(Empresa.id == empresa_id).first()
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada.")
    pago_anterior = empresa.estado_pago
    usr_anterior = empresa.max_usuarios
    inf_anterior = getattr(empresa, "max_informes", MAX_INFORMES_POR_ORGANIZACION)

    if payload.nombre_empresa is not None:
        empresa.nombre_empresa = payload.nombre_empresa.strip()
    if payload.dominio_corporativo is not None:
        empresa.dominio_corporativo = payload.dominio_corporativo.strip().lower() or None
    if payload.estado_pago is not None:
        empresa.estado_pago = payload.estado_pago
    if payload.max_usuarios is not None:
        empresa.max_usuarios = payload.max_usuarios
    if payload.max_informes is not None:
        empresa.max_informes = payload.max_informes
    if payload.fecha_vencimiento is not None:
        empresa.fecha_vencimiento = parsear_fecha(payload.fecha_vencimiento)
    db.commit()
    db.refresh(empresa)

    ampliacion_cupo = (empresa.max_usuarios > usr_anterior) or (empresa.max_informes > inf_anterior)
    extra_txt = ""
    if payload.costo_adicional_usd is not None or (payload.nota_adicional and payload.nota_adicional.strip()):
        costo_str = f"${float(payload.costo_adicional_usd):,.2f} USD" if payload.costo_adicional_usd is not None else "No especificado"
        nota_str = (payload.nota_adicional or "").strip()
        extra_txt = f" · Adicional activado (costo adicional: {costo_str}{'; ' + nota_str if nota_str else ''})"
    elif ampliacion_cupo:
        extra_txt = " · Ampliación de cupo activada por Master Admin (con costo adicional)"

    if payload.estado_pago is not None and payload.estado_pago != pago_anterior:
        _registrar_bitacora(
            db=db,
            actor=admin,
            accion="cambio_estado_pago",
            detalle=f"Estado de pago de '{empresa.nombre_empresa}' cambiado a {'Activo' if empresa.estado_pago else 'Suspendido'}.",
            empresa_id=empresa.id,
        )
    else:
        _registrar_bitacora(
            db=db,
            actor=admin,
            accion="actualizar_empresa",
            detalle=(
                f"Configuración actualizada para '{empresa.nombre_empresa}' "
                f"(usuarios={empresa.max_usuarios}, informes={empresa.max_informes}){extra_txt}."
            ),
            empresa_id=empresa.id,
        )
    return {
        "id": empresa.id,
        "nombre_empresa": empresa.nombre_empresa,
        "estado_pago": empresa.estado_pago,
        "max_usuarios": empresa.max_usuarios,
        "max_informes": empresa.max_informes,
    }


@app.delete("/api/super-admin/empresas/{empresa_id}")
async def eliminar_empresa(
    empresa_id: int,
    admin: dict = Depends(requerir_master_admin),
    db: Session = Depends(get_db),
):
    empresa = db.query(Empresa).filter(Empresa.id == empresa_id).first()
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada.")
    nombre_emp = empresa.nombre_empresa
    db.query(PerfilCalibracionTenant).filter(PerfilCalibracionTenant.empresa_id == empresa_id).delete(synchronize_session=False)
    db.query(BitacoraSoporte).filter(BitacoraSoporte.empresa_id == empresa_id).delete(synchronize_session=False)
    db.query(ConsultaGuardada).filter(ConsultaGuardada.empresa_id == empresa_id).delete(synchronize_session=False)
    db.query(SuscripcionPago).filter(SuscripcionPago.empresa_id == empresa_id).delete(synchronize_session=False)
    db.delete(empresa)
    db.commit()

    _registrar_bitacora(
        db=db,
        actor=admin,
        accion="eliminar_empresa",
        detalle=f"Organización '{nombre_emp}' (ID {empresa_id}) eliminada.",
        empresa_id=None,
    )
    return {"eliminada": True, "id": empresa_id}


@app.post("/api/super-admin/empresas/{empresa_id}/actualizacion-soporte")
async def api_registrar_actualizacion_soporte(
    empresa_id: int,
    payload: ActualizacionSoporteReq,
    admin: dict = Depends(requerir_master_admin),
    db: Session = Depends(get_db),
):
    empresa = db.query(Empresa).filter(Empresa.id == empresa_id).first()
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada.")
    ev = _registrar_bitacora(
        db=db,
        actor=admin,
        accion="actualizacion_soporte",
        detalle=f"[{empresa.nombre_empresa}] {payload.titulo.strip()}: {payload.notas.strip()}",
        empresa_id=empresa.id,
    )
    return {"registrada": True, "evento_id": ev.id, "empresa_id": empresa.id}


@app.post("/api/master-admin/pagos/{pago_id}/validar-activar")
async def api_validar_y_activar_pago_anual(
    pago_id: int,
    admin: dict = Depends(requerir_master_admin),
    db: Session = Depends(get_db),
):
    pago = db.query(SuscripcionPago).filter(SuscripcionPago.id == pago_id).first()
    if not pago:
        raise HTTPException(status_code=404, detail="Registro de pago no encontrado.")

    ahora = datetime.now(timezone.utc)
    empresa = db.query(Empresa).filter(Empresa.id == pago.empresa_id).first() if pago.empresa_id else None
    email_admin = (pago.usuario_email or "").strip().lower()

    if not empresa and email_admin:
        usr_existente = db.query(Usuario).filter(Usuario.email == email_admin).first()
        if usr_existente and usr_existente.empresa_id:
            empresa = db.query(Empresa).filter(Empresa.id == usr_existente.empresa_id).first()

    if not empresa:
        nombre_emp = (pago.nombre_empresa or "").strip() or (email_admin.split("@")[0] if email_admin else f"Cliente #{pago.id}")
        empresa = Empresa(
            nombre_empresa=nombre_emp[:160],
            estado_pago=True,
            max_usuarios=MAX_USUARIOS_ADMIN_CLIENTE,
            max_informes=MAX_INFORMES_POR_ORGANIZACION,
            fecha_vencimiento=ahora + timedelta(days=365),
        )
        db.add(empresa)
        db.flush()
    else:
        base_vence = empresa.fecha_vencimiento
        if base_vence is not None:
            if base_vence.tzinfo is None:
                base_vence = base_vence.replace(tzinfo=timezone.utc)
            nueva_vence = (base_vence + timedelta(days=365)) if base_vence > ahora else (ahora + timedelta(days=365))
        else:
            nueva_vence = ahora + timedelta(days=365)

        if pago.nombre_empresa and pago.nombre_empresa.strip():
            empresa.nombre_empresa = pago.nombre_empresa.strip()[:160]
        empresa.estado_pago = True
        empresa.fecha_vencimiento = nueva_vence

    usuario_admin = None
    if email_admin:
        usuario_admin = db.query(Usuario).filter(Usuario.email == email_admin).first()
        if not usuario_admin:
            usuario_admin = Usuario(
                email=email_admin,
                nombre=((pago.admin_nombre or email_admin.split("@")[0]).strip())[:160],
                rol="admin_cliente",
                empresa_id=empresa.id,
                is_active=True,
                token_version=1,
            )
            db.add(usuario_admin)
            db.flush()
        else:
            if not _es_master_admin({"rol": usuario_admin.rol}):
                usuario_admin.empresa_id = empresa.id
                if usuario_admin.rol == "tenant_user":
                    usuario_admin.rol = "admin_cliente"
            usuario_admin.is_active = True
            if pago.admin_nombre and pago.admin_nombre.strip():
                usuario_admin.nombre = pago.admin_nombre.strip()[:160]

    pago.empresa_id = empresa.id
    if usuario_admin:
        pago.usuario_id = usuario_admin.id
    pago.estado = "activa_anual"

    db.commit()
    db.refresh(pago)
    db.refresh(empresa)

    vence_str = empresa.fecha_vencimiento.strftime("%Y-%m-%d") if empresa.fecha_vencimiento else "N/A"
    _registrar_bitacora(
        db=db,
        actor=admin,
        accion="validar_licencia_anual",
        detalle=(
            f"Pago #{pago.id} ({pago.subscription_id}) validado para '{empresa.nombre_empresa}' "
            f"({email_admin or 'sin correo'}). Licencia anual activa hasta {vence_str}."
        ),
        empresa_id=empresa.id,
        usuario_objetivo_id=usuario_admin.id if usuario_admin else None,
    )
    return {
        "validado": True,
        "pago_id": pago.id,
        "estado_pago_registro": pago.estado,
        "empresa_id": empresa.id,
        "nombre_empresa": empresa.nombre_empresa,
        "admin_email": email_admin,
        "fecha_vencimiento": vence_str,
    }


def resolver_empresa_objetivo(usuario: dict, db: Session, empresa_id_query: Optional[int] = None) -> Empresa:
    if _es_master_admin(usuario):
        target_id = empresa_id_query or usuario.get("empresa_id")
        emp = db.query(Empresa).filter(Empresa.id == target_id).first() if target_id else db.query(Empresa).first()
    else:
        emp = db.query(Empresa).filter(Empresa.id == usuario["empresa_id"]).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Empresa no encontrada.")
    return emp


@app.get("/api/admin-cliente/usuarios")
async def listar_usuarios_cliente(
    empresa_id: Optional[int] = None,
    usuario: dict = Depends(requerir_admin_cliente),
    db: Session = Depends(get_db),
):
    empresa = resolver_empresa_objetivo(usuario, db, empresa_id)
    usuarios = db.query(Usuario).filter(Usuario.empresa_id == empresa.id).order_by(Usuario.id.asc()).all()
    total_usuarios = len(usuarios)
    activos = sum(1 for u in usuarios if u.is_active)
    limite_usuarios = _limite_usuarios_efectivo(empresa, usuario["rol"])
    limite_informes = _limite_informes_efectivo(empresa, usuario["rol"])
    informes_usados = db.query(ConsultaGuardada).filter(ConsultaGuardada.empresa_id == empresa.id).count()

    return {
        "empresa": {
            "id": empresa.id,
            "nombre_empresa": empresa.nombre_empresa,
            "estado_pago": empresa.estado_pago,
            "fecha_vencimiento": empresa.fecha_vencimiento.strftime("%Y-%m-%d") if empresa.fecha_vencimiento else None,
            "max_usuarios": limite_usuarios,
            "usuarios_creados": total_usuarios,
            "licencias_usadas": activos,
            "cupos_disponibles": max(0, limite_usuarios - total_usuarios),
            "max_informes": limite_informes,
            "informes_usados": informes_usados,
            "informes_disponibles": max(0, limite_informes - informes_usados),
        },
        "usuarios": [
            {"id": u.id, "email": u.email, "nombre": u.nombre, "rol": u.rol, "is_active": u.is_active}
            for u in usuarios
        ],
    }


@app.post("/api/admin-cliente/usuarios", status_code=201)
async def crear_usuario_cliente(
    payload: UsuarioClienteCrearIn,
    empresa_id: Optional[int] = None,
    usuario: dict = Depends(requerir_admin_cliente),
    db: Session = Depends(get_db),
):
    empresa = resolver_empresa_objetivo(usuario, db, empresa_id)
    if not _es_master_admin(usuario) and not empresa.estado_pago:
        raise HTTPException(status_code=403, detail="Servicio suspendido por falta de pago.")
    if payload.rol not in ("tenant_user", "consultor", "admin_cliente"):
        raise HTTPException(status_code=400, detail="Rol inválido.")
    email_limpio = payload.email.strip().lower()
    if db.query(Usuario).filter(Usuario.email == email_limpio).first():
        raise HTTPException(status_code=400, detail="Ese correo ya está registrado.")

    limite_usuarios = _limite_usuarios_efectivo(empresa, usuario["rol"])
    totales = db.query(Usuario).filter(Usuario.empresa_id == empresa.id).count()
    if not _es_master_admin(usuario) and totales >= limite_usuarios:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Se alcanzó el límite de colaboradores ({totales} de {limite_usuarios}). "
                "Más de 3 colaboradores requieren costo adicional activado por Master Admin."
            ),
        )
    nuevo = Usuario(
        email=email_limpio,
        nombre=payload.nombre.strip(),
        rol=payload.rol,
        empresa_id=empresa.id,
        is_active=True,
        token_version=1,
    )
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)

    _registrar_bitacora(
        db=db,
        actor=usuario,
        accion="crear_usuario_tenant",
        detalle=f"Usuario {nuevo.email} ({nuevo.rol}) agregado a '{empresa.nombre_empresa}'.",
        empresa_id=empresa.id,
        usuario_objetivo_id=nuevo.id,
    )
    return {
        "id": nuevo.id,
        "email": nuevo.email,
        "nombre": nuevo.nombre,
        "rol": nuevo.rol,
        "is_active": nuevo.is_active,
    }


@app.patch("/api/admin-cliente/usuarios/{user_id}")
async def actualizar_usuario_cliente(
    user_id: int,
    payload: UsuarioClienteActualizarIn,
    usuario: dict = Depends(requerir_admin_cliente),
    db: Session = Depends(get_db),
):
    objetivo = db.query(Usuario).filter(Usuario.id == user_id).first()
    if not objetivo or _es_master_admin({"rol": objetivo.rol}):
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    if not _es_master_admin(usuario) and objetivo.empresa_id != usuario["empresa_id"]:
        raise HTTPException(status_code=403, detail="No puedes modificar usuarios de otra empresa.")
    empresa = db.query(Empresa).filter(Empresa.id == objetivo.empresa_id).first()
    if payload.is_active is True and not objetivo.is_active and empresa and not _es_master_admin(usuario):
        limite_usuarios = _limite_usuarios_efectivo(empresa, usuario["rol"])
        activos = db.query(Usuario).filter(Usuario.empresa_id == empresa.id, Usuario.is_active == True).count()
        if activos >= limite_usuarios:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"No hay cupos activos disponibles ({activos} de {limite_usuarios}). "
                    "Más de 3 colaboradores requieren costo adicional activado por Master Admin."
                ),
            )
    if payload.is_active is not None:
        objetivo.is_active = payload.is_active
    if payload.rol is not None and payload.rol in ("tenant_user", "consultor", "admin_cliente"):
        objetivo.rol = payload.rol
    if payload.nombre is not None:
        objetivo.nombre = payload.nombre.strip()
    db.commit()
    db.refresh(objetivo)

    _registrar_bitacora(
        db=db,
        actor=usuario,
        accion="actualizar_usuario_tenant",
        detalle=f"Usuario {objetivo.email} actualizado (activo={objetivo.is_active}, rol={objetivo.rol}).",
        empresa_id=objetivo.empresa_id,
        usuario_objetivo_id=objetivo.id,
    )
    return {
        "id": objetivo.id,
        "email": objetivo.email,
        "nombre": objetivo.nombre,
        "rol": objetivo.rol,
        "is_active": objetivo.is_active,
    }


@app.post("/api/admin-cliente/usuarios/{user_id}/reset-acceso")
async def api_resetear_acceso_usuario(
    user_id: int,
    payload: ResetAccesoReq = Body(default=ResetAccesoReq()),
    actor: dict = Depends(requerir_admin_cliente),
    db: Session = Depends(get_db),
):
    objetivo = db.query(Usuario).filter(Usuario.id == user_id).first()
    if not objetivo or _es_master_admin({"rol": objetivo.rol}):
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    if not _es_master_admin(actor) and objetivo.empresa_id != actor.get("empresa_id"):
        raise HTTPException(status_code=403, detail="No puedes resetear accesos de otra empresa.")

    objetivo.is_active = True
    objetivo.token_version = int(getattr(objetivo, "token_version", 1) or 1) + 1
    db.commit()
    db.refresh(objetivo)

    motivo_txt = (payload.motivo or "Reseteo de acceso / sesión").strip()
    ev = _registrar_bitacora(
        db=db,
        actor=actor,
        accion="reset_acceso_sesion",
        detalle=(
            f"Acceso reactivado y sesiones previas invalidadas (v{objetivo.token_version}) "
            f"para {objetivo.email}. Motivo: {motivo_txt}"
        ),
        empresa_id=objetivo.empresa_id,
        usuario_objetivo_id=objetivo.id,
    )
    return {
        "reseteado": True,
        "usuario_id": objetivo.id,
        "email": objetivo.email,
        "token_version": objetivo.token_version,
        "evento_id": ev.id,
    }


@app.delete("/api/admin-cliente/usuarios/{user_id}")
async def eliminar_usuario_cliente(
    user_id: int,
    usuario: dict = Depends(requerir_admin_cliente),
    db: Session = Depends(get_db),
):
    objetivo = db.query(Usuario).filter(Usuario.id == user_id).first()
    if not objetivo or _es_master_admin({"rol": objetivo.rol}):
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    if not _es_master_admin(usuario) and objetivo.empresa_id != usuario["empresa_id"]:
        raise HTTPException(status_code=403, detail="No puedes eliminar usuarios de otra empresa.")
    emp_id = objetivo.empresa_id
    email_usr = objetivo.email
    db.delete(objetivo)
    db.commit()

    _registrar_bitacora(
        db=db,
        actor=usuario,
        accion="eliminar_usuario_tenant",
        detalle=f"Usuario {email_usr} (ID {user_id}) eliminado de la organización.",
        empresa_id=emp_id,
        usuario_objetivo_id=None,
    )
    return {"eliminado": True, "id": user_id}


@app.post("/api/pagos/paypal-suscripcion")
async def api_registrar_suscripcion_paypal(
    payload: PaypalSuscripcionReq,
    background_tasks: BackgroundTasks,
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    empresa_nombre_limpio = (payload.nombre_empresa or "").strip() or (usuario.get("empresa_nombre") or "").strip() or None
    admin_nombre_limpio = (payload.admin_nombre or "").strip() or (usuario.get("nombre") or "").strip() or None

    registro = SuscripcionPago(
        empresa_id=usuario.get("empresa_id"),
        usuario_id=usuario.get("id"),
        usuario_email=usuario.get("email", ""),
        nombre_empresa=empresa_nombre_limpio,
        admin_nombre=admin_nombre_limpio,
        proveedor="paypal",
        subscription_id=payload.subscription_id.strip()[:160],
        plan_id=payload.plan_id.strip()[:160],
        estado="pendiente_verificacion",
    )
    db.add(registro)
    db.commit()
    db.refresh(registro)

    _registrar_bitacora(
        db=db,
        actor=usuario,
        accion="pago_pendiente_validacion",
        detalle=(
            f"Pago/suscripción PayPal {registro.subscription_id} (plan {registro.plan_id}) "
            f"registrado en pendiente_verificacion para '{empresa_nombre_limpio or usuario.get('email')}'."
        ),
        empresa_id=usuario.get("empresa_id"),
        usuario_objetivo_id=usuario.get("id"),
    )
    _encolar_notificacion_suscripcion(
        background_tasks=background_tasks,
        usuario=usuario,
        subscription_id=registro.subscription_id,
        plan_id=registro.plan_id,
        registro_id=registro.id,
        empresa_nombre=empresa_nombre_limpio,
    )
    return {
        "registrada": True,
        "id": registro.id,
        "subscription_id": registro.subscription_id,
        "plan_id": registro.plan_id,
        "estado": registro.estado,
    }


@app.post("/api/consultoria/tutor")
async def api_tutor_dimensionamiento(req: TutorDimensionamientoReq, usuario: dict = Depends(requerir_usuario)):
    try:
        resultado = asesorar_dimensionamiento_ia(req.area, req.borrador)
        return {
            "tenant": usuario.get("empresa_nombre"),
            "consultado_por": usuario.get("email"),
            "rol_efectivo": usuario.get("rol_efectivo"),
            "tutor": resultado,
        }
    except Exception as exc:
        logger.exception("Error en tutor de dimensionamiento: %s", exc)
        raise HTTPException(status_code=500, detail="Error interno en el tutor de dimensionamiento.") from exc


@app.post("/api/consultoria/generar")
async def api_generar_consultoria(
    req: SolicitudConsultoria,
    background_tasks: BackgroundTasks,
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    _validar_cuota_informes_o_error(db, usuario)
    try:
        perfil_cal = _obtener_o_crear_perfil_calibracion(db, usuario.get("empresa_id"), req.modulo_principal)
        margen_sug_bd = perfil_cal.margen_sugerido_pct if perfil_cal else 15
        margen_act_bd = float(perfil_cal.margen_activo_pct) if perfil_cal else float(margen_sug_bd)
        try:
            factor_bd = float(perfil_cal.factor_aprendido or "1.0") if perfil_cal else 1.0
        except ValueError:
            factor_bd = 1.0
        muestras_bd = int(perfil_cal.muestras_calibracion or 0) if perfil_cal else 0

        req_efectiva = _normalizar_solicitud_por_modo(
            req=req,
            usuario=usuario,
            margen_sug_bd=margen_sug_bd,
            margen_act_bd=margen_act_bd,
            factor_bd=factor_bd,
            muestras_bd=muestras_bd,
        )
        resultado = generar_propuesta_ia(req_efectiva, incluir_imagenes=False)
        guardada = _guardar_consulta_en_bd(
            db=db,
            usuario=usuario,
            cliente_nombre=req_efectiva.cliente_nombre,
            pais_moneda=req_efectiva.pais_moneda,
            modulo_principal=req_efectiva.modulo_principal,
            horizonte_meses=req_efectiva.horizonte_meses,
            solicitud_obj=req_efectiva,
            propuesta_dict=resultado,
        )
        _encolar_notificacion_consultoria(
            background_tasks=background_tasks,
            usuario=usuario,
            cliente_nombre=req_efectiva.cliente_nombre,
            modulo_principal=req_efectiva.modulo_principal,
            horizonte_meses=req_efectiva.horizonte_meses,
            propuesta_dict=resultado,
            consulta_id=guardada.id,
        )
        propuesta_respuesta = {
            k: v for k, v in (resultado or {}).items()
            if k not in ("_png_flujo_bytes", "_png_arquitectura_bytes")
        }
        return {
            "tenant": usuario.get("empresa_nombre"),
            "generado_por": usuario.get("email"),
            "rol_efectivo": usuario.get("rol_efectivo"),
            "horizonte_meses": req_efectiva.horizonte_meses,
            "modo_generacion": req_efectiva.modo_generacion,
            "consulta_id": guardada.id,
            "calibracion": {
                "margen_sugerido_pct": propuesta_respuesta.get("margen_sugerido_pct"),
                "margen_efectivo_pct": propuesta_respuesta.get("margen_efectivo_pct"),
                "factor_aprendido": factor_bd,
                "muestras_calibracion": muestras_bd,
            },
            "ml_learning_payload": propuesta_respuesta.get("ml_learning_payload"),
            "propuesta": propuesta_respuesta,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error al generar consultoría: %s", exc)
        raise HTTPException(status_code=500, detail="Error interno al generar la consultoría.") from exc


@app.post("/api/consultoria/consultas/{consulta_id}/imagen")
async def api_generar_imagen_consulta(
    consulta_id: int,
    payload: GenerarImagenConsultaReq = Body(default=GenerarImagenConsultaReq()),
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    c = db.query(ConsultaGuardada).filter(ConsultaGuardada.id == consulta_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Consulta no encontrada.")
    if not _es_master_admin(usuario) and c.empresa_id != usuario.get("empresa_id"):
        raise HTTPException(status_code=403, detail="No tienes permiso para generar imágenes en esta consulta.")

    try:
        prop_dict = json.loads(c.propuesta_json or "{}")
    except Exception:
        prop_dict = {}

    prompt_usado = _construir_prompt_imagen_desde_consulta(c, prop_dict, payload.tipo, payload.prompt_personalizado)
    png_bytes = generar_imagen_nano_banana(prompt_usado)
    if not png_bytes:
        raise HTTPException(
            status_code=502,
            detail="No se pudo generar la imagen con Nano Banana. Revisa IMAGE_GEN_MODEL y GEMINI_API_KEY.",
        )

    nombre_archivo = f"consulta_{c.id}_{payload.tipo}.png"
    ruta_archivo = (IMAGES_DIR / nombre_archivo).resolve()
    if ruta_archivo.parent != IMAGES_DIR.resolve():
        raise HTTPException(status_code=400, detail="Ruta de archivo inválida.")
    ruta_archivo.write_bytes(png_bytes)

    url_descarga = f"/api/consultoria/consultas/{c.id}/imagen/{payload.tipo}.png"

    visuales = prop_dict.get("activos_visuales_patch_v21") or {}
    if payload.tipo == "flujo":
        visuales["img_flujo_url"] = url_descarga
    else:
        visuales["img_arquitectura_url"] = url_descarga
    prop_dict["activos_visuales_patch_v21"] = visuales

    bitacora = prop_dict.get("bitacora_imagenes") or []
    bitacora.append({
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "usuario_email": usuario.get("email", ""),
        "tipo": payload.tipo,
        "archivo": nombre_archivo,
        "url_descarga": url_descarga,
        "prompt": prompt_usado,
    })
    prop_dict["bitacora_imagenes"] = bitacora

    c.propuesta_json = json.dumps(prop_dict, ensure_ascii=False)
    db.commit()
    db.refresh(c)

    return {
        "generada": True,
        "consulta_id": c.id,
        "tipo": payload.tipo,
        "url_descarga": url_descarga,
        "bitacora_imagenes": bitacora,
        "activos_visuales_patch_v21": visuales,
    }


@app.get("/api/consultoria/consultas/{consulta_id}/imagen/{tipo}.png")
async def api_descargar_imagen_consulta(
    consulta_id: int,
    tipo: str,
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    if tipo not in ("arquitectura", "flujo"):
        raise HTTPException(status_code=400, detail="Tipo de imagen inválido.")
    c = db.query(ConsultaGuardada).filter(ConsultaGuardada.id == consulta_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Consulta no encontrada.")
    if not _es_master_admin(usuario) and c.empresa_id != usuario.get("empresa_id"):
        raise HTTPException(status_code=403, detail="No tienes permiso para descargar esta imagen.")

    ruta_archivo = (IMAGES_DIR / f"consulta_{c.id}_{tipo}.png").resolve()
    if ruta_archivo.parent != IMAGES_DIR.resolve() or not ruta_archivo.exists():
        raise HTTPException(status_code=404, detail="La imagen aún no ha sido generada para esta consulta.")

    nombre_seguro = "".join(ch if ch.isalnum() or ch in ("-", "_") else "-" for ch in (c.cliente_nombre or "cliente").lower())
    return Response(
        content=ruta_archivo.read_bytes(),
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{nombre_seguro}-{tipo}.png"'},
    )


@app.post("/api/consultoria/consultas", status_code=201)
async def api_guardar_consulta_manual(
    payload: GuardarConsultaManualReq,
    background_tasks: BackgroundTasks,
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    guardada = _guardar_consulta_en_bd(
        db=db,
        usuario=usuario,
        cliente_nombre=payload.cliente_nombre,
        pais_moneda=payload.pais_moneda,
        modulo_principal=payload.modulo_principal,
        horizonte_meses=payload.horizonte_meses,
        solicitud_obj=payload.solicitud,
        propuesta_dict=payload.propuesta,
    )
    _encolar_notificacion_consultoria(
        background_tasks=background_tasks,
        usuario=usuario,
        cliente_nombre=payload.cliente_nombre,
        modulo_principal=payload.modulo_principal,
        horizonte_meses=payload.horizonte_meses,
        propuesta_dict=payload.propuesta,
        consulta_id=guardada.id,
    )
    return {"id": guardada.id, "titulo_propuesta": guardada.titulo_propuesta}


@app.patch("/api/consultoria/consultas/{consulta_id}")
async def api_actualizar_consulta(
    consulta_id: int,
    payload: ActualizarConsultaReq,
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    c = db.query(ConsultaGuardada).filter(ConsultaGuardada.id == consulta_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Consulta no encontrada.")
    if not _es_master_admin(usuario) and c.empresa_id != usuario.get("empresa_id"):
        raise HTTPException(status_code=403, detail="No tienes permiso para editar esta consulta.")

    try:
        prop_anterior = json.loads(c.propuesta_json or "{}")
    except Exception:
        prop_anterior = {}

    prop_dict = {
        k: v for k, v in (payload.propuesta or {}).items()
        if k not in ("_png_flujo_bytes", "_png_arquitectura_bytes")
    }
    if payload.cliente_nombre and payload.cliente_nombre.strip():
        c.cliente_nombre = payload.cliente_nombre.strip()[:180]
    if payload.pais_moneda and payload.pais_moneda.strip():
        c.pais_moneda = payload.pais_moneda.strip()[:100]
    if payload.horizonte_meses is not None:
        c.horizonte_meses = max(1, int(payload.horizonte_meses))
        prop_dict["horizonte_meses"] = c.horizonte_meses

    c.titulo_propuesta = str(prop_dict.get("titulo_propuesta") or c.titulo_propuesta).strip()[:255]
    c.tco_total_usd = f"{float(prop_dict.get('tco_total_usd') or 0.0):,.2f}"
    c.tco_blindado_total_usd = f"{float(prop_dict.get('tco_blindado_total_usd') or 0.0):,.2f}"
    c.propuesta_json = json.dumps(prop_dict, ensure_ascii=False)

    db.commit()
    db.refresh(c)

    _registrar_bitacora(
        db=db,
        actor=usuario,
        accion="editar_consulta",
        detalle=f"Consulta #{c.id} ('{c.cliente_nombre}') actualizada. TCO Base: ${c.tco_total_usd} / Con margen: ${c.tco_blindado_total_usd}.",
        empresa_id=c.empresa_id,
        usuario_objetivo_id=usuario.get("id"),
    )

    calibracion_actualizada = _actualizar_aprendizaje_desde_edicion(
        db=db,
        usuario=usuario,
        consulta=c,
        propuesta_anterior=prop_anterior,
        propuesta_nueva=prop_dict,
    )
    return {
        "actualizada": True,
        "id": c.id,
        "titulo_propuesta": c.titulo_propuesta,
        "calibracion": calibracion_actualizada,
    }


@app.get("/api/consultoria/consultas")
async def api_listar_consultas(
    cliente_nombre: Optional[str] = None,
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    q = db.query(ConsultaGuardada)
    if not _es_master_admin(usuario):
        if usuario.get("empresa_id"):
            q = q.filter(ConsultaGuardada.empresa_id == usuario["empresa_id"])
        else:
            q = q.filter(ConsultaGuardada.usuario_email == usuario.get("email", ""))
    if cliente_nombre and cliente_nombre.strip():
        q = q.filter(ConsultaGuardada.cliente_nombre.ilike(f"%{cliente_nombre.strip()}%"))
    items = q.order_by(ConsultaGuardada.id.desc()).limit(100).all()
    return [
        {
            "id": c.id,
            "empresa_id": c.empresa_id,
            "cliente_nombre": c.cliente_nombre,
            "pais_moneda": c.pais_moneda,
            "modulo_principal": c.modulo_principal,
            "horizonte_meses": c.horizonte_meses,
            "titulo_propuesta": c.titulo_propuesta,
            "tco_total_usd": c.tco_total_usd,
            "tco_blindado_total_usd": c.tco_blindado_total_usd,
            "usuario_email": c.usuario_email,
            "creada_en": c.creada_en.isoformat() if c.creada_en else None,
        }
        for c in items
    ]


@app.get("/api/consultoria/consultas/{consulta_id}")
async def api_obtener_consulta(
    consulta_id: int,
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    c = db.query(ConsultaGuardada).filter(ConsultaGuardada.id == consulta_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Consulta no encontrada.")
    if not _es_master_admin(usuario) and c.empresa_id != usuario.get("empresa_id"):
        raise HTTPException(status_code=403, detail="No tienes permiso para ver esta consulta.")
    return {
        "id": c.id,
        "cliente_nombre": c.cliente_nombre,
        "pais_moneda": c.pais_moneda,
        "modulo_principal": c.modulo_principal,
        "horizonte_meses": c.horizonte_meses,
        "solicitud": json.loads(c.solicitud_json or "{}"),
        "propuesta": json.loads(c.propuesta_json or "{}"),
    }


@app.delete("/api/consultoria/consultas/{consulta_id}")
async def api_eliminar_consulta(
    consulta_id: int,
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    c = db.query(ConsultaGuardada).filter(ConsultaGuardada.id == consulta_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Consulta no encontrada.")
    if not _es_master_admin(usuario) and c.empresa_id != usuario.get("empresa_id"):
        raise HTTPException(status_code=403, detail="No tienes permiso para eliminar esta consulta.")
    emp_id = c.empresa_id
    nombre_cli = c.cliente_nombre
    db.delete(c)
    db.commit()

    _registrar_bitacora(
        db=db,
        actor=usuario,
        accion="eliminar_consulta",
        detalle=f"Consulta #{consulta_id} ('{nombre_cli}') eliminada.",
        empresa_id=emp_id,
        usuario_objetivo_id=usuario.get("id"),
    )
    return {"eliminada": True, "id": consulta_id}


# ==============================================================================
# MÓDULO APARTE: LICITACIONES, TDR, CUMPLIMIENTO, PLIEGO TÉCNICO Y COSTOS
# ==============================================================================

@app.post("/api/licitaciones/evaluar")
async def api_evaluar_licitacion_texto(
    payload: EvaluarLicitacionReq,
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    try:
        evaluacion = evaluar_licitacion_y_tdr_ia(
            texto_licitacion=payload.texto_licitacion,
            cliente_nombre=payload.cliente_nombre,
            marcas_base=payload.marcas_base,
            margen_pct=payload.margen_porcentaje,
            horizonte_meses=payload.horizonte_meses,
        )
        _registrar_bitacora(
            db=db,
            actor=usuario,
            accion="evaluar_licitacion_tdr",
            detalle=f"Evaluación de licitación/TDR generada para '{payload.cliente_nombre}' (documento independiente).",
            empresa_id=usuario.get("empresa_id"),
            usuario_objetivo_id=usuario.get("id"),
        )
        return {"ok": True, "evaluacion": evaluacion}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Error al evaluar licitación: %s", exc)
        raise HTTPException(status_code=500, detail=f"Error al evaluar licitación: {exc}") from exc


@app.post("/api/licitaciones/ingestar-archivo")
async def api_ingestar_archivo_licitacion(
    archivo: UploadFile = File(...),
    cliente_nombre: str = Form("Cliente Licitación"),
    margen_porcentaje: float = Form(15.0),
    horizonte_meses: int = Form(12),
    usuario: dict = Depends(requerir_usuario),
    db: Session = Depends(get_db),
):
    try:
        raw = await archivo.read()
        nombre_low = (archivo.filename or "").lower().strip()
        es_imagen = (
            nombre_low.endswith((".jpg", ".jpeg", ".png", ".webp"))
            or (archivo.content_type or "").lower().startswith("image/")
        )

        if es_imagen:
            texto = extraer_texto_imagen_licitacion(archivo.filename or "", raw)
        else:
            texto = extraer_texto_archivo_licitacion(archivo.filename or "", raw)

        if not texto.strip():
            raise HTTPException(
                status_code=400,
                detail="No se pudo extraer texto del archivo de licitación (prueba con .jpg, .png, .txt, .md, .csv, .json, .docx, .pdf o pega el texto).",
            )
        evaluacion = evaluar_licitacion_y_tdr_ia(
            texto_licitacion=texto,
            cliente_nombre=cliente_nombre,
            marcas_base=[],
            margen_pct=margen_porcentaje,
            horizonte_meses=horizonte_meses,
        )
        _registrar_bitacora(
            db=db,
            actor=usuario,
            accion="ingestar_archivo_licitacion",
            detalle=f"Archivo de licitación '{archivo.filename}' ingerido y evaluado para '{cliente_nombre}'.",
            empresa_id=usuario.get("empresa_id"),
            usuario_objetivo_id=usuario.get("id"),
        )
        return {"ok": True, "archivo_nombre": archivo.filename, "evaluacion": evaluacion}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error al ingestar licitación: %s", exc)
        raise HTTPException(status_code=500, detail=f"Error al ingestar licitación: {exc}") from exc


@app.post("/api/licitaciones/export/docx")
async def api_export_licitacion_docx(
    payload: ExportarLicitacionDocxReq,
    usuario: dict = Depends(requerir_usuario),
):
    try:
        docx_bytes = generar_licitacion_docx_bytes(
            eval_data=payload.evaluacion,
            cliente_nombre=payload.cliente_nombre or usuario.get("empresa_nombre") or "Cliente Licitación",
        )
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="licitacion-cumplimiento-tdr.docx"'},
        )
    except Exception as exc:
        logger.exception("Error exportando DOCX de licitación: %s", exc)
        raise HTTPException(status_code=500, detail=f"Error al exportar DOCX de licitación: {exc}") from exc


@app.post("/export/docx")
async def export_docx(req: ExportarDocumentoReq, usuario: dict = Depends(requerir_usuario)):
    try:
        prop_lista = _preparar_propuesta_export(req)
        meta = _construir_meta_export(req, usuario)
        return Response(
            content=generar_docx_bytes(prop_lista, meta),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="informe-arquitecloud.docx"'},
        )
    except Exception as exc:
        logger.exception("Error al exportar .DOCX: %s", exc)
        raise HTTPException(status_code=500, detail="Error interno al exportar el documento .DOCX.") from exc


@app.post("/export/pdf")
async def export_pdf(req: ExportarDocumentoReq, usuario: dict = Depends(requerir_usuario)):
    try:
        prop_lista = _preparar_propuesta_export(req)
        meta = _construir_meta_export(req, usuario)
        return Response(
            content=generar_pdf_bytes(prop_lista, meta),
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="informe-arquitecloud.pdf"'},
        )
    except Exception as exc:
        logger.exception("Error al exportar .PDF: %s", exc)
        raise HTTPException(status_code=500, detail="Error interno al exportar el documento .PDF.") from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
