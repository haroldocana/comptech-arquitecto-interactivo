import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

load_dotenv()

APP_NAME = os.getenv("APP_NAME", "comptech-arquitecto-interactivo")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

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
from models import Empresa, SessionLocal, Usuario, init_db

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"

app = FastAPI(title=APP_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    init_db()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def render_template(filename: str, context: dict | None = None) -> HTMLResponse:
    path = TEMPLATES_DIR / filename
    html = path.read_text(encoding="utf-8")
    merged = {"APP_NAME": APP_NAME}
    if context:
        merged.update(context)
    for k, v in merged.items():
        html = html.replace(f"{{{{{k}}}}}", str(v))
    return HTMLResponse(content=html)


# Middleware: valida en cada petición protegida que el usuario y empresa.estado_pago estén activos
@app.middleware("http")
async def realtime_tenant_guard(request: Request, call_next):
    rutas_publicas = ("/login", "/auth/", "/static", "/favicon.ico", "/health")
    ruta = request.url.path

    if ruta == "/" or not any(ruta.startswith(p) for p in rutas_publicas):
        db = SessionLocal()
        try:
            usuario_vivo = obtener_usuario_actual_en_vivo(request, db)
            if not usuario_vivo:
                token = request.cookies.get(SESSION_COOKIE_NAME)
                if token:
                    if ruta.startswith("/api/"):
                        return JSONResponse(
                            status_code=403,
                            content={"detail": "Servicio suspendido por falta de pago o usuario deshabilitado"},
                        )
                    return render_template(
                        "login.html",
                        {
                            "MENSAJE_BLOQUEO": "Servicio suspendido por falta de pago o usuario deshabilitado",
                            "TIPO_BLOQUEO": "suspendido",
                        },
                    )
                if ruta.startswith("/api/"):
                    return JSONResponse(status_code=401, content={"detail": "Sesión no iniciada"})
                return RedirectResponse(url="/login", status_code=302)

            request.state.usuario = usuario_vivo
        finally:
            db.close()

    response = await call_next(request)
    return response


def requerir_usuario(request: Request, db: Session = Depends(get_db)) -> dict:
    usuario = getattr(request.state, "usuario", None) or obtener_usuario_actual_en_vivo(request, db)
    if not usuario:
        raise HTTPException(
            status_code=403,
            detail="Servicio suspendido por falta de pago o usuario deshabilitado",
        )
    return usuario


def requerir_super_admin(usuario: dict = Depends(requerir_usuario)) -> dict:
    if usuario["rol"] != "super_admin":
        raise HTTPException(status_code=403, detail="Acceso restringido a Super-Admin.")
    return usuario


def requerir_admin_cliente(usuario: dict = Depends(requerir_usuario)) -> dict:
    if usuario["rol"] not in ("admin_cliente", "super_admin"):
        raise HTTPException(status_code=403, detail="Acceso restringido a Admin Cliente.")
    if usuario["rol"] == "admin_cliente" and not usuario.get("empresa_id"):
        raise HTTPException(status_code=403, detail="El usuario no tiene una empresa asignada.")
    return usuario


# ==========================================
# ESQUEMAS PYDANTIC
# ==========================================

class EmpresaCrearIn(BaseModel):
    nombre_empresa: str = Field(..., min_length=2, max_length=160)
    dominio_corporativo: Optional[str] = Field(default=None, max_length=120)
    max_usuarios: int = Field(default=5, ge=1, le=5000)
    fecha_vencimiento: Optional[str] = None
    admin_email: EmailStr
    admin_nombre: Optional[str] = None


class EmpresaActualizarIn(BaseModel):
    nombre_empresa: Optional[str] = Field(default=None, min_length=2, max_length=160)
    dominio_corporativo: Optional[str] = Field(default=None, max_length=120)
    estado_pago: Optional[bool] = None
    max_usuarios: Optional[int] = Field(default=None, ge=1, le=5000)
    fecha_vencimiento: Optional[str] = None


class UsuarioClienteCrearIn(BaseModel):
    email: EmailStr
    nombre: str = Field(..., min_length=2, max_length=160)
    rol: str = Field(default="consultor")  # consultor | admin_cliente


class UsuarioClienteActualizarIn(BaseModel):
    is_active: Optional[bool] = None
    rol: Optional[str] = None
    nombre: Optional[str] = None


def parsear_fecha(fecha_str: Optional[str]) -> Optional[datetime]:
    if not fecha_str:
        return None
    limpia = fecha_str.strip()
    if not limpia:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(limpia, fmt)
        except ValueError:
            continue
    return datetime.fromisoformat(limpia)


# ==========================================
# RUTAS DE AUTENTICACIÓN SSO (GOOGLE / MICROSOFT)
# ==========================================

@app.get("/health")
async def health():
    return {"status": "ok", "app": APP_NAME}


@app.get("/login", response_class=HTMLResponse)
async def vista_login():
    return render_template("login.html", {"MENSAJE_BLOQUEO": "", "TIPO_BLOQUEO": ""})


@app.get("/auth/google/login")
async def google_login():
    state = crear_state_firmado("google")
    url = construir_url_google_auth(state)
    resp = RedirectResponse(url=url, status_code=302)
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
    if error or not code:
        return render_template(
            "login.html",
            {
                "MENSAJE_BLOQUEO": "Tu correo no está autorizado. Solicita acceso al administrador de tu empresa",
                "TIPO_BLOQUEO": "no_autorizado",
            },
        )

    cookie_state = request.cookies.get(STATE_COOKIE_NAME)
    if not state or cookie_state != state:
        return render_template(
            "login.html",
            {
                "MENSAJE_BLOQUEO": "Tu correo no está autorizado. Solicita acceso al administrador de tu empresa",
                "TIPO_BLOQUEO": "no_autorizado",
            },
        )
    verificar_state_firmado(state)

    perfil = await intercambiar_codigo_google(code)
    permitido, motivo, usuario = evaluar_acceso_usuario(db, perfil["email"], perfil["nombre"])

    if not permitido or not usuario:
        if motivo == "suspendido":
            mensaje = "Servicio suspendido por falta de pago o usuario deshabilitado"
        else:
            mensaje = "Tu correo no está autorizado. Solicita acceso al administrador de tu empresa"
        resp = render_template("login.html", {"MENSAJE_BLOQUEO": mensaje, "TIPO_BLOQUEO": motivo})
        resp.delete_cookie(SESSION_COOKIE_NAME)
        return resp

    jwt_token = emitir_jwt(usuario)
    destino = "/super-admin" if usuario.rol == "super_admin" else "/dashboard"
    resp = RedirectResponse(url=destino, status_code=302)
    resp.delete_cookie(STATE_COOKIE_NAME)
    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=jwt_token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=43200,
    )
    return resp


