"""Payload de Empresas B3, etapa 6a (aba 🏢 Empresas por Setor), só leitura.

O filtro de ações, os logos e os textos saem de ``core.empresas_b3_setores``;
a grade por setor, de ``core.empresas_por_setor``; o selo de frescor, de
``core.frescor``; o aviso de trimestre defasado, de
``core.b3_atualidade_trimestral.aviso_da_medida``; o aviso da cópia congelada,
de ``core.fonte_b3``. É a mesma regra da tela do Streamlit
(``views/empresas_b3.py``).

A API não grava nada: o que o Streamlit registra como lacuna vai aqui nas
listas ``avisos`` e ``detalhes``.
"""
from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any

import pandas as pd

import core.analise_empresa_b3 as _ae
import core.b3_data as _db
import core.b3_yfinance as _b3yf
import core.market_read as _mr
from api.empresas_americanas_criacao import _com_cache
from api.investimentos_payload import _json_seguro
from core.b3_atualidade_trimestral import aviso_da_medida, medir_banco
from core.busca_empresa import buscar_empresas, normalizar_ticker
from core.empresas_b3_setores import (
    AVISO_CADASTRO_VAZIO_ABA,
    INFO_INDISPONIVEL,
    ROTULO_SEM_SETOR_B3,
    aviso_do_cadastro,
    logo_url,
    so_acoes,
)
from core.empresas_por_setor import (
    TAMANHO_PAGINA,
    card,
    grupos_por_setor,
    ordenar_empresas,
)
from core.fonte_b3 import (
    AVISO_RESERVA_TELA,
    ConexaoB3,
    aviso_reserva,
    conferir_volta,
    detalhe_reserva,
    geracao,
)
from core.frescor import (
    carimbo_do_modulo,
    data_do_preco,
    mensagem_do_selo,
    resumo_curto,
    selo_medido,
)
from core.market_companies import normalize_b3_companies

_log = logging.getLogger("api")

TITULO = "Empresas B3"
SUBTITULO = "Análise fundamentalista e construção quantitativa de portfólios brasileiros."
MERCADO = "B3 · Brasil"
NOTA = ("Na web, as cinco abas desta tela só leem; o chat do ativo e o da carteira salva "
        "conversam. Ficam no modo legado (Streamlit): gerar e salvar a carteira da Criação de Portfólio e a "
        "análise por LLM da Avaliação.")
AVISO_FALHA_LEITURA = "A lista de empresas da B3 não pôde ser lida agora."

# Uma hora, como o ``st.cache_data`` de ``design.componentes``; a chave é o dia e
# a geração de ``core.fonte_b3``: a volta do armazém troca a geração e a medida
# feita sobre a cópia congelada deixa de valer.
_ATUALIDADE_TTL_S = 3600.0
_atualidade_cache: dict[tuple, tuple[float, Any]] = {}


def _base() -> dict[str, Any]:
    return {"titulo": TITULO, "subtitulo": SUBTITULO, "nota": NOTA,
            "metadados": [{"rotulo": "Mercado", "valor": MERCADO}],
            "avisos": [], "detalhes": [], "vazio": None,
            "total": 0, "mostradas": 0, "restantes": 0, "limite": TAMANHO_PAGINA,
            "pagina": TAMANHO_PAGINA, "setores": []}


def _selo(out: dict[str, Any]) -> None:
    """Idade da vitrine, como ``frescor_da_vitrine`` + ``selo_de_frescor`` do Streamlit."""
    dados = selo_medido("b3", lambda: carimbo_do_modulo("b3"), lambda: data_do_preco("b3"))
    if dados:
        out["detalhes"].append(f"Vitrine B3: {resumo_curto(dados)}.")
    msg = mensagem_do_selo(dados)
    if msg:
        nivel, texto = msg
        out["avisos" if nivel == "aviso" else "detalhes"].append(texto)


def _medida_atualidade() -> dict | None:
    hoje = date.today()
    return _com_cache(_atualidade_cache, (hoje.isoformat(), geracao()), _ATUALIDADE_TTL_S,
                      lambda: medir_banco(ConexaoB3(), hoje))


def _atualidade(out: dict[str, Any]) -> None:
    """Trimestre defasado; falha em silêncio, como ``aviso_atualidade_trimestral_b3``."""
    try:
        saida = aviso_da_medida(_medida_atualidade())
    except Exception:  # noqa: BLE001 - contexto nao derruba a tela
        _log.warning("Falha ao medir a atualidade da base B3", exc_info=True)
        return
    if saida:
        tipo, texto = saida
        out["avisos" if tipo == "aviso" else "detalhes"].append(texto)


