"""Publicación de eventos en RabbitMQ.

Topología (la declaran el orquestador y los consumidores; es idempotente):
  Exchange  citas.events (topic)  --reserva.*-->  notificaciones.queue  (DLQ: notificaciones.dlq)
                                  --reserva.*-->  auditoria.queue       (DLQ: auditoria.dlq)
  Dead Letter Exchange citas.dlx (direct) -> notificaciones.dlq / auditoria.dlq
"""
import logging
import os

import pika

log = logging.getLogger("orquestador.mq")

RABBIT_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/%2F")
EXCHANGE = "citas.events"
DLX = "citas.dlx"
CONSUMIDORES = ("notificaciones", "auditoria")


def declarar_topologia(ch):
    ch.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
    ch.exchange_declare(exchange=DLX, exchange_type="direct", durable=True)
    for nombre in CONSUMIDORES:
        ch.queue_declare(queue=f"{nombre}.dlq", durable=True)
        ch.queue_bind(queue=f"{nombre}.dlq", exchange=DLX, routing_key=f"{nombre}.dlq")
        ch.queue_declare(
            queue=f"{nombre}.queue",
            durable=True,
            arguments={
                "x-dead-letter-exchange": DLX,
                "x-dead-letter-routing-key": f"{nombre}.dlq",
            },
        )
        ch.queue_bind(queue=f"{nombre}.queue", exchange=EXCHANGE, routing_key="reserva.*")


def publicar(routing_key: str, cuerpo: bytes) -> bool:
    """Publica un mensaje persistente. Devuelve False si RabbitMQ no está disponible."""
    try:
        params = pika.URLParameters(RABBIT_URL)
        params.socket_timeout = 3
        conn = pika.BlockingConnection(params)
        try:
            ch = conn.channel()
            declarar_topologia(ch)  # las colas existen aunque los consumidores estén apagados
            ch.confirm_delivery()
            ch.basic_publish(
                exchange=EXCHANGE,
                routing_key=routing_key,
                body=cuerpo,
                properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"),
                mandatory=True,
            )
            return True
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001
        log.error("No se pudo publicar en RabbitMQ: %s", exc)
        return False
