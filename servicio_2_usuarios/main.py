from contextlib import asynccontextmanager
from typing import List

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import models
import schemas
from database import Base, SessionLocal, engine, get_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(models.Paciente).count() == 0:
            db.add_all([
                models.Paciente(nombre="Ana Torres", email="ana@correo.com", telefono="555-0101"),
                models.Paciente(nombre="Luis Mendoza", email="luis@correo.com", telefono="555-0102"),
                # El email con "fallo" provoca un error simulado en el Worker A (escenario DLQ)
                models.Paciente(nombre="Paciente Falla", email="fallo@correo.com", telefono="555-0103"),
            ])
            db.commit()
    finally:
        db.close()
    yield


app = FastAPI(title="Servicio 2 - Pacientes", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    return {"servicio": "usuarios", "estado": "ok"}


@app.get("/pacientes", response_model=List[schemas.PacienteOut])
def listar(db: Session = Depends(get_db)):
    return db.query(models.Paciente).order_by(models.Paciente.id).all()


@app.get("/pacientes/{paciente_id}", response_model=schemas.PacienteOut)
def obtener(paciente_id: int, db: Session = Depends(get_db)):
    p = db.get(models.Paciente, paciente_id)
    if not p:
        raise HTTPException(404, "Paciente no encontrado")
    return p


@app.post("/pacientes", response_model=schemas.PacienteOut, status_code=201)
def crear(data: schemas.PacienteCreate, db: Session = Depends(get_db)):
    if db.query(models.Paciente).filter_by(email=data.email).first():
        raise HTTPException(409, "Ya existe un paciente con ese email")
    p = models.Paciente(**data.model_dump(), activo=True)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@app.patch("/pacientes/{paciente_id}", response_model=schemas.PacienteOut)
def actualizar(paciente_id: int, data: schemas.PacienteUpdate, db: Session = Depends(get_db)):
    p = db.get(models.Paciente, paciente_id)
    if not p:
        raise HTTPException(404, "Paciente no encontrado")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    db.refresh(p)
    return p


@app.delete("/pacientes/{paciente_id}", response_model=schemas.PacienteOut)
def desactivar(paciente_id: int, db: Session = Depends(get_db)):
    """Baja lógica: el paciente queda inactivo y no podrá reservar."""
    p = db.get(models.Paciente, paciente_id)
    if not p:
        raise HTTPException(404, "Paciente no encontrado")
    p.activo = False
    db.commit()
    db.refresh(p)
    return p
