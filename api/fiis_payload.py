"""Payload da Seleção de FIIs, só leitura: cabeçalho, aba 📋 FIIs Disponíveis (7a)
e aba 🔎 Busca de ativo (7b).

As regras saem de ``core.fii_tela`` -- a mesma casa da tela do Streamlit
(``views/fiis.py``): montagem do universo, gate de publicação, filtros,
ordem por categoria, cards e textos de qualidade. A cobertura do universo
sai de ``core.universo_decisao`` (``Universo.texto_cobertura``), a mesma linha
de ``design.componentes.aviso_cobertura_do_universo("fii")``.

A API não grava nada: o que o Streamlit registra como lacuna vai aqui nas
listas ``avisos`` e ``detalhes``. A Carteira-modelo por liquidez mora em
``api.fiis_carteira_payload``, a seleção integrada em
``api.fiis_carteira_integrada`` e a Retrospectiva em ``api.fiis_retrospectiva``;
salvar a carteira mora em ``api.carteira_padrao.salvar_fii``, o chat da
Carteira-modelo em ``api.chat_carteira_fii`` e o do FII em ``api.chat_ativo``;
o mapa de correlação e o relatório do analista ficam no Streamlit nesta etapa.
"""
from __future__ import annotations

import logging
from typing import Any

import pandas as pd

import core.market_read as _mr
from api.comum import proteger_logger
from api.empresas_americanas_criacao import _com_cache
from api.investimentos_payload import _json_seguro
from core import fii_tela
from core.fii_portfolio_v4 import LIVE_PORTFOLIO_STRATEGY_ID
from core.fii_validation import validation_supports_strategy
from core.glossario import INTERVALO_95_EXCESSO_IFIX
from design.componentes import AVISO_ESCALA_NAO_COMPARAVEL

_log = logging.getLogger("api")
proteger_logger(_log)

NOTA = ("Na web, esta tela lê as quatro abas: FIIs Disponíveis, Busca de ativo, "
        "Carteira-modelo e Retrospectiva; a carteira-modelo também se salva aqui. "
        "O mapa de correlação e o relatório do analista seguem no modo legado (Streamlit); "
        "o chat da Carteira-modelo conversa aqui, na própria aba, e o chat do FII conversa aqui, "
        "na Busca de ativo.")
NOTA_RELATORIO = ("O relatório do analista deste FII segue no modo legado (Streamlit), "
                  "na aba 🔎 Busca de ativo.")
AVISO_TICKER_FORA = "{tk} não está entre os FIIs da vitrine; a busca mostra o primeiro da lista."
AVISO_FALHA_VALIDACAO = "A validação da metodologia de FIIs não pôde ser lida agora."
AVISO_FALHA_LEITURA = "O universo de FIIs não pôde ser lido agora."
AVISO_FALHA_IMOVEIS = fii_tela.AVISO_FALHA_IMOVEIS

# Mesmo TTL do ``st.cache_data`` de ``design.componentes._universo_cacheado``:
# ``universo_fii`` leva cerca de 1,6 s e não muda a cada clique de filtro.
_COBERTURA_TTL_S = 900.0
_cobertura_cache: dict[tuple, tuple[float, Any]] = {}


def _base() -> dict[str, Any]:
    return {
        "titulo": fii_tela.TITULO, "subtitulo": fii_tela.SUBTITULO, "nota": NOTA,
        "metadados": [], "legenda": INTERVALO_95_EXCESSO_IFIX,
        "avisos": [], "detalhes": [], "vazio": None, "aprovado": None,
        "filtros": {"categorias": [], "tipos": []},
        "contagem": None, "total": 0, "mostradas": 0, "restantes": 0,
        "limite": 0, "pagina": fii_tela.TAMANHO_PAGINA_DISPONIVEIS,
        "grupos": [], "rodape": None,
        "aviso_escala": AVISO_ESCALA_NAO_COMPARAVEL,
    }


def _texto_cobertura() -> str | None:
    def ler() -> str | None:
        import core.universo_decisao as ud
        return ud.universo_fii().texto_cobertura()

    try:
        return _com_cache(_cobertura_cache, ("fii",), _COBERTURA_TTL_S, ler)
    except Exception:  # noqa: BLE001 - contexto não derruba a tela, como no Streamlit
        _log.warning("Falha ao medir a cobertura do universo de FIIs", exc_info=True)
        return None


