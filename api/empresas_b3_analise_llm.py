"""Análise qualitativa via LLM da carteira B3 salva, na web (botão 🚀 Executar Análise LLM).

A regra mora em ``core.analise_portfolio_b3_llm.executar``, a mesma que o
``views.analise_portfolio_b3`` do Streamlit chama: relatório de cada empresa,
relatório consolidado e redistribuição de pesos pelo modelo único. Aqui a API
lê os insumos, roda a análise uma vez por vez e devolve o resultado já em
textos de tela, os mesmos do Streamlit.

Cada execução chama a LLM paga uma vez por empresa e mais uma para o
consolidado: a rota exige o token de escrita e só aceita uma análise por vez.
O resultado não é guardado no servidor: a tela mostra o que voltou e o 🗑️
Limpar só apaga a cópia do navegador.

A API não registra lacuna: o que o Streamlit manda para a aba Restrições vai
aqui em ``avisos`` e o que ele põe em detalhe técnico vai em ``detalhes``.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Mapping
from typing import Any

from api.comum import TelaIndisponivel, ler_fonte, proteger_logger
from api.investimentos_payload import _json_seguro

_log = logging.getLogger("api")
proteger_logger(_log)

OCUPADA = ("A análise já está rodando. Espere ela terminar para rodar de novo.")
AVISO_WEB = ("Segunda fonte (web) indisponível — a análise segue apenas com o "
             "banco interno.")
CAUSAS_FALHA = ("Causas comuns: cota/limite atingido em todos os provedores "
                "(OpenAI e Gemini), chave sem acesso ao modelo, ou timeout. "
                "Configure GEMINI_API_KEY como fallback, verifique chave/cota e "
                "clique novamente em Executar Análise LLM.")
NOTA_ALOCACAO = (
    "Modelo único: score quantitativo (60%) e qualitativo da LLM (40%), "
    "ajustados por perspectiva, alpha vs Selic, convicção declarada e "
    "corroboração entre banco e web. Piso de 2% e teto de 25% por ativo — "
    "nenhuma empresa é excluída aqui; quem decide entrada é a Criação de "
    "Portfólio."
)

_rodando = threading.Lock()

_ROTULO_PROVEDOR = {"anthropic": "Claude", "openai": "OpenAI", "gemini": "Gemini"}
_ICONE_PERSPECTIVA = {"forte": "🟢", "moderada": "🟡", "fraca": "🔴"}
_SECOES_EMPRESA = (
    ("empresa_hoje", "O que a empresa é hoje"),
    ("analise_pares", "Análise por pares do mesmo setor"),
    ("valuation_interpretado", "Valuation interpretado"),
    ("tendencias", "Tendências operacionais e financeiras"),
    ("qualidade_resultados", "Qualidade dos Resultados"),
    ("resultados", "Resultados"),
    ("dividendos", "Dividendos — recorrente vs extraordinário"),
    ("valuation", "Valuation"),
    ("governanca_controlador", "Governança e controlador"),
    ("eventos_relevantes", "Eventos relevantes e percepção de mercado"),
    ("comportamento_de_mercado", "Liquidez, retorno e reação a resultados (armazém)"),
    ("qualidade_dados", "Qualidade dos dados"),
)
_LINHAS_CONCLUSAO = (
    ("Faixa de valor", "faixa_valor"),
    ("O desconto é justificável?", "desconto_justificavel"),
    ("Percepção implícita", "percepcao_mercado"),
    ("Risco-retorno", "risco_retorno"),
    ("Principal positivo", "principal_positivo"),
    ("Principal risco", "principal_risco"),
)


# ── Textos de tela (os mesmos do Streamlit) ──────────────────────────────────

def _texto(v: Any) -> str:
    return str(v or "").strip()


def _faixa(v: Any, alto: float, baixo: float) -> str:
    """``pos`` a partir de ``alto``, ``neg`` abaixo de ``baixo``, senão ``neu``."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return "neu"
    return "pos" if x >= alto else ("neg" if x < baixo else "neu")


def _card(rotulo: str, valor: str, sub: str, mod: str = "neu") -> dict[str, str]:
    return {"rotulo": rotulo, "valor": valor, "sub": sub, "mod": mod}


def _secoes(origem: Mapping[str, Any], pares: tuple[tuple[str, str | None], ...]) -> list[dict]:
    return [{"titulo": titulo, "texto": _texto(origem.get(chave))}
            for chave, titulo in pares if _texto(origem.get(chave))]