def _reserva(out: dict[str, Any]) -> None:
    """Cópia congelada do Supabase: o aviso vai para o topo, como o ``slot_reserva``."""
    motivo = aviso_reserva()
    if motivo:
        out["avisos"].insert(0, AVISO_RESERVA_TELA)
        out["detalhes"].append(detalhe_reserva(motivo))


def conferir_volta_do_armazem() -> None:
    """Antes de ler: se a B3 caiu na cópia congelada e o armazém voltou, limpa o cache.

    É o que o ``app.py`` do Streamlit faz antes de desenhar a tela; sem isso a
    lista de empresas ficaria na cópia congelada até o cache vencer, enquanto o
    selo, que lê ao vivo, já descreveria o armazém. A conferência é extra: falha
    não derruba a tela.
    """
    try:
        conferir_volta()
    except Exception:  # noqa: BLE001 - conferência é extra, nunca requisito
        _log.warning("Falha ao conferir se o armazém voltou", exc_info=True)


def montar_setores(limite: int = TAMANHO_PAGINA) -> dict[str, Any]:
    """Empresas B3 por setor; ``limite`` é quantos cards ficam visíveis."""
    conferir_volta_do_armazem()
    out = _base()
    out["limite"] = limite
    _selo(out)
    _atualidade(out)
    try:
        df_set = _db.load_setores()
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler o cadastro de setores da B3", exc_info=True)
        out["avisos"].append(AVISO_FALHA_LEITURA)
        out["detalhes"].append(f"Leitura dos setores: {type(exc).__name__}.")
        out["vazio"] = INFO_INDISPONIVEL
        _reserva(out)
        return out
    # A proveniência é lida antes do filtro: ``attrs`` pode não sobreviver a ele.
    fallback_legado = bool(getattr(df_set, "attrs", {}).get("fallback_legado"))
    df_set = so_acoes(df_set)
    aviso = aviso_do_cadastro(df_set, fallback_legado)
    if aviso:
        out["avisos"].append(aviso)
    if df_set.empty:
        out["vazio"] = INFO_INDISPONIVEL
        out["avisos"].append(AVISO_CADASTRO_VAZIO_ABA)
        _reserva(out)
        return out

    df = ordenar_empresas(normalize_b3_companies(df_set, logo_url))
    total = int(len(df))
    out["total"] = total
    out["mostradas"] = min(limite, total)
    out["restantes"] = max(total - limite, 0)
    out["setores"] = [
        {"titulo": g["titulo"], "classificado": g["classificado"], "total": g["total"],
         "cards": [card(row) for _, row in g["empresas"].iterrows()]}
        for g in grupos_por_setor(df, limite, ROTULO_SEM_SETOR_B3)
    ]
    _reserva(out)
    return _json_seguro(out)


# ── Etapa 6b: aba 🔍 Análise de Empresa ──────────────────────────────────────

NOTA_STREAMLIT = ("Score e critérios de avaliação e relatório do analista continuam no "
                  "modo legado (Streamlit).")
AVISO_FALHA_EMPRESA = "Os dados da empresa não puderam ser lidos agora."
TICKER_VALIDO = re.compile(r"[A-Z0-9]{1,12}")

# Dez minutos, como o ``st.cache_data(ttl=600)`` das leituras ao vivo do
# Streamlit (yfinance); a geração de ``core.fonte_b3`` entra na chave: a volta
# do armazém invalida a análise montada sobre a cópia congelada.
_EMPRESA_TTL_S = 600.0
_empresa_cache: dict[tuple, tuple[float, Any]] = {}
_universo_cache: dict[tuple, tuple[float, Any]] = {}


def _sem_negrito(texto: str | None) -> str | None:
    """O Streamlit desenha ``**X**`` em negrito; a web mostra texto puro."""
    return texto.replace("**", "") if isinstance(texto, str) else texto


def _universo() -> tuple[str, ...]:
    return _com_cache(_universo_cache, ("universo", geracao()), _EMPRESA_TTL_S,
                      lambda: _ae.universo_b3(_db.load_setores, _db.load_multiplos_todos))


