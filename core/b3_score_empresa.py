"""Score e dossiê da empresa B3 fora do Streamlit.

A seção "🏆 Score e critérios de avaliação" da Análise de Empresa B3 nasceu na
view (``views/empresas_b3.py``). A API da web não importa ``views/``; por isso
a conta mora aqui e as duas telas chamam a mesma função:

* ``pontuar_contra_pares`` — grupo comparável, as seis trilhas e a nota do
  motor oficial (a mesma da Criação de Portfólio), com as degradações
  nomeadas em ``attrs["degradacoes"]``;
* ``leitura_trilhas`` e ``tabela_criterios`` — tese, condições de invalidação
  e a tabela de critérios avançados;
* ``bloco_score_b3`` — o pacote em dicionário simples que a API devolve.

A view continua desenhando (``aviso_lacuna``/``detalhe_tecnico`` ficam lá);
aqui não há nenhuma chamada de tela.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

import core.b3_data as _db
import core.data_quality as _dq
from core.b3_methodology import SCORE_VERSION
from core.b3_renda_sustentavel import enrich_decision_universe
from core.b3_score_universo import _degradacoes, _get_pesos_setor, _score_universo
from core.b3_slopes import enrich_com_slopes

logger = logging.getLogger(__name__)

NOTA_FORTE = 65.0
NOTA_FRACA = 40.0
MAX_EVENTOS = 6


def _universo_com_atual(ticker: str, mult: pd.Series, df_set: pd.DataFrame) -> pd.DataFrame:
    universo = _db.load_multiplos_todos()
    if universo is None:
        universo = pd.DataFrame()
    universo = universo.copy()
    if universo.empty:
        universo = pd.DataFrame([mult.to_dict()]) if not mult.empty else pd.DataFrame()
    if "Ticker" not in universo.columns:
        universo["Ticker"] = ""
    universo["Ticker"] = (
        universo["Ticker"].astype(str).str.replace(".SA", "", regex=False)
        .str.strip().str.upper()
    )

    # O snapshot individual é o mais recente e prevalece sobre a linha do universo.
    atual = mult.to_dict() if not mult.empty else {}
    atual["Ticker"] = ticker
    if ticker in set(universo["Ticker"]):
        idx = universo.index[universo["Ticker"] == ticker][0]
        for campo, valor in atual.items():
            universo.loc[idx, campo] = valor
    else:
        universo = pd.concat([universo, pd.DataFrame([atual])], ignore_index=True)

    meta_cols = [c for c in ("ticker", "SETOR", "SUBSETOR", "SEGMENTO") if c in df_set]
    if "ticker" in meta_cols:
        meta = df_set[meta_cols].copy().rename(columns={"ticker": "Ticker"})
        meta["Ticker"] = meta["Ticker"].astype(str).str.replace(".SA", "", regex=False).str.upper()
        meta = meta.drop_duplicates("Ticker")
        universo = universo.drop(columns=[c for c in ("SETOR", "SUBSETOR", "SEGMENTO")
                                           if c in universo.columns], errors="ignore")
        universo = universo.merge(meta, on="Ticker", how="left")
    return universo


def _grupo_comparavel(universo: pd.DataFrame, alvo: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    if alvo.empty:
        return universo, "universo B3"
    for coluna, rotulo in (
        ("SEGMENTO", "segmento"), ("SUBSETOR", "subsetor"), ("SETOR", "setor")
    ):
        if coluna not in universo.columns:
            continue
        valor = alvo.iloc[0].get(coluna)
        if pd.isna(valor) or not str(valor).strip() or str(valor) == "—":
            continue
        candidatos = universo[universo[coluna] == valor]
        if candidatos["Ticker"].nunique() >= 4:
            return candidatos.copy(), f"{rotulo} {valor}"
    return universo, "universo B3"


def pontuar_contra_pares(
    ticker: str,
    mult: pd.Series,
    df_set: pd.DataFrame,
    *,
    score_universo: Callable[..., pd.DataFrame] | None = None,
    enriquecer_slopes: Callable[..., pd.DataFrame] | None = None,
    enriquecer_evidencia: Callable[..., pd.DataFrame] | None = None,
) -> tuple[pd.Series, str]:
    """Monta o grupo comparável e calcula as seis trilhas do painel individual.

    Os três chamáveis são injetáveis para a view passar os seus nomes de
    módulo (pontos de troca dos testes antigos); sem eles, valem os de core.
    """
    from core.b3_company_score import score_cross_section

    score_universo = score_universo or _score_universo
    enriquecer_slopes = enriquecer_slopes or enrich_com_slopes
    enriquecer_evidencia = enriquecer_evidencia or enrich_decision_universe

    universo = _universo_com_atual(ticker, mult, df_set)
    alvo = universo[universo["Ticker"] == ticker]
    pares, referencia = _grupo_comparavel(universo, alvo)

    pares = pares.drop_duplicates("Ticker").reset_index(drop=True)
    tickers = tuple(pares["Ticker"].dropna().astype(str).tolist())
    historicos: dict[str, pd.DataFrame] = {}
    # Degradações do dossiê (INF-M4): viajam em ``attrs`` da linha devolvida
    # e a tela as nomeia ao lado da nota, que traz "Metodologia B3 <versão>".
    degradacoes: list[dict] = []
    try:
        historicos = _db.load_multiplos_historico_batch(tickers)
        pares = enriquecer_slopes(pares, historicos)
        pares = enriquecer_evidencia(pares, historicos, tickers)
    except Exception as exc:  # noqa: BLE001 - segue com crescimento neutro, mas nomeado
        # O score continua calculável com crescimento neutro e cobertura
        # reduzida — só não pode parecer que usou o histórico.
        logger.exception("Histórico dos pares de %s falhou no dossiê B3", ticker)
        degradacoes.append({
            "codigo": "tela.b3.dossie_sem_historico",
            "mensagem": (f"Histórico dos pares indisponível ({type(exc).__name__}): "
                         "crescimento e evidência histórica entraram neutros na nota."),
        })

    scored = score_cross_section(pares)
    linha = scored[scored["Ticker"] == ticker].copy()
    if linha.empty:
        # NaN, não 50: 50 é a mediana do corte, e classification(50) devolve
        # "Neutra" — um veredito de que a empresa é mediana. Sem nenhum par
        # apurado não há veredito nenhum, e é isso que a tela precisa dizer
        # (achado A-103).
        return (pd.Series({"Ticker": ticker, "score": float("nan"), "coverage": 0.0}),
                referencia)

    # A nota principal continua sendo calculada pelo motor oficial da B3. As
    # seis trilhas são uma decomposição diagnóstica para o radar, não um score
    # concorrente com o ranking já utilizado na Criação de Portfólio.
    try:
        setor_alvo = str(alvo.iloc[0].get("SETOR") or "") if not alvo.empty else ""
        pesos = _get_pesos_setor(setor_alvo)
        oficial = score_universo(
            pares, list(tickers), pesos, historicos,
            group_col_prefer="SEGMENTO",
        )
        nota = pd.to_numeric(
            oficial.loc[oficial["Ticker"] == ticker, "score"], errors="coerce"
        )
        if not nota.empty and np.isfinite(float(nota.iloc[0])):
            linha.loc[:, "score"] = float(nota.iloc[0])
        else:
            # O motor rodou mas não deu nota finita a este ticker: a tela fica
            # com a média das trilhas — a mesma troca de nota que a exceção
            # abaixo já nomeia. Cair calado nela rotularia como "Metodologia
            # B3 <versão>" uma nota que não é a do ranking.
            logger.warning("Motor oficial do score B3 sem nota finita para %s", ticker)
            degradacoes.append({
                "codigo": "tela.b3.dossie_nota_das_trilhas",
                "mensagem": (f"Motor oficial do score não produziu nota finita para "
                             f"{ticker}: a nota exibida é a média das seis trilhas, "
                             "não a nota do ranking."),
            })
        degradacoes.extend(_degradacoes(oficial))
    except Exception as exc:  # noqa: BLE001 - troca de nota precisa ser nomeada
        # Em indisponibilidade pontual do motor completo, a média das trilhas
        # mantém o painel utilizável — mas é OUTRA nota, não a do ranking da
        # Criação de Portfólio, e a tela dizia "Metodologia B3 <versão>" do mesmo jeito.
        logger.exception("Motor oficial do score B3 falhou no dossiê de %s", ticker)
        degradacoes.append({
            "codigo": "tela.b3.dossie_nota_das_trilhas",
            "mensagem": (f"Motor oficial do score indisponível ({type(exc).__name__}): "
                         f"a nota de {ticker} é a média das seis trilhas, não a "
                         "nota do ranking."),
        })
    out = linha.iloc[0].copy()
    out.attrs["degradacoes"] = degradacoes
    return out, f"{referencia} · {len(pares)} empresa(s)"


# ── Formatação e leitura (sem tela) ──────────────────────────────────────────

def metric_decimal_pct(mult: pd.Series, key: str) -> str:
    try:
        value = float(mult.get(key))
        if not np.isfinite(value):
            return "—"
        return f"{value * 100.0:.1f}%"
    except (TypeError, ValueError):
        return "—"


def fmt_pontuacao(valor: object) -> str:
    """Nota em `x/100`, ou travessão quando não há nota — nunca "nan/100"."""
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return "—"
    return f"{numero:.1f}/100" if np.isfinite(numero) else "—"


def retorno_fco(mult: pd.Series) -> str:
    """Card "Retorno do fluxo de caixa operacional": o inverso de P/FCO."""
    try:
        p_fco = float(mult.get("P_FCO"))
    except (TypeError, ValueError):
        return "—"
    return f"{100 / p_fco:.1f}%" if np.isfinite(p_fco) and p_fco > 0 else "—"


def trilhas_observadas(score_row, labels: dict[str, str]) -> list[tuple[str, float]]:
    """(rótulo, nota) das trilhas com nota; ausência fica de fora.

    0,0 é a pior posição entre os pares (percentil mínimo com cobertura
    cheia), não ausência — ``float(x or 50)`` a exibia como nota neutra no
    radar, na tese e na tabela de critérios.
    """
    out = []
    for coluna, rotulo in labels.items():
        valor = _dq.to_float(score_row.get(coluna))
        if valor is not None:
            out.append((rotulo, valor))
    return out


def leitura_trilhas(score_row) -> tuple[list[str], list[str]]:
    """Tese (pontos fortes) e condições de invalidação, lidas das trilhas."""
    from core.b3_company_score import TRACK_LABELS

    fortes: list[str] = []
    invalidacoes: list[str] = []
    trilhas = trilhas_observadas(score_row, TRACK_LABELS)
    for trilha, valor in trilhas:
        if valor >= NOTA_FORTE:
            fortes.append(f"{trilha}: {valor:.1f}/100 entre os pares.")
        elif valor < NOTA_FRACA:
            invalidacoes.append(f"{trilha}: {valor:.1f}/100; exige acompanhamento.")
    if not trilhas:
        fortes.append("Sem nota por trilha para este ativo.")
    elif not fortes:
        fortes.append("Nenhuma trilha superou 65 pontos; a leitura permanece equilibrada.")
    if not invalidacoes:
        invalidacoes.append("Reavaliar se fundamentos, preço ou cobertura se deteriorarem.")
    return fortes, invalidacoes


def tabela_criterios(score_row) -> list[dict[str, Any]]:
    """Linhas da tabela "Critérios avançados da classificação"."""
    from core.b3_company_score import FACTOR_TRACKS, TRACK_LABELS

    criterios = []
    for coluna, trilha in TRACK_LABELS.items():
        key = coluna.removeprefix("score_")
        criterios.append({
            "Trilha": trilha,
            "Pontuação": _dq.to_float(score_row.get(coluna)),
            "Cobertura (%)": float(score_row.get(f"coverage_{key}", 0) or 0),
            "Indicadores B3": ", ".join(nome for nome, _ in FACTOR_TRACKS[key]),
        })
    return criterios


def texto_cobertura_da_nota(referencia: str, score_row) -> str:
    return (f"Classificação relativa a {referencia}, com "
            f"{float(score_row.get('coverage', 0)):.0f}% de cobertura. "
            "Ausências ficam neutras e reduzem a cobertura.")


def texto_metodologia() -> str:
    return f"Metodologia B3 {SCORE_VERSION}."


# ── Pacote para a API ────────────────────────────────────────────────────────

def _flags(dossie: dict) -> dict[str, list[str]]:
    from core.dossie_b3 import (
        SEVERIDADE_COBERTURA,
        SEVERIDADE_CONTEXTO,
        SEVERIDADE_RISCO,
        agrupa_flags_por_severidade,
    )

    grupos = agrupa_flags_por_severidade(dossie.get("red_flags"))
    return {"risco": list(grupos[SEVERIDADE_RISCO]),
            "contexto": list(grupos[SEVERIDADE_CONTEXTO]),
            "cobertura": list(grupos[SEVERIDADE_COBERTURA])}


def _eventos(dossie: dict) -> list[dict[str, Any]]:
    eventos = (dossie.get("eventos_societarios") or {}).get("eventos") or []
    return [{"data": str(e.get("data") or ""), "categoria": str(e.get("categoria") or ""),
             "titulo": str(e.get("titulo") or "")}
            for e in eventos[:MAX_EVENTOS] if isinstance(e, dict)]


def bloco_score_b3(ticker: str, mult: pd.Series, df_set: pd.DataFrame) -> dict[str, Any]:
    """A seção inteira em dicionário simples: os mesmos números da tela antiga.

    O dossiê nunca levanta (``build_dossie`` devolve ``erro``); a pontuação
    pode levantar e quem chama nomeia a falha.
    """
    from core.b3_company_score import TRACK_LABELS, classification
    from core.dossie_b3 import build_dossie

    score_row, referencia = pontuar_contra_pares(ticker, mult, df_set)
    rotulo, tipo = classification(score_row.get("score"))
    dossie = build_dossie(ticker) or {}
    erro = dossie.get("erro")
    fortes, invalidacoes = leitura_trilhas(score_row)
    juros = (dossie.get("sensibilidade_juros") or {}) if not erro else {}
    return {
        "ticker": ticker,
        "selo": {"rotulo": rotulo, "tipo": tipo},
        "cards": [
            {"rotulo": "Pontuação fundamentalista",
             "valor": fmt_pontuacao(score_row.get("score"))},
            {"rotulo": "Cobertura", "valor": f"{float(score_row.get('coverage', 0)):.0f}%"},
            {"rotulo": "ROIC", "valor": metric_decimal_pct(mult, "ROIC")},
            {"rotulo": "Retorno do fluxo de caixa operacional", "valor": retorno_fco(mult)},
        ],
        "radar": [{"rotulo": r, "nota": v} for r, v in trilhas_observadas(score_row, TRACK_LABELS)],
        "referencia": referencia,
        "cobertura_da_nota": texto_cobertura_da_nota(referencia, score_row),
        "metodologia": texto_metodologia(),
        "degradacoes": [str(d.get("mensagem") or "") for d in _degradacoes(score_row)],
        "atualidade": (dossie.get("atualidade") or {}).get("aviso"),
        "dossie_erro": (f"Dossiê determinístico indisponível: {erro}" if erro else None),
        "flags": _flags(dossie) if not erro else {"risco": [], "contexto": [], "cobertura": []},
        "pontos_fortes": fortes,
        "invalidacao": invalidacoes,
        "criterios": [{"trilha": c["Trilha"], "pontuacao": c["Pontuação"],
                       "cobertura": c["Cobertura (%)"], "indicadores": c["Indicadores B3"]}
                      for c in tabela_criterios(score_row)],
        "juros": juros.get("regra") or None,
        "eventos": _eventos(dossie) if not erro else [],
    }