def montar_disponiveis(
    *, categoria: str | None = None, tipo: str | None = None,
    dy_min: float = 0.0, pvp_max: float = 1.3,
    limite: int = fii_tela.TAMANHO_PAGINA_DISPONIVEIS,
) -> dict[str, Any]:
    """Cabeçalho da tela e a aba FIIs Disponíveis com os filtros pedidos.

    ``dy_min`` vem em pontos percentuais (0 a 20), como o controle da tela.
    """
    out = _base()
    out["detalhes"].append(fii_tela.texto_versao_metodologia())

    try:
        validation = _mr.load_fii_validation_status(fii_tela.METHODOLOGY_VERSION)
        validation_applicable = validation_supports_strategy(
            validation, LIVE_PORTFOLIO_STRATEGY_ID)
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler a validação de FIIs", exc_info=True)
        out["avisos"].append(AVISO_FALHA_VALIDACAO)
        out["detalhes"].append(f"Leitura da validação: {type(exc).__name__}.")
        validation, validation_applicable = {}, False
    out["metadados"] = [
        {"rotulo": "Validação", "valor": fii_tela.rotulo_validacao(validation_applicable)},
        {"rotulo": "Excesso vs IFIX", "valor": fii_tela.metadado_do_excesso(validation)},
    ]

    try:
        inputs = _mr.load_fii_methodology_inputs()
        universo = fii_tela.montar_universo(inputs, validation_applicable)
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler o universo de FIIs", exc_info=True)
        out["avisos"].append(AVISO_FALHA_LEITURA)
        out["detalhes"].append(f"Leitura do universo: {type(exc).__name__}.")
        out["vazio"] = fii_tela.TEXTO_INDISPONIVEL
        return _json_seguro(out)
    if universo is None:
        lacuna = fii_tela.lacuna_universo_vazio(inputs)
        out["avisos"].append(lacuna["texto"])
        out["vazio"] = fii_tela.TEXTO_INDISPONIVEL
        return _json_seguro(out)

    df, ranked, gate, metrics = universo.df, universo.ranked, universo.gate, universo.metrics
    if gate.can_publish_recommendation:
        out["aprovado"] = fii_tela.TEXTO_APROVADO
    out["detalhes"].extend([
        fii_tela.texto_qualidade_resumo(metrics),
        fii_tela.publication_gate_message(metrics, gate),
        fii_tela.texto_qualidade_detalhe(metrics, gate),
    ])
    lacuna = fii_tela.lacuna_divergencia(metrics)
    if lacuna is not None:
        out["avisos"].append(lacuna["texto"])

    out["filtros"] = fii_tela.opcoes_de_filtro(ranked)
    view = fii_tela.filtrar_disponiveis(
        ranked, categoria=categoria or None, tipo=tipo or None,
        dy_min=dy_min, pvp_max=pvp_max)
    if view.empty:
        out["contagem"] = fii_tela.TEXTO_SEM_FILTRO
    else:
        ordenado = fii_tela.ordenar_disponiveis(view)
        total = len(ordenado)
        out.update({
            "contagem": fii_tela.texto_contagem_filtro(total),
            "total": total, "limite": limite,
            "mostradas": min(limite, total), "restantes": max(total - limite, 0),
            "grupos": fii_tela.grupos_disponiveis(ordenado, limite),
        })

    out["detalhes"].append(fii_tela.texto_metodologia_ranking(df, ranked))
    publicavel = bool(gate.can_publish_recommendation)
    out["rodape"] = fii_tela.selection_status_copy(
        validation_applicable=publicavel, can_publish=publicavel)["footer"]
    cobertura = _texto_cobertura()
    if cobertura:
        out["detalhes"].append(cobertura)
    return _json_seguro(out)


def _ler_universo(out: dict[str, Any]):
    """Universo da vitrine, como em ``montar_disponiveis``; falha vira aviso nomeado."""
    try:
        validation = _mr.load_fii_validation_status(fii_tela.METHODOLOGY_VERSION)
        validation_applicable = validation_supports_strategy(
            validation, LIVE_PORTFOLIO_STRATEGY_ID)
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler a validação de FIIs", exc_info=True)
        out["avisos"].append(AVISO_FALHA_VALIDACAO)
        out["detalhes"].append(f"Leitura da validação: {type(exc).__name__}.")
        validation_applicable = False
    try:
        inputs = _mr.load_fii_methodology_inputs()
        return fii_tela.montar_universo(inputs, validation_applicable)
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler o universo de FIIs", exc_info=True)
        out["avisos"].append(AVISO_FALHA_LEITURA)
        out["detalhes"].append(f"Leitura do universo: {type(exc).__name__}.")
        return None