def _setores() -> pd.DataFrame:
    """Cadastro só de ações, como o ``df_set`` que a tela recebe; falha vira vazio."""
    try:
        return so_acoes(_db.load_setores())
    except Exception:  # noqa: BLE001 - sem cadastro, o cabeçalho usa o próprio ticker
        _log.warning("Falha ao ler o cadastro de setores da B3", exc_info=True)
        return pd.DataFrame(columns=["ticker", "nome_empresa", "SETOR", "SUBSETOR"])


def buscar_empresa(busca: str = "") -> dict[str, Any]:
    """Botão **Analisar**: um candidato abre direto, vários viram escolha.

    Sem candidato, o texto segue como ticker e cai na validação do universo,
    que sugere tickers parecidos -- como no Streamlit.
    """
    out: dict[str, Any] = {"busca": (busca or "").strip(), "candidatos": [], "legenda": None,
                           "abrir": None, "aviso": None, "detalhes": []}
    if not out["busca"]:
        out["aviso"] = _ae.MSG_SEM_BUSCA
        return out
    conferir_volta_do_armazem()
    try:
        universo = _universo()
    except Exception as exc:  # noqa: BLE001 - a busca segue só pelo cadastro
        _log.warning("Falha ao ler o universo B3", exc_info=True)
        universo = ()
        out["detalhes"].append(f"Universo B3: {type(exc).__name__}.")
    candidatos = buscar_empresas(out["busca"], _setores(), universo)
    if len(candidatos) == 1:
        out["abrir"] = candidatos[0][0]
    elif candidatos:
        out["legenda"] = _ae.legenda_candidatos(len(candidatos))
        out["candidatos"] = [{"ticker": tk, "nome": nome,
                              "rotulo": _ae.rotulo_candidato(tk, nome)}
                             for tk, nome in candidatos]
    else:
        out["abrir"] = normalizar_ticker(out["busca"]) or None
    return out


def _linhas(frame: pd.DataFrame | None, colunas: dict[str, str]) -> list[dict[str, Any]]:
    if frame is None or frame.empty:
        return []
    sub = frame[[c for c in colunas if c in frame]].rename(columns=colunas)
    return _json_seguro(sub.astype(object).where(sub.notna(), None).to_dict("records"))


def _serie(bloco: dict | None, *, com_seletor: bool = True) -> dict[str, Any] | None:
    """Série por data: opções (chave, rótulo), escolha padrão e linhas."""
    if bloco is None or not bloco.get("colunas"):
        return None
    colunas = list(bloco["colunas"])
    padrao = list(bloco["padrao"]) if com_seletor else colunas
    return {
        "opcoes": [{"chave": c, "rotulo": bloco["rotulos"][c]} for c in colunas],
        "padrao": [c for c in colunas if c in padrao],
        "linhas": _linhas(bloco["tabela"], {"Data": "data", **{c: c for c in colunas}}),
    }


def _retornos(frame: pd.DataFrame | None) -> list[dict[str, Any]]:
    """Retorno anual em duas séries (alta e queda), para a cor sair do sinal da conta."""
    linhas = []
    for r in _linhas(frame, {"Ano": "ano", "Retorno": "retorno", "Positivo": "positivo",
                             "Texto": "texto"}):
        positivo = bool(r.pop("positivo"))
        r["ano"] = str(r["ano"])
        r["alta"] = r["retorno"] if positivo else None
        r["queda"] = None if positivo else r["retorno"]
        linhas.append(r)
    return linhas


def _base_empresa(ticker: str) -> dict[str, Any]:
    return {"ticker": ticker, "encontrada": False, "vazio": None, "fora": None,
            "avisos": [], "detalhes": [], "nota_streamlit": NOTA_STREAMLIT}


def _ler_analise(tk: str) -> dict[str, Any]:
    """Lê as fontes da aba (banco e yfinance ao vivo, só GET) e monta a análise."""
    df_set = _setores()
    preco, preco_status = _b3yf.preco_atual_com_status(tk)
    df_fin = _db.load_demonstracoes(tk)
    df_mult_hist = _db.load_multiplos_historico(tk)
    mult = _db.load_multiplos(tk)
    df_divs, fonte_divs, registros = _b3yf.proventos_anuais(
        tk, _mr.load_dividendos_anuais, _b3yf.dividendos_anuais)
    df_precos = _b3yf.precos_diarios(tk)

    from core.inteligencia_ativos.fontes_valuation import referencia_b3
    from core.varredura_armazem import resumo_para_tela

    return _ae.montar_analise(
        tk, df_set, preco=preco, preco_status=preco_status, df_fin=df_fin,
        df_mult_hist=df_mult_hist, mult=mult, df_divs=df_divs, fonte_divs=fonte_divs,
        registros_divs=registros, df_precos=df_precos,
        referencia=referencia_b3(mult.to_dict()),
        varredura=lambda: resumo_para_tela("b3", tk)), df_fin, df_mult_hist


