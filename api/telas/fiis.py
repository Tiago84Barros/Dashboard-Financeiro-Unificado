"""Rotas da tela Seleção de FIIs (só leitura)."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from api import fiis_carteira_payload as carteira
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
