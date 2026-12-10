# Sistema de Reserva de Citas Médicas (Opción X: Reservas con pago y eventos)

## 1. Datos del alumno
Vega Angeles Christopher - 22140787 
Moya Arreola Cristian    - 22140757

## 2. Descripción y Arquitectura del Sistema
Una clínica permite a sus pacientes **reservar citas médicas con pago en línea**. Para reservar hay que
validar al paciente, bloquear la cita para que nadie más la tome, cobrar y confirmar. Si el cobro falla,
la cita vuelve a `DISPONIBLE` (transacción compensatoria). Al confirmar, se publica un evento en RabbitMQ
que envían a notificaciones y a auditoría/facturación de forma desacoplada.

```mermaid
flowchart LR
    CLI["Cliente / Frontend"] -->|"POST /reservas"| ORQ["Orquestador :8003"]
    ORQ -->|"GET /pacientes/id"| USR["Pacientes :8002<br/>servicio_2.db"]
    ORQ -->|"PATCH /citas/id/bloquear | confirmar | liberar"| CAT["Catálogo :8001<br/>servicio_1.db"]
    ORQ -->|"POST /pagos | PATCH /pagos/id/reembolsar"| PAG["Pagos :8004<br/>servicio_4.db"]
    ORQ ==>|"publica reserva.confirmada"| EX{{"Exchange citas.events<br/>(topic)"}}
    EX ==>|"reserva.*"| QA["notificaciones.queue"]
    EX ==>|"reserva.*"| QB["auditoria.queue"]
    QA ==> WA["Worker A :8005<br/>servicio_5.db"]
    QB ==> WB["Worker B :8006<br/>servicio_6.db"]
    QA -.->|"NACK tras 3 intentos"| DLX{{"Exchange citas.dlx<br/>(direct)"}}
    QB -.->|"NACK tras 3 intentos"| DLX
    DLX -.->|"notificaciones.dlq"| DA["notificaciones.dlq"]
    DLX -.->|"auditoria.dlq"| DB["auditoria.dlq"]
```

## 3. Catálogo de Microservicios y Puertos
| Puerto | Servicio | BD SQLite | Endpoints principales | Rol RabbitMQ |
|---|---|---|---|---|
| 8001 | Catálogo de citas | `servicio_1.db` | `GET /citas`, `GET /citas/{id}`, `POST /citas`, `PATCH /citas/{id}`, `DELETE /citas/{id}`, `PATCH /citas/{id}/bloquear\|confirmar\|liberar`, `POST /seed/reiniciar` | N/A |
| 8002 | Pacientes | `servicio_2.db` | `GET /pacientes`, `GET /pacientes/{id}`, `POST /pacientes`, `PATCH /pacientes/{id}`, `DELETE /pacientes/{id}` (baja lógica) | N/A |
| 8003 | Orquestador | — (sin BD) | `POST /reservas`, `POST /eventos/prueba-fallo` | Productor |
| 8004 | Pagos | `servicio_4.db` | `POST /pagos`, `GET /pagos`, `GET /pagos/{id}`, `PATCH /pagos/{id}/reembolsar` | N/A |
| 8005 | Worker A (Notificaciones) | `servicio_5.db` | `GET /notificaciones`, `GET /notificaciones/{id}`, `GET /estado` | Consumidor `notificaciones.queue` |
| 8006 | Worker B (Auditoría/Facturación) | `servicio_6.db` | `GET /auditoria`, `GET /auditoria/{id}`, `GET /estado` | Consumidor `auditoria.queue` |

Todos exponen además `GET /health`.

## 4. Requisitos Previos e Instalación
1. Python 3.10 o superior.
   ```bash
   python -m venv venv
   # Windows:      venv\Scripts\activate
   # Linux / Mac:  source venv/bin/activate
   ```
