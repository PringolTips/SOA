from sqlalchemy import Column, Float, Integer, String

from database import Base


class Pago(Base):
    __tablename__ = "pagos"

    id = Column(Integer, primary_key=True, index=True)
    paciente_id = Column(Integer, nullable=False)
    cita_id = Column(Integer, nullable=False)
    monto = Column(Float, nullable=False)
    tarjeta_ultimos4 = Column(String, nullable=False)
    estado = Column(String, nullable=False)  # APROBADO | RECHAZADO | REEMBOLSADO
    motivo = Column(String, nullable=True)
    creado_en = Column(String, nullable=False)