def _expostos(item: Mapping[str, Any]) -> str:
    return ", ".join(str(a) for a in (item.get("ativos_expostos") or []))


def montar_consolidado(port: Mapping[str, Any], detalhes: list[str]) -> dict[str, Any] | None:
    """📊 Relatório Consolidado do Portfólio, como ``_render_relatorio_consolidado``."""
    if not port:
        return None
    qual = str(port.get("qualidade_carteira") or "—")
    persp = str(port.get("perspectiva_12m") or "—")
    conf = port.get("confianca_media", 0)
    score = port.get("score_medio", 0)
    kpis = [
        _card("Qualidade", qual.upper(), "visão LLM da carteira",
              {"alta": "pos", "media": "neu", "baixa": "neg"}.get(qual, "neu")),
        _card("Perspectiva 12m", persp.upper(), "horizonte de médio prazo",
              {"construtiva": "pos", "equilibrada": "neu", "cautelosa": "neg"}.get(persp, "neu")),
        _card("Confiança", f"{conf}", "índice 0–100 da análise"),
        _card("Score LLM", f"{score}", "nota qualitativa média", _faixa(score, 60, 40)),
    ]
    if port.get("aviso_ancoragem"):
        detalhes.append(_texto(port["aviso_ancoragem"]))

    riscos = [{"titulo": _texto(r.get("risco")) or "Risco",
               "texto": _texto(r.get("mecanismo")),
               "expostos": _expostos(r),
               "monitorar": _texto(r.get("monitoramento"))}
              for r in (port.get("riscos_transmissao") or []) if isinstance(r, dict)]
    catalisadores = [{"titulo": _texto(c.get("catalisador")) or "Catalisador",
                      "texto": _texto(c.get("mecanismo")),
                      "expostos": _expostos(c)}
                     for c in (port.get("catalisadores_portfolio") or []) if isinstance(c, dict)]
    fit = port.get("adequacao_carteira") or {}
    adequacao = " · ".join(_texto(fit.get(k)) for k in
                           ("perfil", "horizonte", "volatilidade", "condicoes")
                           if _texto(fit.get(k))) if isinstance(fit, dict) else ""
    return {
        "kpis": kpis,
        "resumo": _secoes(port, (
            ("resumo_executivo", "Resumo Executivo"),
            ("papel_dos_ativos", "Papel dos Ativos na Carteira"),
            ("comportamento_de_mercado", "Liquidez, retorno e volatilidade (armazém)"),
        )),
        "fortes": [_texto(f) for f in (port.get("pontos_fortes") or []) if _texto(f)],
        "fracos": [_texto(f) for f in (port.get("pontos_fracos") or []) if _texto(f)],
        "estrategico": _secoes(port, (
            ("relatorio_estrategico", None),
            ("sintese_alocacao", "Leitura da Alocação do Modelo"),
            ("diagnostico_causal", "Diagnóstico causal"),
        )),
        "riscos": riscos,
        "catalisadores": catalisadores,
        "adequacao": adequacao or None,
    }


def _delta(novo: float, antigo: float) -> tuple[str, str]:
    d = novo - antigo
    if abs(d) < 0.001:
        return "= sem mudança", "neu"
    return f"{'▲' if d > 0 else '▼'} {abs(d) * 100:.1f}pp", "pos" if d > 0 else "neg"


def _forca(persp: str) -> str:
    return {"forte": "FORTE", "moderada": "MODERADA", "fraca": "FRACA"}.get(persp, persp.upper())


def _por_peso(itens: list[dict], pesos: Mapping[str, float]) -> list[dict]:
    return sorted(itens, key=lambda x: -pesos.get(x.get("ticker", ""), 0))


def montar_alocacao(itens: list[dict], pesos: Mapping[str, float]) -> dict[str, Any] | None:
    """🎯 Alocação do Modelo, como ``_render_alocacao``."""
    if not itens or not pesos:
        return None
    from core.empresas_b3_setores import logo_url

    cards = []
    for it in _por_peso(itens, pesos):
        tk = str(it.get("ticker") or "")
        novo = float(pesos.get(tk, 0.0))
        delta, tom = _delta(novo, float(it.get("peso_pct") or 0.0) / 100.0)
        persp = str((it.get("analise") or {}).get("perspectiva") or "moderada")
        cards.append({"ticker": tk, "nome": str(it.get("nome") or tk)[:24],
                      "peso": f"{novo * 100:.1f}%", "delta": delta, "delta_tom": tom,
                      "forca": _forca(persp), "perspectiva": persp,
                      "logo": logo_url(tk) if tk else None})
    return {"nota": NOTA_ALOCACAO, "cards": cards}