2. Dependencias: `pip install -r requirements.txt`
3. RabbitMQ (Docker):
   ```bash
   docker run -d --name rabbitmq -p 5672:5672 -p 15672:15672 rabbitmq:3-management
   ```
   Panel: http://localhost:15672 (usuario `guest`, contraseña `guest`).

## 5. Instrucciones de Ejecución
Abre **6 terminales** (con el `venv` activo), una por servicio:
```bash
cd servicio_1_catalogo       && uvicorn main:app --port 8001 --reload
cd servicio_2_usuarios       && uvicorn main:app --port 8002 --reload
cd servicio_3_orquestador    && uvicorn main:app --port 8003 --reload
cd servicio_4_pagos          && uvicorn main:app --port 8004 --reload
cd servicio_5_worker_a       && uvicorn main:app --port 8005 --reload
cd servicio_6_worker_b       && uvicorn main:app --port 8006 --reload
```
También puedes usar VS Code: *Run and Debug → «Todos los servicios»* (`.vscode/launch.json`).

**Datos semilla:** se cargan solos al primer arranque (5 citas y 3 pacientes). Para restaurar las citas:
`POST http://localhost:8001/seed/reiniciar`. Swagger del orquestador: http://localhost:8003/docs

Reglas de simulación: tarjeta que termina en `0000` → pago rechazado. Paciente 3 (`fallo@correo.com`) →
error simulado en el Worker A.

## 6. Guía de Pruebas y Escenarios de Validación
(Colección importable en `pruebas/coleccion_prueba.json`; también `python pruebas/probar_escenarios.py`.)

**1. Flujo feliz** — `POST http://localhost:8003/reservas`
```json
{ "paciente_id": 1, "cita_id": 1, "tarjeta": "4242424242424242" }
```
Esperado: `201` con `estado: CONFIRMADA`, `evento_publicado: true`. `GET :8001/citas/1` → `CONFIRMADA`;
`GET :8005/notificaciones` y `GET :8006/auditoria` muestran el registro.

**2. Rollback distribuido** — `POST http://localhost:8003/reservas`
```json
{ "paciente_id": 1, "cita_id": 2, "tarjeta": "4000000000000000" }
```
Esperado: `402` con `compensacion: "Cita liberada (DISPONIBLE)"`. Luego `GET http://localhost:8001/citas/2`
→ `"estado": "DISPONIBLE"`; `GET :8004/pagos` muestra el pago `RECHAZADO`.

**3. Desacoplamiento asíncrono**
1. Detén el Worker A (`Ctrl+C` en su terminal).
2. `POST :8003/reservas` con `{ "paciente_id": 2, "cita_id": 3, "tarjeta": "4242424242424242" }` → `201` inmediato.
3. En RabbitMQ (*Queues*) `notificaciones.queue` tiene 1 mensaje en *Ready*.
4. Reinicia el Worker A: consume el mensaje; `GET :8005/notificaciones` lo muestra y la cola vuelve a 0.

**4. Tolerancia a fallos / DLQ** (cualquiera de las dos vías)
* `POST http://localhost:8003/eventos/prueba-fallo` (JSON inválido; falla en ambos workers), o
* reservar con el paciente 3: `{ "paciente_id": 3, "cita_id": 4, "tarjeta": "4242424242424242" }`
  (falla solo en el Worker A).

Esperado: en el log del worker se ven 3 intentos fallidos, luego *«el mensaje se envía a ...dlq»*; el servicio
sigue vivo (`GET :8005/estado` → `enviados_a_dlq` aumenta) y la cola `*.dlq` muestra 1 mensaje en RabbitMQ.

## 7. Evidencias de Funcionamiento
Guarda las capturas en `/docs`:
* `docs/swagger_orquestador.png` — http://localhost:8003/docs
* `docs/rabbitmq_dlq.png` — colas y exchanges con al menos 1 mensaje en una `*_dlq`
* `docs/rollback.png` — respuesta 402 + `GET :8001/citas/2` en `DISPONIBLE`
