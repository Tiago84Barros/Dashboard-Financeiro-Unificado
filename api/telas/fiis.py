"""Rotas da tela Seleção de FIIs (só leitura)."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from api import fiis_carteira_integrada as integrada
from api import fiis_carteira_payload as carteira
from api import fiis_retrospectiva as retrospectiva
from api.fiis_payload import montar_busca, montar_disponiveis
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
    """Aba Busca de ativo; sem ticker (ou fora da vitrine), o FII de maior Score."""
    return montar_busca(ticker or None)


@router.get("/fiis/carteira/liquidez")
def fiis_carteira_liquidez_spec() -> dict:
    """Textos, padrões e limites da Carteira por liquidez; não lê dado."""
    return carteira.montar_spec()


_Teto = Annotated[int, Query(ge=1, le=100)]


@router.get("/fiis/carteira/liquidez/montar")
def fiis_carteira_liquidez_montar(
    n_alvo: Annotated[int, Query(ge=1, le=60)],
    liquidez_mi: Annotated[float, Query(ge=0.0, le=100.0)],
    historico: Annotated[int, Query(ge=0, le=240)],
    teto_fundo: _Teto, teto_administrador: _Teto, teto_tipo: _Teto,
    teto_segmento: _Teto, teto_inquilino: _Teto, teto_devedor: _Teto,
) -> dict:
    """Monta a carteira com a vitrine de agora. Só lê; nada é salvo."""
    tetos = {"teto_fundo": teto_fundo, "teto_administrador": teto_administrador,
             "teto_tipo": teto_tipo, "teto_segmento": teto_segmento,
             "teto_inquilino": teto_inquilino, "teto_devedor": teto_devedor}
    try:
        return carteira.montar_liquidez(n_alvo=n_alvo, liquidez_mi=liquidez_mi,
                                        historico=historico, tetos=tetos)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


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


@router.get("/fiis/carteira/integrada/montar")
def fiis_carteira_integrada_montar(
    n_ativos: Annotated[int, Query(ge=8, le=20)] = 14,
    max_fii_pct: Annotated[int, Query(ge=5, le=25)] = 10,
    liquidez_mi: Annotated[float, Query(ge=0.0, le=20.0)] = 1.0,
    historico: Annotated[int, Query(ge=0, le=60)] = 24,
    dy_pct: Annotated[float, Query(ge=0.0, le=20.0)] = 8.0,
    drawdown_pct: Annotated[int, Query(ge=10, le=60)] = 35,
    correlacao: Annotated[float, Query(ge=0.0, le=0.30)] = 0.12,
    pvp_abaixo_1: bool = False,
    regioes: bool = False,
    imoveis: bool = False,
    multicategoria: bool = False,
    incerteza_pct: Annotated[int, Query(ge=20, le=50)] = 35,
    selic: Annotated[float | None, Query(ge=0.0, le=30.0)] = None,
    ipca: Annotated[float | None, Query(ge=-2.0, le=20.0)] = None,
    delta_selic: Annotated[float | None, Query(ge=-15.0, le=15.0)] = None,
    vacancia_pct: Annotated[float, Query(ge=0.0, le=20.0)] = 8.0,
    credito_pct: Annotated[float, Query(ge=0.0, le=10.0)] = 3.0,
    macro_mode: Annotated[str, Query(max_length=20)] = "moderate",
) -> dict:
    """Monta a Seleção integrada com a vitrine de agora. Só lê; nada é salvo.

    Selic, IPCA e Δ Selic ausentes valem o padrão observado, como na tela."""
    observado = integrada.cenario_observado()
    padroes = {c["chave"]: c["padrao"] for c in integrada.campos_macro(observado)}
    try:
        prefs = integrada.preferencias(
            n_ativos=n_ativos, max_fii_pct=max_fii_pct, liquidez_mi=liquidez_mi,
            historico=historico, dy_pct=dy_pct, drawdown_pct=drawdown_pct,
            correlacao=correlacao, pvp_abaixo_1=pvp_abaixo_1, regioes=regioes,
            imoveis=imoveis, multicategoria=multicategoria,
            incerteza_pct=incerteza_pct,
            selic=padroes["selic"] if selic is None else selic,
            ipca=padroes["ipca"] if ipca is None else ipca,
            delta_selic=padroes["delta_selic"] if delta_selic is None else delta_selic,
            vacancia_pct=vacancia_pct, credito_pct=credito_pct,
            macro_mode=macro_mode, observado=observado)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return integrada.montar_integrada(prefs)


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
