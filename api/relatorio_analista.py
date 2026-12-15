"""🧭 Relatório do analista de um ativo, na web.

A regra mora em ``core.inteligencia_ativos.relatorio_analista``: a mesma
avaliação, o mesmo limite, a mesma tese, os mesmos riscos, faixas e gatilhos
que a tela do Streamlit (``design.relatorio_analista``) mostra. Aqui só se
acham o nome e o setor do ativo, como cada tela os passa, e o relatório vira
JSON com o tom de cada bloco (a cor é da web).

- empresa da B3: nome e setor do cadastro (``core.analise_empresa_b3.cabecalho``),
  como a aba 🔍 Análise de Empresa;
- empresa americana: nome da vitrine, sem setor, como a aba 🔍 Empresa;
- FII: nome da vitrine, sem setor, como a aba 🔎 Busca de ativo.

As limitações do relatório não vão para a tela (regra de 05/10/2026), e a
API não grava lacuna: quem as registra para Configurações → Restrições é a tela
do Streamlit, como nas outras rotas da web. A régua setorial e a procedência
de cada número também não saem, como na tela antiga.
"""
from __future__ import annotations

import logging
from typing import Any

from api.comum import TelaIndisponivel, proteger_logger
from api.empresas_americanas_criacao import _com_cache
from core.inteligencia_ativos import relatorio_analista as ra

_log = logging.getLogger("api")
proteger_logger(_log)

FALHA = "Não foi possível montar o relatório do analista agora."
VAZIO_GATILHOS = "Nenhum gatilho conferido com os dados de hoje."
VAZIO_LISTA = "Nenhum ponto apurado nos dados de hoje."

#: Uma hora, como o cache de sessão do Streamlit: o relatório lê notícias e
#: vitrines que mudam no dia.
_TTL_S = 3600.0
_TETO = 64
_cache: dict = {}


def _nome_b3(tk: str) -> tuple[str, str]:
    """(nome, setor) do cadastro; fora do universo é mensagem da tela (503)."""
    import core.analise_empresa_b3 as _ae
    from api import empresas_b3_payload as b3

    b3.conferir_volta_do_armazem()
    try:
        universo = b3._universo()
    except Exception as exc:  # noqa: BLE001
        _log.warning("Universo B3 indisponível para o relatório: %s", type(exc).__name__)
        raise TelaIndisponivel(b3.AVISO_FALHA_EMPRESA) from exc
    if universo and tk not in universo:
        from core.varredura_armazem import resumo_para_tela

        fora = _ae.fora_do_universo(tk, universo, resumo_para_tela("b3", tk))
        raise TelaIndisponivel(b3._sem_negrito(fora["erro"]))
    cab = _ae.cabecalho(tk, b3._setores())
    setor = str(cab.get("setor") or "")
    return str(cab.get("nome") or ""), "" if setor == "—" else setor


def _nome_us(tk: str) -> tuple[str, str]:
    """(nome, "") da vitrine americana; sem setor, como a tela passa."""
    from api import empresas_americanas_payload as eua
    from core.analise_empresa_eua import MSG_FORA_DA_VITRINE, MSG_SEM_UNIVERSO
    from core.market_companies import localize_us_company_frame

    if eua._offline():
        raise TelaIndisponivel(eua.VAZIO_OFFLINE_EMPRESA)
    try:
        universo = eua._universo()
    except Exception as exc:  # noqa: BLE001
        _log.warning("Universo americano indisponível para o relatório: %s",
                     type(exc).__name__)
        raise TelaIndisponivel(eua.AVISO_FALHA_EMPRESA) from exc
    if universo is None or universo.empty:
        raise TelaIndisponivel(MSG_SEM_UNIVERSO)
    match = universo[universo["symbol"] == tk]
    if match.empty:
        raise TelaIndisponivel(MSG_FORA_DA_VITRINE)
    row = localize_us_company_frame(match).iloc[0]
    return str(row.get("name", "") or ""), ""


