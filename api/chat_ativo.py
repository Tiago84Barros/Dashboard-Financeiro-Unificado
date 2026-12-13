"""Chat "💬 Converse sobre {ticker}" da análise de uma empresa, na web.

A regra mora em ``core.chat_ativo_fluxo``, a mesma da barra do Streamlit
(``design.chat_ativo``): os mesmos textos, a mesma chave de memória (uma
conversa por ativo), a conjuntura de ``core.contexto_mercado``, o veredito da
Inteligência dos Ativos e a resposta conferida.

O contexto do ativo é o que a tela do Streamlit monta:

- empresa americana: ``build_us_ativo_context`` com a linha da vitrine, as
  demonstrações e o preço de ``core.analise_empresa_eua.montar_analise`` (os
  mesmos números da aba 🔍 Empresa) e o texto do relatório do analista;
- empresa da B3: ``build_b3_ativo_context`` com o cabeçalho do cadastro
  (``core.analise_empresa_b3.cabecalho``), o preço com o status, o snapshot
  de múltiplos com a procedência, as demonstrações e o relatório do analista
  (com setor, como a aba 🔍 Análise de Empresa);
- FII: ``build_fii_ativo_context`` com a linha do fundo e os KPIs da vitrine
  (``core.fii_tela.kpis_da_vitrine``), o universo da Seleção de FIIs (os
  pares), a carteira de imóveis quando o tipo tem imóvel e o relatório do
  analista (sem setor, como a aba 🔎 Busca de ativo).

O relatório que falha é nomeado no contexto, nunca some.

Memória, gravação, travas e tratamento de falha são os dos outros chats
(``api.chat_payload.conversar``/``apagar``): o dono vem do servidor e a
pergunta sem resposta não é gravada.
"""
from __future__ import annotations

import logging
from typing import Any

from api import chat_payload as cp
from api.comum import TelaIndisponivel, proteger_logger
from core import chat_ativo_fluxo as fluxo
from core import chat_carteira_fluxo as fluxo_carteira

_log = logging.getLogger("api")
proteger_logger(_log)

MERCADOS = ("us", "b3", "fii")
NAO_RESPONDEU = "Chat do ativo não respondeu"
AVISO_FII_FORA = "{tk} não está entre os FIIs da vitrine; o chat conversa sobre os FIIs da busca."


def _simbolo(mercado: str, ticker: str) -> str:
    """Símbolo normalizado; vazio quando o mercado ou o formato não vale."""
    if mercado == "us":
        from api.empresas_americanas_payload import SIMBOLO_VALIDO

        tk = str(ticker or "").strip().upper()
        return tk if SIMBOLO_VALIDO.fullmatch(tk) else ""
    if mercado == "b3":
        from api.empresas_b3_payload import TICKER_VALIDO
        from core.busca_empresa import normalizar_ticker

        tk = normalizar_ticker(str(ticker or ""))
        return tk if tk and TICKER_VALIDO.fullmatch(tk) else ""
    if mercado == "fii":
        from api.fiis_carteira_payload import _TICKER

        tk = str(ticker or "").strip().upper()
        return tk if _TICKER.fullmatch(tk) else ""
    return ""


def _relatorio(tk: str, nome: str, mercado: str, setor: str = "") -> str:
    """Texto do relatório do analista para o contexto, como o Streamlit monta
    (o ativo americano vai sem setor, como o portão da Inteligência o lê)."""
    from core.inteligencia_ativos import relatorio_analista as ra

    try:
        return ra.texto(ra.montar_relatorio(tk, nome or None, setor or None,
                                            mercado=mercado))
    except Exception as exc:  # noqa: BLE001 - o contexto segue com a falha nomeada
        cp._avisar("Relatório do analista indisponível para o chat", exc)
        return ra.texto_de_falha(tk, exc)


