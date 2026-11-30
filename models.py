import os
from datetime import datetime
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Boolean,
    create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./comptech-arquitecto-interactivo.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Empresa(Base):
    __tablename__ = "empresas"

    id = Column(Integer, primary_key=True, index=True)
    nombre_empresa = Column(String(160), nullable=False, index=True)
    dominio_corporativo = Column(String(120), nullable=True, index=True)
    estado_pago = Column(Boolean, default=True, nullable=False)
    max_usuarios = Column(Integer, default=5, nullable=False)
    fecha_vencimiento = Column(DateTime, nullable=True)
    creada_en = Column(DateTime, default=datetime.utcnow, nullable=False)

    usuarios = relationship(
        "Usuario",
        back_populates="empresa",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(180), unique=True, nullable=False, index=True)
    nombre = Column(String(160), nullable=False)
    rol = Column(String(32), default="consultor", nullable=False)  # super_admin | admin_cliente | consultor
    empresa_id = Column(Integer, ForeignKey("empresas.id", ondelete="CASCADE"), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    creado_en = Column(DateTime, default=datetime.utcnow, nullable=False)

    empresa = relationship("Empresa", back_populates="usuarios")


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        super_email = (os.getenv("SUPER_ADMIN_EMAIL") or "").strip().lower()
        if super_email:
            existente = db.query(Usuario).filter(Usuario.email == super_email).first()
            if not existente:
                db.add(
                    Usuario(
                        email=super_email,
                        nombre="Super Admin comptech-arquitecto-interactivo",
                        rol="super_admin",
                        empresa_id=None,
                        is_active=True,
                    )
                )
                db.commit()
            elif existente.rol != "super_admin" or not existente.is_active:
                existente.rol = "super_admin"
                existente.is_active = True
                db.commit()
    finally:
        db.close()
