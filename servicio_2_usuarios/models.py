from sqlalchemy import Boolean, Column, Integer, String

from database import Base


class Paciente(Base):
    __tablename__ = "pacientes"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False)
    email = Column(String, nullable=False, unique=True, index=True)
    telefono = Column(String, nullable=True)
    activo = Column(Boolean, nullable=False, default=True)