def _kpis_dossie(dossie: Mapping[str, Any]) -> list[dict[str, str]]:
    val = dossie.get("valuation") or {}
    dv = dossie.get("dividendos") or {}
    sj = dossie.get("sensibilidade_juros") or {}
    if not (val or dv):
        return []
    preco, ret = val.get("preco"), val.get("ret_12m_pct")
    dy = dv.get("dy_12m_pct")
    plc, pvp = val.get("pl_calc"), val.get("pvp_calc")
    nd = sj.get("div_liq_mi")
    posicao = {"caixa_liquido": "caixa líquido", "endividada": "endividada",
               "moderada": "alavancagem moderada"}.get(sj.get("posicao"), "—")
    sub_preco = str(val.get("data_preco") or "")
    if ret is not None:
        sub_preco += f" · 12m {ret:+.1f}%"
    return [
        _card("Preço", f"R$ {preco:.2f}" if preco is not None else "—", sub_preco),
        _card("DY 12m recomputado", f"{dy:.1f}%" if dy is not None else "—",
              "proventos dedup ÷ preço", "pos" if (dy or 0) >= 6 else "neu"),
        _card("P/L · P/VP (calc)",
              f"{plc if plc is not None else '—'} · {pvp if pvp is not None else '—'}",
              f"ano-base {val.get('ano_base_valuation') or '—'}"),
        _card("Dívida líquida", f"R$ {nd:,.0f} mi" if nd is not None else "—",
              posicao, "pos" if (nd is not None and nd < 0) else "neu"),
    ]


def _riscos_empresa(an: Mapping[str, Any]) -> list[dict[str, str]]:
    out = []
    for r in an.get("riscos") or []:
        if isinstance(r, dict):
            out.append({"titulo": _texto(r.get("risco")) or "Risco",
                        "texto": _texto(r.get("mecanismo")),
                        "monitorar": _texto(r.get("indicador_monitorado"))})
        elif _texto(r):
            out.append({"titulo": "", "texto": _texto(r), "monitorar": ""})
    return out


def _catalisadores_empresa(an: Mapping[str, Any]) -> list[dict[str, str]]:
    out = []
    for c in an.get("catalisadores") or []:
        if isinstance(c, dict):
            out.append({"titulo": _texto(c.get("catalisador")) or "Catalisador",
                        "texto": _texto(c.get("mecanismo")),
                        "gatilho": _texto(c.get("janela_ou_gatilho"))})
        elif _texto(c):
            out.append({"titulo": "", "texto": _texto(c), "gatilho": ""})
    return out


def _cenarios(an: Mapping[str, Any]) -> list[dict[str, str]]:
    out = []
    for c in an.get("cenarios") or []:
        if not isinstance(c, dict):
            continue
        try:
            prob = f"{float(c.get('probabilidade_pct') or 0):.1f}%"
        except (TypeError, ValueError):
            prob = "—"
        out.append({"cenario": _texto(c.get("cenario")) or "—", "probabilidade": prob,
                    "impacto": _texto(c.get("impacto_esperado")),
                    "fundamentacao": _texto(c.get("fundamentacao"))})
    return out


def _score_detalhado(an: Mapping[str, Any]) -> list[dict[str, str]]:
    detalhe = an.get("score_qualitativo_detalhado") or {}
    if not isinstance(detalhe, dict):
        return []
    return [{"criterio": _texto(s.get("label")) or "—",
             "nota": str(s.get("nota", "—")),
             "peso": f"{s.get('peso_pct', 0)}%",
             "justificativa": _texto(s.get("justificativa")),
             "evidencia": _texto(s.get("evidencia_ou_lacuna"))}
            for s in detalhe.values() if isinstance(s, dict)]


