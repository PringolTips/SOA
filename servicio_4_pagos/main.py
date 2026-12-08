from contextlib import asynccontextmanager
from datetime import datetime
from typing import List

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import models
import schemas
from database import Base, engine, get_db

LIMITE_MONTO = 10000.0


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Servicio 4 - Pagos (simulado)", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    return {"servicio": "pagos", "estado": "ok"}


@app.post("/pagos", response_model=schemas.PagoOut, status_code=201)
def crear_pago(data: schemas.PagoCreate, db: Session = Depends(get_db)):
    """Simulación: tarjeta terminada en 0000 => rechazo; monto > 10000 => rechazo."""
    ultimos4 = data.tarjeta[-4:]
    motivo = None
    if ultimos4 == "0000":
        motivo = "Tarjeta rechazada por el banco emisor (simulado)"
    elif data.monto > LIMITE_MONTO:
        motivo = "Monto excede el límite autorizado"

    pago = models.Pago(
        paciente_id=data.paciente_id,
        cita_id=data.cita_id,
        monto=data.monto,
        tarjeta_ultimos4=ultimos4,
        estado="RECHAZADO" if motivo else "APROBADO",
        motivo=motivo,
        creado_en=datetime.now().isoformat(timespec="seconds"),
    )
    db.add(pago)
    db.commit()
    db.refresh(pago)
    if motivo:
        raise HTTPException(402, detail=motivo)
    return pago


@app.get("/pagos", response_model=List[schemas.PagoOut])
def listar(db: Session = Depends(get_db)):
    return db.query(models.Pago).order_by(models.Pago.id.desc()).all()


@app.get("/pagos/{pago_id}", response_model=schemas.PagoOut)
def obtener(pago_id: int, db: Session = Depends(get_db)):
    pago = db.get(models.Pago, pago_id)
    if not pago:
        raise HTTPException(404, "Pago no encontrado")
    return pago


@app.patch("/pagos/{pago_id}/reembolsar", response_model=schemas.PagoOut)
def reembolsar(pago_id: int, db: Session = Depends(get_db)):
    """Compensación: reembolsa un pago aprobado."""
    pago = db.get(models.Pago, pago_id)
    if not pago:
        raise HTTPException(404, "Pago no encontrado")
    if pago.estado == "RECHAZADO":
        raise HTTPException(409, "Un pago rechazado no se puede reembolsar")
    pago.estado = "REEMBOLSADO"
    db.commit()
    db.refresh(pago)
    return pago