@app.get("/auth/microsoft/login")
async def microsoft_login():
    state = crear_state_firmado("microsoft")
    url = construir_url_microsoft_auth(state)
    resp = RedirectResponse(url=url, status_code=302)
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
    cookie_state = request.cookies.get(STATE_COOKIE_NAME)
    if not code or not state or cookie_state != state:
        return render_template(
            "login.html",
            {
                "MENSAJE_BLOQUEO": "Tu correo no está autorizado. Solicita acceso al administrador de tu empresa",
                "TIPO_BLOQUEO": "no_autorizado",
            },
        )
    verificar_state_firmado(state)
    perfil = await intercambiar_codigo_microsoft(code)
    permitido, motivo, usuario = evaluar_acceso_usuario(db, perfil["email"], perfil["nombre"])
    if not permitido or not usuario:
        mensaje = (
            "Servicio suspendido por falta de pago o usuario deshabilitado"
            if motivo == "suspendido"
            else "Tu correo no está autorizado. Solicita acceso al administrador de tu empresa"
        )
        return render_template("login.html", {"MENSAJE_BLOQUEO": mensaje, "TIPO_BLOQUEO": motivo})

    jwt_token = emitir_jwt(usuario)
    destino = "/super-admin" if usuario.rol == "super_admin" else "/dashboard"
    resp = RedirectResponse(url=destino, status_code=302)
    resp.delete_cookie(STATE_COOKIE_NAME)
    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=jwt_token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=43200,
    )
    return resp


@app.post("/auth/logout")
@app.get("/auth/logout")
async def logout():
    resp = RedirectResponse(url="/login", status_code=302)
    resp.delete_cookie(SESSION_COOKIE_NAME)
    return resp


# ==========================================
# VISTAS HTML PROTEGIDAS
# ==========================================

@app.get("/", response_class=HTMLResponse)
async def ruta_raiz(usuario: dict = Depends(requerir_usuario)):
    if usuario["rol"] == "super_admin":
        return RedirectResponse(url="/super-admin", status_code=302)
    return RedirectResponse(url="/dashboard", status_code=302)


@app.get("/super-admin", response_class=HTMLResponse)
async def vista_super_admin(usuario: dict = Depends(requerir_super_admin)):
    return render_template("super_admin.html")


@app.get("/admin-cliente", response_class=HTMLResponse)
async def vista_admin_cliente(usuario: dict = Depends(requerir_admin_cliente)):
    return render_template("admin_cliente.html")


