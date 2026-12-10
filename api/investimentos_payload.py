"""Payload da tela Investimentos (etapa 4a): cabeçalho e aba Dashboard, só leitura."""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

from api.comum import TelaIndisponivel, ler_fonte, ler_fonte_verificada
from core import investimentos_painel as painel
from core.estrategia import portao
from core.investimentos import (
    get_carteira,
    get_cashflow_mensal_estrito,
    get_evolucao_patrimonial,
)
from core.proventos import get_proventos

_log = logging.getLogger("api")
CARTEIRA_INDISPONIVEL = "Não foi possível carregar a carteira de investimentos."
NOTA_FIM_DA_ABA = "Cenário macroeconômico, dependências e correlação ainda estão no Streamlit."


def _carteira() -> dict:
    try:
        carteira = get_carteira()
    except Exception as exc:  # noqa: BLE001
        _log.warning("Carteira indisponível", exc_info=True)
        raise TelaIndisponivel(CARTEIRA_INDISPONIVEL) from exc
    if not isinstance(carteira, dict) or carteira.get("data_source") == "error":
        raise TelaIndisponivel(CARTEIRA_INDISPONIVEL)
    return carteira


def _proventos(avisos: list[str]) -> dict | None:
    """None quando falhou (com o aviso do Streamlit, sem repetir o "Fonte indisponível")."""
    descartar: list[str] = []
    lido = ler_fonte_verificada("proventos", get_proventos, None, descartar)
    ok = painel.proventos_ok(lido)
    if not ok:
        avisos.append(painel.AVISO_PROVENTOS)
    for a in descartar:  # avisos_dados de proventos que deu certo
        if not a.startswith("Fonte indisponível") and a not in avisos:
            avisos.append(a)
    # data_source "error" conta como falha: sem selo e sem renda/DY, igual à view.
    return lido if ok else None


def _avisos_carteira(carteira: dict, avisos: list[str]) -> None:
    for a in carteira.get("avisos_dados") or []:
        if str(a) not in avisos:
            avisos.append(str(a))


def _data_iso(ref: Any) -> str | None:
    """date, datetime, pd.Timestamp ou texto ISO -> "AAAA-MM-DD"."""
    if not ref:
        return None
    if isinstance(ref, str):
        return ref[:10]
    if isinstance(ref, datetime) or (hasattr(ref, "date") and not isinstance(ref, date)):
        return ref.date().isoformat()
    return ref.isoformat()


def montar_base() -> dict[str, Any]:
    carteira = _carteira()
    avisos: list[str] = []
    _avisos_carteira(carteira, avisos)
    proventos = _proventos(avisos)
    real = carteira.get("data_source") == "real"
    fonte_rotulo = "Dados reais" if real else "Modo mock"
    fonte_tom = "positivo" if real else "alerta"
    rot_cot, ok_cot = painel.selo_cotacoes(carteira)
    selos = [{"rotulo": fonte_rotulo, "tom": fonte_tom},
             {"rotulo": rot_cot, "tom": "positivo" if ok_cot else "alerta"}]
    if proventos is not None:
        selos.append({"rotulo": f"{proventos.get('num_eventos', 0)} proventos", "tom": None})
    try:
        disponivel = bool(portao.verificar().disponivel)
    except Exception:  # noqa: BLE001 - falha fechada, como o portão
        _log.warning("Portão da Inteligência indisponível", exc_info=True)
        disponivel = False
    return {
        "meta": {"referencia": _data_iso(carteira.get("data_referencia_max")),
                 "cotacoes": painel.rotulo_cotacao_viva(carteira.get("cotacao_viva")),
                 "fonte_rotulo": fonte_rotulo, "fonte_tom": fonte_tom},
        "selos": selos,
        "abas": [
            {"id": "dashboard", "rotulo": "📊 Dashboard", "disponivel": True},
            {"id": "historico", "rotulo": "📈 Histórico", "disponivel": False},
            {"id": "analise", "rotulo": "🔍 Análise", "disponivel": False},
            {"id": "inteligencia", "rotulo": painel.rotulo_aba_inteligencia(disponivel, " "),
             "disponivel": False},
            {"id": "imposto_renda", "rotulo": "🧾 Imposto de Renda", "disponivel": False},
        ],
        "avisos": avisos,
    }


