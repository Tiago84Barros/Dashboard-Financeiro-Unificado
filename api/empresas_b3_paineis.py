"""Painéis da geração B3. As carteiras já estão decididas pelo motor."""
import logging

import pandas as pd

from core import b3_data, b3_paineis, b3_qualidade_painel, proventos_b3
from core.empresas_b3_setores import logo_url

_log = logging.getLogger(__name__)


def painel(itens, resultados, ano, *, rota=False):
    if not itens:
        return None
    dados = b3_paineis.diagnosticos(itens, resultados, rota)
    dados["ano"] = ano
    dados["empresas"] = [
        {"ticker": p["tk"], "nome": p.get("nome"), "logo": logo_url(p["tk"]),
         "peso": p.get("peso"), "motivos": p.get("motivos") or [],
         "setor": p.get("setor"), "segmento": p.get("segmento")}
        for p in itens
    ]
    dados["qualidade"] = []
    return dados


def incluir_qualidade(out, geracao):
    """Uma única consulta em lote de DRE para as carteiras, sem fallback externo."""
    paineis = [p for k in ("rota_valor", "lider") if (p := (out.get(k) or {}).get("painel"))]
    tickers = sorted({c["ticker"] for p in paineis for c in p["empresas"]})
    if not tickers:
        return
    try:
        dre = b3_data.load_demonstracoes_batch(tuple(tickers)) or {}
    except Exception:
        _log.warning("Demonstrações indisponíveis para o Patch 5 B3")
        dre = {}
        out["avisos"].append("Patch 5: demonstrações financeiras indisponíveis.")
    # O crescimento dos dividendos sai da coluna Dividendos do lote; o ticker que
    # a brapi deixou de renovar segue nela com o valor antigo. Mesmo aviso do
    # Streamlit (views/portfolio_b3.py::_avisar_proventos_velhos).
    for _tk, aviso in proventos_b3.fotos_velhas(dre):
        out["avisos"].append(f"Patch 5: {aviso}")
    indicadores = {}
    for tk in tickers:
        try:
            indicadores[tk] = b3_qualidade_painel.indicadores(
                tk, (geracao.hist_batch or {}).get(tk), dre.get(tk), geracao.df_precos_all)
        except (ValueError, TypeError, KeyError, ArithmeticError):
            out["avisos"].append(f"Patch 5: indicadores indisponíveis para {tk}.")
    for p in paineis:
        linhas = [indicadores[c["ticker"]] for c in p["empresas"] if c["ticker"] in indicadores]
        if linhas:
            df = b3_qualidade_painel.ordenar_qualidade(pd.DataFrame(linhas))
            p["qualidade"] = df.drop(columns="_ord").to_dict("records")