@app.get("/dashboard", response_class=HTMLResponse)
async def vista_dashboard(usuario: dict = Depends(requerir_usuario)):
    return render_template("dashboard.html")


@app.get("/api/me")
async def api_me(usuario: dict = Depends(requerir_usuario)):
    return usuario


# ==========================================
# API PANEL 1: SUPER-ADMIN (TENANTS / EMPRESAS)
# ==========================================

@app.get("/api/super-admin/empresas")
async def listar_empresas(
    _admin: dict = Depends(requerir_super_admin),
    db: Session = Depends(get_db),
):
    empresas = db.query(Empresa).order_by(Empresa.id.desc()).all()
    resultado = []
    for emp in empresas:
        activos = db.query(Usuario).filter(Usuario.empresa_id == emp.id, Usuario.is_active == True).count()
        total_u = db.query(Usuario).filter(Usuario.empresa_id == emp.id).count()
        admins = [
            u.email
            for u in db.query(Usuario)
            .filter(Usuario.empresa_id == emp.id, Usuario.rol == "admin_cliente")
            .all()
        ]
        resultado.append(
            {
                "id": emp.id,
                "nombre_empresa": emp.nombre_empresa,
                "dominio_corporativo": emp.dominio_corporativo,
                "estado_pago": emp.estado_pago,
                "max_usuarios": emp.max_usuarios,
                "usuarios_activos": activos,
                "usuarios_totales": total_u,
                "admins": admins,
                "fecha_vencimiento": emp.fecha_vencimiento.strftime("%Y-%m-%d") if emp.fecha_vencimiento else None,
            }
        )
    return resultado


@app.post("/api/super-admin/empresas", status_code=201)
async def crear_empresa(
    payload: EmpresaCrearIn,
    _admin: dict = Depends(requerir_super_admin),
    db: Session = Depends(get_db),
):
    admin_email = payload.admin_email.strip().lower()
    existente_u = db.query(Usuario).filter(Usuario.email == admin_email).first()
    if existente_u:
        raise HTTPException(status_code=400, detail="El correo del primer admin_cliente ya está registrado.")

    dominio = (payload.dominio_corporativo or "").strip().lower() or None
    empresa = Empresa(
        nombre_empresa=payload.nombre_empresa.strip(),
        dominio_corporativo=dominio,
        estado_pago=True,
        max_usuarios=payload.max_usuarios,
        fecha_vencimiento=parsear_fecha(payload.fecha_vencimiento),
    )
    db.add(empresa)
    db.flush()

    primer_admin = Usuario(
        email=admin_email,
        nombre=(payload.admin_nombre or admin_email.split("@")[0]).strip(),
        rol="admin_cliente",
        empresa_id=empresa.id,
        is_active=True,
    )
    db.add(primer_admin)
    db.commit()
    db.refresh(empresa)

    return {
        "id": empresa.id,
        "nombre_empresa": empresa.nombre_empresa,
        "admin_email": primer_admin.email,
        "max_usuarios": empresa.max_usuarios,
        "estado_pago": empresa.estado_pago,
    }


@app.patch("/api/super-admin/empresas/{empresa_id}")
async def actualizar_empresa(
    empresa_id: int,
    payload: EmpresaActualizarIn,
    _admin: dict = Depends(requerir_super_admin),
    db: Session = Depends(get_db),
):
    empresa = db.query(Empresa).filter(Empresa.id == empresa_id).first()
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada.")

    if payload.nombre_empresa is not None:
        empresa.nombre_empresa = payload.nombre_empresa.strip()
    if payload.dominio_corporativo is not None:
        empresa.dominio_corporativo = payload.dominio_corporativo.strip().lower() or None
    if payload.estado_pago is not None:
        empresa.estado_pago = payload.estado_pago
    if payload.max_usuarios is not None:
        if payload.max_usuarios < 1:
            raise HTTPException(status_code=400, detail="max_usuarios debe ser al menos 1.")
        empresa.max_usuarios = payload.max_usuarios
    if payload.fecha_vencimiento is not None:
        empresa.fecha_vencimiento = parsear_fecha(payload.fecha_vencimiento)

    db.commit()
    db.refresh(empresa)
    return {
        "id": empresa.id,
        "nombre_empresa": empresa.nombre_empresa,
        "dominio_corporativo": empresa.dominio_corporativo,
        "estado_pago": empresa.estado_pago,
        "max_usuarios": empresa.max_usuarios,
        "fecha_vencimiento": empresa.fecha_vencimiento.strftime("%Y-%m-%d") if empresa.fecha_vencimiento else None,
    }