def _empresa_us(tk: str) -> tuple[Any, dict]:
    """Linha da vitrine e análise da empresa, como ``montar_empresa`` lê.

    Sem a empresa não há contexto: a falha vira mensagem da tela (503)."""
    import core.us_data as us
    from api import empresas_americanas_payload as eua
    from core.analise_empresa_eua import (
        MSG_FORA_DA_VITRINE,
        MSG_SEM_UNIVERSO,
        montar_analise,
    )
    from core.market_companies import localize_us_company_frame

    if eua._offline():
        raise TelaIndisponivel(eua.VAZIO_OFFLINE_EMPRESA)
    try:
        universo = eua._universo()
    except Exception as exc:  # noqa: BLE001
        cp._avisar("Universo americano indisponível para o chat", exc)
        raise TelaIndisponivel(eua.AVISO_FALHA_EMPRESA) from exc
    if universo.empty:
        raise TelaIndisponivel(MSG_SEM_UNIVERSO)
    match = universo[universo["symbol"] == tk]
    if match.empty:
        raise TelaIndisponivel(MSG_FORA_DA_VITRINE)
    row = localize_us_company_frame(match).iloc[0]
    try:
        analise = montar_analise(tk, row, us.company_financials(tk),
                                 us.company_market_data(tk))
    except Exception as exc:  # noqa: BLE001
        cp._avisar("Análise da empresa indisponível para o chat", exc)
        raise TelaIndisponivel(eua.AVISO_FALHA_EMPRESA) from exc
    return row, analise


def _empresa_b3(tk: str) -> dict[str, Any]:
    """Insumos do chat da aba 🔍 Análise de Empresa da B3, lidos como a tela lê.

    Ticker fora do universo não tem chat no Streamlit: vira mensagem da tela
    (503), com a mesma frase do aviso "ticker não encontrado"."""
    import core.analise_empresa_b3 as _ae
    import core.b3_data as _db
    import core.b3_yfinance as _b3yf
    from api import empresas_b3_payload as b3

    b3.conferir_volta_do_armazem()
    try:
        universo = b3._universo()
    except Exception as exc:  # noqa: BLE001
        cp._avisar("Universo B3 indisponível para o chat", exc)
        raise TelaIndisponivel(b3.AVISO_FALHA_EMPRESA) from exc
    if universo and tk not in universo:
        from core.varredura_armazem import resumo_para_tela

        fora = _ae.fora_do_universo(tk, universo, resumo_para_tela("b3", tk))
        raise TelaIndisponivel(b3._sem_negrito(fora["erro"]))
    try:
        preco, preco_status = _b3yf.preco_atual_com_status(tk)
        cab = _ae.cabecalho(tk, b3._setores())
        df_fin = _db.load_demonstracoes(tk)
        mult = _db.load_multiplos(tk)
        fontes = _ae.fontes_do_snapshot(mult)
    except Exception as exc:  # noqa: BLE001
        cp._avisar("Dados da empresa B3 indisponíveis para o chat", exc)
        raise TelaIndisponivel(b3.AVISO_FALHA_EMPRESA) from exc
    return {"nome": str(cab["nome"] or ""), "setor": str(cab["setor"] or ""),
            "subsetor": str(cab["subsetor"] or ""), "preco": preco,
            "preco_status": preco_status, "mult": mult, "df_fin": df_fin,
            "fontes": fontes}


def _fii(tk: str) -> dict[str, Any]:
    """Insumos do chat da aba 🔎 Busca de ativo de um FII, lidos como a tela lê.

    O Streamlit só abre o chat de um FII da vitrine com dados: fora disso, e na
    falha de leitura, vira mensagem da tela (503). A falha dos imóveis também
    para o chat: o contexto diria "não cadastrada", e falha não é ausência."""
    import pandas as pd

    import core.market_read as _mr
    from api import fiis_payload as fp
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
        cp._avisar("Detalhe do FII indisponível para o chat", exc)
        raise TelaIndisponivel(fii_tela.AVISO_FALHA_DETALHE.format(tk=tk)) from exc
    if d is None or d.empty:
        raise TelaIndisponivel(fii_tela.lacuna_sem_dados(tk)["texto"])
    d = fii_tela.kpis_da_vitrine(d, df, tk)
    imoveis = pd.DataFrame()
    if fii_tela.detem_imoveis(fii_tela.tipo_normalizado(d)):
        try:
            imoveis = fii_tela.exigir_leitura(_mr.load_fii_imoveis(tk))
        except Exception as exc:  # noqa: BLE001
            cp._avisar("Imóveis do FII indisponíveis para o chat", exc)
            raise TelaIndisponivel(fp.AVISO_FALHA_IMOVEIS) from exc
    return {"nome": str(d.get("Nome") or ""), "dados": d, "universo": df,
            "imoveis": imoveis}


