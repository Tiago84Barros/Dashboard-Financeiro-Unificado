"""Seção "🗂️ Desempenho safra a safra" da Criação de Portfólio B3 na web.

O mesmo que ``views.portfolio_b3_safras.render_safras`` mostra (Bloco 1), lido
de ``core.b3_safras_tela`` e ``core.b3_safras``: as safras medidas fora da
amostra (gravadas no repositório) e, sem medição, a reconstrução com os
segmentos que o portão aprova hoje.

A tela legada escolhe o topo pela estratégia do seletor; aqui saem os dois
(``topo_lider`` e ``topo_rota``) e a web mostra o da estratégia escolhida.

O Bloco 3, "🎯 O que esperar da safra vigente" (``expectativa``), sai de
``core.b3_safras_expectativa.expectativa_para_tela``: os mesmos cartões e
legendas da tela legada, sem a explicação do Rank-IC.

A API não registra lacuna: o que a tela legada manda para a aba Restrições
vai em ``detalhes`` do resultado.
"""
from __future__ import annotations

import logging
from typing import Any, Callable

import pandas as pd

import core.b3_safras_tela as st_
from api.comum import proteger_logger
from core.b3_safras import tabela_de_safras
from core.b3_safras_expectativa import expectativa_para_tela

_log = logging.getLogger("api")
proteger_logger(_log)

TITULO = "🗂️ Desempenho safra a safra"
FALHA = "O desempenho safra a safra não pôde ser montado agora."


def _valor(v: Any, casas: int | None) -> Any:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if casas is not None:
        try:
            return round(float(v), 4)
        except (TypeError, ValueError):
            return v
    return v


def _tabela(df: pd.DataFrame, casas_de: Callable[[str, pd.Series], int | None],
            rotulos: dict[str, str] | None = None) -> dict[str, Any]:
    """Colunas e linhas de qualquer tabela de safras, na ordem do DataFrame."""
    rotulos = rotulos or {}
    colunas = [(c, casas_de(c, df[c])) for c in df.columns]
    linhas = df.astype(object).to_dict("records")
    return {
        "colunas": [{"chave": c, "rotulo": rotulos.get(c, c), "casas": casas, "ajuda": None}
                    for c, casas in colunas],
        "linhas": [{c: _valor(ln[c], casas) for c, casas in colunas} for ln in linhas],
    }


def _inteiro(serie: pd.Series) -> bool:
    return (pd.api.types.is_numeric_dtype(serie)
            and not pd.api.types.is_bool_dtype(serie))


def _casas_reconstruida(coluna: str, serie: pd.Series) -> int | None:
    if coluna in st_._COLUNAS_1CASA:
        return st_._CASAS_TABELA
    return 0 if _inteiro(serie) else None


def _casas_medida(coluna: str, serie: pd.Series) -> int | None:
    if coluna.endswith("(%)") or coluna.endswith("(pp)"):
        return st_._CASAS_TABELA
    if coluna in ("Safra", "Ações"):
        return 0
    return None


def _topo_medido(medidas: dict, tabela_m: pd.DataFrame, toda_medida: bool,
                 estrategia: str, aviso: str | None) -> dict[str, Any]:
    resumo = st_.resumo_medido(tabela_m)
    return {
        "medido": True,
        "aviso": aviso,
        "legenda": st_.legenda_tabela_medida(medidas, resumo, estrategia),
        "cartoes": st_.cartoes_topo_medido(resumo, estrategia),
        "tabela": _tabela(tabela_m, _casas_medida),
        "rodape": [st_.legenda_colunas_medida(toda_medida, estrategia)],
        "detalhe": st_.premissas_medidas(medidas, estrategia),
    }


def _topo_reconstruido(resumo: dict, tabela: pd.DataFrame) -> dict[str, Any]:
    return {
        "medido": False,
        "aviso": None,
        "legenda": st_._legenda_resumo(resumo) + st_.SUFIXO_TOPO_RECONSTRUIDO,
        "cartoes": st_.cartoes_topo_reconstruido(resumo),
        "tabela": _tabela(st_._tabela_para_exibicao(tabela), _casas_reconstruida,
                          st_._ROTULOS_BRUTOS),
        "rodape": [st_.LEGENDA_LIQUIDO_RECONSTRUIDO, st_._legenda_selic(tabela)],
        "detalhe": st_._texto_premissas_liquido_b3(),
    }


def _topo(medidas: dict, resumo: dict, tabela: pd.DataFrame, fontes: dict,
          estrategia: str) -> dict[str, Any]:
    """O topo da estratégia e o fecho do peso sem preço, como no fim de
    ``render_safras``: tela toda medida vira detalhe; senão, peso sem preço
    na reconstrução vira aviso."""
    tabela_m, mede, aviso = st_.topo_da_estrategia(medidas, estrategia)
    toda_medida = st_._tela_toda_medida(tabela_m, fontes)
    if tabela_m.empty:
        topo = _topo_reconstruido(resumo, tabela)
    else:
        topo = _topo_medido(medidas, tabela_m, toda_medida, mede, aviso)
    # O gráfico é o mesmo nas duas estratégias; a tela legada só o desenha
    # com safra completa na reconstrução ou com a tabela medida do topo.
    topo["com_grafico"] = not resumo["completas"].empty or not tabela_m.empty
    topo["detalhe_peso"] = st_.TEXTO_SEM_PRECO_MEDIDO if toda_medida else None
    topo["aviso_peso"] = (st_.texto_peso_sem_preco(resumo["peso_ausente_max"],
                                                   not tabela_m.empty)
                          if not toda_medida and resumo["peso_ausente_max"] > 0
                          else None)
    return topo


