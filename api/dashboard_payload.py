"""Monta o JSON do Dashboard Geral para o piloto web.

Chama as mesmas funções de ``core/`` que ``views/dashboard_geral.py::render``
chama, e as mesmas contas de ``core.dashboard_geral_calc``. Nada aqui lê ou
escreve em banco por conta própria. Números vão crus; o formato é do front.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from api.comum import TelaIndisponivel
from core.controle import get_gastos_categoria_anual_estrito, get_historico_anual
from core.controle_indicadores import indicadores_caixa
from core.dashboard_geral_calc import (
    POUPANCA_META,
    ROTULO_STATUS_CAIXA,
    leitura_do_mes,
    maior_posicao,
    maiores_posicoes,
    mes_parcial_ate,
    n_efetivo,
    portfolio_position_label,
    rotulo_do_periodo,
    rotulo_fonte,
    rotulo_mes_curto,
    rotulo_taxa,
    short_asset_label,
    split_br_ext,
    tom_rentabilidade,
    tom_saldo,
    tom_taxa,
    top5_pct,
)
from core.financeiro import get_visao_geral, patrimonio_investido_confiavel
from core.investimentos import (
    get_carteira,
    get_cashflow_mensal_estrito,
    get_evolucao_patrimonial,
)
from core.secoes_app import visiveis_da_sessao

_CAIXA = "controle_financeiro"
_CARTEIRA = "investimentos"
_META_POUPANCA = float(POUPANCA_META)
# Mesmo fuso da tela do Streamlit (views/dashboard_geral.py::render).
_FUSO = "America/Cayenne"


class DashboardIndisponivel(TelaIndisponivel):
    """A fonte base (visão geral) não respondeu: sem ela não há painel."""


_STATUS_COM_ERRO = frozenset({"error", "real_error"})


def _meses_por_ativo(snapshots: list, campo: str) -> str:
    """``"TPRE2029 (jun/23 a ago/26, 39 meses); LCI (jun/26, 1 mês)"`` — igual à tela Streamlit."""
    por_ativo: dict[str, list[str]] = {}
    for s in snapshots:
        for tk in s.get(campo) or []:
            por_ativo.setdefault(str(tk), []).append(str(s.get("label")))
    partes = []
    for tk in sorted(por_ativo):
        meses = por_ativo[tk]
        faixa = meses[0] if len(meses) == 1 else f"{meses[0]} a {meses[-1]}"
        partes.append(f"{tk} ({faixa}, {len(meses)} {'mês' if len(meses) == 1 else 'meses'})")
    return "; ".join(partes)


def avisos_cobertura_historica(evolucao: dict, snapshots: list) -> list[str]:
    """Lacunas da série histórica, com a mesma redação da aba de Investimentos.

    Sem isto o gráfico mostra totais parciais do passado ao lado do total
    consolidado de hoje, e o salto parece crescimento.
    """
    out: list[str] = []
    if evolucao.get("exterior_historico_ok") is False:
        out.append("Não foi possível recompor o exterior (Nomad) nos meses passados; "
                   "só o ponto de hoje o inclui.")
    sem_cotacao = [
        f"{s.get('label')} ({', '.join(str(t) for t in s['exterior_sem_preco'])})"
        for s in snapshots if s.get("exterior_sem_preco")
    ]
    if sem_cotacao:
        out.append("Exterior sem cotação na data, fora da soma: " + "; ".join(sem_cotacao) + ".")
    if evolucao.get("procedencia") == "negociacoes":
        if evolucao.get("tesouro_historico_ok") is False:
            out.append("Não foi possível remontar o Tesouro Direto nos meses passados; "
                       "só o ponto de hoje o inclui.")
        sem_preco = _meses_por_ativo(snapshots, "sem_preco")
        if sem_preco:
            out.append("Sem fechamento da B3 no mês, avaliado pelo custo: " + sem_preco + ".")
        a_custo = _meses_por_ativo(snapshots, "a_custo")
        if a_custo:
            out.append("Sem preço publicado no mês (renda fixa, ou Tesouro antes da série "
                       "do Tesouro Transparente), avaliado pelo custo: " + a_custo + ".")
    sem_custo = [str(s.get("label")) for s in snapshots if s.get("valor_investido") is None]
    if sem_custo:
        out.append(
            f"Valor Investido sem linha em {len(sem_custo)} foto(s) "
            f"({sem_custo[0]} a {sem_custo[-1]}): o relatório da corretora não "
            "trouxe o custo de todas as posições, e uma soma parcial pareceria "
            "custo menor que o real."
        )
    return out


def _ler(nome: str, leitor: Callable[[], Any], padrao: Any, avisos: list[str]) -> Any:
    """Lê uma fonte. Se falhar, devolve o padrão e NOMEIA a falha em `avisos`.

    Os leitores de `core/` costumam capturar a própria exceção e devolver um dict
    com `data_source` "error"/"real_error" (e zeros de enfeite). Isso também é
    falha: vai para `avisos` e a fonte vira o padrão vazio, nunca zero como se
    fosse resultado. Os `avisos_dados` do leitor sobem sempre, com falha ou não.
    """
    try:
        lido = leitor()
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        avisos.append(f"Fonte indisponível: {nome} ({type(exc).__name__}).")
        return padrao
    if not isinstance(lido, dict):
        return lido
    falhou = lido.get("data_source") in _STATUS_COM_ERRO
    if falhou:
        motivo = lido.get("error_message") or lido.get("error") or "o leitor devolveu erro"
        avisos.append(f"Fonte indisponível: {nome} ({motivo}).")
    # Leitura que deu certo, mas com ressalva (cotação velha, câmbio ausente...),
    # também declara: o painel não pode chamar de "Dados reais" sem dizer a ressalva.
    for extra in lido.get("avisos_dados") or []:
        if str(extra) not in avisos:
            avisos.append(str(extra))
    return padrao if falhou else lido


def _f(valor: Any) -> float:
    return float(valor or 0.0)


def _f_ou_none(valor: Any) -> float | None:
    """`float()` que preserva `None` (ausência não é zero). O core pode mandar `Decimal`."""
    return None if valor is None else float(valor)


def _rotulo_mes(h: dict) -> str:
    return rotulo_mes_curto(h["ano"], h["mes"])


def montar_dashboard(hoje: date | None = None, areas: frozenset[str] | None = None) -> dict:
    hoje = hoje or datetime.now(ZoneInfo(_FUSO)).date()
    areas = visiveis_da_sessao() if areas is None else areas
    tem_caixa = _CAIXA in areas
    tem_carteira = _CARTEIRA in areas
    avisos: list[str] = []

    try:
        d = get_visao_geral()
    except Exception as exc:  # noqa: BLE001
        raise DashboardIndisponivel(f"Visão geral indisponível ({type(exc).__name__}).") from exc

    # None = consulta falhou. [] seria "mês sem lançamento" e viraria aporte zero.
    hist_lido = _ler("fluxo de caixa mensal", get_cashflow_mensal_estrito, None, avisos) if tem_caixa else []
    aportes_lidos = hist_lido is not None
    hist_cashflow = hist_lido if aportes_lidos else []
    hist_anual = (
        _ler("histórico anual", get_historico_anual, {}, avisos) if tem_caixa or tem_carteira else {}
    )
    carteira = _ler("carteira", get_carteira, {}, avisos) if tem_carteira else {}
    evolucao = _ler("evolução patrimonial", get_evolucao_patrimonial, {}, avisos) if tem_carteira else {}
    cats = (
        _ler("categorias de despesa", lambda: get_gastos_categoria_anual_estrito(hoje.year), [], avisos)
        if tem_caixa else []
    )

    cur = next((h for h in hist_cashflow if h["ano"] == hoje.year and h["mes"] == hoje.month), None)
    receitas = cur["receitas"] if cur else d["fluxo_mes"]["receitas"]
    despesas = cur["despesas"] if cur else d["fluxo_mes"]["despesas"]
    aportes = cur.get("investimentos", 0.0) if cur else (0.0 if aportes_lidos else None)
    mes_corrente = cur is not None or not tem_caixa

    pat = d["patrimonio"]
    ind = indicadores_caixa(receitas, despesas, aportes or 0.0)
    # Sem os aportes não há taxa de poupança nem como saber se eles passaram da
    # sobra: só o déficit (receitas < despesas) continua certo.
    status = ind["status"] if aportes is not None or ind["status"] == "deficit" else None
    taxa = (ind["poupanca_alocada_pct"] or 0.0) if aportes is not None else None
    de_caixa_anterior = bool(ind["poupanca_de_caixa_anterior"]) and aportes is not None
    # Sem carteira, ou com o core dizendo que a rentabilidade não é calculável,
    # o número fica ausente: zero verde seria um resultado que não existe.
    rentab_ok = bool(carteira) and carteira.get("rentabilidade_total_disponivel", True) is not False
    rentab = _f_ou_none(carteira.get("rentabilidade_total_pct")) if rentab_ok else None
    portfolio = d.get("portfolio") or {}
    prov_mes, prov_ano = portfolio.get("dividendos_mes"), portfolio.get("dividendos_ano")
    indisponivel = prov_mes is None or prov_ano is None
    fonte_rotulo, fonte_tom = rotulo_fonte(d.get("data_source", "mock"))

    patrimonio_investido = patrimonio_investido_confiavel(carteira, pat) if tem_carteira else None
    parcial = mes_parcial_ate(mes_corrente, hoje)

    fora_do_total = (pat.get("fora_do_total") or []) if tem_carteira else []
    if fora_do_total:
        avisos.append("Fora do patrimônio por falta de câmbio válido: " + ", ".join(fora_do_total) + ".")

    hist6 = sorted(hist_cashflow, key=lambda h: (h["ano"], h["mes"]))[-6:]
    total_cats = sum(_f(c["gasto"]) for c in cats)
    anos = hist_anual.get("anos", []) if hist_anual else []
    por_ano = hist_anual.get("por_ano", {}) if hist_anual else {}

    posicoes = carteira.get("posicoes", []) if carteira else []
    total_mercado = _f(carteira.get("total_mercado")) if carteira else 0.0
    br, ext = split_br_ext(posicoes)
    maior = maior_posicao(posicoes)
    snapshots = evolucao.get("snapshots", []) if isinstance(evolucao, dict) else []
    if tem_carteira and posicoes and not snapshots and evolucao:
        avisos.append("Evolução patrimonial sem snapshots suficientes.")
    if tem_carteira and isinstance(evolucao, dict) and snapshots:
        for extra in avisos_cobertura_historica(evolucao, snapshots):
            if extra not in avisos:
                avisos.append(extra)

    return {
        "meta": {
            "periodo": rotulo_do_periodo(mes_corrente, d, hoje),
            "data_source": d.get("data_source", "mock"),
            "fonte_rotulo": fonte_rotulo,
            "fonte_tom": fonte_tom,
            "parcial_ate": parcial.isoformat() if parcial else None,
            "tem_caixa": tem_caixa,
            "tem_carteira": tem_carteira,
        },
        "kpis": {
            "patrimonio_investido": {
                "valor": patrimonio_investido,
                "num_ativos": int(carteira.get("num_ativos") or 0) if carteira else 0,
            },
            "saldo_mes": {
                "valor": _f(ind["saldo"]),
                "status": status,
                "rotulo_status": (
                    ROTULO_STATUS_CAIXA[status] if status else "situação indisponível: aportes não lidos"
                ),
                "tom": tom_saldo(status) if status else "info",
            },
            "taxa_poupanca": {
                "valor": taxa,
                "meta": _META_POUPANCA,
                "sobra": _f(ind["saldo"]),
                "aportes": None if aportes is None else _f(aportes),
                "no_teto": aportes is not None and bool(ind["poupanca_no_teto"]),
                "rotulo_status": (
                    "indisponível: aportes não lidos" if taxa is None
                    else rotulo_taxa(taxa, de_caixa_anterior)
                ),
                "tom": "info" if taxa is None else tom_taxa(taxa, de_caixa_anterior),
            },
            "rentabilidade": {
                "valor": rentab, "tom": "info" if rentab is None else tom_rentabilidade(rentab),
            },
            "proventos": {
                "mes": None if indisponivel else float(prov_mes),
                "ano": None if indisponivel else float(prov_ano),
            },
        },
        "leitura_mes": leitura_do_mes(status) if tem_caixa and status else None,
        "historico_6m": [
            {
                "rotulo": _rotulo_mes(h), "ano": h["ano"], "mes": h["mes"],
                "receitas": _f(h["receitas"]), "despesas": _f(h["despesas"]),
                "investimentos": _f(h.get("investimentos")),
            }
            for h in hist6
        ],
        "categorias_ano": {
            "ano": hoje.year,
            "itens": [
                {
                    "nome": str(c["nome"]), "gasto": _f(c["gasto"]),
                    "pct": _f(c["gasto"]) / total_cats * 100 if total_cats else 0.0,
                }
                for c in cats
            ],
        },
        "ano_a_ano": [
            {
                "ano": a, "receitas": _f(por_ano[a]["receitas"]),
                "despesas": _f(por_ano[a]["despesas"]),
                "investimentos": _f(por_ano[a].get("investimentos")),
            }
            for a in anos
        ],
        "raio_x": {
            "metricas": {
                "rentabilidade": rentab,
                "pct_exterior": (ext / total_mercado * 100) if total_mercado else 0.0,
                "valor_exterior": ext,
                "n_efetivo": n_efetivo(posicoes),
                "top5_pct": top5_pct(posicoes),
                "maior_posicao": (
                    {
                        "rotulo": short_asset_label(portfolio_position_label(maior), 24),
                        "pct": _f(maior.get("pct_carteira")),
                    }
                    if maior else None
                ),
            },
            "classes": [
                {
                    "nome": c["nome"], "valor": _f(c["valor"]),
                    "pct": _f(c.get("pct_carteira")), "cor": c.get("cor"),
                }
                for c in (d.get("classes_ativo") or [])
            ] if tem_carteira else [],
            "br_ext": {"brasil": br, "exterior": ext},
            "top_posicoes": [
                {
                    "rotulo": short_asset_label(portfolio_position_label(p)),
                    "ticker": str(p.get("ticker") or ""),
                    "classe": str(p.get("classe") or ""),
                    "valor": _f(p.get("valor_mercado")),
                    "pct": _f(p.get("pct_carteira")),
                    "cor": p.get("cor"),
                }
                for p in maiores_posicoes(posicoes, 10)
            ],
            "evolucao": [
                {
                    "rotulo": s.get("label"),
                    "mercado": _f(s.get("valor_mercado")),
                    "investido": _f_ou_none(s.get("valor_investido")),
                }
                for s in snapshots
            ],
        },
        "avisos": avisos,
    }
