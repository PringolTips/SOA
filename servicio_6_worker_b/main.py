import logging
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import consumer
import models
from database import Base, engine, get_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    stop = threading.Event()
    hilo = threading.Thread(target=consumer.iniciar, args=(stop,), name="consumidor", daemon=True)
    hilo.start()
    yield
    stop.set()
    hilo.join(timeout=5)


app = FastAPI(title="Servicio 6 - Worker B (Auditoría y Facturación)", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _dict(a: models.Auditoria) -> dict:
    return {c.name: getattr(a, c.name) for c in a.__table__.columns if c.name != "payload"}


@app.get("/health")
def health():
    return {"servicio": "worker_b_auditoria", "estado": "ok", "rabbitmq": consumer.estado["conectado"]}


@app.get("/estado")
def estado():
    return consumer.estado


@app.get("/auditoria")
def listar(db: Session = Depends(get_db)):
    return [_dict(a) for a in db.query(models.Auditoria).order_by(models.Auditoria.id.desc()).all()]


@app.get("/auditoria/{registro_id}")
def obtener(registro_id: int, db: Session = Depends(get_db)):
    a = db.get(models.Auditoria, registro_id)
    if not a:
        raise HTTPException(404, "Registro no encontrado")
    return {**_dict(a), "payload": a.payload}
