"""Chat "Tire Dúvidas sobre o Portfólio" da Avaliação de Portfólio B3.

Regra única do chat, sem Streamlit: a tela do Streamlit
(``views.analise_portfolio_b3``) e a API da web (``api.chat_portfolio_b3``)
montam o mesmo contexto e pedem a mesma resposta por aqui.

O contexto tem seis seções da carteira salva (identificação, indicadores
consolidados, empresas, documentos CVM/IPE, análise qualitativa e macro),
a camada ampla de ``core.llm_context_b3`` (universo B3, setores, armazém
local), a conjuntura de ``core.contexto_mercado`` e o veredito da
Inteligência dos Ativos. Os gráficos que a LLM pede num bloco ```charts```
só são desenhados no Streamlit.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

import core.b3_data as _db  # facade de leitura B3 — fonte financeira única: market.* (brapi)
import core.data_reconciliacao as _recon
from core.chat_memory import conversation_key
from core.inteligencia_ativos import veredito
from core.llm_b3 import chat_coerente, parse_chart_directives
from core.llm_context_b3 import build_llm_context_for_portfolio_chat
from core.llm_grounding import aviso_ancoragem
from core.rag_b3 import format_rag_context, retrieve_chunks

TITULO = "💬 Tire Dúvidas sobre o Portfólio"
INTRO = ("Pergunte sobre indicadores (DY, P/L, ROE…), médias da carteira, comparações "
         "com empresas fora da carteira, setores, ranking de múltiplos, "
         "a lógica da seleção, documentos CVM ou estratégia. A IA consulta a carteira, o "
         "universo B3 inteiro, os setores e os documentos — e gera gráficos quando ajudam.")
PLACEHOLDER = "Pergunte sobre o portfólio…"
ESPERA = "Consultando carteira, banco, setores e documentos…"
CONTEXTO_FALHA = "chat da Avaliação de Portfólio B3"


def tickers_da_carteira(model: dict) -> tuple[str, ...]:
    """Tickers da carteira salva, em ordem: a mesma tupla do cache e da memória."""
    return tuple(sorted(it["ticker"] for it in model.get("items", [])))


def chave_conversa(model: dict) -> str:
    """Chave da conversa salva. Streamlit e web leem o mesmo histórico."""
    return conversation_key("apb3", ",".join(tickers_da_carteira(model)))


# ─────────────────────────────────────────────────────────────────────────────
# Classificação de formatação dos indicadores
IND_PCT   = ("DY", "ROE", "ROA", "ROIC", "Margem_Liquida", "Margem_Operacional",
              "Payout", "cresc_receita", "cresc_lucro")
IND_RATIO = ("P/L", "P/VP", "EV_EBIT", "Liquidez_Corrente", "Endividamento_Total", "P_FCO")
IND_LABEL = {
    "DY": "Dividend Yield", "P/L": "P/L", "P/VP": "P/VP", "ROE": "ROE", "ROA": "ROA",
    "ROIC": "ROIC", "Margem_Liquida": "Margem líquida", "Margem_Operacional": "Margem op.",
    "Endividamento_Total": "Dív/Patrim.", "Liquidez_Corrente": "Liquidez corrente",
    "EV_EBIT": "EV/EBIT", "Payout": "Payout", "P_FCO": "P/FCO",
    "cresc_receita": "Cresc. receita (a.a.)", "cresc_lucro": "Cresc. lucro (a.a.)",
}


def fmt_ind(key: str, v) -> str:
    """Formata um indicador conforme seu tipo (% ou múltiplo)."""
    if v is None or (isinstance(v, float) and not np.isfinite(v)) or pd.isna(v):
        return "N/D"
    v = float(v)
    if key in IND_PCT:
        return f"{v*100:.1f}%" if abs(v) <= 2.0 else f"{v:.1f}%"
    return f"{v:.2f}x"


def dre_series(dfd: pd.DataFrame, col: str) -> pd.Series:
    if dfd is None or dfd.empty or col not in dfd.columns:
        return pd.Series(dtype=float)
    d = dfd.copy()
    if "Data" in d.columns:
        d["Data"] = pd.to_datetime(d["Data"], errors="coerce")
        d = d.dropna(subset=["Data"]).sort_values("Data")
    return pd.to_numeric(d[col], errors="coerce")


def growth_log(series: pd.Series) -> float | None:
    vals = pd.to_numeric(series, errors="coerce").dropna()
    vals = vals[vals > 0].tail(6)
    if len(vals) < 3:
        return None
    x = np.arange(len(vals), dtype=float)
    y = np.log(vals.astype(float).to_numpy())
    slope = float(np.polyfit(x, y, 1)[0])
    return float(np.exp(slope) - 1.0)


def fundamentos(tickers_tuple: tuple[str, ...]) -> dict[str, dict]:
    """Fundamentos por ticker: múltiplos atuais (banco) + crescimento (DRE)."""
    fund: dict[str, dict] = {}
    mult_cols = ("DY", "P/L", "P/VP", "ROE", "ROA", "ROIC", "Margem_Liquida",
                 "Margem_Operacional", "Endividamento_Total", "Liquidez_Corrente",
                 "EV_EBIT", "Payout", "P_FCO")
    try:
        df_all = _db.load_multiplos_todos()
        df_recon, _, _ = _recon.batch_multiplos_reconciliados(
            tickers_tuple,
            df_base=df_all,
            include_status=False,
        )
        if not df_recon.empty and "Ticker" in df_recon.columns:
            df_recon = df_recon.copy()
            df_recon["_TK"] = df_recon["Ticker"].astype(str).str.upper().str.replace(".SA", "", regex=False)
            idx = df_recon.set_index("_TK")
            for tk in tickers_tuple:
                if tk in idx.index:
                    row = idx.loc[tk]
                    if isinstance(row, pd.DataFrame):
                        row = row.iloc[0]
                    fund[tk] = {
                        c: (float(row[c]) if c in idx.columns and pd.notna(row.get(c)) else None)
                        for c in mult_cols
                    }
    except Exception:
        pass
    # Crescimento de receita/lucro a partir da DRE
    try:
        dre = _db.load_demonstracoes_batch(tickers_tuple)
        for tk, dfd in (dre or {}).items():
            tku = str(tk).upper().replace(".SA", "")
            fund.setdefault(tku, {})
            fund[tku]["cresc_receita"] = growth_log(dre_series(dfd, "Receita_Liquida"))
            fund[tku]["cresc_lucro"]   = growth_log(dre_series(dfd, "Lucro_Liquido"))
    except Exception:
        pass
    return fund


def pesos_do_modelo(model: dict) -> dict[str, float]:
    raw = {
        str(it.get("ticker", "")).upper().replace(".SA", ""): float(it.get("weight") or 0)
        for it in model.get("items", [])
    }
    tot = sum(raw.values()) or 1.0
    return {k: v / tot for k, v in raw.items()}


def metricas_consolidadas(fund: dict[str, dict], weights: dict[str, float]) -> dict[str, dict]:
    """Médias ponderada (por peso) e simples de cada indicador da carteira."""
    keys = ("DY", "P/L", "P/VP", "ROE", "ROIC", "Margem_Liquida",
            "Endividamento_Total", "Payout", "Liquidez_Corrente",
            "cresc_receita", "cresc_lucro")
    consol: dict[str, dict] = {}
    for k in keys:
        acc = wsum = 0.0
        vals: list[float] = []
        for tk, f in fund.items():
            v = f.get(k)
            if v is None or (isinstance(v, float) and not np.isfinite(v)):
                continue
            vals.append(v)
            w = weights.get(tk, 0.0)
            if w > 0:
                acc += v * w
                wsum += w
        if vals:
            consol[k] = {
                "ponderada": (acc / wsum) if wsum > 0 else None,
                "simples": sum(vals) / len(vals),
                "n": len(vals),
            }
    return consol


def motivos_do_item(it: dict) -> list[str]:
    raw = it.get("motivos_json") or it.get("motivos")
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(x) for x in raw]
    try:
        parsed = json.loads(raw)
        return [str(x) for x in parsed] if isinstance(parsed, list) else [str(parsed)]
    except Exception:
        return [str(raw)]


def documentos_da_pergunta(user_input: str, model: dict, cobertura_docs: dict,
                           cache: dict | None = None) -> str:
    """Recupera trechos de documentos CVM/IPE relevantes para a pergunta."""
    items = model.get("items", [])
    port_tks = [str(it.get("ticker", "")).upper().replace(".SA", "") for it in items]
    n_docs = sum(1 for v in cobertura_docs.values() if v > 0)
    cov = (f"Documentos CVM/IPE indexados: {n_docs}/{len(port_tks)} empresas, "
           f"{sum(cobertura_docs.values()):,} trechos no total.")
    if n_docs == 0:
        return cov + " (Nenhum documento corporativo indexado para esta carteira.)"

    up = (user_input or "").upper()
    mencionados = [tk for tk in port_tks if tk and tk in up]
    com_docs = [tk for tk in port_tks if cobertura_docs.get(tk, 0) > 0]
    alvo = [tk for tk in (mencionados or com_docs) if cobertura_docs.get(tk, 0) > 0][:3]

    cache = {} if cache is None else cache
    chunks: list[dict] = []
    for tk in alvo:
        if tk not in cache:
            try:
                c, _ = retrieve_chunks(tk, top_k_total=12, per_topic_k=3)
                cache[tk] = c or []
            except Exception:
                cache[tk] = []
        chunks.extend(cache[tk])

    if chunks:
        return cov + "\n" + format_rag_context(chunks, max_chars=4000)
    return cov + " (Documentos disponíveis, mas sem trechos recuperados para as empresas consultadas.)"


def contexto_base(model: dict, state: dict, macro_hist: dict,
                  fund: dict, consol: dict, weights: dict,
                  cobertura_docs: dict, rag_ctx: str) -> str:
    """Compila contexto REAL e completo do portfólio para o chat."""
    items = model.get("items", [])
    by_w = sorted(items, key=lambda it: -float(it.get("weight") or 0))
    lines: list[str] = []

    # 1 — Identificação da carteira
    lines.append("PORTFÓLIO ATUALMENTE AVALIADO:")
    nome_mod = model.get("name") or "Carteira modelo B3"
    ano_compra = model.get("ano_compra")
    lines.append(f"  Nome: {nome_mod}" + (f" | Ano de compra: {ano_compra}" if ano_compra else ""))
    lines.append(f"  Nº de empresas: {len(items)}")
    # Composição setorial
    metrics = model.get("metrics_json") or {}
    params = model.get("params_json") or {}
    for obj_name, obj in (("metrics", metrics), ("params", params)):
        if isinstance(obj, str):
            try:
                parsed = json.loads(obj)
                if obj_name == "metrics":
                    metrics = parsed
                else:
                    params = parsed
            except Exception:
                pass
    if metrics:
        met_parts = []
        for k in ("alpha_selic_medio", "alpha_ew_medio", "score_medio", "score_entrada_medio"):
            if k in metrics and metrics.get(k) is not None:
                met_parts.append(f"{k}={metrics.get(k)}")
        if met_parts:
            lines.append("  Metricas salvas da Criacao de Portfolio: " + " | ".join(met_parts))
    if params:
        par_parts = []
        for k in ("segmentos_analisados", "segmentos_aprovados", "min_anos_dre", "status_invest_reconciliacao"):
            if k in params and params.get(k) is not None:
                par_parts.append(f"{k}={params.get(k)}")
        if par_parts:
            lines.append("  Parametros/resultados da Criacao de Portfolio: " + " | ".join(par_parts))
    lines.append("  Portão da Inteligência dos Ativos na criação (vetos e substituições):")
    lines.extend(veredito.log_para_texto(veredito.log_do_payload(params)))
    segs: dict[str, float] = {}
    for it in items:
        seg = str(it.get("segmento") or it.get("setor") or "—")
        segs[seg] = segs.get(seg, 0.0) + weights.get(str(it.get("ticker","")).upper().replace(".SA",""), 0.0)
    comp = ", ".join(f"{s}={w*100:.0f}%" for s, w in sorted(segs.items(), key=lambda x: -x[1]))
    lines.append(f"  Composição por segmento: {comp}")

    # 2 — Indicadores consolidados
    lines.append("\nINDICADORES CONSOLIDADOS DA CARTEIRA (ponderado por peso | média simples | nº empresas com dado):")
    for k, agg in consol.items():
        pond = fmt_ind(k, agg.get("ponderada"))
        simp = fmt_ind(k, agg.get("simples"))
        lines.append(f"  {IND_LABEL.get(k,k)}: ponderada={pond} | simples={simp} | n={agg.get('n')}")
    if not consol:
        lines.append("  (Sem múltiplos suficientes no banco para consolidar.)")
    lines.append("  Obs.: valor de mercado não consta na base (apenas múltiplos e DRE).")

    # 3 — Dados por empresa (banco + carteira)
    lines.append("\nEMPRESAS DA CARTEIRA (dados do banco + scores da Criação de Portfólio):")
    for it in by_w:
        tk = str(it.get("ticker", "")).upper().replace(".SA", "")
        w  = weights.get(tk, 0.0) * 100
        f  = fund.get(tk, {})
        meta = [f"peso={w:.1f}%"]
        if it.get("segmento"):
            meta.append(f"segmento={it['segmento']}")
        if it.get("score_sem_par"):
            meta.append("score=sem par comparável")
        elif it.get("score") is not None:
            meta.append(f"score={float(it['score']):.1f}")
        if it.get("alpha_selic") is not None:
            meta.append(f"alphaSelic={float(it['alpha_selic']):+.1f}%")
        if it.get("ano_lider"):
            meta.append(f"líder_em={it['ano_lider']}")
        lines.append(f"  {tk} ({it.get('nome','')}) | " + " | ".join(meta))
        inds = " | ".join(
            f"{IND_LABEL.get(c,c)}={fmt_ind(c, f.get(c))}"
            for c in ("DY", "P/L", "P/VP", "ROE", "ROIC", "Margem_Liquida",
                      "Endividamento_Total", "Payout", "Liquidez_Corrente",
                      "cresc_receita", "cresc_lucro")
            if f.get(c) is not None
        )
        if inds:
            lines.append(f"    Fundamentos: {inds}")
        motivos = motivos_do_item(it)
        if motivos:
            lines.append(f"    Justificativa de aprovação: {'; '.join(motivos[:4])}")

    # 4 — Documentos / relatórios
    lines.append("\nDOCUMENTOS E RELATÓRIOS (CVM/IPE):")
    lines.append("  " + (rag_ctx or "Sem documentos.").replace("\n", "\n  "))

    # 5 — Análise qualitativa (se já executada)
    if state:
        port_an = state.get("port_analise", {})
        items_an = state.get("items_analisados", [])
        pesos_novos = state.get("pesos_novos", {})
        lines.append("\nANÁLISE QUALITATIVA (LLM) JÁ EXECUTADA:")
        lines.append(f"  Qualidade: {port_an.get('qualidade_carteira','N/D')} | "
                     f"Perspectiva 12m: {port_an.get('perspectiva_12m','N/D')} | "
                     f"Score médio: {port_an.get('score_medio','N/D')}")
        if port_an.get("resumo_executivo"):
            lines.append(f"  Resumo: {port_an['resumo_executivo'][:400]}")
        for it in sorted(items_an, key=lambda x: -pesos_novos.get(x.get("ticker", ""), 0))[:30]:
            an = it.get("analise", {})
            tk = it.get("ticker", "")
            extra = []
            if an.get("perspectiva"):
                extra.append(f"perspectiva={an['perspectiva']}")
            if an.get("acao_sugerida"):
                extra.append(f"ação={an['acao_sugerida']}")
            if an.get("resumo"):
                extra.append(f"tese={an['resumo'][:160]}")
            if extra:
                lines.append(f"  {tk}: " + " | ".join(extra))
    else:
        lines.append("\nANÁLISE QUALITATIVA (LLM): ainda não executada nesta sessão "
                     "(o usuário pode rodá-la no botão 'Executar Análise LLM'). "
                     "Os dados quantitativos acima já permitem responder a maioria das perguntas.")

    # 6 — Macro
    anos = sorted(macro_hist.keys(), reverse=True)[:2] if macro_hist else []
    if anos:
        lines.append("\nMACROECONOMIA:")
        for ano in sorted(anos):
            d = macro_hist[ano]
            parts = []
            if "selic" in d:
                parts.append(f"Selic={d['selic']*100:.2f}%")
            if "ipca" in d:
                parts.append(f"IPCA={d['ipca']*100:.2f}%")
            if "cambio" in d:
                parts.append(f"USD/BRL={d['cambio']:.2f}")
            if parts:
                lines.append(f"  {ano}: {', '.join(parts)}")

    return "\n".join(lines)


def veredito_do_chat(items: list[dict], mencionados) -> tuple[str, dict]:
    """Bloco 'AVALIAÇÃO POR REGRAS' das ações da carteira e das citadas na
    pergunta, e as avaliações por ticker (para a conferência pós-resposta):
    o chat lê o mesmo veredito da Inteligência dos Ativos. Se a avaliação
    inteira cair, o bloco diz isso em vez de sumir."""
    alvo = list(items or []) + [{"ticker": t} for t in (mencionados or ()) if t]
    try:
        bloco, avs = veredito.bloco_para_llm(alvo)
    except Exception as exc:
        return ("\n\n=== AVALIAÇÃO POR REGRAS (Inteligência dos Ativos) ===\n"
                f"Indisponível agora ({type(exc).__name__}); não recomende "
                "comprar ou aumentar sem ela."), {}
    return ("\n\n" + bloco if bloco else ""), avs


def contexto(model: dict, pergunta: str, history: list[dict], macro_hist: dict,
             cobertura_docs: dict, *, state: dict | None = None,
             fund: dict | None = None, rag_cache: dict | None = None,
             ) -> tuple[str, dict, dict]:
    """Contexto completo de uma pergunta: (texto, avaliações, chart_meta).

    ``history`` são as mensagens anteriores, sem a pergunta. ``fund`` deixa a
    tela passar os fundamentos do próprio cache.
    """
    items = model.get("items", [])
    weights = pesos_do_modelo(model)
    if fund is None:
        fund = fundamentos(tickers_da_carteira(model))
    consol = metricas_consolidadas(fund, weights)
    rag_ctx = documentos_da_pergunta(pergunta, model, cobertura_docs, rag_cache)
    base_context = contexto_base(
        model, state or {}, macro_hist, fund, consol, weights,
        cobertura_docs, rag_ctx,
    )
    # Camada ampla: enriquece com universo B3, setores, fundamentos
    # externos e Criação de Portfólio conforme a intenção da pergunta.
    context, chart_meta = build_llm_context_for_portfolio_chat(
        user_question=pergunta,
        base_context=base_context,
        model=model,
        weights=weights,
        macro_hist=macro_hist,
        portfolio_tickers=[it.get("ticker", "") for it in items],
        cobertura_docs=cobertura_docs,
        history=history,
    )
    from core.contexto_mercado import conjuntura_da_carteira

    context = context + "\n\n" + conjuntura_da_carteira("b3", items)
    bloco_veredito, avaliacoes = veredito_do_chat(
        items, chart_meta.get("mentioned_tickers"))
    return context + bloco_veredito, avaliacoes, chart_meta


def responder(context: str, history: list[dict], pergunta: str,
              avaliacoes: dict) -> tuple[str, list[dict], str]:
    """(resposta sem o bloco de gráficos, diretivas de gráfico, aviso de ancoragem).

    Conferência pós-resposta: contradição com o veredito pede reescrita; se
    persistir, sai com aviso.
    """
    resposta_raw = chat_coerente(context, history, pergunta, avaliacoes)
    resposta, diretivas = parse_chart_directives(resposta_raw)
    return resposta, diretivas, aviso_ancoragem(resposta, context, pergunta)