@app.delete("/api/super-admin/empresas/{empresa_id}")
async def eliminar_empresa(
    empresa_id: int,
    _admin: dict = Depends(requerir_super_admin),
    db: Session = Depends(get_db),
):
    empresa = db.query(Empresa).filter(Empresa.id == empresa_id).first()
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada.")
    db.delete(empresa)
    db.commit()
    return {"eliminada": True, "id": empresa_id}


# ==========================================
# API PANEL 2: ADMIN CLIENTE (USUARIOS DEL TENANT)
# ==========================================

def resolver_empresa_objetivo(usuario: dict, db: Session, empresa_id_query: Optional[int] = None) -> Empresa:
    if usuario["rol"] == "super_admin":
        target_id = empresa_id_query or usuario.get("empresa_id")
        if not target_id:
            primera = db.query(Empresa).first()
            if not primera:
                raise HTTPException(status_code=404, detail="No hay empresas creadas aún.")
            return primera
        emp = db.query(Empresa).filter(Empresa.id == target_id).first()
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
    usuarios = (
        db.query(Usuario)
        .filter(Usuario.empresa_id == empresa.id)
        .order_by(Usuario.id.asc())
        .all()
    )
    activos = sum(1 for u in usuarios if u.is_active)
    return {
        "empresa": {
            "id": empresa.id,
            "nombre_empresa": empresa.nombre_empresa,
            "estado_pago": empresa.estado_pago,
            "max_usuarios": empresa.max_usuarios,
            "licencias_usadas": activos,
            "cupos_disponibles": max(0, empresa.max_usuarios - activos),
        },
        "usuarios": [
            {
                "id": u.id,
                "email": u.email,
                "nombre": u.nombre,
                "rol": u.rol,
                "is_active": u.is_active,
            }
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
    if not empresa.estado_pago:
        raise HTTPException(status_code=403, detail="Servicio suspendido por falta de pago.")

    if payload.rol not in ("consultor", "admin_cliente"):
        raise HTTPException(status_code=400, detail="Rol inválido. Use consultor o admin_cliente.")

    email_limpio = payload.email.strip().lower()
    if db.query(Usuario).filter(Usuario.email == email_limpio).first():
        raise HTTPException(status_code=400, detail="Ese correo ya está registrado en el sistema.")

    activos = db.query(Usuario).filter(Usuario.empresa_id == empresa.id, Usuario.is_active == True).count()
    if activos >= empresa.max_usuarios:
        raise HTTPException(
            status_code=400,
            detail=f"Se alcanzó el límite de licencias ({activos} de {empresa.max_usuarios} usadas).",
        )

    nuevo = Usuario(
        email=email_limpio,
        nombre=payload.nombre.strip(),
        rol=payload.rol,
        empresa_id=empresa.id,
        is_active=True,
    )
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)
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
    if not objetivo or objetivo.rol == "super_admin":
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")

    if usuario["rol"] != "super_admin" and objetivo.empresa_id != usuario["empresa_id"]:
        raise HTTPException(status_code=403, detail="No puedes modificar usuarios de otra empresa.")

    empresa = db.query(Empresa).filter(Empresa.id == objetivo.empresa_id).first()
    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada.")

    if payload.is_active is True and not objetivo.is_active:
        activos = db.query(Usuario).filter(Usuario.empresa_id == empresa.id, Usuario.is_active == True).count()
        if activos >= empresa.max_usuarios:
            raise HTTPException(
                status_code=400,
                detail=f"No hay cupos disponibles ({activos} de {empresa.max_usuarios} licencias usadas).",
            )

    if payload.is_active is not None:
        objetivo.is_active = payload.is_active
    if payload.rol is not None and payload.rol in ("consultor", "admin_cliente"):
        objetivo.rol = payload.rol
    if payload.nombre is not None:
        objetivo.nombre = payload.nombre.strip()

    db.commit()
    db.refresh(objetivo)
    return {
        "id": objetivo.id,
        "email": objetivo.email,
        "nombre": objetivo.nombre,
        "rol": objetivo.rol,
        "is_active": objetivo.is_active,
    }


@app.delete("/api/admin-cliente/usuarios/{user_id}")
async def eliminar_usuario_cliente(
    user_id: int,
    usuario: dict = Depends(requerir_admin_cliente),
    db: Session = Depends(get_db),
):
    objetivo = db.query(Usuario).filter(Usuario.id == user_id).first()
    if not objetivo or objetivo.rol == "super_admin":
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")

    if usuario["rol"] != "super_admin" and objetivo.empresa_id != usuario["empresa_id"]:
        raise HTTPException(status_code=403, detail="No puedes eliminar usuarios de otra empresa.")

    db.delete(objetivo)
    db.commit()
    return {"eliminado": True, "id": user_id}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
