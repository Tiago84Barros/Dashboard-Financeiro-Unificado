"""Avaliação de Portfólio (EUA): a parte determinística da tela, sem LLM.

Regra única para ``views.analise_portfolio_us`` (Streamlit) e para a API web
(``api.empresas_americanas_avaliacao``). Aqui moram os números e os textos que
as duas telas mostram: os cards da carteira salva, a procedência da base, a
frase do câmbio, o cenário macro (controles, selo, cards e impulso por setor)
e a avaliação quantitativa. Nada aqui grava, registra lacuna ou chama LLM.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import pandas as pd

from core import us_lista_estudo
from core.b3_methodology import media_scores_comparaveis
from core.market_companies import translate_us_industry, translate_us_sector
from core.portfolio_report_us import CAMBIO_VELHO_DIAS, idade_do_cambio
from core.us_macro import (
    FONTE_OBSERVADO,
    FONTE_PREMISSA,
    USMacroSnapshot,
    evaluate_macro,
)

NOME_PADRAO = "Portfólio EUA Modelo"

TEXTO_INTRO = (
    "Julga a carteira criada na aba Criação de Portfólio como um todo — "
    "diversificação, concentração por ativo, indústria e setor, exposição a "
    "risco, geração de caixa e crescimento consolidados, qualidade contábil e "
    "adequação ao objetivo. Combina demonstrações SEC/US GAAP, o regime "
    "macroeconômico americano e interpretação LLM. Responde: esse conjunto "
    "forma uma carteira coerente, diversificada e defensável?"
)
TEXTO_SEM_CARTEIRA = (
    "Nenhum portfólio modelo salvo. Crie uma carteira na aba "
    "**🚀 Criação de Portfólio** e clique em **💾 Salvar como carteira padrão**."
)
TEXTO_FALHA_CARTEIRA = "Não foi possível carregar a carteira salva."
TEXTO_SEM_BASE_DOCUMENTAL = (
    "Sem base documental indexada para o mercado americano: a evidência vem "
    "do dossiê determinístico e dos indicadores de qualidade (Piotroski, Altman, "
    "Sloan), calculados em código sobre as demonstrações SEC."
)
TEXTO_SEM_CAMBIO = "Cotação USD/BRL não disponível na base."
CAMBIO_TITULO = "Carteira em dólares."
CAMBIO_TEXTO = (
    "Seu retorno em reais é o retorno do ativo combinado com a variação do "
    "câmbio — o USD/BRL é um segundo ativo embutido nesta carteira"
)

TITULO_MACRO = "🌐 Cenário Macroeconômico — Estados Unidos"
TITULO_CONTROLES = "⚙️ Ajustar o cenário macro usado na análise"
TEXTO_CENARIO_HIPOTETICO = (
    "Alterar qualquer valor transforma a leitura em cenário hipotético: "
    "o relatório passa a responder “e se”, não “como está” — e é marcado "
    "como premissa mesmo que haja série observada."
)
TEXTO_MACRO_INDISPONIVEL = "Cenário macro americano indisponível."
TEXTO_MACRO_PREMISSA = (
    "O cenário macro é premissa de simulação, não leitura de mercado: "
    "nenhuma série do FRED foi ingerida. Para usar dado observado, rode "
    "`python run_us_ingest.py macro --warehouse`."
)
LEGENDA_SETORES = "Impulso do regime por setor (-10 a +10)"
TITULO_QUANTITATIVA = "📐 Avaliação Quantitativa (determinística)"

# Controles do cenário macro: chave do USMacroSnapshot, rótulo, mínimo,
# máximo e passo — os mesmos do ``st.number_input`` da tela.
CAMPOS_MACRO: tuple[tuple[str, str, float, float, float], ...] = (
    ("fed_funds", "Fed funds (%)", 0.0, 12.0, 0.25),
    ("cpi_yoy", "CPI a/a (%)", -2.0, 15.0, 0.1),
    ("real_gdp_yoy", "PIB real a/a (%)", -5.0, 8.0, 0.1),
    ("unemployment", "Desemprego (%)", 2.0, 15.0, 0.1),
    ("yield_curve_10y_2y", "Curva 10a-2a (p.p.)", -3.0, 3.0, 0.05),
    ("high_yield_spread", "Spread high yield (p.p.)", 1.0, 20.0, 0.1),
)


def faixa(v: Any, hi: float, lo: float) -> str:
    """Modificador de cor do card por faixa: >=hi pos, <lo neg, senão neu."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "neu"
    return "pos" if v >= hi else ("neg" if v < lo else "neu")


