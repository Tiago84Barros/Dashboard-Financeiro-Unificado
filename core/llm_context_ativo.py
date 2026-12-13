"""Contexto auditável de UM ativo para o chat da tela de análise.

Reaproveita os construtores já usados pelos chats de carteira
(`core.llm_context_b3`, `core.llm_context_us`), mas recorta tudo em volta do
ticker aberto na tela em vez de uma seleção de portfólio.
"""
from __future__ import annotations

import logging

import pandas as pd

logger = logging.getLogger(__name__)

_CAP_CONTEXTO = 22000


def _fmt(value, casas: int = 2) -> str:
    try:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return "ausente"
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return f"{float(value):,.{casas}f}"
    except Exception:
        pass
    text = str(value).strip()
    return text or "ausente"


def _cap(texto: str) -> str:
    if len(texto) <= _CAP_CONTEXTO:
        return texto
    return texto[:_CAP_CONTEXTO] + "\n[contexto truncado por limite de tamanho]"


def _series_block(dados, campos: list[tuple[str, str]], titulo: str) -> str:
    linhas = [titulo]
    for rotulo, chave in campos:
        try:
            valor = dados.get(chave)
        except Exception:
            valor = None
        linhas.append(f"  {rotulo}: {_fmt(valor)}")
    return "\n".join(linhas)


def _local_macro_block(asset_class: str, symbol: str, sector: str) -> str:
    """Recorte mínimo por ativo; falha local nunca bloqueia a análise-base."""
    if not symbol or not sector:
        return ""
    try:
        from core.macro_data.database import descrever_fonte_macro, get_macro_source
        from core.macro_data.portfolio_context import (
            format_portfolio_macro_context,
            load_portfolio_macro_snapshot,
        )

        fonte = get_macro_source()
        if fonte is None:
            # Nomeado, não vazio: string vazia fazia o LLM ler o setor como
            # neutro ao macro em vez de sem medição.
            return ("CONTEXTO MACRO SETORIAL: indisponível (sem Docker local e sem "
                    "arquivo publicado recente). Não trate como exposição neutra.")
        try:
            snapshot = load_portfolio_macro_snapshot(
                fonte, asset_class=asset_class, assets={symbol: sector},
            )
        finally:
            if hasattr(fonte, "dispose"):
                fonte.dispose()
        return format_portfolio_macro_context(snapshot, descrever_fonte_macro(fonte))
    except Exception:
        logger.exception("contexto macro de %s indisponível", symbol)
        return ""


# ─────────────────────────────────────────────────────────────────────────────
# B3
# ─────────────────────────────────────────────────────────────────────────────


def _cadastro_cvm_linha(ticker: str) -> str:
    """Constituição e registro na CVM (migration 078), com a ausência nomeada.

    Rótulos precisos de propósito: DT_REG é o registro de companhia aberta na
    CVM, não a listagem na B3 — sem o aviso a LLM responde "listada desde".
    """
    rotulo = "  Cadastro CVM: "
    try:
        from sqlalchemy import text

        from core.database import get_engine

        engine = get_engine()
        if engine is None:
            return rotulo + "indisponível (banco não conectado)."
        with engine.connect() as conn:
            colunas = set(conn.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'market' AND table_name = 'companies'"
            )).scalars())
            if "dt_constituicao" not in colunas:
                return (rotulo + "datas de constituição e de registro ainda não "
                        "gravadas no banco (migration 078 pendente).")
            linha = conn.execute(text("""
                SELECT c.dt_constituicao, c.dt_registro_cvm,
                       c.categoria_registro, c.controle_acionario
                FROM market.companies c
                JOIN market.assets a ON a.company_id = c.id
                WHERE a.ticker = :tk
                LIMIT 1
            """), {"tk": ticker}).first()
    except Exception as exc:
        logger.exception("cadastro CVM de %s indisponível", ticker)
        return rotulo + f"falha ao consultar o banco ({type(exc).__name__})."
    if linha is None:
        return rotulo + "empresa sem linha em market.companies."
    const, registro, categoria, controle = linha
    partes = [
        f"constituição da companhia em {_data_br(const)}",
        f"registro de companhia aberta na CVM em {_data_br(registro)} "
        "(não é a data de listagem na B3, que a CVM não publica)",
    ]
    if categoria:
        partes.append(f"{categoria}")
    if controle:
        partes.append(f"controle acionário {controle.lower()}")
    return rotulo + "; ".join(partes) + " (fonte: cad_cia_aberta.csv da CVM)."