def _serie(df: pd.DataFrame, coluna: str) -> list[dict[str, Any]]:
    """[{data, valor}] da coluna, sem linhas vazias, em ordem de data."""
    s = df[["Data", coluna]].dropna()
    s = s.assign(Data=pd.to_datetime(s["Data"], errors="coerce")).dropna(subset=["Data"])
    return [{"data": d, "valor": float(v)} for d, v in s.sort_values("Data").itertuples(index=False)]


def _texto_ou_traco(v) -> str:
    return "—" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)


def _linhas_imoveis(imoveis: pd.DataFrame) -> list[dict[str, Any]]:
    """Linhas da tabela de imóveis com os formatos do ``st.dataframe`` da view."""
    def pct(v) -> str:
        return "—" if v is None or pd.isna(v) else f"{v*100:.2f}%"

    def area(v) -> str:
        return "—" if v is None or pd.isna(v) else f"{v:.0f}"

    linhas = []
    for i, r in enumerate(imoveis.to_dict("records")):
        linhas.append({
            "id": i,
            "imovel": _texto_ou_traco(r.get("Imóvel")),
            "area": area(r.get("Área_m2")),
            "vacancia": pct(r.get("Vacância")),
            "cidade": _texto_ou_traco(r.get("Cidade")),
            "uf": _texto_ou_traco(r.get("UF")),
            "regiao": _texto_ou_traco(r.get("Região")),
            "segmento": _texto_ou_traco(r.get("Segmento")),
            "receita": pct(r.get("Pct_Receita")),
            "fonte": _texto_ou_traco(r.get("Fonte")),
        })
    return linhas


def _base_busca() -> dict[str, Any]:
    return {
        "titulo": fii_tela.TITULO, "subtitulo": fii_tela.SUBTITULO, "nota": NOTA,
        "legenda": fii_tela.TEXTO_BUSCA_LEGENDA, "avisos": [], "detalhes": [],
        "vazio": None, "opcoes": [], "ticker": None, "cabecalho": None, "tags": None,
        "kpis": [], "historico": None, "proventos": [], "composicao": [],
        "imoveis": None, "nota_relatorio": NOTA_RELATORIO,
        "rotulos": {
            "pvp": fii_tela.ROTULO_PVP_MENSAL, "vpa": fii_tela.ROTULO_VPA_MENSAL,
            "proventos": fii_tela.ROTULO_PROVENTOS,
            "composicao": fii_tela.LEGENDA_COMPOSICAO,
            "por_regiao": fii_tela.ROTULO_IMOVEIS_POR_REGIAO,
        },
    }


def _historico(out: dict[str, Any], tk: str) -> None:
    try:
        met = _mr.load_fii_metrics_mensal(tk)
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler o histórico mensal do FII", exc_info=True)
        out["avisos"].append("O histórico mensal deste FII não pôde ser lido agora.")
        out["detalhes"].append(f"Leitura do histórico mensal: {type(exc).__name__}.")
        out["historico"] = {"vazio": fii_tela.TEXTO_SEM_HISTORICO, "pvp": [], "vpa": [],
                            "pvp_indisponivel": None}
        return
    if met is None or met.empty:
        out["avisos"].append(fii_tela.lacuna_sem_serie_mensal()["texto"])
        out["historico"] = {"vazio": fii_tela.TEXTO_SEM_HISTORICO, "pvp": [], "vpa": [],
                            "pvp_indisponivel": None}
        return
    pvp = _serie(met, "P/VP")
    indisponivel = None
    if not pvp:
        out["avisos"].append(
            fii_tela.lacuna_pvp_mensal(bool(met.attrs.get("pvp_load_error")))["texto"])
        indisponivel = fii_tela.TEXTO_SERIE_INDISPONIVEL
    out["historico"] = {"vazio": None, "pvp": pvp, "vpa": _serie(met, "VPA"),
                        "pvp_indisponivel": indisponivel}


def _proventos(out: dict[str, Any], tk: str) -> None:
    try:
        series = _mr.load_fii_series((tk,))
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler os proventos do FII", exc_info=True)
        out["avisos"].append("Os proventos deste FII não puderam ser lidos agora.")
        out["detalhes"].append(f"Leitura dos proventos: {type(exc).__name__}.")
        return
    divs = (series.get("dividendos") or {}).get(tk) or []
    if not divs:
        return
    dv = pd.DataFrame(divs, columns=["Data", "Provento"])
    out["proventos"] = _serie(dv, "Provento")