def montar_chat(mercado: str, ticker: str) -> dict[str, Any]:
    """Textos do chat do ativo, se há provedor e quantas mensagens ele lembra."""
    tk = _simbolo(mercado, ticker)
    base: dict[str, Any] = {
        "titulo": fluxo.titulo(tk),
        "intro": fluxo.INTRO,
        "tem_posicoes": False,
        "disponivel": False,
        "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": [],
        "placeholder": fluxo.placeholder(mercado, tk),
        "espera": fluxo.espera(tk),
        "lembradas": 0,
        "aviso_memoria": None,
    }
    if not tk:
        return base
    base["tem_posicoes"] = True
    base["sugestoes"] = list(fluxo.sugestoes(mercado))
    base["disponivel"] = cp._llm_disponivel()
    historico, _, lido = cp._historico(fluxo.chave_conversa(mercado, tk), cp._dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo_carteira.MEMORIA_INDISPONIVEL
    return base


def responder(mercado: str, ticker: str, pergunta: str) -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso.

    Símbolo fora do formato ou mercado sem chat sobem como ``ValueError``
    (a rota devolve 422)."""
    tk = _simbolo(mercado, ticker)
    if not tk:
        raise ValueError("Ativo inválido para o chat.")
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    if mercado == "us":
        row, analise = _empresa_us(tk)
        nome = str(row.get("name", "") or "")

        def base_do_ativo() -> str:
            from core.llm_context_ativo import build_us_ativo_context

            return build_us_ativo_context(
                tk, user_question=pergunta, row=row, financials=analise["financials"],
                current_price=analise["preco_atual"],
                relatorio=_relatorio(tk, nome, mercado))
    elif mercado == "fii":
        fii = _fii(tk)
        nome = fii["nome"]

        def base_do_ativo() -> str:
            from core.llm_context_ativo import build_fii_ativo_context

            return build_fii_ativo_context(
                tk, user_question=pergunta, dados=fii["dados"],
                universo=fii["universo"], imoveis=fii["imoveis"],
                relatorio=_relatorio(tk, nome, mercado))
    else:
        emp = _empresa_b3(tk)
        nome = emp["nome"]

        def base_do_ativo() -> str:
            from core.llm_context_ativo import build_b3_ativo_context

            return build_b3_ativo_context(
                tk, user_question=pergunta, nome=nome, setor=emp["setor"],
                subsetor=emp["subsetor"], preco=emp["preco"],
                preco_status=emp["preco_status"], mult=emp["mult"],
                df_fin=emp["df_fin"], fontes=emp["fontes"],
                relatorio=_relatorio(tk, nome, mercado, emp["setor"]))

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        base = base_do_ativo()
        contexto, avaliacoes = fluxo.contexto(base, mercado=mercado, tk=tk, nome=nome)
        return fluxo.responder(contexto, historico, pergunta, avaliacoes,
                               mercado=mercado, tk=tk)

    return cp.conversar(fluxo.chave_conversa(mercado, tk), uid, pergunta, gerar,
                        NAO_RESPONDEU)


def limpar(mercado: str, ticker: str) -> dict[str, Any]:
    """Apaga a conversa salva deste ativo."""
    tk = _simbolo(mercado, ticker)
    if not tk:
        raise ValueError("Ativo inválido para o chat.")
    cp.apagar(fluxo.chave_conversa(mercado, tk), cp._dono())
    return {"ok": True}
