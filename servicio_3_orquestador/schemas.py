from pydantic import BaseModel, Field, field_validator


class ReservaRequest(BaseModel):
    paciente_id: int
    cita_id: int
    tarjeta: str = Field(examples=["4242424242424242"])

    @field_validator("tarjeta")
    @classmethod
    def solo_digitos(cls, v: str) -> str:
        digitos = "".join(c for c in v if c.isdigit())
        if len(digitos) < 4:
            raise ValueError("La tarjeta debe tener al menos 4 dígitos")
        return digitos


class ReservaResponse(BaseModel):
    reserva_id: str
    estado: str
    paciente_id: int
    cita_id: int
    pago_id: int
    monto: float
    evento_publicado: bool
