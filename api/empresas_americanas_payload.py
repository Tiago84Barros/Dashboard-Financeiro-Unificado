"""Payload de Empresas Americanas (etapa 5a: Empresas por Setor), só leitura.

A grade por setor e a busca saem de ``core.empresas_por_setor``, a mesma regra
que o Streamlit (``views/empresas_americanas.py`` e
``design.market_companies.render_sector_grid``) usa. O selo de frescor sai de
``core.frescor.selo_medido`` e ``mensagem_do_selo``, também os mesmos do
Streamlit.

A API não grava nada: nem lacuna, nem empresa escolhida. O que o Streamlit
registra como lacuna vai aqui nas listas ``avisos`` e ``detalhes``. As abas
Empresa, Criação e Avaliação de Portfólio continuam no Streamlit por enquanto.
"""
from __future__ import annotations

import logging
from typing import Any

import core.us_data as us
from api.investimentos_payload import _json_seguro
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
from core.market_companies import normalize_us_companies

_log = logging.getLogger("api")

TITULO = "Empresas Americanas"
SUBTITULO = "Análise fundamentalista e portfólios com dados corporativos SEC/GAAP."
MERCADO = "NYSE · Nasdaq · AMEX"
NOTA = ("Na web, esta tela por enquanto só lista as empresas por setor. A análise "
        "da empresa, a criação e a avaliação de portfólio continuam no Streamlit.")
VAZIO_OFFLINE = "Sem dados locais para listar as empresas."
AVISO_OFFLINE = ("Sem dados locais: a listagem de empresas depende da "
                 "sincronização do armazém americano.")
VAZIO_SEM_EMPRESAS = "Nenhuma ação americana válida encontrada na vitrine."
AVISO_FALHA_LEITURA = "A lista de empresas americanas não pôde ser lida agora."
NOTA_ABRIR = "A análise de {ticker} ainda está no Streamlit (aba 🔍 Empresa)."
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