def _data_br(valor) -> str:
    if valor is None:
        return "data ausente no cadastro"
    try:
        return valor.strftime("%d/%m/%Y")
    except AttributeError:
        return str(valor)


def _varredura(asset_class: str, symbol: str) -> str:
    """Seção VARREDURA DO ARMAZÉM LOCAL do ativo: quantas linhas e que período
    o armazém tem dele, fonte por fonte. Entra em todo contexto de ativo para a
    LLM separar "o armazém não tem" de "o dado não veio a este contexto" antes
    de afirmar lacuna (regra de 08/11/2026). Nunca levanta."""
    try:
        from core.varredura_armazem import bloco_varredura

        return bloco_varredura(asset_class, [symbol])
    except Exception as exc:  # noqa: BLE001 - vira linha no prompt
        logger.exception("varredura do armazém de %s falhou", symbol)
        return ("VARREDURA DO ARMAZÉM LOCAL: não feita nesta resposta "
                f"({type(exc).__name__}); não trate como ausência de dado.")


def _conjuntura_block(asset_class: str, symbol: str, sector: str) -> str:
    """Bloco conjuntural do ativo: noticias com procedencia e o nao medido.

    Fica ao lado de :func:`_local_macro_block` e nao o repete -- o macro detalha
    seus numeros la, e aqui entram o noticiario, a cobertura dos componentes e
    as decisoes que essa cobertura autoriza (nenhuma delas vende).
    """
    from core.conjuntura import bloco_para_prompt

    return bloco_para_prompt(asset_class=asset_class, ativos={symbol: sector},
                             max_itens=8)


def build_b3_ativo_context(
    ticker: str, *, user_question: str = "", nome: str = "", setor: str = "",
    subsetor: str = "", preco=None, preco_status: str = "", mult=None,
    df_fin: pd.DataFrame | None = None, fontes: dict | None = None,
    relatorio: str = "",
) -> str:
    """Identidade, relatório de analista, múltiplos, DRE, pares de segmento,
    documentos CVM e macro. O relatório entra cedo para o ``_cap`` não cortá-lo."""
    from core.llm_context_b3 import (
        get_chunks_context,
        get_company_fundamentals_context,
        get_dre_history_context,
        get_macro_context,
        get_peers_context,
        get_warehouse_detail_context,
    )
    tk = str(ticker or "").strip().upper()
    preco_txt = {
        "falha_rede": "indisponível (falha de rede ao consultar o provedor)",
        "sem_dado": "indisponível (sem cotação no provedor)",
    }.get(str(preco_status or ""), _fmt(preco))
    blocos = [
        "ATIVO EM ANÁLISE (tela Empresas B3 → Análise de empresas):",
        f"  Ticker: {tk} | Nome: {nome or 'ausente'}",
        f"  Setor: {setor or 'ausente'} | Subsetor: {subsetor or 'ausente'}",
        _cadastro_cvm_linha(tk),
        f"  Preço corrente: {preco_txt}",
    ]
    if relatorio:
        blocos.append("\n" + relatorio + "\n")
    if mult is not None and getattr(mult, "empty", True) is False:
        itens = [f"{k}={_fmt(v)}" for k, v in mult.to_dict().items()
                 if k not in ("Ticker", "data") and v is not None]
        blocos.append("  Múltiplos do snapshot: " + ("; ".join(itens) or "ausentes"))
    else:
        blocos.append("  Múltiplos do snapshot: ausentes no banco para este ticker.")
    if fontes:
        blocos.append("  Procedência por métrica: " + "; ".join(
            f"{k}={v}" for k, v in list(fontes.items())[:20]))
    if df_fin is not None and not df_fin.empty:
        blocos.append(f"  Demonstrações disponíveis: {len(df_fin)} exercícios no banco.")
    else:
        blocos.append("  Demonstrações: nenhuma linha no banco para este ticker.")

    for fn in (get_company_fundamentals_context, get_dre_history_context):
        try:
            texto = fn([tk])
            if texto:
                blocos.append("\n" + texto)
        except Exception:
            logger.exception("contexto B3 do ativo %s falhou em %s", tk, fn.__name__)
    try:
        pares_txt, _ = get_peers_context([tk], max_tickers=1)
        if pares_txt:
            blocos.append("\n" + pares_txt)
    except Exception:
        logger.exception("pares de %s indisponíveis", tk)
    try:
        # Proventos ano a ano e DY de cinco anos: sem o bloco, o chat dizia
        # "não há histórico de proventos" com a série no arquivo publicado.
        from core.llm_ferramentas import proventos_ativo

        blocos.append("\nPROVENTOS DO ATIVO (mesmo dado da ferramenta "
                      "proventos_ativo):\n" + proventos_ativo([tk]))
    except Exception:
        logger.exception("proventos de %s indisponíveis", tk)
    try:
        detalhe = get_warehouse_detail_context([tk])
        if detalhe:
            blocos.append("\n" + detalhe)
    except Exception:
        logger.exception("detalhe do armazém de %s indisponível", tk)
    blocos.append("\n" + _varredura("b3", tk))
    try:
        docs = get_chunks_context(user_question or tk, [tk], None)
        if docs:
            blocos.append("\n" + docs)
    except Exception:
        logger.exception("documentos CVM de %s indisponíveis", tk)
    try:
        macro = get_macro_context(None)
        if macro:
            blocos.append("\n" + macro)
    except Exception:
        logger.exception("macro indisponível")
    local_macro = _local_macro_block("b3", tk, setor)
    if local_macro:
        blocos.append("\n" + local_macro)
    conjuntura = _conjuntura_block("b3", tk, setor)
    if conjuntura:
        blocos.append("\n" + conjuntura)
    return _cap("\n".join(blocos))


