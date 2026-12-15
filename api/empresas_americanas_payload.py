"""Payload de Empresas Americanas (etapas 5a a 5d), só leitura.

A grade por setor e a busca saem de ``core.empresas_por_setor``, a mesma regra
que o Streamlit (``views/empresas_americanas.py`` e
``design.market_companies.render_sector_grid``) usa. O selo de frescor sai de
``core.frescor.selo_medido`` e ``mensagem_do_selo``, também os mesmos do
Streamlit.

A API não grava nada: nem lacuna, nem empresa escolhida. O que o Streamlit
registra como lacuna vai aqui nas listas ``avisos`` e ``detalhes``.

A aba 🔍 Análise de Empresa (5b) sai de ``core.analise_empresa_eua``, a mesma
regra do ``_tab_empresa`` do Streamlit. O dossiê sai de
``api.empresas_americanas_dossie`` (rota própria); o relatório do analista
continua no Streamlit; o chat do ativo sai de ``api.chat_ativo`` (rotas em
``/api/chat/ativo/us``). A aba Criação de
Portfólio (5c) sai de ``api.empresas_americanas_criacao`` e a Avaliação de
Portfólio (5d), de ``api.empresas_americanas_avaliacao``.
"""
from __future__ import annotations

import logging
import re
from typing import Any

import pandas as pd

import core.us_data as us
from api.investimentos_payload import _json_seguro
from core.analise_empresa_eua import (
    MSG_FORA_DA_VITRINE,
    MSG_NADA_ACHADO,
    MSG_SEM_BUSCA,
    MSG_SEM_UNIVERSO,
    PERIODO_PADRAO,
    PERIODOS,
    candidatos_da_busca,
    inicio_do_periodo,
    montar_analise,
    preparar_universo,
    rotulo_candidato,
)
from core.empresas_por_setor import (
    NOTA_PARECIDOS,
    SEM_RESULTADO,
    TAMANHO_PAGINA,
    card,
    grupos_por_setor,
    ordenar_empresas,
    resolver_busca,
)
from core.frescor import (
    carimbo_do_modulo,
    data_do_preco,
    mensagem_do_selo,
    resumo_curto,
    selo_medido,
)
from core.market_companies import localize_us_company_frame, normalize_us_companies
from design.componentes import AVISO_ESCALA_NAO_COMPARAVEL

_log = logging.getLogger("api")

TITULO = "Empresas Americanas"
SUBTITULO = "Análise fundamentalista e portfólios com dados corporativos SEC/GAAP."
MERCADO = "NYSE · Nasdaq · AMEX"
NOTA = ("Na web, esta tela lista as empresas por setor, mostra a análise da "
        "empresa com o chat do ativo, cria o portfólio e avalia a carteira salva. "
        "O relatório do analista continua no modo legado (Streamlit).")
VAZIO_OFFLINE = "Sem dados locais para listar as empresas."
AVISO_OFFLINE = ("Sem dados locais: a listagem de empresas depende da "
                 "sincronização do armazém americano.")
VAZIO_SEM_EMPRESAS = "Nenhuma ação americana válida encontrada na vitrine."
AVISO_FALHA_LEITURA = "A lista de empresas americanas não pôde ser lida agora."
NOTA_ABRIR = "Abrindo a análise de {ticker}."
VAZIO_OFFLINE_EMPRESA = "Sem dados locais para analisar empresas."
AVISO_FALHA_EMPRESA = "Os dados da empresa não puderam ser lidos agora."
NOTA_STREAMLIT = ("O relatório do analista continua no modo legado "
                  "(Streamlit), na aba 🔍 Empresa.")
# Símbolo da vitrine americana: letras, dígitos, ponto e hífen (BRK.B, BF-B).
SIMBOLO_VALIDO = re.compile(r"[A-Z0-9.\-]{1,12}")
# O mesmo teto da tela do Streamlit (``us.companies(limit=5000)``).
LIMITE_LEITURA = 5000


def _base() -> dict[str, Any]:
    return {"titulo": TITULO, "subtitulo": SUBTITULO, "nota": NOTA,
            "metadados": [{"rotulo": "Mercado", "valor": MERCADO},
                          {"rotulo": "Vitrine", "valor": ""}],
            "avisos": [], "detalhes": [], "vazio": None, "busca": "",
            "nota_busca": None, "abrir": None, "nota_abrir": None,
            "total": 0, "mostradas": 0, "restantes": 0, "limite": TAMANHO_PAGINA,
            "pagina": TAMANHO_PAGINA, "setores": []}


def _selo(out: dict[str, Any]) -> None:
    dados = selo_medido("us", lambda: carimbo_do_modulo("us"), lambda: data_do_preco("us"))
    if dados:
        out["metadados"][1]["valor"] = resumo_curto(dados)
    msg = mensagem_do_selo(dados)
    if msg:
        nivel, texto = msg
        out["avisos" if nivel == "aviso" else "detalhes"].append(texto)


