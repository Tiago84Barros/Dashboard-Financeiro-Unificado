"""O que a web guarda para o botão **Salvar portfólio padrão** da Criação B3.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). A gravação grava a
MESMA carteira que a tela mostrou: a seção "Empresas líderes para o próximo
ano" (``api.empresas_b3_criacao._lider``) guarda aqui os itens, os
parâmetros e as métricas, sob um id próprio, e devolve à tela só o id, os
textos e os cartões. ``api.carteira_padrao.salvar_b3`` lê o que foi guardado
e recusa quando expirou, em vez de remontar uma carteira que ninguém viu.

O que se grava sai de ``core.b3_carteira_gravacao``, a regra do Streamlit.
"""
from __future__ import annotations

import copy
import math
import threading
import time
import uuid
from typing import Any

from api.investimentos_payload import _guardar_no_cache
from core import b3_carteira_gravacao as _bgr

#: O mesmo prazo do resultado da criação: depois dele a tela roda de novo.
TTL_S = 900.0
TETO = 48  # até três estratégias por geração

_trava = threading.Lock()
_cache: dict[tuple, tuple[float, Any]] = {}


def limpar() -> None:
    with _trava:
        _cache.clear()


def guardar(itens: list[dict], params: dict, metrics: dict, *, nome: str,
            pode: bool, motivo: str | None) -> str:
    """Guarda a carteira mostrada e devolve o id da gravação."""
    execucao = uuid.uuid4().hex
    valor = copy.deepcopy({"itens": itens, "params": params, "metrics": metrics,
                           "nome": nome, "pode": bool(pode), "motivo": motivo})
    with _trava:
        _guardar_no_cache(_cache, (execucao,), time.monotonic(), TTL_S, valor, teto=TETO)
    return execucao


def ler(execucao: str) -> dict | None:
    """O que a gravação guardou, ou ``None`` se expirou ou nunca existiu."""
    with _trava:
        achado = _cache.get((execucao,))
        if achado is None or time.monotonic() - achado[0] >= TTL_S:
            return None
        return copy.deepcopy(achado[1])


def _cartao(titulo: str, valor: str) -> dict[str, Any]:
    """O formato dos cartões da Criação (``CartaoRotaB3`` na web)."""
    return {"titulo": titulo, "valor": valor, "delta": None, "positivo": None,
            "ajuda": ""}


def bloco_pesos_iguais(itens: list[dict], estado: dict, estrategia: str) -> dict | None:
    """Guarda a seleção pronta da rota ou de nota + fatores, sem refazer os pesos."""
    pesos = estado.get("pesos") or {}
    if not itens or len(itens) != len(pesos) or not estado.get("safra"):
        return None
    if len({i["tk"] for i in itens}) != len(itens) or any(
        not math.isclose(i["peso"], 1 / len(itens)) for i in itens
    ):
        return None
    titulo = {"rota_valor": "Rota de valor", "nota_fatores": "Nota + fatores"}[estrategia]
    params = {"estrategia": estrategia, "perfil": estado.get("perfil"),
              "ano_compra": estado["safra"], "previa": estado.get("previa")}
    nome = f"B3 · {titulo} · {estado['safra']}"
    return {
        "execucao": guardar(itens, params, {"n_ativos": len(itens)}, nome=nome,
                            pode=True, motivo=None),
        "pode_salvar": True, "motivo": None, "titulo": nome,
        "legenda": (f"{len(itens)} ativos com pesos iguais. Ao salvar, esta carteira será "
                    "o modelo B3 ativo. A versão anterior ficará no histórico."),
        "rotulo": _bgr.ROTULO_SALVAR, "cartoes": [],
    }


def bloco(itens: list[dict], aprovados: list, params: dict,
          metrics: dict, *, nome: str, viavel: bool,
          relaxada: bool) -> dict[str, Any] | None:
    """O bloco ``salvar`` da seção Líder: id, textos, cartões e a regra do botão.

    ``None`` sem carteira: a tela antiga também não mostra a seção."""
    if not itens:
        return None
    pode = _bgr.pode_salvar(viavel, relaxada)
    motivo = _bgr.motivo_para_nao_salvar(viavel, relaxada)
    return {
        "execucao": guardar(itens, params, metrics, nome=nome, pode=pode,
                            motivo=motivo),
        "pode_salvar": pode, "motivo": motivo,
        "titulo": _bgr.TITULO, "legenda": _bgr.LEGENDA, "rotulo": _bgr.ROTULO_SALVAR,
        "cartoes": [
            _cartao("Empresas selecionadas", str(len(itens))),
            _cartao("Segmentos aprovados", str(len(aprovados))),
            _cartao("Score médio", _bgr.texto_score_medio(metrics.get("score_medio"))),
        ],
    }
