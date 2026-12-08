from sqlalchemy import Column, Float, Integer, String

from database import Base


class Cita(Base):
    __tablename__ = "citas"

    id = Column(Integer, primary_key=True, index=True)
    medico = Column(String, nullable=False)
    especialidad = Column(String, nullable=False)
    fecha_hora = Column(String, nullable=False)
    precio = Column(Float, nullable=False)
    # DISPONIBLE -> BLOQUEADA -> CONFIRMADA
    estado = Column(String, nullable=False, default="DISPONIBLE")