def _card(rotulo: str, valor: str, sub: str, mod: str = "neu") -> dict[str, str]:
    return {"rotulo": rotulo, "valor": valor, "sub": sub, "mod": mod}


# ── Carteira salva ───────────────────────────────────────────────────────────

def metricas_salvas(model: Mapping[str, Any]) -> dict[str, Any]:
    """``metrics_json`` do modelo como dict (o banco pode devolver texto)."""
    metrics = model.get("metrics_json") or {}
    if isinstance(metrics, str):
        try:
            metrics = json.loads(metrics)
        except Exception:  # noqa: BLE001 - JSON ilegível vale como ausente
            metrics = {}
    return metrics if isinstance(metrics, dict) else {}


def traduzir_itens(items: list[dict]) -> None:
    """Setor e indústria do item no rótulo corrente, traduzido (em lugar)."""
    for it in items:
        it["setor"] = translate_us_sector(it.get("setor"), it.get("industria"))
        it["industria"] = translate_us_industry(it.get("industria") or it.get("setor"))


def nome_da_carteira(model: Mapping[str, Any]) -> str:
    return str(model.get("name") or NOME_PADRAO)


def cards_carteira(model: Mapping[str, Any]) -> list[dict[str, str]]:
    """Os quatro cards da carteira salva: empresas, ano-base, entrada, setores."""
    items = list(model.get("items") or [])
    if us_lista_estudo.e_do_estudo(model):
        return [
            _card("Fundos de índice", str(len(items)), "na carteira"),
            _card("Ano-base", str(model.get("ano_compra") or "—"), "ciclo de referência"),
            _card("Score de entrada", "—", "não se aplica a fundo"),
            _card("Setores", "—", "cada fundo reúne vários"),
        ]
    entrada = metricas_salvas(model).get("entry_score")
    if entrada is None and items:
        entrada = media_scores_comparaveis(items, "entry_score")
    setores = {str(it.get("setor") or "—") for it in items}
    return [
        _card("Empresas", str(len(items)), "na carteira"),
        _card("Ano-base", str(model.get("ano_compra") or "—"), "ciclo de referência"),
        _card("Score de entrada",
              f"{float(entrada):.1f}" if entrada is not None else "—",
              "média das selecionadas", faixa(entrada, 60, 40)),
        _card("Setores", str(len(setores)), "diversificação por setor"),
    ]


def ticker_do_item(it: Mapping[str, Any]) -> str:
    return str(it.get("ticker") or it.get("symbol") or "")


def itens_por_peso(items: list[dict]) -> list[dict]:
    """Itens do maior para o menor peso, como a grade de logos."""
    return sorted(items, key=lambda x: -float(x.get("weight") or 0))


def texto_peso(peso: float) -> str:
    return f"{peso * 100:.1f}%"


# ── Procedência e câmbio ─────────────────────────────────────────────────────

def texto_base(status: Mapping[str, Any]) -> str:
    """De quando é o dado que sustenta a leitura: modo, ingestão e universo."""
    modo_txt = {"warehouse": "warehouse local completo",
                "snapshot": "vitrine publicada"}.get(
        str(status.get("mode") or ""), "origem não identificada")
    ultima = status.get("last_update")
    return (
        f"Base: {modo_txt}"
        + (f"; última ingestão {str(ultima)[:19]}" if ultima else
           "; data de ingestão não informada")
        + (f"; universo {status['companies']} empresas" if status.get("companies") else "")
    )


def usd_brl_da_base() -> tuple[float | None, object]:
    """Última cotação USD/BRL do banco unificado (asset_quotes) e a data dela.

    Número real, não estimativa: a exposição cambial só é dizível se a taxa
    tiver origem. A data vai junto porque a última linha da tabela pode ser de
    semanas atrás, e sem ela a tela e o prompt a liam como a taxa de hoje.
    Sem a cotação, ``(None, None)`` e o relatório declara a ausência.
    """
    try:
        from sqlalchemy import text

        from core.database import get_engine
        engine = get_engine()
        if engine is None:
            return None, None
        with engine.connect() as conn:
            linha = conn.execute(text("""
                SELECT q.close, q.date
                FROM asset_quotes q
                JOIN assets a ON a.id = q.asset_id
                WHERE UPPER(a.ticker) IN ('USDBRL', 'USDBRL=X', 'USD/BRL')
                ORDER BY q.date DESC
                LIMIT 1
            """)).first()
        if linha is None or linha[0] is None:
            return None, None
        return float(linha[0]), linha[1]
    except Exception:  # noqa: BLE001 - câmbio é contexto, não bloqueio
        return None, None