def montar_setores(busca: str = "", limite: int = TAMANHO_PAGINA) -> dict[str, Any]:
    """Empresas por setor: ``busca`` como a caixa do Streamlit, ``limite`` cards visíveis."""
    out = _base()
    out["limite"] = limite
    _selo(out)
    try:
        status = us.data_status()
    except Exception:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler o estado do armazém americano", exc_info=True)
        status = {"offline": True}
    if status.get("offline"):
        out["vazio"] = VAZIO_OFFLINE
        out["avisos"].append(AVISO_OFFLINE)
        return out
    try:
        companies = normalize_us_companies(us.companies(limit=LIMITE_LEITURA))
    except Exception as exc:  # noqa: BLE001 - mesma fronteira do Streamlit
        _log.warning("Falha ao ler as empresas americanas", exc_info=True)
        out["avisos"].append(AVISO_FALHA_LEITURA)
        out["detalhes"].append(f"Leitura das empresas: {type(exc).__name__}.")
        out["vazio"] = VAZIO_SEM_EMPRESAS
        return out
    if companies is None or companies.empty:
        out["vazio"] = VAZIO_SEM_EMPRESAS
        return out

    # O Streamlit devolve o texto da caixa com ``.strip()`` (render_company_search).
    query = (busca or "").strip()
    out["busca"] = query
    if query:
        r = resolver_busca(companies, query)
        companies = r["empresas"]
        if r["abrir"]:
            out["abrir"] = r["abrir"]
            out["nota_abrir"] = NOTA_ABRIR.format(ticker=r["abrir"])
        if r["parecidos"]:
            out["nota_busca"] = NOTA_PARECIDOS

    if companies.empty:
        out["vazio"] = SEM_RESULTADO
        return _json_seguro(out)
    df = ordenar_empresas(companies)
    total = int(len(df))
    out["total"] = total
    out["mostradas"] = min(limite, total)
    out["restantes"] = max(total - limite, 0)
    out["setores"] = [
        {"titulo": g["titulo"], "classificado": g["classificado"], "total": g["total"],
         "cards": [card(row) for _, row in g["empresas"].iterrows()]}
        for g in grupos_por_setor(df, limite)
    ]
    return _json_seguro(out)


# ── Aba 🔍 Análise de Empresa (5b) ─────────────────────────────────────────

def _offline() -> bool:
    try:
        return bool(us.data_status().get("offline"))
    except Exception:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler o estado do armazém americano", exc_info=True)
        return True


def _universo() -> pd.DataFrame:
    return preparar_universo(us.scored_universe())


def buscar_empresa(busca: str = "") -> dict[str, Any]:
    """Botão **Analisar**: um candidato abre direto, vários viram escolha."""
    out: dict[str, Any] = {"busca": (busca or "").strip(), "candidatos": [],
                           "abrir": None, "aviso": None, "vazio": None, "detalhes": []}
    if not out["busca"]:
        out["aviso"] = MSG_SEM_BUSCA
        return out
    if _offline():
        out["vazio"] = VAZIO_OFFLINE_EMPRESA
        return out
    try:
        universo = _universo()
    except Exception as exc:  # noqa: BLE001
        _log.warning("Falha ao ler o universo americano pontuado", exc_info=True)
        out["vazio"] = AVISO_FALHA_EMPRESA
        out["detalhes"].append(f"Universo pontuado: {type(exc).__name__}.")
        return out
    if universo.empty:
        out["vazio"] = MSG_SEM_UNIVERSO
        return out
    candidatos = candidatos_da_busca(universo, out["busca"])
    if len(candidatos) == 1:
        out["abrir"] = candidatos[0][0]
    elif candidatos:
        out["candidatos"] = [{"ticker": tk, "nome": nome, "rotulo": rotulo_candidato(tk, nome)}
                             for tk, nome in candidatos]
    else:
        out["aviso"] = MSG_NADA_ACHADO
    return out


def _registros(frame: pd.DataFrame | None, colunas: dict[str, str]) -> list[dict[str, Any]]:
    if frame is None or frame.empty:
        return []
    sub = frame[[c for c in colunas if c in frame]].rename(columns=colunas)
    return _json_seguro(sub.astype(object).where(sub.notna(), None).to_dict("records"))


def _serie(bloco: dict | None) -> dict[str, Any] | None:
    """Série com seletor: opções (chave, rótulo), escolha padrão e linhas por ano."""
    if bloco is None:
        return None
    colunas = list(bloco["colunas"])
    # Sem seletor no Streamlit (fluxo, capital): todas as colunas entram.
    escolha = bloco.get("padrao", [bloco["rotulos"][c] for c in colunas])
    return {
        "opcoes": [{"chave": c, "rotulo": bloco["rotulos"][c]} for c in colunas],
        "padrao": [c for c in colunas if bloco["rotulos"][c] in escolha],
        "linhas": _registros(bloco["tabela"], {"fiscal_year": "ano", **{c: c for c in colunas}}),
    }