# ─────────────────────────────────────────────────────────────────────────────
# Empresas americanas
# ─────────────────────────────────────────────────────────────────────────────

_US_CAMPOS = [
    ("Nome", "name"), ("Setor", "sector"), ("Indústria", "industry"),
    ("Score total", "score_total"), ("Confiança do score", "score_confidence"),
    ("Cobertura", "coverage"), ("Status", "status"),
    ("ROE", "roe"), ("Margem líquida", "net_margin"), ("P/L", "pe"),
    ("EV/EBIT", "ev_ebit"), ("Dívida/PL", "debt_to_equity"),
    ("Liquidez corrente", "current_ratio"), ("Dividend yield", "dividend_yield"),
]


def _bloco_documentos_sec(sym: str, n: int = 8) -> str:
    """Documentos recentes entregues à SEC (8-K, 10-Q, 10-K...), da vitrine.

    O mesmo leitor da tela (``fontes_informacoes.relatorios_de``): a LLM e o
    usuário veem a mesma lista. Sem documento, o bloco diz por quê -- fonte
    que falha é nomeada, nunca some (premissa do CLAUDE.md).
    """
    try:
        from core.inteligencia_ativos import fontes_informacoes as fi
        rel = fi.relatorios_de(fi.arquivo(), sym, fi.ACAO)
    except Exception:
        logger.exception("documentos da SEC de %s indisponíveis", sym)
        return "DOCUMENTOS ENTREGUES À SEC: indisponíveis (falha ao ler a vitrine)."
    if not rel.documentos:
        return f"DOCUMENTOS ENTREGUES À SEC: {rel.motivo or 'nenhum na janela.'}"
    linhas = [f"DOCUMENTOS ENTREGUES À SEC (fonte {rel.fonte or 'SEC/EDGAR'}, "
              f"base até {rel.base_ate or '?'}; o item do 8-K diz o fato, o "
              "texto não foi lido):"]
    for d in rel.documentos[:n]:
        linhas.append(f"  - {d.reference_date or '?'} | {d.rotulo} | {d.titulo}")
    return "\n".join(linhas)


