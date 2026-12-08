from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class PacienteCreate(BaseModel):
    nombre: str = Field(min_length=2)
    email: str = Field(pattern=EMAIL_RE)
    telefono: Optional[str] = None


class PacienteUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, min_length=2)
    email: Optional[str] = Field(default=None, pattern=EMAIL_RE)
    telefono: Optional[str] = None
    activo: Optional[bool] = None


class PacienteOut(PacienteCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    activo: bool
