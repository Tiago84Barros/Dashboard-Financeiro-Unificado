"""API local do piloto web. Só leitura, só `127.0.0.1`.

Rodar:  py -3.12 -m api.main
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.dashboard_payload import DashboardIndisponivel, montar_dashboard

HOST = "127.0.0.1"
PORT = 8000
ORIGENS_LOCAIS = ["http://127.0.0.1:5173", "http://localhost:5173"]
# Contra DNS rebinding: site de fora que aponte o próprio nome para 127.0.0.1
# manda `Host` diferente de localhost e leva 400.
HOSTS_PERMITIDOS = ["127.0.0.1", "localhost"]

app = FastAPI(title="Piloto web — Dashboard Geral", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS_PERMITIDOS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGENS_LOCAIS,
    allow_methods=["GET"],
    allow_headers=[],
)


@app.get("/api/saude")
def saude() -> dict:
    return {"ok": True}


@app.get("/api/dashboard")
def dashboard() -> dict:
    try:
        return montar_dashboard()
    except DashboardIndisponivel as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT)
