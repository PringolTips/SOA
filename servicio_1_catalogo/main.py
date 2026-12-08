from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import models
import schemas
from database import Base, SessionLocal, engine, get_db

SEED = [
    ("Dra. Elena Ruiz", "Cardiología", "2026-12-10 09:00", 800.0),
    ("Dr. Marco Salas", "Pediatría", "2026-12-10 10:00", 600.0),
    ("Dra. Lucía Vega", "Dermatología", "2026-12-11 11:30", 750.0),
    ("Dr. Iván Prado", "Medicina General", "2026-12-11 16:00", 450.0),
    ("Dra. Elena Ruiz", "Cardiología", "2026-12-12 09:30", 800.0),
]


def sembrar(db: Session, forzar: bool = False):
    if forzar:
        db.query(models.Cita).delete()
        db.commit()
    if db.query(models.Cita).count() == 0:
        db.add_all(
            models.Cita(medico=m, especialidad=e, fecha_hora=f, precio=p, estado="DISPONIBLE")
            for m, e, f, p in SEED
        )
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        sembrar(db)
    finally:
        db.close()
    yield


app = FastAPI(title="Servicio 1 - Catálogo de Citas", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _transicion(db: Session, cita_id: int, desde: list, hacia: str) -> models.Cita:
    """Cambio de estado atómico (UPDATE condicional) para evitar doble reserva."""
    cita = db.get(models.Cita, cita_id)
    if not cita:
        raise HTTPException(404, "Cita no encontrada")
    filas = (
        db.query(models.Cita)
        .filter(models.Cita.id == cita_id, models.Cita.estado.in_(desde))
        .update({"estado": hacia}, synchronize_session=False)
    )
    db.commit()
    db.refresh(cita)
    if filas == 0:
        raise HTTPException(409, f"La cita está {cita.estado}; no puede pasar a {hacia}")
    return cita


@app.get("/health")
def health():
    return {"servicio": "catalogo", "estado": "ok"}


@app.get("/citas", response_model=List[schemas.CitaOut])
def listar(estado: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(models.Cita)
    if estado:
        q = q.filter(models.Cita.estado == estado.upper())
    return q.order_by(models.Cita.fecha_hora).all()


@app.get("/citas/{cita_id}", response_model=schemas.CitaOut)
def obtener(cita_id: int, db: Session = Depends(get_db)):
    cita = db.get(models.Cita, cita_id)
    if not cita:
        raise HTTPException(404, "Cita no encontrada")
    return cita


@app.post("/citas", response_model=schemas.CitaOut, status_code=201)
def crear(data: schemas.CitaCreate, db: Session = Depends(get_db)):
    cita = models.Cita(**data.model_dump(), estado="DISPONIBLE")
    db.add(cita)
    db.commit()
    db.refresh(cita)
    return cita


@app.patch("/citas/{cita_id}", response_model=schemas.CitaOut)
def actualizar(cita_id: int, data: schemas.CitaUpdate, db: Session = Depends(get_db)):
    cita = db.get(models.Cita, cita_id)
    if not cita:
        raise HTTPException(404, "Cita no encontrada")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(cita, k, v)
    db.commit()
    db.refresh(cita)
    return cita


@app.delete("/citas/{cita_id}", status_code=204)
def eliminar(cita_id: int, db: Session = Depends(get_db)):
    cita = db.get(models.Cita, cita_id)
    if not cita:
        raise HTTPException(404, "Cita no encontrada")
    if cita.estado != "DISPONIBLE":
        raise HTTPException(409, "Solo se pueden eliminar citas DISPONIBLES")
    db.delete(cita)
    db.commit()


# ---- Endpoints usados por el Orquestador (transacción distribuida) ----
@app.patch("/citas/{cita_id}/bloquear", response_model=schemas.CitaOut)
def bloquear(cita_id: int, db: Session = Depends(get_db)):
    return _transicion(db, cita_id, ["DISPONIBLE"], "BLOQUEADA")


@app.patch("/citas/{cita_id}/confirmar", response_model=schemas.CitaOut)
def confirmar(cita_id: int, db: Session = Depends(get_db)):
    return _transicion(db, cita_id, ["BLOQUEADA"], "CONFIRMADA")


@app.patch("/citas/{cita_id}/liberar", response_model=schemas.CitaOut)
def liberar(cita_id: int, db: Session = Depends(get_db)):
    """Compensación: devuelve la cita a DISPONIBLE."""
    return _transicion(db, cita_id, ["BLOQUEADA", "CONFIRMADA", "DISPONIBLE"], "DISPONIBLE")


@app.post("/seed/reiniciar", response_model=List[schemas.CitaOut])
def reiniciar(db: Session = Depends(get_db)):
    sembrar(db, forzar=True)
    return db.query(models.Cita).order_by(models.Cita.fecha_hora).all()
