from sqlalchemy import Column, Integer, String

from database import Base


class Notificacion(Base):
    __tablename__ = "notificaciones"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String, nullable=False, unique=True, index=True)  # idempotencia
    reserva_id = Column(String, nullable=False)
    destinatario = Column(String, nullable=False)
    mensaje = Column(String, nullable=False)
    estado = Column(String, nullable=False)
    creada_en = Column(String, nullable=False)
