import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from models import Empresa, Usuario

logger = logging.getLogger("comptech.auth")

APP_NAME = os.getenv("APP_NAME", "comptech-arquitecto-interactivo")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
JWT_ALGORITHM = "HS256"
SESSION_COOKIE_NAME = "comptech_arquitecto_interactivo_session"
STATE_COOKIE_NAME = "comptech_arquitecto_interactivo_oauth_state"

if JWT_SECRET == "dev-secret-change-me":
    logger.warning("JWT_SECRET usa el valor por defecto de desarrollo; configura un secreto fuerte en producción.")

GOOGLE_CLIENT_ID = (os.getenv("GOOGLE_CLIENT_ID") or "").strip()
GOOGLE_CLIENT_SECRET = (os.getenv("GOOGLE_CLIENT_SECRET") or "").strip()
GOOGLE_REDIRECT_URI = (
    os.getenv("GOOGLE_REDIRECT_URI") or "http://localhost:8000/auth/google/callback"
).strip()

MS_CLIENT_ID = (os.getenv("MS_CLIENT_ID") or "").strip()
MS_CLIENT_SECRET = (os.getenv("MS_CLIENT_SECRET") or "").strip()
MS_TENANT_ID = (os.getenv("MS_TENANT_ID") or "common").strip()
MS_REDIRECT_URI = (
    os.getenv("MS_REDIRECT_URI") or "http://localhost:8000/auth/microsoft/callback"
).strip()

state_serializer = URLSafeTimedSerializer(JWT_SECRET, salt=f"{APP_NAME}-oauth-state")


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _es_rol_master(rol: str | None) -> bool:
    return rol in ("master_admin", "super_admin")


def _esta_vencida(fecha_vencimiento: datetime | None) -> bool:
    if not fecha_vencimiento:
        return False
    if fecha_vencimiento.tzinfo is None:
        fecha_vencimiento = fecha_vencimiento.replace(tzinfo=timezone.utc)
    return fecha_vencimiento < _ahora_utc()


def get_super_admin_email() -> str:
    return (os.getenv("SUPER_ADMIN_EMAIL") or "").strip().lower()


def crear_state_firmado(provider: str) -> str:
    return state_serializer.dumps({"provider": provider, "nonce": secrets.token_urlsafe(12)})


def verificar_state_firmado(token: str) -> dict:
    try:
        return state_serializer.loads(token, max_age=600)
    except BadSignature as exc:
        raise HTTPException(status_code=400, detail="Estado OAuth inválido o expirado.") from exc


