"""API local do app web. Só leitura, só `127.0.0.1`.

Rodar:  py -3.12 -m api.main   (ou scripts/dev_web.py, que sobe também o front)
"""
from __future__ import annotations

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.comum import registrar_captura_de_erros, registrar_erros
from api.telas import (
    controle_cnpj,
    controle_financeiro,
    dashboard_geral,
    empresas_americanas,
    empresas_b3,
    fiis,
    investimentos,
    portfolio_global,
)

HOST = "127.0.0.1"
PORT = 8000
ORIGENS_LOCAIS = ["http://127.0.0.1:5173", "http://localhost:5173"]
# Contra DNS rebinding: site de fora que aponte o próprio nome para 127.0.0.1
# manda `Host` diferente de localhost e leva 400.
HOSTS_PERMITIDOS = ["127.0.0.1", "localhost"]

# Uma entrada por tela migrada. Tela nova = roteador novo em api/telas/ + linha aqui.
ROTEADORES: list[APIRouter] = [
    dashboard_geral.router, controle_cnpj.router, controle_financeiro.router, investimentos.router,
    portfolio_global.router, empresas_americanas.router, empresas_b3.router, fiis.router,
]

app = FastAPI(title="App4 web", docs_url=None, redoc_url=None, openapi_url=None)
# Ordem importa: o último registrado é o mais externo. Captura de erro por dentro do CORS.
registrar_captura_de_erros(app)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS_PERMITIDOS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGENS_LOCAIS,
    allow_methods=["GET"],
    allow_headers=[],
)
registrar_erros(app)
for _roteador in ROTEADORES:
    app.include_router(_roteador)


@app.get("/api/saude")
def saude() -> dict:
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT)