def montar_empresa(it: Mapping[str, Any], pesos: Mapping[str, float],
                   detalhes: list[str]) -> dict[str, Any]:
    """Um relatório por empresa, como ``_render_empresa_expander``."""
    from core.dossie_b3 import (
        SEVERIDADE_COBERTURA,
        SEVERIDADE_CONTEXTO,
        SEVERIDADE_RISCO,
        TITULO_SEVERIDADE,
        agrupa_flags_por_severidade,
    )

    tk = str(it.get("ticker") or "")
    an = it.get("analise") or {}
    persp = str(an.get("perspectiva") or "moderada")
    peso = float(pesos.get(tk, float(it.get("peso_pct") or 0.0) / 100.0))
    conclusao = an.get("conclusao") or {}
    faixa = str(conclusao.get("faixa_valor") or "indeterminada")
    cabecalho = (f"{_ICONE_PERSPECTIVA.get(persp, '⚪')} {tk}  —  {faixa.upper()}  •  "
                 f"{peso * 100:.1f}%  [{persp.upper()}]")

    veto = ressalva = None
    cls = an.get("classificacao_selecao")
    if cls == "vetar":
        veto = f"🚫 Parecer recomenda VETO: {_texto(an.get('motivo_selecao'))}"
    elif cls == "aprovar_com_ressalvas" and an.get("motivo_selecao"):
        ressalva = f"⚠️ Ressalva do parecer: {_texto(an['motivo_selecao'])}"
    elif cls == "nao_avaliado":
        detalhes.append(f"{tk}: Não avaliado pelo portão: "
                        f"{_texto(an.get('motivo_selecao')) or 'parecer indisponível'}")
    if an.get("aviso_ancoragem"):
        detalhes.append(f"{tk}: {_texto(an['aviso_ancoragem'])}")

    dossie = it.get("dossie") or {}
    grupos = agrupa_flags_por_severidade(dossie.get("red_flags"))
    flags = [{"titulo": TITULO_SEVERIDADE[sev], "icone": icone,
              "itens": [str(f) for f in grupos[sev]]}
             for sev, icone in ((SEVERIDADE_RISCO, "🚩"), (SEVERIDADE_CONTEXTO, "ℹ️"))
             if grupos[sev]]
    detalhes.extend(f"{tk}: {f}" for f in grupos[SEVERIDADE_COBERTURA])

    fit = an.get("adequacao_investidor") or {}
    adequacao = " · ".join(_texto(fit.get(k)) for k in
                           ("perfil", "horizonte", "tolerancia_volatilidade", "condicoes")
                           if _texto(fit.get(k))) if isinstance(fit, dict) else ""

    linhas = [{"rotulo": rotulo, "texto": _texto(conclusao.get(chave))}
              for rotulo, chave in _LINHAS_CONCLUSAO if _texto(conclusao.get(chave))]
    tese = _texto(conclusao.get("resumo_executivo")) or _texto(an.get("tese_final"))

    sc, cf = an.get("score_qualitativo"), an.get("confianca")
    ponderado = an.get("score_qualitativo_ponderado")
    n_docs = int(it.get("n_docs") or 0)
    metricas = [
        _card("Score qualitativo", f"{sc}/100" if sc is not None else "—",
              f"ponderado {ponderado}/10" if ponderado is not None else "nota ponderada",
              _faixa(sc, 60, 40)),
        _card("Confiança", f"{cf}/100" if cf is not None else "—",
              "convicção da análise", _faixa(cf, 70, 50)),
        _card("Valuation", faixa.upper(),
              _texto(conclusao.get("percepcao_mercado")) or "leitura não disponível"),
        _card("Docs CVM", f"{n_docs:,}" if n_docs else "—",
              "chunks IPE/ENET no RAG" if n_docs else "sem documentos",
              "pos" if n_docs else "neu"),
    ]

    rag = it.get("rag_stats") or {}
    if rag and (rag.get("total_hits") or 0) > 0:
        modo = {"semantic": "semântico", "temporal_fallback": "temporal"}.get(
            rag.get("mode", ""), rag.get("mode", ""))
        detalhes.append(f"{tk}: RAG {modo}: {rag['total_hits']} chunks recuperados "
                        f"(últimos {rag.get('months_back', 36)} meses)")

    return {
        "ticker": tk,
        "cabecalho": cabecalho,
        "veto": veto,
        "ressalva": ressalva,
        "sintese": _texto(an.get("resumo")) or None,
        "kpis_dossie": _kpis_dossie(dossie),
        "secoes": _secoes(an.get("relatorio") or {}, _SECOES_EMPRESA),
        "flags": flags,
        "riscos": _riscos_empresa(an),
        "sensibilidade": [str(m) for m in (an.get("sensibilidade_macro") or []) if _texto(m)],
        "catalisadores": _catalisadores_empresa(an),
        "monitoramento": _texto(an.get("proxima_acao")) or None,
        "cenarios": _cenarios(an),
        "score_detalhado": _score_detalhado(an),
        "adequacao": adequacao or None,
        "alerta": _texto(an.get("alerta_principal")) or None,
        "conclusao": {"linhas": linhas, "tese": tese or None} if (linhas or tese) else None,
        "metricas": metricas,
    }