def construir_url_google_auth(state: str) -> str:
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=500, detail="Falta configurar GOOGLE_CLIENT_ID en el entorno.")
    params = {
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"


async def intercambiar_codigo_google(code: str) -> dict:
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        raise HTTPException(status_code=500, detail="Faltan credenciales de Google OAuth en el entorno.")

    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "redirect_uri": GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=401, detail="Error intercambiando código con Google.")
        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise HTTPException(status_code=401, detail="Google no devolvió access_token.")

        userinfo_resp = await client.get(
            "https://openidconnect.googleapis.com/v1/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if userinfo_resp.status_code != 200:
            raise HTTPException(status_code=401, detail="No se pudo obtener el perfil desde Google.")
        info = userinfo_resp.json()

    email = (info.get("email") or "").strip().lower()
    if not email:
        raise HTTPException(status_code=400, detail="La cuenta de Google no proporcionó correo electrónico.")
    if info.get("email_verified") is False:
        raise HTTPException(status_code=401, detail="El correo de Google no está verificado.")
    return {
        "email": email,
        "nombre": info.get("name") or email.split("@")[0],
        "provider": "google",
    }


def construir_url_microsoft_auth(state: str) -> str:
    if not MS_CLIENT_ID:
        raise HTTPException(status_code=501, detail="Microsoft Entra ID aún no configurado en el entorno.")
    params = {
        "client_id": MS_CLIENT_ID,
        "redirect_uri": MS_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid profile email User.Read",
        "state": state,
        "prompt": "select_account",
    }
    return f"https://login.microsoftonline.com/{MS_TENANT_ID}/oauth2/v2.0/authorize?{urlencode(params)}"


async def intercambiar_codigo_microsoft(code: str) -> dict:
    if not MS_CLIENT_ID or not MS_CLIENT_SECRET:
        raise HTTPException(status_code=501, detail="Microsoft Entra ID aún no configurado en el entorno.")
    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            f"https://login.microsoftonline.com/{MS_TENANT_ID}/oauth2/v2.0/token",
            data={
                "client_id": MS_CLIENT_ID,
                "client_secret": MS_CLIENT_SECRET,
                "code": code,
                "redirect_uri": MS_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=401, detail="Error autenticando con Microsoft Entra ID.")
        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise HTTPException(status_code=401, detail="Microsoft no devolvió access_token.")

        me_resp = await client.get(
            "https://graph.microsoft.com/v1.0/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if me_resp.status_code != 200:
            raise HTTPException(status_code=401, detail="No se pudo obtener el perfil desde Microsoft Graph.")
        me = me_resp.json()

    email = (me.get("mail") or me.get("userPrincipalName") or "").strip().lower()
    if not email:
        raise HTTPException(status_code=400, detail="La cuenta de Microsoft no proporcionó correo electrónico.")
    return {
        "email": email,
        "nombre": me.get("displayName") or email.split("@")[0],
        "provider": "microsoft",
    }


def evaluar_acceso_usuario(db: Session, email: str, nombre: str) -> tuple[bool, str, Usuario | None]:
    normal_email = (email or "").strip().lower()
    super_email = get_super_admin_email()

    if super_email and normal_email == super_email:
        usuario = db.query(Usuario).filter(Usuario.email == normal_email).first()
        if not usuario:
            usuario = Usuario(
                email=normal_email,
                nombre=nombre or "Master Admin comptech-arquitecto-interactivo",
                rol="master_admin",
                empresa_id=None,
                is_active=True,
            )
            db.add(usuario)
            db.commit()
            db.refresh(usuario)
        else:
            if not _es_rol_master(usuario.rol):
                usuario.rol = "master_admin"
            usuario.is_active = True
            if nombre and usuario.nombre != nombre:
                usuario.nombre = nombre
            db.commit()
            db.refresh(usuario)
        return True, "ok", usuario

    usuario = db.query(Usuario).filter(Usuario.email == normal_email).first()
    if not usuario:
        return False, "no_autorizado", None

    if nombre and not usuario.nombre:
        usuario.nombre = nombre
        db.commit()

    if not usuario.is_active:
        return False, "suspendido", usuario

    if not _es_rol_master(usuario.rol):
        if not usuario.empresa_id:
            return False, "no_autorizado", usuario
        empresa = db.query(Empresa).filter(Empresa.id == usuario.empresa_id).first()
        if not empresa or not empresa.estado_pago:
            return False, "suspendido", usuario
        if _esta_vencida(empresa.fecha_vencimiento):
            return False, "suspendido", usuario

    return True, "ok", usuario


def emitir_jwt(usuario: Usuario) -> str:
    ahora = _ahora_utc()
    payload = {
        "app": APP_NAME,
        "sub": str(usuario.id),
        "email": usuario.email,
        "nombre": usuario.nombre,
        "rol": usuario.rol,
        "empresa_id": usuario.empresa_id,
        "iat": int(ahora.timestamp()),
        "exp": int((ahora + timedelta(hours=12)).timestamp()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decodificar_jwt(token: str) -> dict | None:
    if not token:
        return None
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def obtener_usuario_actual_en_vivo(request: Request, db: Session) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    payload = decodificar_jwt(token)
    if not payload:
        return None

    user_id = payload.get("sub")
    try:
        uid_int = int(user_id) if user_id is not None else None
    except (TypeError, ValueError):
        return None

    usuario = db.query(Usuario).filter(Usuario.id == uid_int).first() if uid_int is not None else None
    if not usuario or not usuario.is_active:
        return None

    empresa = None
    if not _es_rol_master(usuario.rol):
        if not usuario.empresa_id:
            return None
        empresa = db.query(Empresa).filter(Empresa.id == usuario.empresa_id).first()
        if not empresa or not empresa.estado_pago:
            return None
        if _esta_vencida(empresa.fecha_vencimiento):
            return None

    return {
        "app": APP_NAME,
        "id": usuario.id,
        "email": usuario.email,
        "nombre": usuario.nombre,
        "rol": usuario.rol,
        "empresa_id": usuario.empresa_id,
        "empresa_nombre": empresa.nombre_empresa if empresa else APP_NAME,
        "estado_pago": empresa.estado_pago if empresa else True,
        "max_usuarios": empresa.max_usuarios if empresa else None,
        "max_informes": getattr(empresa, "max_informes", None) if empresa else None,
    }