def referencia_cambio(taxa: float | None, data, hoje=None) -> str:
    """Fim da frase do câmbio: taxa e data do fechamento, marcando a velha."""
    if not taxa:
        return "."
    idade = idade_do_cambio(data, hoje=hoje)
    if idade is None:
        return f" (referência na base: R$ {taxa:.2f}, sem data do fechamento)."
    quando = f"{pd.Timestamp(data):%d/%m/%Y}"
    if idade > CAMBIO_VELHO_DIAS:
        return (f" (referência na base: R$ {taxa:.2f}, fechamento de {quando} — "
                f"{idade} dias atrás, não é a taxa de hoje).")
    return f" (referência na base: R$ {taxa:.2f}, fechamento de {quando})."


# ── Cenário macro ────────────────────────────────────────────────────────────

def texto_macro_observado(as_of: Any) -> str:
    return ("Regime macro com séries oficiais (FRED) ingeridas no warehouse; "
            f"data-base {as_of or 'não informada'}.")


def base_macro(observado: Mapping[str, Any]) -> dict[str, float]:
    """Valor de partida de cada controle: a série observada ou a premissa."""
    padrao = USMacroSnapshot()
    return {chave: float(observado.get(chave, getattr(padrao, chave)))
            for chave, *_ in CAMPOS_MACRO}