# Tipo do selo (``badge_status``) → tom da web.
_TOM_DO_SELO = {"sucesso": "positivo", "info": "info", "neutro": "neutro",
                "alerta": "alerta", "erro": "negativo"}


def _retornos(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Retorno anual em duas séries (alta e queda), para a cor sair do sinal da conta."""
    linhas = []
    for r in _registros(frame, {"Ano": "ano", "Retorno": "retorno", "Positivo": "positivo",
                                "Texto": "texto"}):
        positivo = bool(r.pop("positivo"))
        r["alta"] = r["retorno"] if positivo else None
        r["queda"] = None if positivo else r["retorno"]
        linhas.append(r)
    return linhas


def _score(bloco: dict) -> dict[str, Any]:
    selo = dict(bloco["selo"])
    selo["tom"] = _TOM_DO_SELO.get(selo["tipo"], "neutro")
    return {**bloco, "selo": selo}


def _base_empresa(symbol: str) -> dict[str, Any]:
    return {"symbol": symbol, "encontrada": False, "vazio": None, "avisos": [],
            "detalhes": [], "nota_streamlit": NOTA_STREAMLIT,
            "aviso_escala": AVISO_ESCALA_NAO_COMPARAVEL}


def montar_empresa(symbol: str) -> dict[str, Any]:
    """Análise de ``symbol``: os mesmos números da aba 🔍 Empresa do Streamlit."""
    symbol = (symbol or "").strip().upper()
    out = _base_empresa(symbol)
    if not SIMBOLO_VALIDO.fullmatch(symbol):
        out["vazio"] = MSG_FORA_DA_VITRINE
        return out
    if _offline():
        out["vazio"] = VAZIO_OFFLINE_EMPRESA
        return out
    try:
        universo = _universo()
    except Exception as exc:  # noqa: BLE001
        _log.warning("Falha ao ler o universo americano pontuado", exc_info=True)
        out["vazio"] = AVISO_FALHA_EMPRESA
        out["detalhes"].append(f"Universo pontuado: {type(exc).__name__}.")
        return out
    if universo.empty:
        out["vazio"] = MSG_SEM_UNIVERSO
        return out
    match = universo[universo["symbol"] == symbol]
    if match.empty:
        out["vazio"] = MSG_FORA_DA_VITRINE
        # A vitrine não é o limite do que o projeto sabe: antes de concluir
        # "sem dado", a tela diz o que o armazém local tem deste símbolo.
        from core.varredura_armazem import resumo_para_tela

        varredura = resumo_para_tela("us", symbol)
        if varredura:
            out["avisos"].append(varredura)
        return out
    row = localize_us_company_frame(match).iloc[0]
    try:
        analise = montar_analise(symbol, row, us.company_financials(symbol),
                                 us.company_market_data(symbol))
    except Exception as exc:  # noqa: BLE001
        _log.warning("Falha ao montar a análise de %s", symbol, exc_info=True)
        out["vazio"] = AVISO_FALHA_EMPRESA
        out["detalhes"].append(f"Análise da empresa: {type(exc).__name__}.")
        return out

    precos = analise["precos"]
    inicios = {p: inicio_do_periodo(precos, p) for p in PERIODOS}
    out.update({
        "encontrada": True,
        "nome": analise["nome"], "setor": analise["setor"], "industria": analise["industria"],
        "logo": analise["logo"], "preco_texto": analise["preco_texto"],
        "avisos": [a["mensagem"] for a in analise["avisos"]],
        "precos": _registros(precos, {"date": "data", "price": "preco"}),
        "periodos": [{"rotulo": p, "inicio": inicios[p]} for p in PERIODOS],
        "periodo_padrao": PERIODO_PADRAO,
        "retornos": _retornos(analise["retornos"]),
        "cagr": analise["cagr"], "ultimo": analise["ultimo"],
        "demonstracoes": _serie(analise["demonstracoes"]),
        "dividendos": _registros(analise["dividendos"],
                                 {"fiscal_year": "ano", "dividends_per_share": "valor"}),
        "multiplos": _serie(analise["multiplos"]),
        "caixa": analise["caixa"], "fluxo": _serie(analise["fluxo"]),
        "capital": analise["capital"], "capital_grafico": _serie(analise["capital_grafico"]),
        "rentabilidade": analise["rentabilidade"], "valuation": analise["valuation"],
        "estrutura": analise["estrutura"], "score": _score(analise["score"]),
    })
    return _json_seguro(out)
