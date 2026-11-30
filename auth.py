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

APP_NAME = os.getenv("APP_NAME", "comptech-arquitecto-interactivo")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
JWT_ALGORITHM = "HS256"
SESSION_COOKIE_NAME = "comptech_arquitecto_interactivo_session"
STATE_COOKIE_NAME = "comptech_arquitecto_interactivo_oauth_state"

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google/callback")

MS_CLIENT_ID = os.getenv("MS_CLIENT_ID", "")
MS_CLIENT_SECRET = os.getenv("MS_CLIENT_SECRET", "")
MS_TENANT_ID = os.getenv("MS_TENANT_ID", "common")
MS_REDIRECT_URI = os.getenv("MS_REDIRECT_URI", "http://localhost:8000/auth/microsoft/callback")

state_serializer = URLSafeTimedSerializer(JWT_SECRET, salt=f"{APP_NAME}-oauth-state")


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
        raise HTTPException(status_code=500, detail="Falta configurar GOOGLE_CLIENT_ID en .env")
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
        raise HTTPException(status_code=500, detail="Faltan credenciales de Google OAuth en .env")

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
        token_data = token_resp.json()
        access_token = token_data.get("access_token")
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
    return {
        "email": email,
        "nombre": info.get("name") or email.split("@")[0],
        "provider": "google",
    }


# Estructura modular lista para Microsoft Entra ID (OIDC)
def construir_url_microsoft_auth(state: str) -> str:
    if not MS_CLIENT_ID:
        raise HTTPException(status_code=501, detail="Microsoft Entra ID aún no configurado en .env")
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
        raise HTTPException(status_code=501, detail="Microsoft Entra ID aún no configurado en .env")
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
        me_resp = await client.get(
            "https://graph.microsoft.com/v1.0/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        me = me_resp.json()
    email = (me.get("mail") or me.get("userPrincipalName") or "").strip().lower()
    return {
        "email": email,
        "nombre": me.get("displayName") or email.split("@")[0],
        "provider": "microsoft",
    }


def evaluar_acceso_usuario(db: Session, email: str, nombre: str) -> tuple[bool, str, Usuario | None]:
    """
    Valida el acceso del usuario antes de emitir sesión:
    1. Si es SUPER_ADMIN_EMAIL -> entra automáticamente como super_admin.
    2. Si no existe en usuarios -> no autorizado.
    3. Si usuario.is_active es False o empresa.estado_pago es False -> suspendido/deshabilitado.
    """
    normal_email = (email or "").strip().lower()
    super_email = get_super_admin_email()

    if super_email and normal_email == super_email:
        usuario = db.query(Usuario).filter(Usuario.email == normal_email).first()
        if not usuario:
            usuario = Usuario(
                email=normal_email,
                nombre=nombre or "Super Admin comptech-arquitecto-interactivo",
                rol="super_admin",
                empresa_id=None,
                is_active=True,
            )
            db.add(usuario)
            db.commit()
            db.refresh(usuario)
        else:
            usuario.rol = "super_admin"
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

    if usuario.rol != "super_admin":
        if not usuario.empresa_id:
            return False, "no_autorizado", usuario
        empresa = db.query(Empresa).filter(Empresa.id == usuario.empresa_id).first()
        if not empresa or not empresa.estado_pago:
            return False, "suspendido", usuario
        if empresa.fecha_vencimiento and empresa.fecha_vencimiento < datetime.utcnow():
            return False, "suspendido", usuario

    return True, "ok", usuario


def emitir_jwt(usuario: Usuario) -> str:
    ahora = datetime.now(timezone.utc)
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
    usuario = db.query(Usuario).filter(Usuario.id == int(user_id)).first() if user_id else None
    if not usuario or not usuario.is_active:
        return None

    empresa = None
    if usuario.rol != "super_admin":
        if not usuario.empresa_id:
            return None
        empresa = db.query(Empresa).filter(Empresa.id == usuario.empresa_id).first()
        if not empresa or not empresa.estado_pago:
            return None
        if empresa.fecha_vencimiento and empresa.fecha_vencimiento < datetime.utcnow():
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
    }