def _barras(registros: pd.DataFrame) -> list[dict[str, Any]]:
    return [{"safra": int(r["Safra"]), "serie": str(r["Série"]),
             "valor": round(float(r["Retorno da safra (%)"]), 4)}
            for r in registros.to_dict("records")
            if r["Retorno da safra (%)"] is not None
            and not pd.isna(r["Retorno da safra (%)"])]


def _grafico(completas: pd.DataFrame, medidas: dict) -> dict[str, Any]:
    acum = st_.acumulado_medido(medidas)
    medidas_barras = st_.dados_das_barras_medidas(medidas)
    cores_medidas = {rotulo: cor for _k, rotulo, cor in st_._SERIES_ACUMULADO}
    if not medidas_barras.empty:
        barras = {"medidas": True, "pontos": _barras(medidas_barras),
                  "ordem": [r for _k, r, _c in st_._SERIES_ACUMULADO],
                  "cores": cores_medidas,
                  "legenda": st_.legenda_barras_medidas(medidas)}
    else:
        reconstruidas = st_.dados_das_barras_reconstruidas(completas)
        ordem = [st_._ROTULOS_BRUTOS.get(c, c) for c in st_.SERIES_BARRAS_RECONSTRUIDAS
                 if c in completas.columns]
        barras = {"medidas": False, "pontos": _barras(reconstruidas), "ordem": ordem,
                  "cores": dict(st_._CORES_SERIE),
                  "legenda": st_.LEGENDA_BARRAS_RECONSTRUIDAS}
    acumulado = None
    if acum["n"]:
        curva = st_.dados_da_curva_acumulada(acum)
        acumulado = {
            "pontos": [{"data": str(r["Data"]), "serie": str(r["Série"]),
                        "valor": round(float(r["Valor de R$ 1"]), 6)}
                       for r in curva.to_dict("records")],
            "ordem": [r for _k, r, _c in st_._SERIES_ACUMULADO],
            "cores": cores_medidas,
            "legenda_linha": st_.LEGENDA_LINHA_ACUMULADA,
            "cartoes": st_.cartoes_acumulado(acum, medidas),
            "legenda": st_.legenda_medidas(acum, medidas),
        }
    return {"rotulo_ano": st_._VISAO_ANUAL, "rotulo_acumulado": st_._VISAO_ACUMULADA,
            "barras": barras, "acumulado": acumulado,
            "avisos": list(medidas.get("avisos") or [])}


def _selic_mensal(detalhes: list[str]) -> dict:
    from core.b3_data import load_selic_mensal
    try:
        return load_selic_mensal()
    except Exception as exc:  # noqa: BLE001 -- fonte opcional, a legenda cai na meta
        _log.warning("Selic mensal indisponível; safras usam a meta", exc_info=True)
        detalhes.append(f"Selic mensal das safras: {type(exc).__name__}.")
        return {}


def _expectativa(resultados: list[dict], tabela: pd.DataFrame, fontes: dict,
                 detalhes: list[str]) -> dict[str, Any] | None:
    """O Bloco 3. Uma falha aqui não derruba o topo nem o gráfico, que
    já foram montados: o bloco some e o motivo vai para ``detalhes``."""
    try:
        bloco = expectativa_para_tela(resultados, tabela, fontes)
        # Fora do site por decisão do usuário (23/12/2026); segue no Streamlit.
        bloco.pop("explicacao", None)
        return bloco
    except Exception as exc:  # noqa: BLE001 -- o resto da seção segue de pé
        _log.warning("Expectativa das safras indisponível", exc_info=True)
        detalhes.append(f"O que esperar da safra vigente: {type(exc).__name__}.")
        return None


def secao(resultados: list[dict], df_precos: pd.DataFrame | None, *,
          selic_por_ano: dict, taxa_selic_aa: float,
          detalhes: list[str]) -> dict[str, Any]:
    """A seção inteira, pronta para a tela. ``detalhes`` é o do resultado."""
    out: dict[str, Any] = {"titulo": TITULO, "vazio": None, "topo_lider": None,
                           "topo_rota": None, "grafico": None, "expectativa": None}
    if not resultados or df_precos is None or df_precos.empty:
        out["vazio"] = st_.VAZIO_SEM_ANALISE
        return out
    tabela = tabela_de_safras(resultados, df_precos, selic_por_ano=selic_por_ano,
                              taxa_selic_aa=taxa_selic_aa,
                              selic_mensal=_selic_mensal(detalhes))
    if tabela.empty:
        out["vazio"] = st_.VAZIO_SEM_SAFRA
        return out
    resumo = st_._resumo_safras(tabela)
    medidas = st_._carregar_medidas()
    fontes = st_._carregar_fontes_expectativa(medidas)
    out["topo_lider"] = _topo(medidas, resumo, tabela, fontes, st_.ESTRATEGIA_LIDER)
    out["topo_rota"] = _topo(medidas, resumo, tabela, fontes, st_.ESTRATEGIA_ROTA_VALOR)
    if out["topo_lider"]["com_grafico"] or out["topo_rota"]["com_grafico"]:
        out["grafico"] = _grafico(resumo["completas"], medidas)
    out["expectativa"] = _expectativa(resultados, tabela, fontes, detalhes)
    return out
