"""Sensibilidade dos pesos ao histórico macro (Líder de cada segmento, B3).

É o expander "🕰️ Sensibilidade dos pesos ao histórico macro" que o Streamlit
desenha abaixo da camada macro da Líder (``views.portfolio_b3`` →
``design.macro_portfolio.render_historical_macro_path``). Textos, datas de
corte e tabela por ano saem do mesmo núcleo (``core.trajetoria_macro``), e a
reconstrução dos pesos é a mesma da tela (``apply_b3_macro`` com o teto por
ativo, o teto por setor e o teto cíclico da rodada).

A carteira de partida é a que a tela mostrou: :func:`guardar` recebe os itens
da Líder quando a camada macro rodou (``api.empresas_b3_criacao._lider``) e
devolve um id; a rota lê por esse id e recusa quando expirou, em vez de
remontar uma carteira que ninguém viu (o mesmo desenho de ``api.b3_gravacao``).

Só leitura: o banco macro é o Docker local e nada é gravado. Nenhum registro
de lacuna é feito: o que o Streamlit manda para ``aviso_lacuna`` e
``detalhe_tecnico`` vai aqui em ``detalhes``.
"""
from __future__ import annotations

import copy
import logging
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from functools import partial
from typing import Any

import pandas as pd
from sqlalchemy.exc import SQLAlchemyError

import core.trajetoria_macro as tm
from api.comum import proteger_logger
from api.empresas_americanas_criacao import _do_cache, _guardar
from api.empresas_americanas_trajetoria import _base, _indisponivel
from api.investimentos_payload import _guardar_no_cache, _json_seguro

_log = logging.getLogger("api")
proteger_logger(_log)

#: O mesmo prazo do resultado da criação: depois dele a tela roda de novo.
TTL_CARTEIRA_S = 900.0
_TETO_CARTEIRA = 16
_TTL_S = 3600.0
_TETO = 8
EXPIROU = ("A carteira da Líder desta trajetória expirou ou não existe: gere o "
           "portfólio de novo.")
_ID = re.compile(r"^[0-9a-f]{32}$")

_trava = threading.Lock()
_carteiras: dict[tuple, tuple[float, Any]] = {}
_cache: dict[tuple, tuple[float, Any]] = {}

#: Colunas que a trajetória lê: as da tela (``tk``→symbol, ``setor``→sector,
#: ``peso``→weight) e o peso antes da camada macro, de onde ela parte.
_COLUNAS = ("symbol", "sector", "weight", "peso_fundamental", "score")


def limpar() -> None:
    with _trava:
        _carteiras.clear()
        _cache.clear()


def textos() -> dict[str, str]:
    return {"titulo": tm.TITULO, "legenda": tm.LEGENDA, "botao": tm.BOTAO}


def guardar(itens: list[dict], *, modo: str, cap: float, teto_setor: float,
            teto_ciclico: float, snapshot_id: Any) -> str:
    """Guarda a carteira Líder mostrada (já com a camada macro) e devolve o id."""
    linhas = [{"symbol": str(it["tk"]), "sector": it.get("setor"),
               "weight": it.get("peso"), "peso_fundamental": it.get("peso_fundamental"),
               "score": it.get("score", 0.0)} for it in itens]
    valor = copy.deepcopy({"linhas": linhas, "modo": str(modo), "cap": float(cap),
                           "teto_setor": float(teto_setor),
                           "teto_ciclico": float(teto_ciclico),
                           "snapshot": str(snapshot_id)})
    execucao = uuid.uuid4().hex
    with _trava:
        _guardar_no_cache(_carteiras, (execucao,), time.monotonic(), TTL_CARTEIRA_S,
                          valor, teto=_TETO_CARTEIRA)
    return execucao


def _ler(execucao: str) -> dict | None:
    with _trava:
        achado = _carteiras.get((execucao,))
        if achado is None or time.monotonic() - achado[0] >= TTL_CARTEIRA_S:
            return None
        return copy.deepcopy(achado[1])


def montar_trajetoria(execucao: str, *, agora: datetime | None = None) -> dict[str, Any]:
    """Botão **Calcular trajetória desde 2010** para a carteira ``execucao``.

    ``ValueError`` de id fora do formato sobe para a rota (422)."""
    if not _ID.match(execucao or ""):
        raise ValueError("execucao inválida")
    out = _base()
    carteira = _ler(execucao)
    if carteira is None:
        return _indisponivel(out, EXPIROU)
    holdings = pd.DataFrame(carteira["linhas"], columns=list(_COLUNAS))

    agora = agora or datetime.now(timezone.utc)
    # A assinatura do Streamlit: modo, carteira, tetos, snapshot e o dia (UTC).
    chave = (carteira["modo"], tm.impressao_carteira(holdings), carteira["cap"],
             carteira["teto_setor"], carteira["teto_ciclico"], carteira["snapshot"],
             agora.date().isoformat())
    path = _do_cache(_cache, chave, _TTL_S)
    if path is None:
        from core.macro_data.b3_weights import apply_b3_macro
        from core.macro_data.database import get_local_macro_engine

        engine = get_local_macro_engine()
        if engine is None:
            return _indisponivel(out, tm.LACUNA_SEM_BANCO)
        try:
            path = tm.calcular(
                engine, asset_class="b3", holdings=holdings,
                symbol_column="symbol", sector_column="sector",
                score_column="score", mode=carteira["modo"],
                rebuild=partial(apply_b3_macro, cap=carteira["cap"],
                                sector_cap=carteira["teto_setor"],
                                cyclical_cap=carteira["teto_ciclico"]),
                agora=agora)
        except (SQLAlchemyError, ValueError):
            _log.warning("Trajetória macro da Líder indisponível", exc_info=True)
            return _indisponivel(out, tm.LACUNA_INDISPONIVEL)
        except Exception as exc:  # noqa: BLE001 - falha nomeada, nunca some
            _log.warning("Falha na trajetória macro da Líder", exc_info=True)
            return _indisponivel(out, f"Trajetória macro: {type(exc).__name__}.")
        finally:
            descartar = getattr(engine, "dispose", None)
            if callable(descartar):
                descartar()
        _guardar(_cache, chave, _TTL_S, path, _TETO)

    out["por_ano"] = tm.linhas_por_ano(path)
    out["anos"] = [int(a) for a in out["por_ano"]]
    return _json_seguro(out)
