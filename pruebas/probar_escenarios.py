"""Prueba rápida del flujo feliz y del rollback. Requiere los servicios 1-4 levantados.
Uso:  python pruebas/probar_escenarios.py
"""
import httpx

ORQ, CAT = "http://localhost:8003", "http://localhost:8001"

httpx.post(f"{CAT}/seed/reiniciar")

r = httpx.post(f"{ORQ}/reservas", json={"paciente_id": 1, "cita_id": 1, "tarjeta": "4242424242424242"})
print("E1 flujo feliz      ->", r.status_code, r.json())
assert r.status_code == 201

r = httpx.post(f"{ORQ}/reservas", json={"paciente_id": 1, "cita_id": 2, "tarjeta": "4000000000000000"})
estado = httpx.get(f"{CAT}/citas/2").json()["estado"]
print("E2 pago rechazado   ->", r.status_code, r.json())
print("E2 estado de cita 2 ->", estado)
assert r.status_code == 402 and estado == "DISPONIBLE"
print("OK: flujo feliz y rollback verificados")
