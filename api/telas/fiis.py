"""Rotas da tela Seleção de FIIs (só leitura)."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from api import fiis_carteira_integrada as integrada
from api import fiis_carteira_payload as carteira
from api import fiis_retrospectiva as retrospectiva
from api.fiis_payload import montar_busca, montar_disponiveis
from api.progresso_portfolio import acompanhar, consultar
from api.relatorio_analista import montar as montar_relatorio
from api.tarefa_longa import executar
from core.fii_tela import TAMANHO_PAGINA_DISPONIVEIS

router = APIRouter(prefix="/api")


@router.get("/fiis/disponiveis")
def fiis_disponiveis(
    categoria: Annotated[str, Query(max_length=80)] = "",
    tipo: Annotated[str, Query(max_length=40)] = "",
    dy_min: Annotated[float, Query(ge=0.0, le=20.0)] = 0.0,
    pvp_max: Annotated[float, Query(ge=0.5, le=1.5)] = 1.3,
    limite: Annotated[int, Query(ge=1, le=10000)] = TAMANHO_PAGINA_DISPONIVEIS,
) -> dict:
    """Cabeçalho e aba FIIs Disponíveis; categoria/tipo vazios são "todos"."""
    return montar_disponiveis(categoria=categoria or None, tipo=tipo or None,
                              dy_min=dy_min, pvp_max=pvp_max, limite=limite)


@router.get("/fiis/busca")
def fiis_busca(ticker: Annotated[str, Query(max_length=16)] = "") -> dict:
    """Aba Busca de ativo; sem ticker válido, retorna apenas as opções de fundos."""
    return montar_busca(ticker or None)


@router.get("/fiis/relatorio/{ticker}")
def fiis_relatorio(ticker: Annotated[str, Path(max_length=16)]) -> dict:
    """🧭 Relatório do analista do FII: limite, leituras, tese, riscos e gatilhos."""
    try:
        return montar_relatorio("fii", ticker)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/fiis/carteira/liquidez")
def fiis_carteira_liquidez_spec() -> dict:
    """Textos, padrões e limites da Carteira por liquidez; não lê dado."""
    return carteira.montar_spec()


_Teto = Annotated[int, Query(ge=1, le=100)]


@router.get("/fiis/carteira/progresso/{chave}")
def progresso_carteira(chave: UUID) -> dict:
    return consultar(str(chave))


@router.get("/fiis/carteira/liquidez/montar")
def fiis_carteira_liquidez_montar(
    request: Request,
    n_alvo: Annotated[int, Query(ge=1, le=60)],
    liquidez_mi: Annotated[float, Query(ge=0.0, le=100.0)],
    historico: Annotated[int, Query(ge=0, le=240)],
    teto_fundo: _Teto, teto_administrador: _Teto, teto_tipo: _Teto,
    teto_segmento: _Teto, teto_inquilino: _Teto, teto_devedor: _Teto,
    acompanhamento: UUID | None = None,
) -> dict:
    """Monta a carteira com a vitrine de agora. Não grava: guarda a carteira
    mostrada para o botão de salvar (`POST /api/configuracoes/carteira-padrao/fii/salvar`)."""
    tetos = {"teto_fundo": teto_fundo, "teto_administrador": teto_administrador,
             "teto_tipo": teto_tipo, "teto_segmento": teto_segmento,
             "teto_inquilino": teto_inquilino, "teto_devedor": teto_devedor}

    def criar() -> dict:
        with acompanhar(acompanhamento, "liquidez", "Carregando os dados dos FIIs") as progresso:
            resultado = carteira.montar_liquidez(n_alvo=n_alvo, liquidez_mi=liquidez_mi,
                                                 historico=historico, tetos=tetos)
            if resultado.get("gravacao"):
                progresso.concluir()
            return resultado

    try:
        return executar(request, acompanhamento, criar)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/fiis/carteira/estudo/montar")
def fiis_carteira_estudo_montar(request: Request, acompanhamento: UUID | None = None) -> dict:
    """Monta a lista do estudo (10 fundos) com a vitrine de agora. Não grava."""

    def criar() -> dict:
        with acompanhar(acompanhamento, "estudo", "Carregando os dados dos FIIs") as progresso:
            resultado = carteira.montar_estudo()
            if resultado.get("gravacao"):
                progresso.concluir()
            return resultado

    return executar(request, acompanhamento, criar)


@router.get("/fiis/carteira/liquidez/aporte")
def fiis_carteira_liquidez_aporte(
    tickers: Annotated[str, Query(max_length=900)],
    pesos: Annotated[str, Query(max_length=1500)],
    valor: Annotated[float, Query(ge=0.0, le=1e12)] = 0.0,
) -> dict:
    """Sugestão de aporte sobre a lista-alvo da última montagem. Só lê."""
    try:
        alvo = carteira.ler_alvo(tickers, pesos)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return carteira.montar_aporte(alvo, valor)


@router.get("/fiis/carteira/integrada")
def fiis_carteira_integrada_spec() -> dict:
    """Controles da Seleção integrada: faixas, padrões e o cenário observado."""
    return integrada.montar_spec_integrada()


class CriteriosIntegrada(BaseModel):
    """Critérios da Seleção integrada, nas faixas da tela. Usados pela montagem
    e pelo chat da carteira (``api/telas/chat.py``): uma só cópia das faixas."""
    model_config = ConfigDict(extra="forbid")

    n_ativos: Annotated[int, Field(ge=8, le=20)] = 14
    max_fii_pct: Annotated[int, Field(ge=5, le=25)] = 10
    liquidez_mi: Annotated[float, Field(ge=0.0, le=20.0)] = 1.0
    historico: Annotated[int, Field(ge=0, le=60)] = 24
    dy_pct: Annotated[float, Field(ge=0.0, le=20.0)] = 8.0
    drawdown_pct: Annotated[int, Field(ge=10, le=60)] = 35
    correlacao: Annotated[float, Field(ge=0.0, le=0.30)] = 0.12
    pvp_abaixo_1: bool = False
    regioes: bool = False
    imoveis: bool = False
    multicategoria: bool = False
    incerteza_pct: Annotated[int, Field(ge=20, le=50)] = 35
    selic: Annotated[float | None, Field(ge=0.0, le=30.0)] = None
    ipca: Annotated[float | None, Field(ge=-2.0, le=20.0)] = None
    delta_selic: Annotated[float | None, Field(ge=-15.0, le=15.0)] = None
    vacancia_pct: Annotated[float, Field(ge=0.0, le=20.0)] = 8.0
    credito_pct: Annotated[float, Field(ge=0.0, le=10.0)] = 3.0
    macro_mode: Annotated[str, Field(max_length=20)] = "moderate"


def preferencias_integrada(criterios: CriteriosIntegrada) -> dict:
    """As ``preferences`` da tela. Selic, IPCA e Δ Selic ausentes valem o
    padrão observado, como na tela; fora da faixa da tela é 422."""
    observado = integrada.cenario_observado()
    padroes = {c["chave"]: c["padrao"] for c in integrada.campos_macro(observado)}
    valores = criterios.model_dump()
    for chave in ("selic", "ipca", "delta_selic"):
        if valores[chave] is None:
            valores[chave] = padroes[chave]
    try:
        return integrada.preferencias(**valores, observado=observado)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


class MontagemIntegrada(CriteriosIntegrada):
    acompanhamento: UUID | None = None


@router.get("/fiis/carteira/integrada/montar")
def fiis_carteira_integrada_montar(
    request: Request,
    criterios: Annotated[MontagemIntegrada, Query()],
) -> dict:
    """Monta a Seleção integrada com a vitrine de agora. Não grava: guarda a
    carteira mostrada para o botão de salvar (`POST /api/configuracoes/carteira-padrao/fii/salvar`)."""
    def criar() -> dict:
        with acompanhar(criterios.acompanhamento, "integrada",
                        "Carregando o cenário econômico") as progresso:
            filtros = CriteriosIntegrada(**criterios.model_dump(exclude={"acompanhamento"}))
            resultado = integrada.montar_integrada(preferencias_integrada(filtros))
            if resultado.get("gravacao"):
                progresso.concluir()
            return resultado

    return executar(request, criterios.acompanhamento, criar)


@router.get("/fiis/retrospectiva")
def fiis_retrospectiva() -> dict:
    """Aba Retrospectiva: a validação point-in-time da metodologia."""
    return retrospectiva.montar_validacao()


@router.get("/fiis/retrospectiva/selecao")
def fiis_retrospectiva_selecao(
    tickers: Annotated[str, Query(max_length=900)],
    pesos: Annotated[str, Query(max_length=1500)],
) -> dict:
    """Retrospectiva buy-and-hold da seleção da última montagem. Só lê."""
    try:
        selecao = retrospectiva.ler_selecao(tickers, pesos)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return retrospectiva.montar_retrospectiva(selecao)
