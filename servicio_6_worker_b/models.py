from sqlalchemy import Column, Float, Integer, String, Text

from database import Base


class Auditoria(Base):
    __tablename__ = "auditoria"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String, nullable=False, unique=True, index=True)  # idempotencia
    tipo_evento = Column(String, nullable=False)
    reserva_id = Column(String, nullable=False)
    paciente_id = Column(Integer, nullable=False)
    cita_id = Column(Integer, nullable=False)
    monto = Column(Float, nullable=False)
    factura = Column(String, nullable=False)
    payload = Column(Text, nullable=False)
    creada_en = Column(String, nullable=False)
