"""Validação histórica da Criação de Portfólio dos EUA: payload só de leitura.

É a seção "🧪 Validação histórica e benchmarks" da aba 🚀 Criação de Portfólio
(``views.empresas_americanas._tab_backtests``). O teste é o mesmo
``core.us_data.backtest`` e os cartões, textos e linhas da curva saem do mesmo
núcleo (``core.validacao_historica_eua``) que a tela do Streamlit desenha: aqui
só se valida a entrada, guarda o resultado e monta o JSON.

Nada é gravado e nenhum registro de lacuna é feito: o que a tela do Streamlit
manda para ``aviso_lacuna``/``detalhe_tecnico`` vira texto em ``avisos`` e
``detalhes``.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import core.criacao_portfolio_eua as cr
import core.us_data as us
import core.validacao_historica_eua as vh
from api.empresas_americanas_criacao import _do_cache, _guardar, _offline, _trava
from api.investimentos_payload import _json_seguro

_log = logging.getLogger("api")

ROTULO_TOP_N = "Top N por período"
ROTULO_PONDERACAO = "Ponderação"
ROTULO_BENCHMARK = "Benchmark de mercado"
AVISO_FALHA = "A validação histórica não pôde rodar agora."

_TTL_S = 900.0
_TETO = 32
_cache: dict[tuple, tuple[float, Any]] = {}


def _limpar_cache_validacao() -> None:
    with _trava:
        _cache.clear()


def normalizar(brutos: Mapping[str, str] | None) -> dict[str, Any]:
    """Top N, ponderação e benchmark validados; o que falta vale o padrão.

    Chave desconhecida ou valor fora das opções é ``ValueError`` (422 na rota),
    nunca um padrão em silêncio: o número exibido tem de ser o do controle.
    """
    brutos = dict(brutos or {})
    opcoes_bm = list(us.benchmark_options())
    desconhecidas = sorted(set(brutos) - {"top_n", "ponderacao", "benchmark"})
    if desconhecidas:
        raise ValueError(f"controle desconhecido: {desconhecidas[0]}")
    try:
        top_n = int(brutos.get("top_n", vh.TOP_N_PADRAO))
    except (TypeError, ValueError):
        raise ValueError("top_n: número inválido") from None
    if not vh.TOP_N_MIN <= top_n <= vh.TOP_N_MAX:
        raise ValueError(f"top_n: entre {vh.TOP_N_MIN} e {vh.TOP_N_MAX}")
    ponderacao = brutos.get("ponderacao", vh.PONDERACOES[0])
    if ponderacao not in vh.PONDERACOES:
        raise ValueError(f"ponderacao: uma de {', '.join(vh.PONDERACOES)}")
    benchmark = brutos.get("benchmark", opcoes_bm[0] if opcoes_bm else None)
    if benchmark not in opcoes_bm:
        raise ValueError("benchmark: opção desconhecida")
    return {"top_n": top_n, "ponderacao": ponderacao, "benchmark": benchmark}


def _controles(valores: dict[str, Any]) -> dict[str, Any]:
    return {
        "top_n": {"rotulo": ROTULO_TOP_N, "min": vh.TOP_N_MIN, "max": vh.TOP_N_MAX,
                  "padrao": vh.TOP_N_PADRAO, "valor": valores["top_n"]},
        "ponderacao": {"rotulo": ROTULO_PONDERACAO, "valor": valores["ponderacao"],
                       "opcoes": [{"valor": v, "rotulo": cr.WEIGHTING_LABELS[v]}
                                  for v in vh.PONDERACOES]},
        "benchmark": {"rotulo": ROTULO_BENCHMARK, "valor": valores["benchmark"],
                      "opcoes": list(us.benchmark_options())},
    }


def _backtest(valores: dict[str, Any]) -> dict:
    """O teste, guardado só quando deu certo: falha tenta de novo na próxima."""
    chave = (valores["top_n"], valores["ponderacao"], valores["benchmark"])
    achado = _do_cache(_cache, chave, _TTL_S)
    if achado is not None:
        return achado
    res = us.backtest(top_n=valores["top_n"], weighting=valores["ponderacao"],
                      benchmark=valores["benchmark"])
    if res.get("ok"):
        _guardar(_cache, chave, _TTL_S, res, _TETO)
    return res


def _frase_regra_pit() -> str:
    """Como ``views.empresas_americanas._frase_regra_pit``: falha não afirma regra."""
    try:
        from core.database import get_engine
        from core.us_pit import cobertura_procedencia
        c = cobertura_procedencia(get_engine())
    except Exception:  # noqa: BLE001 - sem contagem, nenhuma regra é afirmada
        _log.warning("Falha ao medir a procedência PIT dos EUA", exc_info=True)
        return ""
    return vh.frase_regra_pit(c)


def _frase_medicao_de_retorno() -> str | None:
    try:
        from core.us_survivorship import frase_medicao_de_retorno
        return frase_medicao_de_retorno()
    except Exception:  # noqa: BLE001 - frase de medição é opcional na tela
        _log.warning("Falha ao ler a medição de retorno dos EUA", exc_info=True)
        return None


def montar_validacao(brutos: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Payload da validação histórica. ``ValueError`` para controle inválido."""
    valores = normalizar(brutos)
    out: dict[str, Any] = {
        "titulo": vh.TITULO, "legenda": vh.LEGENDA, "controles": _controles(valores),
        "vazio": None, "rank_ic": None, "liquido": None, "bruto": None,
        "benchmark": None, "alerta": None, "curva": None,
        "avisos": [], "detalhes": [vh.DETALHE_REQUER_PIT],
    }
    if _offline():
        out["vazio"] = cr.SEM_DADOS
        return _json_seguro(out)
    try:
        res = _backtest(valores)
    except Exception:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha na validação histórica dos EUA", exc_info=True)
        out["vazio"] = vh.INDISPONIVEL
        out["avisos"].append(AVISO_FALHA)
        return _json_seguro(out)
    if not res.get("ok"):
        out["vazio"] = vh.INDISPONIVEL
        out["avisos"].append(str(res.get("reason") or vh.MOTIVO_PADRAO))
        return _json_seguro(out)

    aviso_sobrev = vh.aviso_sobrevivencia(_frase_regra_pit())
    out["rank_ic"] = vh.bloco_rank_ic(res)
    out["detalhes"].append(aviso_sobrev)
    out["liquido"] = vh.bloco_liquido(res)
    out["bruto"] = vh.bloco_bruto(res)
    frase_retorno = _frase_medicao_de_retorno()
    if frase_retorno:
        out["detalhes"].append(frase_retorno)
    bloco_bm = vh.bloco_benchmark(res)
    out["benchmark"] = bloco_bm
    if bloco_bm["detalhe"]:
        out["detalhes"].append(bloco_bm["detalhe"])
    out["detalhes"].extend(c["texto"] for c in vh.textos_censura(res, aviso_sobrev))
    out["alerta"] = vh.alerta_concentracao(res)
    curva = vh.curva_capital(res)
    if curva is not None:
        if curva["detalhe"]:
            out["detalhes"].append(curva["detalhe"])
        curva = {k: v for k, v in curva.items() if k != "info"}
    out["curva"] = curva
    return _json_seguro(out)