def montar_dashboard() -> dict[str, Any]:
    carteira = _carteira()
    avisos: list[str] = []  # só os da aba (evolução, fluxo); carteira/proventos ficam no /base
    proventos = _proventos([])
    k = painel.kpis_dashboard(carteira, proventos or {}, proventos is not None)
    kpis = [
        {"id": "patrimonio", "titulo": "Patrimônio Total", "valor": k["total"], "formato": "moeda",
         "detalhe": f"{k['num_ativos']} posições ativas", "tom": "texto"},
        {"id": "brasil", "titulo": "BR Brasil", "valor": k["br"], "formato": "moeda",
         "detalhe": f"{k['pct_br']:.2f}% do patrimônio", "tom": "positivo"},
        {"id": "exterior", "titulo": "Exterior", "valor": k["ext"], "formato": "moeda",
         "detalhe": f"{k['pct_ext']:.2f}% do patrimônio", "tom": "info"},
        {"id": "resultado", "titulo": "Resultado de Mercado", "valor": k["resultado"],
         "formato": "moeda_sinal", "detalhe": painel.detalhe_resultado(k),
         "tom": painel.tom_resultado(k)},
        {"id": "renda", "titulo": "Renda Recebida (12M)", "valor": k["renda_12m"], "formato": "moeda",
         "detalhe": "Proventos dos últimos 12 meses", "tom": "alerta"},
        {"id": "dy", "titulo": "Dividend Yield (12M)", "valor": k["dy"], "formato": "percentual",
         "detalhe": "Renda 12m / Patrimônio atual", "tom": "invest"},
        {"id": "ativos", "titulo": "Nº de Ativos", "valor": k["num_ativos"], "formato": "inteiro",
         "detalhe": f"N efetivo: {k['n_efetivo']}", "tom": "texto"},
    ]
    itens, aviso_estado = painel.estado_carteira(carteira, k["n_efetivo"], k["pct_ext"])
    # Evolução: snapshots (fonte verificada) -> senão fluxo estrito -> senão vazio.
    evolucao = ler_fonte_verificada("evolução patrimonial", get_evolucao_patrimonial, None, avisos)
    tipo, nota = painel.nota_evolucao(evolucao, tem_cashflow=False)
    cashflow: list = []
    if tipo != "snapshots":
        cashflow = ler_fonte("fluxo de caixa mensal", get_cashflow_mensal_estrito, [], avisos) or []
        tipo, nota = painel.nota_evolucao(evolucao, tem_cashflow=bool(cashflow))
    if tipo == "snapshots":
        serie = painel.serie_snapshots(evolucao["snapshots"])
    elif tipo == "fluxo":
        serie = painel.evolucao_por_fluxo(cashflow, k["total"])
    else:
        serie = []
    return {
        "kpis": kpis,
        "estado": {"itens": itens, "aviso": aviso_estado},
        "evolucao": {"tipo": tipo, "nota": nota, "serie": serie},
        "radar": {"eixos": painel.radar_risco(carteira, k["n_efetivo"], k["pct_ext"]),
                  "legenda": painel.LEGENDA_RADAR},
        "acoes": painel.acoes_sugeridas(carteira, k["n_efetivo"], k["dy"]),
        "distribuicao": [{"nome": c["nome"], "valor": c["valor_mercado"], "cor": c.get("cor")}
                         for c in carteira.get("por_classe", [])],
        "nota": NOTA_FIM_DA_ABA,
        "avisos": avisos,
    }