def build_us_ativo_context(
    symbol: str, *, user_question: str = "", row=None,
    financials: pd.DataFrame | None = None, current_price=None,
    relatorio: str = "",
) -> str:
    """Relatório de analista, cadastro pontuado, série de demonstrações, pares
    de indústria, dossiê, detalhe do armazém e varredura do armazém."""
    from core.llm_context_us import (
        get_peers_context,
        get_sector_context,
        get_warehouse_detail_context,
    )
    sym = str(symbol or "").strip().upper()
    blocos = [
        "ATIVO EM ANÁLISE (tela Empresas Americanas → Análise de empresas):",
        f"  Símbolo: {sym}",
        f"  Preço corrente: US$ {_fmt(current_price)}",
        "  Universo: apenas ações ordinárias; REIT, fundo, SPAC e preferencial "
        "estão fora do módulo por regra.",
    ]
    if relatorio:
        blocos.append("\n" + relatorio + "\n")
    if row is not None:
        blocos.append(_series_block(row, _US_CAMPOS, "  Cadastro pontuado:"))
    if financials is not None and not financials.empty:
        col_ano = next((c for c in ("fiscal_year", "year", "period_end")
                        if c in financials.columns), None)
        anos = ""
        if col_ano:
            serie = financials[col_ano].dropna().astype(str)
            if not serie.empty:
                anos = f" ({serie.min()}–{serie.max()})"
        blocos.append(f"  Demonstrações: {len(financials)} períodos no banco{anos}.")
    else:
        blocos.append("  Demonstrações: nenhuma linha no banco para este símbolo.")

    try:
        setor = str(row.get("sector")) if row is not None else ""
    except Exception:
        setor = ""
    try:
        from core.market_companies import translate_us_sector

        setor_macro = translate_us_sector(
            row.get("sector") if row is not None else "",
            row.get("industry") if row is not None else "",
        )
    except Exception:
        setor_macro = setor
    if setor and setor.lower() not in ("none", "nan", ""):
        try:
            texto = get_sector_context([setor])
            if texto:
                blocos.append("\n" + texto)
        except Exception:
            logger.exception("contexto setorial de %s indisponível", sym)
    try:
        pares_txt, _ = get_peers_context([sym], max_tickers=1)
        if pares_txt:
            blocos.append("\n" + pares_txt)
    except Exception:
        logger.exception("pares de %s indisponíveis", sym)
    try:
        from core.llm_ferramentas import proventos_ativo

        blocos.append("\nDIVIDENDOS DO ATIVO (mesmo dado da ferramenta "
                      "proventos_ativo):\n" + proventos_ativo([sym]))
    except Exception:
        logger.exception("dividendos de %s indisponíveis", sym)
    try:
        import core.us_data as us
        dossie = us.dossie(sym)
        if isinstance(dossie, dict) and not dossie.get("erro"):
            itens = [f"{k}={v}" for k, v in dossie.items()
                     if not isinstance(v, (dict, list, pd.DataFrame)) and v is not None]
            if itens:
                blocos.append("\nDOSSIÊ DA EMPRESA: " + "; ".join(itens[:30]))
        elif isinstance(dossie, dict):
            # Dossiê ausente é nomeado: vazio a LLM lê como "empresa sem dado".
            blocos.append(f"\nDOSSIÊ DA EMPRESA: indisponível ({dossie.get('erro')}).")
    except Exception:
        logger.exception("dossiê de %s indisponível", sym)
    # Trimestres, exercícios e proventos: armazém direto, túnel ou o arquivo
    # publicado. Antes, o chat da empresa só recebia a CONTAGEM de períodos
    # ("Demonstrações: 9 períodos no banco") e respondia sobre o último
    # trimestre sem o número dele.
    try:
        detalhe = get_warehouse_detail_context([sym])
        if detalhe:
            blocos.append("\n" + detalhe)
    except Exception:
        logger.exception("detalhe trimestral de %s indisponível", sym)
    blocos.append("\n" + _varredura("us", sym))
    sec = _bloco_documentos_sec(sym)
    if sec:
        blocos.append("\n" + sec)
    local_macro = _local_macro_block("us", sym, setor_macro)
    if local_macro:
        blocos.append("\n" + local_macro)
    conjuntura = _conjuntura_block("us", sym, setor_macro)
    if conjuntura:
        blocos.append("\n" + conjuntura)
    return _cap("\n".join(blocos))


# ─────────────────────────────────────────────────────────────────────────────
# FIIs
# ─────────────────────────────────────────────────────────────────────────────

_FII_CAMPOS = [
    ("Nome", "Nome"), ("Tipo", "Tipo"), ("Segmento", "Segmento"),
    ("Gestão", "Gestao"), ("Preço", "Preço"), ("P/VP", "P/VP"),
    ("DY 12m", "DY_12m"), ("VPA", "VPA"), ("Patrimônio líquido", "Patrimonio"),
    ("Cotistas", "Cotistas"), ("Liquidez diária", "Liquidez_Diaria"),
    ("Vacância", "Vacancia"), ("Nº de imóveis", "Num_Imoveis"),
    ("% imóveis", "Pct_Imoveis"), ("% papel", "Pct_Papel"),
    ("% caixa", "Pct_Caixa"), ("% fundos", "Pct_Fundos"),
]

