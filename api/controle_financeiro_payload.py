"""Controle Financeiro para o app web: o que a aba Dashboard mostra, em JSON.

Os montadores não desenham nada e não gravam nada. As regras moram em
``core.controle_financeiro_painel`` e ``core.controle_indicadores`` (a view do
Streamlit chama as mesmas); aqui só se junta o resultado, se decide o tom de
cada número e se copia o texto que a tela mostra.

Regras do contrato:
- número vai cru e data vai em ISO; formatar é com o front;
- dado sem fonte é ``None``, nunca zero;
- fonte secundária que falha vira uma linha em ``avisos`` e a tela segue;
- falha da fonte base (``get_controle``) levanta ``TelaIndisponivel`` (503),
  sem o detalhe do erro.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any

from api.comum import TelaIndisponivel, ler_fonte
from core.controle import _MESES_PT, get_controle
from core.controle_financeiro_painel import (
    LIMITE_ULTIMOS,
    descricao_saldo,
    indice_periodo_com_dados,
    lancamentos_manuais,
    opcoes_mes,
    pct_da_renda,
    rotulo_tipo,
    tom_comprometido,
    tom_lancamento,
    ultimos_seis,
)
from core.controle_indicadores import indicadores_caixa
from core.dashboard_geral_calc import tom_saldo
from core.investimentos import get_cashflow_mensal_estrito

_log = logging.getLogger("api")

N_OPCOES_MES = 12
#: As sete seções da tela do Streamlit, na ordem. Só o Dashboard já existe no app web.
SECOES = [
    ("dashboard", "📊 Dashboard", True),
    ("analises", "📈 Análises", False),
    ("tabelas", "🧾 Tabelas", False),
    ("a_pagar_e_receber", "📅 A pagar e receber", False),
    ("cartao_credito", "💳 Cartão de Crédito", False),
    ("ipca_pessoal", "🧮 IPCA Pessoal", False),
    ("ipca_pessoal_v2", "🧺 IPCA Pessoal v2", False),
]

DESCRICAO_RENDA = "Somatório de todas as entradas no período selecionado."
DESCRICAO_DESPESAS = "Despesas de caixa no período, sem aportes em investimentos."
DESCRICAO_COMPROMETIDO = "Despesas de caixa / renda do mês; exclui investimentos."
DESCRICAO_SEM_RENDA = "Sem renda positiva para calcular a porcentagem."
FONTE_BASE_INDISPONIVEL = "Não foi possível carregar os lançamentos do mês."

# Mesmos rótulos e tons do selo de fonte da view (`views/controle_financeiro.py::render`).
_FONTE_ROTULO = {"real": ("Dados reais", "positivo"),
                 "mock_fallback": ("Fallback (mock)", "negativo")}
_FONTE_PADRAO = ("Modo mock", "alerta")


def _rotulo_mes(ano: int, mes: int) -> str:
    return f"{_MESES_PT[mes]}/{ano}"


def _iso(d: Any) -> str | None:
    return d.isoformat() if hasattr(d, "isoformat") else None


def _f_ou_none(valor: Any) -> float | None:
    """``float()`` que preserva ``None`` (ausência não é zero). O banco pode mandar ``Decimal``."""
    return None if valor is None else float(valor)


def _historico(avisos: list[str]) -> list[dict] | None:
    """Histórico mensal. ``None`` = a consulta falhou; ``[]`` seria "sem movimento"."""
    return ler_fonte("fluxo de caixa mensal", get_cashflow_mensal_estrito, None, avisos)


# ─────────────────────────────────────────────────────────────────────────────
# /base
# ─────────────────────────────────────────────────────────────────────────────

def montar_base(hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    avisos: list[str] = []
    opcoes = opcoes_mes(N_OPCOES_MES, hoje)
    historico = _historico(avisos)
    # Sem histórico, o padrão é o mês atual (índice 0), como a tela do Streamlit.
    padrao = opcoes[indice_periodo_com_dados(opcoes, historico or [])]
    return {
        "opcoes_mes": [{"ano": o["ano"], "mes": o["mes"], "rotulo": o["label"]} for o in opcoes],
        "mes_padrao": {"ano": padrao["ano"], "mes": padrao["mes"]},
        "secoes": [{"id": i, "rotulo": r, "disponivel": ok} for i, r, ok in SECOES],
        "avisos": avisos,
    }


# ─────────────────────────────────────────────────────────────────────────────
# /dashboard
# ─────────────────────────────────────────────────────────────────────────────

def _fonte_base(ano: int, mes: int) -> dict:
    try:
        return get_controle(ano, mes)
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        _log.warning("Controle Financeiro: fonte base indisponível", exc_info=True)
        raise TelaIndisponivel(FONTE_BASE_INDISPONIVEL) from exc


def _aviso_periodo(fonte: str, historico: list[dict] | None, ano: int, mes: int) -> str | None:
    """Mês sem lançamento liquidado, afirmado só com fonte real e histórico lido."""
    if fonte != "real" or historico is None:
        return None
    if any(h.get("ano") == ano and h.get("mes") == mes for h in historico):
        return None
    return (f"Não há lançamentos liquidados em {_rotulo_mes(ano, mes)}. Os indicadores "
            "permanecem zerados até existirem movimentações nesse período.")


def _linha_lancamento(tx: dict) -> dict:
    return {"id": tx.get("id"), "data": _iso(tx.get("data")), "descricao": tx.get("descricao"),
            "categoria": tx.get("categoria"), "tipo": rotulo_tipo(tx), "tom": tom_lancamento(tx),
            "valor": _f_ou_none(tx.get("valor")), "conta": tx.get("conta")}


def montar_dashboard(ano: int, mes: int) -> dict:
    avisos: list[str] = []
    d = _fonte_base(ano, mes)
    historico = _historico(avisos)

    receitas, despesas = d["receitas"], d["despesas"]
    # Mês que a tabela do histórico não traz soma aporte zero, como a tela. Histórico que
    # falhou é outra coisa: aporte desconhecido (None), nunca zero.
    if historico is None:
        aportes = None
    else:
        aportes = next((h.get("investimentos") or 0.0 for h in historico
                        if h.get("ano") == ano and h.get("mes") == mes), 0.0)
    try:
        ind = indicadores_caixa(receitas, despesas, aportes or 0.0)
    except ValueError as exc:
        _log.warning("Controle Financeiro: totais do mês inválidos", exc_info=True)
        raise TelaIndisponivel(FONTE_BASE_INDISPONIVEL) from exc
    # Sem os aportes não se sabe se eles passaram da sobra: só o déficit continua certo.
    status = ind["status"] if aportes is not None or ind["status"] == "deficit" else None
    comprometido = ind["comprometido_pct"]
    fonte = d.get("data_source", "mock")
    fonte_rotulo, fonte_tom = _FONTE_ROTULO.get(fonte, _FONTE_PADRAO)

    cats = d.get("categorias") or []
    manuais = lancamentos_manuais(d.get("transacoes") or [])
    return {
        "meta": {
            "fonte_rotulo": fonte_rotulo,
            "fonte_tom": fonte_tom,
            "aviso_periodo": _aviso_periodo(fonte, historico, ano, mes),
        },
        "kpis": {
            "renda": {"valor": float(receitas), "descricao": DESCRICAO_RENDA},
            "despesas": {"valor": float(despesas), "descricao": DESCRICAO_DESPESAS},
            "saldo": {
                "valor": ind["saldo"],
                "status": status,
                "tom": tom_saldo(status) if status else "positivo",
                "descricao": descricao_saldo(status or "", aportes),
            },
            "comprometido": {
                "valor": comprometido,
                "tom": tom_comprometido(comprometido),
                "descricao": DESCRICAO_COMPROMETIDO if comprometido is not None
                else DESCRICAO_SEM_RENDA,
            },
        },
        "categorias": {
            "mostrar_pct_renda": pct_da_renda(1, receitas) is not None,
            "itens": [{"nome": str(c["nome"]), "gasto": float(c["gasto"]),
                       "pct_renda": pct_da_renda(float(c["gasto"]), receitas)} for c in cats],
        },
        "historico_6m": [
            {"ano": h["ano"], "mes": h["mes"],
             "rotulo": h.get("label") or f"{_MESES_PT[h['mes']]}/{str(h['ano'])[-2:]}",
             "receitas": _f_ou_none(h.get("receitas")), "despesas": _f_ou_none(h.get("despesas")),
             "investimentos": _f_ou_none(h.get("investimentos"))}
            for h in ultimos_seis(historico or [])
        ],
        "lancamentos": {"linhas": [_linha_lancamento(t) for t in manuais[:LIMITE_ULTIMOS]],
                        "total": len(manuais), "limite": LIMITE_ULTIMOS},
        "avisos": avisos,
    }
