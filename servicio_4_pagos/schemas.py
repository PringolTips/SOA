from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PagoCreate(BaseModel):
    paciente_id: int
    cita_id: int
    monto: float = Field(gt=0)
    tarjeta: str = Field(examples=["4242424242424242"])

    @field_validator("tarjeta")
    @classmethod
    def solo_digitos(cls, v: str) -> str:
        digitos = "".join(c for c in v if c.isdigit())
        if len(digitos) < 4:
            raise ValueError("La tarjeta debe tener al menos 4 dígitos")
        return digitos


class PagoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    paciente_id: int
    cita_id: int
    monto: float
    tarjeta_ultimos4: str
    estado: str
    motivo: Optional[str] = None
    creado_en: str