_TIPOS_SEM_IMOVEL = ("papel", "fof", "fundo de fundos")


def build_fii_ativo_context(
    ticker: str, *, user_question: str = "", dados=None,
    universo: pd.DataFrame | None = None, imoveis: pd.DataFrame | None = None,
    relatorio: str = "",
) -> str:
    """Relatório de analista, cadastro do fundo, carteira de imóveis quando
    houver e pares do mesmo tipo."""
    tk = str(ticker or "").strip().upper()
    blocos = ["ATIVO EM ANÁLISE (tela Seleção de FIIs → Busca de ativo):",
              f"  Ticker: {tk}"]
    if relatorio:
        blocos.append("\n" + relatorio + "\n")
    if dados is not None:
        blocos.append(_series_block(dados, _FII_CAMPOS, "  Cadastro do fundo:"))
    try:
        tipo = str(dados.get("Tipo") or "").strip() if dados is not None else ""
    except Exception:
        tipo = ""
    if tipo.lower() in _TIPOS_SEM_IMOVEL:
        blocos.append(f"  Vacância e carteira de imóveis não se aplicam ao tipo {tipo}.")
    elif imoveis is not None and imoveis.attrs.get("load_error"):
        # Falha de leitura não é carteira vazia: a LLM não pode dizer "sem imóveis".
        blocos.append("  Carteira de imóveis: a leitura falhou agora (não consultado); "
                      "não afirme que o fundo não tem imóveis.")
    elif imoveis is not None and not imoveis.empty:
        blocos.append(f"  Carteira de imóveis: {len(imoveis)} ativos cadastrados.")
        col_reg = next((c for c in ("Região", "Regiao", "regiao") if c in imoveis.columns), None)
        if col_reg:
            regioes = imoveis[col_reg].dropna().astype(str).value_counts().head(6)
            blocos.append("  Regiões: " + "; ".join(
                f"{k}={int(v)}" for k, v in regioes.items()))
        if "Área_m2" in imoveis.columns:
            area = pd.to_numeric(imoveis["Área_m2"], errors="coerce").sum()
            blocos.append(f"  Área total cadastrada: {_fmt(area, 0)} m²")
    else:
        blocos.append("  Carteira de imóveis: não cadastrada no banco para este fundo.")

    if universo is not None and not universo.empty and "Ticker" in universo.columns:
        pares = universo[universo["Ticker"] != tk]
        if tipo and "Tipo" in pares.columns:
            mesmo = pares[pares["Tipo"].astype(str).str.strip().str.lower() == tipo.lower()]
            if not mesmo.empty:
                pares = mesmo
        if "Score" in pares.columns:
            pares = pares.sort_values("Score", ascending=False, na_position="last")
        cols = [c for c in ("Ticker", "Nome", "Tipo", "Segmento", "P/VP", "DY_12m", "Score")
                if c in pares.columns]
        if cols:
            titulo = f"\nPARES{' DO TIPO ' + tipo.upper() if tipo else ''} (maiores scores primeiro):"
            linhas = [titulo]
            for _, r in pares.head(10)[cols].iterrows():
                linhas.append("  " + " | ".join(f"{c}={_fmt(r.get(c))}" for c in cols))
            if len(linhas) > 1:
                blocos.append("\n".join(linhas))
    try:
        from core.llm_ferramentas import proventos_ativo

        blocos.append("\nPROVENTOS DO FUNDO (mesmo dado da ferramenta "
                      "proventos_ativo):\n" + proventos_ativo([tk]))
    except Exception:
        logger.exception("proventos de %s indisponíveis", tk)
    try:
        # Informe mensal da CVM, liquidez, composição, imóveis e score mês a
        # mês: o chat do fundo não recebia o detalhe que o chat da seleção já
        # recebia (views/fiis.py), e dizia não ter histórico com ele no armazém.
        from core.llm_context_fii import get_warehouse_detail_context

        detalhe = get_warehouse_detail_context([tk])
        if detalhe:
            blocos.append("\n" + detalhe)
    except Exception:
        logger.exception("detalhe do armazém de %s indisponível", tk)
    blocos.append("\n" + _varredura("fii", tk))
    local_macro = _local_macro_block("fii", tk, tipo.lower())
    if local_macro:
        blocos.append("\n" + local_macro)
    conjuntura = _conjuntura_block("fii", tk, tipo.lower())
    if conjuntura:
        blocos.append("\n" + conjuntura)
    return _cap("\n".join(blocos))
