"""Consumidor RabbitMQ de auditoría y facturación.

- ACK manual solo después de guardar en la base de datos.
- 3 intentos con espera exponencial (1 s, 2 s); si todos fallan => NACK sin requeue
  y RabbitMQ enruta el mensaje a auditoria.dlq mediante el Dead Letter Exchange.
- Si RabbitMQ no está disponible, reintenta la conexión cada 5 s sin tumbar la API.
"""
import json
import logging
import os
import time
from datetime import datetime

import pika

import models
from database import SessionLocal

log = logging.getLogger("auditoria")

RABBIT_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/%2F")
EXCHANGE = "citas.events"
DLX = "citas.dlx"
NOMBRE = "auditoria"
QUEUE = f"{NOMBRE}.queue"
DLQ = f"{NOMBRE}.dlq"
MAX_INTENTOS = 3

estado = {"conectado": False, "procesados": 0, "reintentos": 0, "enviados_a_dlq": 0}


def declarar_topologia(ch):
    ch.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
    ch.exchange_declare(exchange=DLX, exchange_type="direct", durable=True)
    ch.queue_declare(queue=DLQ, durable=True)
    ch.queue_bind(queue=DLQ, exchange=DLX, routing_key=DLQ)
    ch.queue_declare(
        queue=QUEUE,
        durable=True,
        arguments={"x-dead-letter-exchange": DLX, "x-dead-letter-routing-key": DLQ},
    )
    ch.queue_bind(queue=QUEUE, exchange=EXCHANGE, routing_key="reserva.*")


def procesar_mensaje(body: bytes):
    evento = json.loads(body)  # JSON inválido -> excepción
    r = evento["reserva"]
    db = SessionLocal()
    try:
        if db.query(models.Auditoria).filter_by(event_id=evento["event_id"]).first():
            log.info("Evento duplicado ignorado: %s", evento["event_id"])
            return
        db.add(models.Auditoria(
            event_id=evento["event_id"],
            tipo_evento=evento["tipo"],
            reserva_id=r["reserva_id"],
            paciente_id=r["paciente_id"],
            cita_id=r["cita_id"],
            monto=r["monto"],
            factura=f"FAC-{r['reserva_id'][:8].upper()}",
            payload=json.dumps(evento, ensure_ascii=False),
            creada_en=datetime.now().isoformat(timespec="seconds"),
        ))
        db.commit()
        log.info("Auditoría y factura registradas para la reserva %s", r["reserva_id"])
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _manejar(ch, method, body: bytes):
    for intento in range(1, MAX_INTENTOS + 1):
        try:
            procesar_mensaje(body)
            ch.basic_ack(method.delivery_tag)
            estado["procesados"] += 1
            return
        except Exception as exc:  # noqa: BLE001
            log.warning("Intento %s/%s fallido: %s", intento, MAX_INTENTOS, exc)
            if intento < MAX_INTENTOS:
                estado["reintentos"] += 1
                time.sleep(2 ** (intento - 1))
    log.error("Reintentos agotados: el mensaje se envía a %s", DLQ)
    ch.basic_nack(method.delivery_tag, requeue=False)
    estado["enviados_a_dlq"] += 1


def iniciar(stop_event):
    """Bucle del consumidor (se ejecuta en un hilo desde el lifespan de FastAPI)."""
    while not stop_event.is_set():
        try:
            conn = pika.BlockingConnection(pika.URLParameters(RABBIT_URL))
            ch = conn.channel()
            declarar_topologia(ch)
            ch.basic_qos(prefetch_count=1)
            estado["conectado"] = True
            log.info("Consumiendo la cola %s", QUEUE)
            for method, _props, body in ch.consume(QUEUE, inactivity_timeout=1):
                if stop_event.is_set():
                    break
                if method is None:
                    continue
                _manejar(ch, method, body)
            ch.cancel()
            conn.close()
        except Exception as exc:  # noqa: BLE001
            estado["conectado"] = False
            log.warning("RabbitMQ no disponible (%s). Reintentando en 5 s...", exc)
            stop_event.wait(5)
    estado["conectado"] = False
