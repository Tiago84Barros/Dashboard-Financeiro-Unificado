"""✏️ Editores de preço médio e de posição anterior ao extrato, na web.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). Espelha
``views/investimentos.py::_editor_preco_medio_manual`` e
``_editor_posicao_anterior`` chamando as MESMAS funções:
``core.precos_medios_manuais`` e ``core.posicao_anterior`` (listar, salvar,
remover), ``core.investimentos_historico`` (o bloco das vendas sem custo) e
``core.investimentos`` (a carteira e o resultado realizado).

A tela só escolhe entre os ativos que o Streamlit também oferece: os da
carteira, no preço médio; os vendidos sem custo e os já declarados, na posição
anterior. O aviso das vendas sem custo não se repete aqui: ele já vem nos
avisos da Evolução Patrimonial (``hist.avisos_historico``). Tudo roda como o
dono deste computador (``api.identidade``); a identidade nunca vem do cliente.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, TypeVar

from api.comum import proteger_logger
from api.configuracoes_importacao import Indisponivel, PedidoInvalido
from api.configuracoes_investimentos import _limpar_caches
from api.identidade import como_dono
from core import investimentos_historico as hist
from core import posicao_anterior as pos_ant
from core import precos_medios_manuais as pm
from core.investimentos import get_carteira, get_resultado_realizado

_log = logging.getLogger("api")
proteger_logger(_log)

T = TypeVar("T")

FALHA_SALVAR = "Não foi possível salvar."
FALHA_APAGAR = "Não foi possível apagar."
CARTEIRA_INDISPONIVEL = "A carteira não está disponível no momento."
REALIZADO_INDISPONIVEL = "O resultado das vendas não está disponível no momento."
ATIVO_FORA = "Este ativo não está entre as opções do editor."
SEM_DECLARACAO = "Não há declaração deste ativo para apagar."

TITULO_PRECO_MEDIO = "✏️ Preço médio informado por você"
EXPLICACAO_PRECO_MEDIO = (
    "Use quando nem as notas de negociação nem o extrato da B3 souberem o preço "
    "médio real de um ativo. O valor fica guardado em tabela própria. Ele "
    "sobrevive a um novo upload de planilha e ao recálculo das posições. O card "
    "passa a mostrar “informado por você”, nunca como declarado pela B3."
)


def _rodar(acao: Callable[[], T], falha: str) -> T:
    """Roda como o dono; ValueError do core vira pedido inválido."""
    try:
        return como_dono(acao)
    except (PermissionError, PedidoInvalido, Indisponivel):
        raise
    except ValueError as exc:
        raise PedidoInvalido(str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        _log.warning("editores de investimentos: falha (%s)", type(exc).__name__)
        raise Indisponivel(falha) from None


def _uid() -> str:
    """O dono, lido dentro do ``como_dono`` (o mesmo ``settings.OWNER_USER_ID``)."""
    from core.config import settings

    return str(settings.OWNER_USER_ID or "").strip()


# ── Preço médio informado ────────────────────────────────────────────────────
def _posicoes() -> list[dict]:
    try:
        carteira = get_carteira()
    except Exception as exc:  # noqa: BLE001
        _log.warning("editores: carteira indisponível (%s)", type(exc).__name__)
        raise Indisponivel(CARTEIRA_INDISPONIVEL) from None
    if not isinstance(carteira, dict) or carteira.get("data_source") == "error":
        raise Indisponivel(CARTEIRA_INDISPONIVEL)
    return [p for p in carteira.get("posicoes") or [] if p.get("ticker")]


def _fonte(custo_fonte: Any) -> str | None:
    """O "Este ativo usa X como fonte" do Streamlit; nada quando já é declarado."""
    if not custo_fonte or custo_fonte == pm.CUSTO_FONTE:
        return None
    return pm.ROTULO_CUSTO_FONTE.get(custo_fonte, custo_fonte)


def _numero(valor: Any) -> float | None:
    try:
        return float(valor) if valor is not None else None
    except (TypeError, ValueError):
        return None


def montar_preco_medio() -> dict[str, Any]:
    def ler() -> dict[str, Any]:
        atuais = pm.listar(_uid())
        por_ticker = {p["ticker"]: p for p in _posicoes()}
        ativos = []
        for tk in sorted(por_ticker):
            p = por_ticker[tk]
            vigente = atuais.get(tk)
            ativos.append({
                "ticker": tk,
                "preco_medio": _numero(p.get("preco_medio")),
                "fonte": _fonte(p.get("custo_fonte")),
                "declarado": None if vigente is None else {
                    "preco_medio": _numero(vigente.get("preco_medio")),
                    "nota": vigente.get("nota") or "",
                },
            })
        declarados = [{"ticker": tk, "preco_medio": _numero(d.get("preco_medio")),
                       "nota": d.get("nota") or ""} for tk, d in sorted(atuais.items())]
        titulo = TITULO_PRECO_MEDIO + (f" · {len(atuais)} ativo(s)" if atuais else "")
        return {"titulo": titulo, "explicacao": EXPLICACAO_PRECO_MEDIO,
                "ativos": ativos, "declarados": declarados}

    return _rodar(ler, CARTEIRA_INDISPONIVEL)


def salvar_preco_medio(ticker: str, preco_medio: float, nota: str) -> dict[str, str]:
    def gravar() -> dict[str, str]:
        tickers = {p["ticker"] for p in _posicoes()}
        if ticker not in tickers:
            raise PedidoInvalido(ATIVO_FORA)
        pm.salvar(_uid(), ticker, preco_medio, nota)
        _limpar_caches()
        return {"mensagem": f"{ticker}: preço médio informado por você gravado."}

    return _rodar(gravar, FALHA_SALVAR)


def apagar_preco_medio(ticker: str) -> dict[str, str]:
    def apagar() -> dict[str, str]:
        uid = _uid()
        if ticker not in pm.listar(uid):
            raise PedidoInvalido(SEM_DECLARACAO)
        pm.remover(uid, ticker)
        _limpar_caches()
        return {"mensagem": f"{ticker}: declaração apagada."}

    return _rodar(apagar, FALHA_APAGAR)


# ── Posição anterior ao extrato ──────────────────────────────────────────────
def _realizado() -> dict:
    try:
        realizado = get_resultado_realizado()
    except Exception as exc:  # noqa: BLE001
        _log.warning("editores: resultado realizado indisponível (%s)", type(exc).__name__)
        raise Indisponivel(REALIZADO_INDISPONIVEL) from None
    if not isinstance(realizado, dict):
        raise Indisponivel(REALIZADO_INDISPONIVEL)
    # O core não levanta: devolve {"ganho": None, "motivo": ...} quando não lê o
    # extrato. Lido como vazio, viraria "nada pendente" e esconderia o editor.
    if realizado.get("ganho") is None and realizado.get("motivo"):
        raise Indisponivel(REALIZADO_INDISPONIVEL)
    return realizado


def _pendentes(realizado: dict) -> dict[str, dict]:
    pendentes = realizado.get("sem_custo_por_ticker")
    return pendentes if isinstance(pendentes, dict) else {}


def montar_posicao_anterior() -> dict[str, Any]:
    def ler() -> dict[str, Any]:
        realizado = _realizado()
        atuais = pos_ant.listar(_uid())
        bloco = hist.posicao_anterior(realizado, atuais)
        if bloco is None:
            return {"bloco": None, "ativos": []}
        pendentes = _pendentes(realizado)
        ativos = []
        for tk in sorted(set(pendentes) | set(atuais)):
            vigente = atuais.get(tk)
            sugerida = _numero((pendentes.get(tk) or {}).get("qtd"))
            ativos.append({
                "ticker": tk,
                "quantidade_sugerida": sugerida,
                "declarado": None if vigente is None else {
                    "quantidade": _numero(vigente.get("quantidade")),
                    "custo_total": _numero(vigente.get("custo_total")),
                    "nota": vigente.get("nota") or "",
                },
            })
        return {"bloco": bloco, "ativos": ativos}

    return _rodar(ler, REALIZADO_INDISPONIVEL)


def _opcoes_posicao(uid: str) -> set[str]:
    return set(_pendentes(_realizado())) | set(pos_ant.listar(uid))


def salvar_posicao_anterior(ticker: str, quantidade: float, custo_total: float,
                            nota: str) -> dict[str, str]:
    def gravar() -> dict[str, str]:
        uid = _uid()
        if ticker not in _opcoes_posicao(uid):
            raise PedidoInvalido(ATIVO_FORA)
        pos_ant.salvar(uid, ticker, quantidade, custo_total, nota)
        _limpar_caches()
        return {"mensagem": f"{ticker}: posição anterior ao extrato gravada."}

    return _rodar(gravar, FALHA_SALVAR)


def apagar_posicao_anterior(ticker: str) -> dict[str, str]:
    def apagar() -> dict[str, str]:
        uid = _uid()
        if ticker not in pos_ant.listar(uid):
            raise PedidoInvalido(SEM_DECLARACAO)
        pos_ant.remover(uid, ticker)
        _limpar_caches()
        return {"mensagem": f"{ticker}: declaração apagada."}

    return _rodar(apagar, FALHA_APAGAR)
