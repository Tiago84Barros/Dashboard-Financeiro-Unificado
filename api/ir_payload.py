"""Tela Imposto de Renda (etapa 4f) para a API web, só leitura.

Mesmo núcleo do Streamlit (``core/ir_renda_variavel_tela.py``): a carga, o
seletor de ano, os cartões, a declaração e a apuração saem de lá. Aqui só se
escolhe o ano pedido, se dá a cor de cada cartão e se juntam as lacunas em
avisos (o que o usuário precisa saber) e detalhes (o técnico), sem gravar nada.
"""
from __future__ import annotations

import copy
import logging
import threading
import time
from datetime import date
from typing import Any

import core.ir_renda_variavel_tela as irt
from api.comum import TelaIndisponivel
from api.investimentos_payload import _guardar_no_cache, _json_seguro, _unico
from core.config import settings
from core.database import get_engine

_log = logging.getLogger("api")

_IR_TTL_S = 900.0  # o mesmo ``ttl`` do ``user_cache_data`` da view
_ir_trava = threading.Lock()
_ir_cache: dict[tuple, tuple[float, dict]] = {}


def _limpar_cache_ir() -> None:
    with _ir_trava:
        _ir_cache.clear()


def _hoje() -> date:
    return date.today()


def _insumos(engine, owner: str, hoje: date) -> dict:
    """Carga pelo núcleo, em cache. Fonte que falhou não fica guardada."""
    chave = (str(owner), hoje.isoformat())
    with _ir_trava:
        agora = time.monotonic()
        achado = _ir_cache.get(chave)
        if achado is not None and agora - achado[0] < _IR_TTL_S:
            return copy.deepcopy(achado[1])
        ins = irt.carregar(engine, owner, hoje)
        if not ins.get("falhas"):
            _guardar_no_cache(_ir_cache, chave, agora, _IR_TTL_S, copy.deepcopy(ins))
        return ins


def _tom(positivo: bool | None) -> str:
    return "neutro" if positivo is None else "positivo" if positivo else "negativo"


def _valor_ano(v: Any) -> str:
    return irt.VISAO_GERAL if v == irt.VISAO_GERAL else str(v)


def _escolher(opcoes: list, padrao: int, pedido: str | None) -> Any:
    """O ano pedido, se estiver entre as opções; senão, o sugerido (como o seletor)."""
    for o in opcoes:
        if pedido is not None and _valor_ano(o) == str(pedido).strip():
            return o
    return opcoes[padrao]


def _separar(lacunas: list[dict], avisos: list[str], detalhes: list[str]) -> None:
    _unico(avisos, (x["texto"] for x in lacunas if x["tipo"] == "aviso"))
    _unico(detalhes, (x["texto"] for x in lacunas if x["tipo"] == "detalhe"))


def _base(info: str | None = None) -> dict[str, Any]:
    return {"titulo": irt.TITULO, "subtitulo": irt.SUBTITULO, "info": info,
            "anos": [], "ano": None, "tela": None, "avisos": [], "detalhes": []}


def montar_ir(ano: str | None = None) -> dict[str, Any]:
    """Tela inteira do ano pedido (``"geral"`` = visão geral; vazio = o sugerido)."""
    engine = get_engine()
    owner = getattr(settings, "OWNER_USER_ID", None)
    if engine is None or not owner:
        out = _base(irt.SEM_BANCO_INFO)
        out["avisos"].append(irt.SEM_BANCO_LACUNA)
        return out
    hoje = _hoje()
    try:
        ins = _insumos(engine, owner, hoje)
    except Exception as exc:  # noqa: BLE001 - a tela diz que não carregou
        _log.warning("IR: carga indisponível", exc_info=True)
        raise TelaIndisponivel(irt.FALHA_CARGA) from exc
    if not irt.tem_dado(ins):
        return _base(irt.SEM_DADOS)

    out = _base()
    _separar(irt.lacunas_apuracao(ins["apuracao"]), out["avisos"], out["detalhes"])
    opcoes, padrao = irt.opcoes_ano(ins, hoje)
    escolha = _escolher(opcoes, padrao, ano)
    out["anos"] = [{"valor": _valor_ano(o), "rotulo": irt.rotulo_ano(o)} for o in opcoes]
    out["ano"] = _valor_ano(escolha)

    tela = irt.montar_tela(ins, escolha, hoje)
    tela["cards"] = [{**c, "tom": _tom(c["positivo"])} for c in tela["cards"]]
    d = tela["declaracao"]
    if d:
        _separar(d.pop("lacunas_antes") + d.pop("lacunas_depois"), out["avisos"], out["detalhes"])
    a = tela["apuracao"]
    if a:
        _separar(a.pop("lacunas"), out["avisos"], out["detalhes"])
        # Quais colunas são valores em R$: a web formata, mas não decide (mesma
        # regra do ``column_config`` da view).
        a["colunas_moeda"] = [c for c in a["colunas"] if c not in irt.COLUNAS_MENSAL_TEXTO]
        if a["resumo"]:
            a["resumo"]["colunas_moeda"] = [c for c in a["resumo"]["colunas"]
                                            if c not in irt.COLUNAS_ANUAL_NAO_MOEDA]
    out["tela"] = tela
    return _json_seguro(out)
