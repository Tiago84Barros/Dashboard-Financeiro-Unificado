"""API do app web. Escuta só em `127.0.0.1`; de fora, chega pelo túnel do dono.

Toda rota de `/api/` exige a sessão do login (`api/sessao.py`), menos
`/api/saude` e as rotas da própria sessão. Toda escrita mora em `/api/chat/` ou
`/api/configuracoes/` e exige também o token de `api/seguranca_escrita.py`.

Também serve a tela gerada em ``web/dist`` (``api/estaticos.py``): em produção,
uma porta só.

Rodar:  py -3.12 -m api.main   (ou scripts/dev_web.py, que sobe também o front)
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api import estaticos, seguranca_escrita, sessao
from api.comum import registrar_captura_de_erros, registrar_erros
from api.empresas_b3_criacao import adiantar_gate
from api.resposta_tela import GuardaRota, RespostaDaTela
from api.seguranca_escrita import HOST, PORT, hosts_permitidos
from api.telas import (
    casa_financiada,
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
    globo,
    imoveis_dividas,
    investimentos,
    portfolio_global,
)

__all__ = ["HOST", "PORT", "ROTEADORES", "app"]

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
    seguranca_escrita.router, chat.router, globo.router,
    imoveis_dividas.router,
    casa_financiada.router,
]

@asynccontextmanager
async def _ao_subir(_app: FastAPI):
    """Adianta, em segundo plano, o que deixaria lenta a primeira abertura."""
    adiantar_gate()
    yield


app = FastAPI(title="App4 web", lifespan=_ao_subir, docs_url=None, redoc_url=None, openapi_url=None,
              default_response_class=RespostaDaTela)
# Ordem importa: o último registrado é o mais externo.
registrar_captura_de_erros(app)
app.add_middleware(GuardaRota)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts_permitidos())
estaticos.registrar_cabecalhos(app)
registrar_erros(app)
# Sem CORS: a tela e a API têm a mesma origem (em desenvolvimento, o Vite
# repassa /api para cá). Navegador de outra origem não lê nem escreve.
app.include_router(sessao.router)
for _roteador in ROTEADORES:
    app.include_router(_roteador, dependencies=[Depends(sessao.exigir_sessao)])


@app.get("/api/saude")
def saude() -> dict:
    return {"ok": True}


# Por último: a rota coringa da tela fica atrás de todas as da API.
estaticos.montar_tela(app)


if __name__ == "__main__":
    import uvicorn

    # O túnel do dono fala com a 127.0.0.1 e diz, em X-Forwarded-Proto, que o
    # pedido veio por HTTPS; só ele (endereço local) é ouvido.
    uvicorn.run(app, host=HOST, port=PORT, proxy_headers=True, forwarded_allow_ips="127.0.0.1")