def montar_resultado(resultado: Mapping[str, Any], avisos: list[str],
                     detalhes: list[str]) -> dict[str, Any]:
    """O retorno de ``executar`` em textos de tela, na ordem do Streamlit."""
    itens = list(resultado.get("items_analisados") or [])
    port = resultado.get("port_analise") or {}
    pesos = resultado.get("pesos_novos") or {}
    erros = [str(e) for e in (resultado.get("erros") or [])]
    falha = None
    if erros:
        falha = (f"{len(erros)} parte(s) da análise não foram geradas — o relatório "
                 "pode estar incompleto. Tente executar novamente em instantes.")
        avisos.extend(erros)
        detalhes.append(CAUSAS_FALHA)
    return {
        "falha": falha,
        "consolidado": montar_consolidado(port, detalhes),
        "alocacao": montar_alocacao(itens, pesos),
        "empresas": [montar_empresa(it, pesos, detalhes) for it in _por_peso(itens, pesos)],
        "conclusao": _texto(port.get("conclusao_estrategica")) or None,
    }


# ── Execução ─────────────────────────────────────────────────────────────────

def _modelo() -> dict:
    from api.empresas_b3_avaliacao import _modelo as modelo_salvo
    return modelo_salvo()


def _provedores() -> str:
    from core.llm_b3 import pedido_interativo, provedores_disponiveis
    with pedido_interativo():
        provs = provedores_disponiveis()
    return " → ".join(_ROTULO_PROVEDOR.get(p, p) for p in provs)


def _rodar(model: dict) -> dict[str, Any]:
    import core.analise_portfolio_b3_llm as analise
    import core.avaliacao_portfolio_b3 as apb3
    import core.b3_data as db
    from api.empresas_b3_avaliacao import _cobertura, _macro_hist
    from api.empresas_b3_payload import _reserva, conferir_volta_do_armazem
    from core.llm_b3 import pedido_interativo
    from core.llm_context_b3 import get_web_evidence_context

    avisos: list[str] = []
    detalhes: list[str] = []
    conferir_volta_do_armazem()
    items = list(model["items"])
    tickers = tuple(sorted(str(it["ticker"]) for it in items))

    macro = ler_fonte("Histórico macro", _macro_hist, {}, avisos) or {}
    cobertura = ler_fonte("Cobertura de documentos", lambda: _cobertura(tickers),
                          {}, avisos) or {}
    detalhes.append(apb3.texto_cobertura_rag(cobertura, len(items)))
    mult = ler_fonte("Múltiplos históricos",
                     lambda: db.load_multiplos_historico_batch(tickers), {}, avisos) or {}
    dre = ler_fonte("Demonstrações financeiras",
                    lambda: db.load_demonstracoes_batch(tickers), {}, avisos) or {}
    try:
        web_ctx, web_sinal = get_web_evidence_context(tickers)
    except Exception:  # noqa: BLE001 - a web nunca bloqueia a análise
        _log.warning("Segunda fonte (web) da análise B3 falhou", exc_info=True)
        avisos.append(AVISO_WEB)
        web_ctx, web_sinal = "", {}
    provs = ler_fonte("Lista de provedores de LLM", _provedores, "", avisos)
    if provs:
        detalhes.append(f"Provedores LLM ativos (com fallback automático): {provs}")

    with pedido_interativo():
        resultado = analise.executar(items, macro, mult, dre, cobertura_docs=cobertura,
                                     web_context=web_ctx, web_sinal=web_sinal)
    out: dict[str, Any] = {"avisos": avisos, "detalhes": detalhes}
    out.update(montar_resultado(resultado, avisos, detalhes))
    _reserva(out)
    return out


def executar_analise() -> dict[str, Any]:
    """Roda a análise da carteira salva. Uma de cada vez; LLM paga."""
    import core.avaliacao_portfolio_b3 as apb3
    from api import chat_payload as cp
    from core import chat_carteira_fluxo as fluxo
    from core.portfolio_staleness import texto_defasagem

    if not _rodando.acquire(blocking=False):
        raise TelaIndisponivel(OCUPADA)
    try:
        if not cp._llm_disponivel():
            raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
        model = cp._tentar("Carteira B3 salva", _modelo, {}) or {}
        if not model.get("items"):
            raise TelaIndisponivel(apb3.TEXTO_SEM_CARTEIRA)
        if model.get("is_stale"):
            raise TelaIndisponivel(texto_defasagem(model))
        return _json_seguro(_rodar(model))
    finally:
        _rodando.release()