def _imoveis(out: dict[str, Any], d: pd.Series, tk: str, tipo: str) -> None:
    if not fii_tela.detem_imoveis(tipo):
        out["imoveis"] = {"detem": False, "texto": fii_tela.texto_sem_imoveis(tipo),
                          "resumo": None, "linhas": [], "por_regiao": []}
        return
    try:
        imoveis = fii_tela.exigir_leitura(_mr.load_fii_imoveis(tk))
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler os imóveis do FII", exc_info=True)
        out["avisos"].append(AVISO_FALHA_IMOVEIS)
        out["detalhes"].append(f"Leitura dos imóveis: {type(exc).__name__}.")
        # Falha de leitura não é carteira vazia: sem "0 imóveis" e sem o aviso
        # de coleta pendente. O número da ficha do fundo, se houver, continua.
        n = d.get("Num_Imoveis")
        out["imoveis"] = {
            "detem": True, "texto": None,
            "resumo": {"n": int(n) if pd.notna(n) else "—", "regioes": "—", "area": "—"},
            "linhas": [], "por_regiao": [],
        }
        return
    resumo = fii_tela.resumo_imoveis(d, imoveis)
    resumo["regioes"] = resumo["regioes"] or "—"
    vazio = imoveis is None or imoveis.empty
    if vazio:
        out["avisos"].append(fii_tela.lacuna_imoveis_nao_coletados()["texto"])
    por_reg = pd.Series(dtype="int64") if vazio else fii_tela.imoveis_por_regiao(imoveis)
    out["imoveis"] = {
        "detem": True, "texto": None, "resumo": resumo,
        "linhas": [] if vazio else _linhas_imoveis(imoveis),
        "por_regiao": [{"regiao": str(k), "n": int(v)} for k, v in por_reg.items()],
    }


def montar_busca(ticker: str | None = None) -> dict[str, Any]:
    """Aba 🔎 Busca de ativo de um FII da vitrine (o de maior Score, sem ``ticker``)."""
    out = _base_busca()
    universo = _ler_universo(out)
    df = universo.df if universo is not None else None
    opcoes = fii_tela.opcoes_busca(df)
    if not opcoes:
        if universo is not None or not out["avisos"]:
            out["avisos"].append(fii_tela.lacuna_busca_sem_fiis()["texto"])
        out["vazio"] = fii_tela.TEXTO_INDISPONIVEL
        return _json_seguro(out)
    out["opcoes"] = [{"valor": tk, "rotulo": rotulo} for rotulo, tk in opcoes]
    pedido = (ticker or "").strip().upper()
    validos = [tk for _, tk in opcoes]
    tk = pedido if pedido in validos else validos[0]
    if pedido and pedido not in validos:
        out["avisos"].append(AVISO_TICKER_FORA.format(tk=pedido))
    out["ticker"] = tk

    try:
        d = fii_tela.exigir_leitura(_mr.load_fii_one(tk))
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler o detalhe do FII", exc_info=True)
        out["avisos"].append(fii_tela.AVISO_FALHA_DETALHE.format(tk=tk))
        out["detalhes"].append(f"Leitura do detalhe: {type(exc).__name__}.")
        out["vazio"] = fii_tela.TEXTO_INDISPONIVEL
        return _json_seguro(out)
    if d is None or d.empty:
        out["avisos"].append(fii_tela.lacuna_sem_dados(tk)["texto"])
        out["vazio"] = fii_tela.TEXTO_INDISPONIVEL
        return _json_seguro(out)
    d = fii_tela.kpis_da_vitrine(d, df, tk)
    tipo = fii_tela.tipo_normalizado(d)

    out["cabecalho"] = f"{d.get('Ticker')} · {d.get('Nome') or ''}"
    tags = fii_tela.tags_busca(d)
    out["tags"] = " · ".join(tags) if tags else None
    painel = fii_tela.kpis_busca(d)
    out["kpis"] = painel["kpis"]
    out["detalhes"].extend(det["texto"] for det in painel["detalhes"])

    _historico(out, tk)
    _proventos(out, tk)
    out["composicao"] = [{"classe": k, "valor": v} for k, v in fii_tela.composicao_busca(d).items()]
    _imoveis(out, d, tk, tipo)
    return _json_seguro(out)
