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
    event,
    inspect,
    text,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

raw_db_url = (os.getenv("DATABASE_URL") or "sqlite:///./comptech-arquitecto-interactivo.db").strip()
if raw_db_url.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + raw_db_url[len("postgres://") :]
else:
    DATABASE_URL = raw_db_url

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Empresa(Base):
    __tablename__ = "empresas"

    id = Column(Integer, primary_key=True, index=True)
    nombre_empresa = Column(String(160), nullable=False, index=True)
    dominio_corporativo = Column(String(120), nullable=True, index=True)
    estado_pago = Column(Boolean, default=True, nullable=False)
    max_usuarios = Column(Integer, default=3, nullable=False)
    max_informes = Column(Integer, default=60, nullable=False)
    fecha_vencimiento = Column(DateTime(timezone=True), nullable=True)
    creada_en = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    usuarios = relationship(
        "Usuario",
        back_populates="empresa",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    consultas = relationship(
        "ConsultaGuardada",
        back_populates="empresa",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    suscripciones = relationship(
        "SuscripcionPago",
        back_populates="empresa",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(180), unique=True, nullable=False, index=True)
    nombre = Column(String(160), nullable=False)
    rol = Column(String(32), default="tenant_user", nullable=False)
    empresa_id = Column(Integer, ForeignKey("empresas.id", ondelete="CASCADE"), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    creado_en = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    empresa = relationship("Empresa", back_populates="usuarios")


class ConsultaGuardada(Base):
    __tablename__ = "consultas_guardadas"

    id = Column(Integer, primary_key=True, index=True)
    empresa_id = Column(Integer, ForeignKey("empresas.id", ondelete="CASCADE"), nullable=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, index=True)
    usuario_email = Column(String(180), nullable=False, index=True)

    cliente_nombre = Column(String(180), nullable=False, index=True)
    pais_moneda = Column(String(100), default="USD", nullable=False)
    modulo_principal = Column(String(180), nullable=False)
    horizonte_meses = Column(Integer, default=12, nullable=False)
    titulo_propuesta = Column(String(255), nullable=False)
    tco_total_usd = Column(String(40), default="0.00", nullable=False)
    tco_blindado_total_usd = Column(String(40), default="0.00", nullable=False)

    solicitud_json = Column(Text, nullable=False)
    propuesta_json = Column(Text, nullable=False)
    creada_en = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    empresa = relationship("Empresa", back_populates="consultas")


class SuscripcionPago(Base):
    __tablename__ = "suscripciones_pago"

    id = Column(Integer, primary_key=True, index=True)
    empresa_id = Column(Integer, ForeignKey("empresas.id", ondelete="CASCADE"), nullable=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True, index=True)
    usuario_email = Column(String(180), nullable=False, index=True)
    proveedor = Column(String(40), default="paypal", nullable=False)
    subscription_id = Column(String(160), nullable=False, index=True)
    plan_id = Column(String(160), nullable=False)
    estado = Column(String(40), default="pendiente_verificacion", nullable=False)
    creada_en = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    empresa = relationship("Empresa", back_populates="suscripciones")


def _asegurar_columnas_compatibles() -> None:
    inspector = inspect(engine)
    migraciones = [
        ("empresas", "max_informes", "INTEGER NOT NULL DEFAULT 60"),
        ("consultas_guardadas", "usuario_id", "INTEGER"),
        ("suscripciones_pago", "usuario_id", "INTEGER"),
    ]
    with engine.begin() as conn:
        for tabla, col, ddl in migraciones:
            if not inspector.has_table(tabla):
                continue
            cols_existentes = {c["name"] for c in inspector.get_columns(tabla)}
            if col not in cols_existentes:
                conn.execute(text(f"ALTER TABLE {tabla} ADD COLUMN {col} {ddl}"))


def init_db():
    Base.metadata.create_all(bind=engine)
    _asegurar_columnas_compatibles()
    db = SessionLocal()
    try:
        super_email = (os.getenv("SUPER_ADMIN_EMAIL") or "").strip().lower()
        if super_email:
            existente = db.query(Usuario).filter(Usuario.email == super_email).first()
            if not existente:
                db.add(
                    Usuario(
                        email=super_email,
                        nombre="Master Admin comptech-arquitecto-interactivo",
                        rol="master_admin",
                        empresa_id=None,
                        is_active=True,
                    )
                )
                db.commit()
            elif existente.rol not in ("master_admin", "super_admin") or not existente.is_active:
                existente.rol = "master_admin"
                existente.is_active = True
                db.commit()
    finally:
        db.close()
