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


app = FastAPI(title="Servicio 5 - Worker A (Notificaciones)", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _dict(n: models.Notificacion) -> dict:
    return {c.name: getattr(n, c.name) for c in n.__table__.columns}


@app.get("/health")
def health():
    return {"servicio": "worker_a_notificaciones", "estado": "ok", "rabbitmq": consumer.estado["conectado"]}


@app.get("/estado")
def estado():
    return consumer.estado


@app.get("/notificaciones")
def listar(db: Session = Depends(get_db)):
    return [_dict(n) for n in db.query(models.Notificacion).order_by(models.Notificacion.id.desc()).all()]


@app.get("/notificaciones/{notificacion_id}")
def obtener(notificacion_id: int, db: Session = Depends(get_db)):
    n = db.get(models.Notificacion, notificacion_id)
    if not n:
        raise HTTPException(404, "Notificación no encontrada")
    return _dict(n)