def _nome_fii(tk: str) -> tuple[str, str]:
    """(nome, "") do detalhe do FII, como a aba 🔎 Busca de ativo lê; sem setor,
    como o portão da Inteligência dos Ativos lê o FII."""
    import core.market_read as _mr
    from api import fiis_payload as fp
    from api.chat_ativo import AVISO_FII_FORA
    from core import fii_tela

    out: dict[str, Any] = {"avisos": [], "detalhes": []}
    universo = fp._ler_universo(out)
    if universo is None:
        raise TelaIndisponivel(fp.AVISO_FALHA_LEITURA)
    df = universo.df
    if tk not in {t for _, t in fii_tela.opcoes_busca(df)}:
        raise TelaIndisponivel(AVISO_FII_FORA.format(tk=tk))
    try:
        d = fii_tela.exigir_leitura(_mr.load_fii_one(tk))
    except Exception as exc:  # noqa: BLE001
        _log.warning("Detalhe do FII indisponível para o relatório: %s",
                     type(exc).__name__)
        raise TelaIndisponivel(fii_tela.AVISO_FALHA_DETALHE.format(tk=tk)) from exc
    if d is None or d.empty:
        raise TelaIndisponivel(fii_tela.lacuna_sem_dados(tk)["texto"])
    d = fii_tela.kpis_da_vitrine(d, df, tk)
    return str(d.get("Nome") or ""), ""


_NOME = {"b3": _nome_b3, "us": _nome_us, "fii": _nome_fii}


def _gatilho(rel: ra.RelatorioAnalista, g: ra.Gatilho) -> dict[str, Any]:
    simbolo, tom, estado = ra.aparencia_gatilho(g)
    return {"indicador": g.indicador, "atual": g.atual, "regra": g.regra,
            "simbolo": simbolo, "estado": estado, "tom": tom}


def _leitura(rel: ra.RelatorioAnalista, x: ra.Leitura) -> dict[str, Any]:
    simbolo, tom = ra.aparencia_leitura(x.leitura)
    return {"dimensao": x.dimensao, "leitura": x.leitura, "simbolo": simbolo,
            "tom": tom, "favoraveis": int(x.favoraveis),
            "desfavoraveis": int(x.desfavoraveis),
            "nota": rel.para_tela(x.nota) if x.nota else None}


def _faixa(f: ra.FaixaImplicita) -> dict[str, Any]:
    return {"rotulo": f.rotulo, "atual": f.atual, "intervalo": f.intervalo,
            "preco_min": ra.sinal_na_tela(f.variacao_min),
            "preco_max": ra.sinal_na_tela(f.variacao_max),
            "premissa": f.premissa}


def payload(rel: ra.RelatorioAnalista) -> dict[str, Any]:
    """O relatório como a tela do Streamlit mostra (os mesmos campos passam
    por ``para_tela``): sem limitações, régua nem procedência."""
    simbolo, tom, frase = ra.aparencia_limite(rel.limite)

    def tela(itens):
        return [rel.para_tela(x) for x in itens]

    return {
        "ticker": rel.ticker,
        "nome": rel.nome if rel.nome and rel.nome != rel.ticker else None,
        "limite": rel.limite,
        "rotulo_limite": rel.rotulo_limite,
        "simbolo": simbolo,
        "tom": tom,
        "frase": frase,
        "motivo": rel.para_tela(rel.motivo_limite) if rel.motivo_limite else None,
        "leituras": [_leitura(rel, x) for x in rel.leituras],
        "tese": tela(rel.tese),
        "riscos": tela(rel.riscos),
        "contexto": tela(rel.contexto),
        "faixas": [_faixa(f) for f in rel.faixas],
        "leitura_faixas": rel.leitura_faixas or None,
        "gatilhos": [_gatilho(rel, g) for g in ra.gatilhos_conferidos(rel)],
        "tom_gatilhos": ra.tom_dos_gatilhos(rel),
        "noticias": list(rel.noticias),
        "aviso": rel.aviso,
        "vazio_lista": VAZIO_LISTA,
        "vazio_gatilhos": VAZIO_GATILHOS,
    }


def _montar(mercado: str, tk: str) -> ra.RelatorioAnalista:
    nome, setor = _NOME[mercado](tk)
    try:
        return ra.montar_relatorio(tk, nome or None, setor or None, mercado=mercado)
    except Exception as exc:  # noqa: BLE001 - falha vira mensagem da tela
        _log.warning("Relatório do analista indisponível: %s", type(exc).__name__)
        raise TelaIndisponivel(FALHA) from exc


def montar(mercado: str, ticker: str) -> dict[str, Any]:
    """Relatório do ativo. Símbolo inválido é ``ValueError`` (422); fora da
    vitrine ou falha, ``TelaIndisponivel`` (503). Falha não fica em cache."""
    from api.chat_ativo import _simbolo

    tk = _simbolo(mercado, ticker)
    if not tk or mercado not in _NOME:
        raise ValueError("ticker inválido")
    from core.fonte_b3 import geracao

    # A geração muda quando a B3 volta do armazém: o relatório relê as fontes.
    rel = _com_cache(_cache, (mercado, tk, geracao()), _TTL_S,
                     lambda: _montar(mercado, tk), teto=_TETO)
    return payload(rel)
