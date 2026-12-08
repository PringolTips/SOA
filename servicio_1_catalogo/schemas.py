from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class CitaCreate(BaseModel):
    medico: str = Field(min_length=2)
    especialidad: str = Field(min_length=2)
    fecha_hora: str = Field(examples=["2026-12-20 10:00"])
    precio: float = Field(gt=0)


class CitaUpdate(BaseModel):
    medico: Optional[str] = None
    especialidad: Optional[str] = None
    fecha_hora: Optional[str] = None
    precio: Optional[float] = Field(default=None, gt=0)


class CitaOut(CitaCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    estado: str
