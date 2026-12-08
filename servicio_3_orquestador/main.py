import asyncio
import json
import logging
import os
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import rabbitmq_publisher as mq
from schemas import ReservaRequest, ReservaResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("orquestador")

URL_CATALOGO = os.getenv("URL_CATALOGO", "http://localhost:8001")
URL_USUARIOS = os.getenv("URL_USUARIOS", "http://localhost:8002")
URL_PAGOS = os.getenv("URL_PAGOS", "http://localhost:8004")

app = FastAPI(title="Servicio 3 - Orquestador de Reservas", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


async def _llamar(client: httpx.AsyncClient, metodo: str, url: str, servicio: str, **kw):
    try:
        return await client.request(metodo, url, **kw)
    except httpx.RequestError:
        raise HTTPException(503, f"El servicio '{servicio}' no está disponible")


async def _compensar(client: httpx.AsyncClient, cita_id: int, pago_id: int | None):
    """Rollback distribuido (best effort): reembolsa el pago y libera la cita."""
    if pago_id:
        try:
            await client.patch(f"{URL_PAGOS}/pagos/{pago_id}/reembolsar")
            log.info("Compensación: pago %s reembolsado", pago_id)
        except httpx.RequestError:
            log.error("Compensación fallida: no se pudo reembolsar el pago %s", pago_id)
    try:
        await client.patch(f"{URL_CATALOGO}/citas/{cita_id}/liberar")
        log.info("Compensación: cita %s liberada (DISPONIBLE)", cita_id)
    except httpx.RequestError:
        log.error("Compensación fallida: no se pudo liberar la cita %s", cita_id)


@app.get("/health")
def health():
    return {"servicio": "orquestador", "estado": "ok"}


@app.post("/reservas", response_model=ReservaResponse, status_code=201)
async def crear_reserva(req: ReservaRequest):
    reserva_id = str(uuid.uuid4())
    async with httpx.AsyncClient(timeout=5.0) as client:
        # 1) Validar paciente (:8002)
        r = await _llamar(client, "GET", f"{URL_USUARIOS}/pacientes/{req.paciente_id}", "usuarios")
        if r.status_code == 404:
            raise HTTPException(404, "El paciente no existe")
        if r.status_code != 200:
            raise HTTPException(502, "Error consultando pacientes")
        paciente = r.json()
        if not paciente["activo"]:
            raise HTTPException(409, "El paciente está inactivo")

        # 2) Bloquear la cita (:8001)
        r = await _llamar(client, "PATCH", f"{URL_CATALOGO}/citas/{req.cita_id}/bloquear", "catalogo")
        if r.status_code == 404:
            raise HTTPException(404, "La cita no existe")
        if r.status_code == 409:
            raise HTTPException(409, "La cita ya no está disponible")
        if r.status_code != 200:
            raise HTTPException(502, "Error bloqueando la cita")
        cita = r.json()

        pago_id = None
        try:
            # 3) Cobrar (:8004)
            r = await _llamar(client, "POST", f"{URL_PAGOS}/pagos", "pagos", json={
                "paciente_id": req.paciente_id,
                "cita_id": req.cita_id,
                "monto": cita["precio"],
                "tarjeta": req.tarjeta,
            })
            if r.status_code == 402:
                raise HTTPException(402, {"mensaje": "Pago rechazado", "motivo": r.json().get("detail")})
            if r.status_code != 201:
                raise HTTPException(502, "Error procesando el pago")
            pago = r.json()
            pago_id = pago["id"]

            # 4) Confirmar la cita (:8001)
            r = await _llamar(client, "PATCH", f"{URL_CATALOGO}/citas/{req.cita_id}/confirmar", "catalogo")
            if r.status_code != 200:
                raise HTTPException(502, "No se pudo confirmar la cita")
        except HTTPException as exc:
            log.warning("Fallo en la reserva %s (%s). Ejecutando rollback...", reserva_id, exc.detail)
            await _compensar(client, req.cita_id, pago_id)
            detalle = exc.detail if isinstance(exc.detail, dict) else {"mensaje": exc.detail}
            detalle["compensacion"] = "Cita liberada (DISPONIBLE)" + ("; pago reembolsado" if pago_id else "")
            raise HTTPException(exc.status_code, detail=detalle)

    # 5) Publicar evento asíncrono (no bloquea ni invalida la reserva si RabbitMQ falla)
    evento = {
        "event_id": str(uuid.uuid4()),
        "tipo": "reserva.confirmada",
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reserva": {
            "reserva_id": reserva_id,
            "paciente_id": paciente["id"],
            "paciente_nombre": paciente["nombre"],
            "paciente_email": paciente["email"],
            "cita_id": cita["id"],
            "medico": cita["medico"],
            "fecha_hora": cita["fecha_hora"],
            "monto": cita["precio"],
            "pago_id": pago_id,
        },
    }
    publicado = await asyncio.to_thread(mq.publicar, "reserva.confirmada", json.dumps(evento).encode())

    return ReservaResponse(
        reserva_id=reserva_id, estado="CONFIRMADA", paciente_id=paciente["id"],
        cita_id=cita["id"], pago_id=pago_id, monto=cita["precio"], evento_publicado=publicado,
    )


@app.post("/eventos/prueba-fallo", status_code=202)
async def publicar_evento_invalido():
    """Escenario DLQ: publica un mensaje con JSON inválido para que los consumidores lo rechacen."""
    publicado = await asyncio.to_thread(mq.publicar, "reserva.confirmada", b"{esto-no-es-json")
    if not publicado:
        raise HTTPException(503, "RabbitMQ no disponible")
    return {"mensaje": "Evento inválido publicado; revisa las colas *.dlq tras los reintentos"}
