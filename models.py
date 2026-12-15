import os
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    inspect,
    text,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

DATABASE_URL = (os.getenv("DATABASE_URL") or "sqlite:///./comptech-arquitecto-interactivo.db").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Empresa(Base):
    __tablename__ = "empresas"

    id = Column(Integer, primary_key=True, index=True)
    nombre_empresa = Column(String(160), nullable=False)
    dominio_corporativo = Column(String(120), nullable=True)
    estado_pago = Column(Boolean, default=True, nullable=False)
    max_usuarios = Column(Integer, default=3, nullable=False)
    max_informes = Column(Integer, default=60, nullable=False)
    fecha_vencimiento = Column(DateTime(timezone=True), nullable=True)
    creada_en = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    usuarios = relationship("Usuario", back_populates="empresa", cascade="all, delete-orphan")


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(180), unique=True, index=True, nullable=False)
    nombre = Column(String(160), nullable=False)
    rol = Column(String(40), default="tenant_user", nullable=False)
    empresa_id = Column(Integer, ForeignKey("empresas.id", ondelete="CASCADE"), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    token_version = Column(Integer, default=1, nullable=False)
    creado_en = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    empresa = relationship("Empresa", back_populates="usuarios")


class ConsultaGuardada(Base):
    __tablename__ = "consultas_guardadas"

    id = Column(Integer, primary_key=True, index=True)
    empresa_id = Column(Integer, ForeignKey("empresas.id", ondelete="CASCADE"), nullable=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, index=True)
    usuario_email = Column(String(180), nullable=False)
    cliente_nombre = Column(String(180), nullable=False, index=True)
    pais_moneda = Column(String(100), default="USD", nullable=False)
    modulo_principal = Column(String(180), default="", nullable=False)
    horizonte_meses = Column(Integer, default=12, nullable=False)
    titulo_propuesta = Column(String(255), nullable=False)
    tco_total_usd = Column(String(40), default="0.00", nullable=False)
    tco_blindado_total_usd = Column(String(40), default="0.00", nullable=False)
    solicitud_json = Column(Text, default="{}", nullable=False)
    propuesta_json = Column(Text, default="{}", nullable=False)
    creada_en = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


class SuscripcionPago(Base):
    __tablename__ = "suscripciones_pago"

    id = Column(Integer, primary_key=True, index=True)
    empresa_id = Column(Integer, ForeignKey("empresas.id", ondelete="CASCADE"), nullable=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, index=True)
    usuario_email = Column(String(180), nullable=False)
    nombre_empresa = Column(String(160), nullable=True)
    admin_nombre = Column(String(160), nullable=True)
    pais_moneda = Column(String(100), nullable=True)
    referencia_pago = Column(String(200), nullable=True)
    proveedor = Column(String(40), default="paypal", nullable=False)
    subscription_id = Column(String(160), nullable=False, index=True)
    plan_id = Column(String(160), nullable=False)
    estado = Column(String(40), default="pendiente_verificacion", nullable=False)
    creada_en = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


class BitacoraSoporte(Base):
    __tablename__ = "bitacora_soporte"

    id = Column(Integer, primary_key=True, index=True)
    empresa_id = Column(Integer, ForeignKey("empresas.id", ondelete="CASCADE"), nullable=True, index=True)
    usuario_objetivo_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_email = Column(String(180), nullable=False, index=True)
    actor_rol = Column(String(40), nullable=False)
    accion = Column(String(80), nullable=False, index=True)
    detalle = Column(Text, default="", nullable=False)
    creada_en = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


class PerfilCalibracionTenant(Base):
    __tablename__ = "perfiles_calibracion_tenant"

    id = Column(Integer, primary_key=True, index=True)
    empresa_id = Column(Integer, ForeignKey("empresas.id", ondelete="CASCADE"), nullable=False, index=True)
    modulo_principal = Column(String(180), default="General", nullable=False, index=True)
    margen_sugerido_pct = Column(Integer, default=15, nullable=False)
    margen_activo_pct = Column(Integer, default=15, nullable=False)
    factor_aprendido = Column(String(20), default="1.0000", nullable=False)
    muestras_calibracion = Column(Integer, default=0, nullable=False)
    actualizado_en = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


def _asegurar_columnas_compatibles() -> None:
    inspector = inspect(engine)
    tablas = set(inspector.get_table_names())

    with engine.begin() as conn:
        if "empresas" in tablas:
            cols_emp = {c["name"] for c in inspector.get_columns("empresas")}
            if "max_informes" not in cols_emp:
                conn.execute(text("ALTER TABLE empresas ADD COLUMN max_informes INTEGER NOT NULL DEFAULT 60"))
        if "usuarios" in tablas:
            cols_usr = {c["name"] for c in inspector.get_columns("usuarios")}
            if "token_version" not in cols_usr:
                conn.execute(text("ALTER TABLE usuarios ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1"))
        if "suscripciones_pago" in tablas:
            cols_pag = {c["name"] for c in inspector.get_columns("suscripciones_pago")}
            if "nombre_empresa" not in cols_pag:
                conn.execute(text("ALTER TABLE suscripciones_pago ADD COLUMN nombre_empresa VARCHAR(160)"))
            if "admin_nombre" not in cols_pag:
                conn.execute(text("ALTER TABLE suscripciones_pago ADD COLUMN admin_nombre VARCHAR(160)"))
            if "pais_moneda" not in cols_pag:
                conn.execute(text("ALTER TABLE suscripciones_pago ADD COLUMN pais_moneda VARCHAR(100)"))
            if "referencia_pago" not in cols_pag:
                conn.execute(text("ALTER TABLE suscripciones_pago ADD COLUMN referencia_pago VARCHAR(200)"))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _asegurar_columnas_compatibles()