def controles_macro(observado: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Os seis controles com o valor de partida, para a interface desenhar."""
    base = base_macro(observado)
    return [{"chave": chave, "rotulo": rotulo, "minimo": lo, "maximo": hi,
             "passo": passo, "valor": base[chave]}
            for chave, rotulo, lo, hi, passo in CAMPOS_MACRO]


def validar_escolha(brutos: Mapping[str, object]) -> dict[str, float]:
    """Valores digitados nos controles, conferidos contra mínimo e máximo.

    Só as chaves dos controles valem; ``ValueError`` para chave desconhecida,
    número ilegível ou fora da faixa (a API devolve 422)."""
    faixas = {chave: (lo, hi) for chave, _r, lo, hi, _p in CAMPOS_MACRO}
    saida: dict[str, float] = {}
    for chave, bruto in brutos.items():
        if chave not in faixas:
            raise ValueError(f"controle desconhecido: {chave}")
        try:
            valor = float(str(bruto))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{chave}: número inválido") from exc
        lo, hi = faixas[chave]
        if not (lo <= valor <= hi):  # NaN também cai aqui
            raise ValueError(f"{chave}: fora da faixa {lo} a {hi}")
        saida[chave] = valor
    return saida


def avaliar_macro(observado: Mapping[str, Any],
                  escolhido: Mapping[str, float] | None = None) -> dict[str, Any]:
    """Regime macro: prefere série observada; premissa só quando não há dado.

    ``escolhido`` são os controles mexidos pelo usuário; o que faltar fica no
    valor de partida. Mexeu num controle → deixa de ser observação e vira
    cenário. Manter o rótulo "observado" depois de o usuário alterar o número
    seria pior que não ter rótulo nenhum.
    """
    base = base_macro(observado)
    escolhido = {k: float((escolhido or {}).get(k, base[k])) for k in base}
    tem_observado = bool(observado)
    intacto = all(abs(escolhido[k] - float(base[k])) < 1e-9 for k in escolhido)
    fonte = FONTE_OBSERVADO if (tem_observado and intacto) else FONTE_PREMISSA
    return evaluate_macro(USMacroSnapshot(
        **escolhido, fonte=fonte,
        as_of=observado.get("as_of") if fonte == FONTE_OBSERVADO else None,
    ))


def selo_macro(macro: Mapping[str, Any]) -> dict[str, Any]:
    if macro.get("observado"):
        return {"observado": True,
                "texto": "📡 observado" + (f" · {macro.get('as_of')}" if macro.get("as_of") else "")}
    return {"observado": False, "texto": "📐 premissa de simulação"}


def cards_macro(macro: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Cinco indicadores e o regime; ``cor`` True/False/None (sobe, desce, neutro)."""
    e = macro.get("inputs") or {}
    cor_regime = {"favorável": True, "adverso": False}.get(macro.get("tone", "neutro"))
    return [
        {"rotulo": "Fed funds", "valor": f"{e.get('fed_funds', 0):.2f}%",
         "sub": "taxa de política monetária", "cor": None},
        {"rotulo": "CPI a/a", "valor": f"{e.get('cpi_yoy', 0):.2f}%",
         "sub": "inflação ao consumidor", "cor": None},
        {"rotulo": "PIB real a/a", "valor": f"{e.get('real_gdp_yoy', 0):.2f}%",
         "sub": "atividade", "cor": None},
        {"rotulo": "Desemprego", "valor": f"{e.get('unemployment', 0):.2f}%",
         "sub": "mercado de trabalho", "cor": None},
        {"rotulo": "Curva 10a-2a", "valor": f"{e.get('yield_curve_10y_2y', 0):+.2f} p.p.",
         "sub": "inclinação da curva", "cor": None},
        {"rotulo": "Regime", "valor": f"{macro.get('score', 0):.0f}/100",
         "sub": str(macro.get("regime", "—")), "cor": cor_regime},
    ]


def impulsos_por_setor(macro: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Impulso do regime por setor, do maior para o menor, rótulo traduzido."""
    impactos = macro.get("sector_impacts") or {}
    return [{"setor": translate_us_sector(setor), "valor": float(valor),
             "texto": f"{translate_us_sector(setor)} {valor:+.1f}"}
            for setor, valor in sorted(impactos.items(), key=lambda kv: -kv[1])]


# ── Avaliação quantitativa ───────────────────────────────────────────────────

def avaliacao_quantitativa(items: list[dict], scored: pd.DataFrame | None,
                           macro: Mapping[str, Any]) -> dict[str, Any]:
    """Roda a avaliação determinística sobre a carteira SALVA."""
    if not items or scored is None or scored.empty:
        return {}
    try:
        from core.us_portfolio_analysis import evaluate_portfolio
        holdings = pd.DataFrame([
            {"symbol": ticker_do_item(it).upper(),
             "weight": float(it.get("weight") or 0) * 100.0}
            for it in items
        ])
        return evaluate_portfolio(holdings, scored, dict(macro)) or {}
    except Exception:  # noqa: BLE001 - camada determinística não bloqueia a aba
        return {}


def cards_avaliacao(avaliacao: Mapping[str, Any]) -> list[dict[str, str]]:
    """Os quatro cards da avaliação; vazio quando ela não fechou."""
    if not avaliacao or not avaliacao.get("ok"):
        return []
    ajuste = avaliacao.get("macro_adjustment", 0)
    return [
        _card("Pontuação consolidada", f"{avaliacao.get('adjusted_score', 0):.1f}/100",
              f"macro {ajuste:+.1f} · {avaliacao.get('classification', '—')}",
              faixa(avaliacao.get("adjusted_score"), 60, 45)),
        _card("Diversificação", f"{avaliacao.get('diversification_score', 0):.0f}/100",
              f"{avaliacao.get('effective_assets', 0):.1f} ativos efetivos",
              faixa(avaliacao.get("diversification_score"), 60, 40)),
        _card("Maior setor", f"{avaliacao.get('max_sector_weight', 0):.1f}%",
              "concentração setorial máxima",
              "neg" if avaliacao.get("max_sector_weight", 0) > 35 else "neu"),
        _card("Cobertura pontuada", f"{avaliacao.get('coverage_weight', 0):.1f}%",
              "do peso com score válido",
              "pos" if avaliacao.get("coverage_weight", 0) >= 90 else "neg"),
    ]


def alertas_avaliacao(avaliacao: Mapping[str, Any]) -> list[str]:
    if not avaliacao or not avaliacao.get("ok"):
        return []
    return [str(a) for a in avaliacao.get("alerts", [])]


def texto_sem_pontuacao(avaliacao: Mapping[str, Any]) -> str | None:
    """Aviso dos itens sem score no universo; None quando todos têm."""
    if not avaliacao or not avaliacao.get("ok"):
        return None
    ausentes = avaliacao.get("missing") or []
    if not ausentes:
        return None
    return ("Sem pontuação no universo: " + ", ".join(map(str, ausentes))
            + " — é lacuna de cobertura do warehouse, não qualidade ruim.")