def _cards(cards: list[dict]) -> list[dict]:
    return [{**c, "legenda": _sem_negrito(c.get("legenda"))} for c in cards]


def _montar_empresa(tk: str) -> dict[str, Any]:
    out = _base_empresa(tk)
    universo = _universo()
    if universo and tk not in universo:
        from core.varredura_armazem import resumo_para_tela

        fora = _ae.fora_do_universo(tk, universo, resumo_para_tela("b3", tk))
        out["fora"] = {"erro": _sem_negrito(fora["erro"]), "sugestoes": fora["sugestoes"],
                       "varredura": fora["varredura"]}
        out["avisos"].append(fora["aviso"]["mensagem"])
        return _json_seguro(out)

    analise, df_fin, df_mult_hist = _ler_analise(tk)
    precos = analise["precos"]
    inicios = ({p: _ae.inicio_do_periodo(precos, p) for p in _ae.PERIODOS}
               if precos is not None else {})
    vazio = analise["sem_precos"]
    capital = analise["capital"]
    fluxo = analise["fluxo"]
    out.update({
        "encontrada": True,
        "nome": analise["nome"], "setor": analise["setor"], "subsetor": analise["subsetor"],
        "logo": logo_url(tk),
        "cotacao": analise["cotacao"],
        "legenda_indicadores": analise["legenda_indicadores"],
        "precos": _linhas(precos, {"Data": "data", "Preco": "preco"}),
        "periodos": [{"rotulo": p, "inicio": inicios.get(p)} for p in _ae.PERIODOS],
        "periodo_padrao": _ae.PERIODO_PADRAO,
        "retornos": _retornos(analise["retornos"]),
        "sem_precos": ({"info": _sem_negrito(vazio["info"]), "varredura": vazio["varredura"]}
                       if vazio else None),
        "fundamentos": analise["fundamentos"],
        "cagr": _cards(analise["cagr"]),
        "ultimo": _cards(analise["ultimo"]),
        # Cabeçalhos como no Streamlit: aparecem quando a série tem ``Data``,
        # mesmo que nenhuma coluna desenhe.
        "titulo_dre": analise["fundamentos"] and _ae.tem_serie(df_fin),
        "dre": _serie(analise["dre"]),
        "dividendos": _linhas(analise["dividendos"], {"Data": "data", "Dividendos": "valor"}),
        "titulo_multiplos": analise["fundamentos"] and _ae.tem_serie(df_mult_hist),
        "multiplos": _serie(analise["multiplos"]),
        "fluxo": ({"cards": _cards(fluxo["cards"]), "serie": _serie(fluxo, com_seletor=False)}
                  if fluxo else None),
        "capital": ({"cards": _cards(capital["cards"]),
                     "serie": _serie(capital, com_seletor=False)} if capital else None),
        "indicadores": [{"grupo": g, "titulo": b["titulo"], "colunas": b["colunas"],
                         "cards": _cards(b["cards"]), "legenda": b["legenda"]}
                        for g, b in analise["indicadores"].items()],
        "avisos": [a["mensagem"] for a in analise["avisos"]],
        "detalhes": [d["mensagem"] for d in analise["detalhes"]],
    })
    return _json_seguro(out)


def montar_empresa(ticker: str) -> dict[str, Any]:
    """Análise de ``ticker``: os mesmos números da aba 🔍 Análise de Empresa do Streamlit."""
    tk = normalizar_ticker(ticker or "")
    out = _base_empresa(tk)
    if not tk or not TICKER_VALIDO.fullmatch(tk):
        out["vazio"] = _ae.MSG_SEM_BUSCA
        return out
    conferir_volta_do_armazem()
    try:
        res = _com_cache(_empresa_cache, (tk, geracao()), _EMPRESA_TTL_S,
                         lambda: _montar_empresa(tk))
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao montar a análise de %s", tk, exc_info=True)
        out["vazio"] = AVISO_FALHA_EMPRESA
        out["detalhes"].append(f"Análise da empresa: {type(exc).__name__}.")
        return out
    res = dict(res)
    res["avisos"] = list(res["avisos"])
    res["detalhes"] = list(res["detalhes"])
    _reserva(res)
    return res
