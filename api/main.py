"""API local do app web. Só `127.0.0.1`.

Toda escrita mora em `/api/chat/` ou `/api/configuracoes/` e exige o token de
partida de `api/seguranca_escrita.py`; o resto só lê.

Rodar:  py -3.12 -m api.main   (ou scripts/dev_web.py, que sobe também o front)
"""
from __future__ import annotations

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api import seguranca_escrita
from api.comum import registrar_captura_de_erros, registrar_erros
from api.seguranca_escrita import HOST, HOSTS_PERMITIDOS, ORIGENS_LOCAIS, PORT
from api.telas import (
    chat,
    configuracoes,
    configuracoes_acoes,
    configuracoes_alocacao,
    configuracoes_carteira_padrao,
    configuracoes_editores,
    configuracoes_estrategia,
    configuracoes_geral,
    configuracoes_importacao,
    configuracoes_restricoes,
    configuracoes_seguranca,
    controle_cnpj,
    controle_cnpj_gravacao,
    controle_financeiro,
    controle_financeiro_cartao,
    controle_financeiro_extrato,
    controle_financeiro_ipca,
    controle_financeiro_lancamento,
    dashboard_geral,
    empresas_americanas,
    empresas_b3,
    fiis,
    investimentos,
    portfolio_global,
)

__all__ = ["HOST", "HOSTS_PERMITIDOS", "ORIGENS_LOCAIS", "PORT", "ROTEADORES", "app"]

# Uma entrada por tela migrada. Tela nova = roteador novo em api/telas/ + linha aqui.
ROTEADORES: list[APIRouter] = [
    dashboard_geral.router, controle_cnpj.router, controle_financeiro.router, investimentos.router,
    portfolio_global.router, empresas_americanas.router, empresas_b3.router, fiis.router,
    configuracoes.router, configuracoes_geral.router, configuracoes_seguranca.router,
    configuracoes_acoes.router, configuracoes_importacao.router,
    configuracoes_estrategia.router, configuracoes_editores.router,
    configuracoes_alocacao.router, configuracoes_carteira_padrao.router,
    controle_financeiro_lancamento.router, controle_financeiro_extrato.router,
    controle_financeiro_ipca.router,
    controle_cnpj_gravacao.router,
    controle_financeiro_cartao.router,
    configuracoes_restricoes.router,
    seguranca_escrita.router, chat.router,
]

app = FastAPI(title="App4 web", docs_url=None, redoc_url=None, openapi_url=None)
# Ordem importa: o último registrado é o mais externo. Captura de erro por dentro do CORS.
registrar_captura_de_erros(app)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS_PERMITIDOS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGENS_LOCAIS,
    # POST só existe em /api/chat/ e /api/configuracoes/ e exige o cabeçalho
    # do token, que o CORS libera apenas para as origens locais (preflight).
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", seguranca_escrita.CABECALHO],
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
