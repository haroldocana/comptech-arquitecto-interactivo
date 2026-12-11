import base64
import hashlib
import hmac
import json
import os
import secrets
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
import jwt
from sqlalchemy.orm import Session

from models import Empresa, Usuario, init_db

APP_NAME = os.getenv("APP_NAME", "comptech-arquitecto-interactivo")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
JWT_ALGORITHM = "HS256"
SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "comptech_session")
STATE_COOKIE_NAME = "comptech_oauth_state"

SUPER_ADMIN_EMAIL = (os.getenv("SUPER_ADMIN_EMAIL") or "").strip().lower()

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


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(txt: str) -> bytes:
    padding = "=" * (-len(txt) % 4)
    return base64.urlsafe_b64decode(txt + padding)


def crear_state_firmado(proveedor: str) -> str:
    payload = {
        "p": proveedor,
        "n": secrets.token_urlsafe(16),
        "exp": int((_ahora_utc() + timedelta(minutes=10)).timestamp()),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(JWT_SECRET.encode("utf-8"), raw, hashlib.sha256).digest()
    return f"{_b64url_encode(raw)}.{_b64url_encode(sig)}"


def verificar_state_firmado(state: str) -> dict:
    try:
        raw_b64, sig_b64 = state.split(".", 1)
        raw = _b64url_decode(raw_b64)
        sig = _b64url_decode(sig_b64)
        esperada = hmac.new(JWT_SECRET.encode("utf-8"), raw, hashlib.sha256).digest()
        if not hmac.compare_digest(sig, esperada):
            raise ValueError("Firma de state inválida.")
        data = json.loads(raw.decode("utf-8"))
        if int(data.get("exp", 0)) < int(_ahora_utc().timestamp()):
            raise ValueError("State expirado.")
        return data
    except Exception as exc:
        raise ValueError("Parámetro state OAuth inválido o expirado.") from exc


def construir_url_google_auth(state: str) -> str:
    if not GOOGLE_CLIENT_ID:
        raise RuntimeError("Falta configurar GOOGLE_CLIENT_ID en el entorno.")
    params = {
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)


async def intercambiar_codigo_google(code: str) -> dict:
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        raise RuntimeError("Faltan credenciales GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET.")
    async with httpx.AsyncClient(timeout=20) as client:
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
        token_resp.raise_for_status()
        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise RuntimeError("Google no devolvió access_token.")

        userinfo_resp = await client.get(
            "https://openidconnect.googleapis.com/v1/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        userinfo_resp.raise_for_status()
        info = userinfo_resp.json()

    email = (info.get("email") or "").strip().lower()
    if not email:
        raise RuntimeError("La cuenta de Google no proporcionó correo electrónico.")
    return {
        "email": email,
        "nombre": (info.get("name") or email.split("@")[0]).strip(),
    }


def construir_url_microsoft_auth(state: str) -> str:
    if not MS_CLIENT_ID:
        raise RuntimeError("Falta configurar MS_CLIENT_ID en el entorno.")
    params = {
        "client_id": MS_CLIENT_ID,
        "redirect_uri": MS_REDIRECT_URI,
        "response_type": "code",
        "response_mode": "query",
        "scope": "openid email profile User.Read",
        "state": state,
        "prompt": "select_account",
    }
    return (
        f"https://login.microsoftonline.com/{MS_TENANT_ID}/oauth2/v2.0/authorize?"
        + urllib.parse.urlencode(params)
    )


async def intercambiar_codigo_microsoft(code: str) -> dict:
    if not MS_CLIENT_ID or not MS_CLIENT_SECRET:
        raise RuntimeError("Faltan credenciales MS_CLIENT_ID / MS_CLIENT_SECRET.")
    async with httpx.AsyncClient(timeout=20) as client:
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
        token_resp.raise_for_status()
        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise RuntimeError("Microsoft no devolvió access_token.")

        graph_resp = await client.get(
            "https://graph.microsoft.com/v1.0/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        graph_resp.raise_for_status()
        info = graph_resp.json()

    email = (info.get("mail") or info.get("userPrincipalName") or "").strip().lower()
    if not email:
        raise RuntimeError("La cuenta de Microsoft no proporcionó correo electrónico.")
    return {
        "email": email,
        "nombre": (info.get("displayName") or email.split("@")[0]).strip(),
    }


def _sincronizar_master_admin_si_configurado(db: Session, email_norm: str, nombre: str) -> Optional[Usuario]:
    if not SUPER_ADMIN_EMAIL or email_norm != SUPER_ADMIN_EMAIL:
        return None
    usuario = db.query(Usuario).filter(Usuario.email == email_norm).first()
    if not usuario:
        usuario = Usuario(
            email=email_norm,
            nombre=(nombre or email_norm.split("@")[0]).strip(),
            rol="master_admin",
            empresa_id=None,
            is_active=True,
            token_version=1,
        )
        db.add(usuario)
        db.commit()
        db.refresh(usuario)
        return usuario

    cambios = False
    if usuario.rol not in ("master_admin", "super_admin"):
        usuario.rol = "master_admin"
        cambios = True
    if not usuario.is_active:
        usuario.is_active = True
        cambios = True
    if not getattr(usuario, "token_version", None):
        usuario.token_version = 1
        cambios = True
    if nombre and usuario.nombre != nombre.strip():
        usuario.nombre = nombre.strip()
        cambios = True
    if cambios:
        db.commit()
        db.refresh(usuario)
    return usuario


def _empresa_habilitada(empresa: Optional[Empresa], ahora: datetime) -> bool:
    if not empresa:
        return False
    if not empresa.estado_pago:
        return False
    if empresa.fecha_vencimiento is not None:
        fv = empresa.fecha_vencimiento
        if fv.tzinfo is None:
            fv = fv.replace(tzinfo=timezone.utc)
        if fv < ahora:
            return False
    return True


def evaluar_acceso_usuario(db: Session, email: str, nombre: str) -> tuple[bool, str, Optional[Usuario]]:
    email_norm = (email or "").strip().lower()
    if not email_norm:
        return False, "no_autorizado", None

    master_usr = _sincronizar_master_admin_si_configurado(db, email_norm, nombre)
    if master_usr:
        return True, "ok", master_usr

    usuario = db.query(Usuario).filter(Usuario.email == email_norm).first()
    if not usuario:
        return False, "no_autorizado", None

    if usuario.rol in ("master_admin", "super_admin"):
        if not usuario.is_active:
            return False, "suspendido", None
        return True, "ok", usuario

    if not usuario.is_active:
        return False, "suspendido", None

    ahora = _ahora_utc()
    empresa = db.query(Empresa).filter(Empresa.id == usuario.empresa_id).first() if usuario.empresa_id else None
    if not _empresa_habilitada(empresa, ahora):
        return False, "suspendido", None

    if nombre and usuario.nombre != nombre.strip():
        usuario.nombre = nombre.strip()
        db.commit()
        db.refresh(usuario)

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
        "ver": int(getattr(usuario, "token_version", 1) or 1),
        "iat": int(ahora.timestamp()),
        "exp": int((ahora + timedelta(hours=12)).timestamp()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decodificar_jwt(token: str) -> Optional[dict]:
    try:
        data = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if data.get("app") != APP_NAME:
            return None
        return data
    except Exception:
        return None


def obtener_usuario_actual_en_vivo(request, db: Session) -> Optional[dict]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    payload = decodificar_jwt(token)
    if not payload:
        return None

    uid = payload.get("sub")
    try:
        uid_int = int(uid) if uid is not None else None
    except (TypeError, ValueError):
        uid_int = None

    usuario = db.query(Usuario).filter(Usuario.id == uid_int).first() if uid_int is not None else None
    if not usuario or not usuario.is_active:
        return None

    token_ver = payload.get("ver")
    actual_ver = int(getattr(usuario, "token_version", 1) or 1)
    if token_ver is not None and int(token_ver) != actual_ver:
        return None

    if usuario.rol in ("master_admin", "super_admin"):
        return {
            "id": usuario.id,
            "email": usuario.email,
            "nombre": usuario.nombre,
            "rol": "master_admin",
            "empresa_id": usuario.empresa_id,
            "empresa_nombre": APP_NAME,
            "token_version": actual_ver,
        }

    ahora = _ahora_utc()
    empresa = db.query(Empresa).filter(Empresa.id == usuario.empresa_id).first() if usuario.empresa_id else None
    if not _empresa_habilitada(empresa, ahora):
        return None

    return {
        "id": usuario.id,
        "email": usuario.email,
        "nombre": usuario.nombre,
        "rol": usuario.rol,
        "empresa_id": empresa.id if empresa else None,
        "empresa_nombre": empresa.nombre_empresa if empresa else "",
        "token_version": actual_ver,
    }


def inicializar_seguridad() -> None:
    init_db()
