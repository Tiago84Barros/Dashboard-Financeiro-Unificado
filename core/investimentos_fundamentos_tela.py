"""Sub-abas Ações, FIIs e Alertas da Análise de Investimentos: regras sem Streamlit.

O card fundamentalista vira dado (chips, seções e linhas com tom), e quem
desenha é a view do Streamlit ou a tela web. As regras de cor e de chip são as
mesmas que ``views/investimentos.py`` aplicava direto no HTML; o golden
``tests/fixtures/fundamentos_cards_golden.json`` garante que o Streamlit segue
desenhando o mesmo HTML.

O histórico de preço (pandas) fica aqui dentro: só a variação no mês e em 12
meses sai do módulo.
"""
from __future__ import annotations

from typing import Any

import core.fundamentus as fund
from core.dashboard_geral_calc import is_exterior_position
from core.investimentos_cards_tela import url_logo
from core.portfolio_valuations import CUSTO_NAO_CONHECIDO

TEXTO_SEM_ACOES = "Sem posições de ações na carteira."
TEXTO_SEM_FIIS = "Sem posições de FIIs na carteira."
TEXTO_SEM_ALERTAS = "Nenhum alerta identificado — portfólio dentro dos parâmetros."
TEXTO_SEM_ALERTAS_INCOMPLETO = (
    "Nenhum alerta nos ativos com fundamentos — a avaliação está incompleta."
)
DETALHE_ALERTAS_FONTE = (
    "Alertas gerados com base nos dados do Fundamentus. "
    "Carregue a aba Ações ou FIIs primeiro para atualizar os dados."
)
LIMITE_NOME = 45

# Ordem em que a subaba Alertas desenha os níveis, e o rótulo de cada grupo na web.
NIVEIS_ALERTA = ("red", "yellow", "green", "blue")
TITULO_NIVEL = {"red": "Risco", "yellow": "Atenção", "green": "Oportunidade", "blue": "Informação"}


# ── Quais posições entram em cada subaba ─────────────────────────────────────

def ticker_base(ticker: str) -> str:
    """Ticker sem o F do fracionário (AAAA3F → AAAA3)."""
    return ticker[:-1] if ticker.endswith("F") and len(ticker) > 4 else ticker


def posicoes_acoes(posicoes: list[dict]) -> list[dict]:
    """Ações da B3. A ação estrangeira fica na subaba Exterior, não nas duas."""
    def _e_acao(classe: str) -> bool:
        c = classe.lower()
        return "ação" in c or "ações" in c or "acoes" in c or c == "ações br"
    return [p for p in posicoes if _e_acao(p["classe"]) and not is_exterior_position(p)]


def posicoes_fiis(posicoes: list[dict]) -> list[dict]:
    return [p for p in posicoes
            if "fii" in p["classe"].lower() or "fundo imob" in p["classe"].lower()]


def tickers_acoes(acoes: list[dict]) -> tuple[str, ...]:
    return tuple({ticker_base(p["ticker"]) for p in acoes})


def tickers_fiis(fiis: list[dict]) -> tuple[str, ...]:
    return tuple(p["ticker"] for p in fiis)


# ── Leitura dos fundamentos (a mesma para os cards e para os Alertas) ─────────

def carregar_acoes(acoes: list[dict]) -> tuple[dict, dict]:
    """Fundamentos (banco + Fundamentus) e preços (yfinance) por ticker-base."""
    import core.data_reconciliacao as recon

    tks = tickers_acoes(acoes)
    return recon.batch_fund_fmt(tks), fund.fetch_price_data(tks)


def carregar_fiis(fiis: list[dict]) -> tuple[dict, dict]:
    """Fundamentos (Fundamentus + vitrine) e preços (yfinance) por ticker."""
    tks = tickers_fiis(fiis)
    return fund.batch_fiis(tks), fund.fetch_price_data(tks)


def fundamentos_por_ticker_acoes(acoes: list[dict], fd_por_base: dict) -> dict:
    """Fundamentos chaveados pelo ticker da posição, como as médias da classe leem."""
    return {p["ticker"]: fd_por_base.get(ticker_base(p["ticker"]), {}) for p in acoes}


def fundamentos_por_ticker_fiis(fiis: list[dict], fd: dict) -> dict:
    return {p["ticker"]: fd.get(p["ticker"], {}) for p in fiis}


# ── Formatação (a mesma do HTML de antes) ─────────────────────────────────────

def _br(v, d: int = 2) -> str:
    try:
        s = f"{float(v):,.{d}f}"
        return s.replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return "—"


def _brs(v, d: int = 2) -> str:
    return f"R$ {_br(v, d)}"


def _big(v) -> str:
    try:
        v = float(v)
        if abs(v) >= 1e9:
            return f"R$ {v/1e9:.2f}B"
        if abs(v) >= 1e6:
            return f"R$ {v/1e6:.2f}M"
        return _brs(v, 0)
    except Exception:
        return "—"


def dy_sobre_custo(dy, preco, preco_medio):
    """DY sobre o custo: o mesmo dividendo por ação dos últimos 12 meses do DY,
    dividido pelo preço médio em vez da cotação.

    DY = DPA_12m / cotação  →  DPA_12m = DY × cotação  →  DY s/ custo = DY × cotação / PM.
    Mesmo numerador, só troca o denominador — por isso dá para comparar lado a
    lado com o DY. Não é a renda que o investidor de fato recebeu: quem comprou
    há três meses não recebeu 12 meses de proventos.
    """
    try:
        dy, preco, preco_medio = float(dy), float(preco), float(preco_medio)
    except (TypeError, ValueError):
        return None
    if dy <= 0 or preco <= 0 or preco_medio <= 0:
        return None
    return dy * preco / preco_medio


def _tom_pct(v) -> str:
    if v is None:
        return "neutro"
    return "positivo" if v > 0.1 else ("negativo" if v < -0.1 else "neutro")


def _chip(texto: str, cor: str) -> dict:
    return {"texto": texto, "cor": cor}


def _linha(chave: str, valor: str, tom: str = "neutro") -> dict:
    return {"chave": chave, "valor": valor, "tom": tom}


def _variacao(chg: float) -> dict:
    if chg > 0.1:
        return {"tom": "positivo", "texto": f"▲ {chg:.2f}% hoje"}
    if chg < -0.1:
        return {"tom": "negativo", "texto": f"▼ {abs(chg):.2f}% hoje"}
    return {"tom": "neutro", "texto": f"{chg:.2f}% hoje"}


def variacao_sobre_custo(pos: dict, preco, preco_medio) -> float | None:
    """Quanto o preço atual está acima ou abaixo do preço médio, em %.

    ``None`` sem preço, sem preço médio ou com custo que não é conhecido em
    reais (``CUSTO_NAO_CONHECIDO``): comparar o mercado com ele mesmo daria um
    0% que não é resultado.
    """
    if not preco or not preco_medio or pos.get("custo_fonte") in CUSTO_NAO_CONHECIDO:
        return None
    return (float(preco) / float(preco_medio) - 1) * 100


def _variacao_custo(v: float | None) -> dict:
    if v is None:
        return {"tom": "neutro", "texto": "— vs. preço médio"}
    tom = _tom_pct(v)
    seta = {"positivo": "▲ ", "negativo": "▼ "}.get(tom, "")
    return {"tom": tom, "texto": f"{seta}{abs(v) if seta else v:.2f}% vs. preço médio"}


def _linhas_variacao(hist) -> list[dict]:
    vm_mes = fund.var_mes(hist)
    vm_12 = fund.var_12m(hist)
    return [
        _linha("Var. no Mês", f"{vm_mes:+.1f}%" if vm_mes is not None else "—", _tom_pct(vm_mes)),
        _linha("Var. 12 Meses", f"{vm_12:+.1f}%" if vm_12 is not None else "—", _tom_pct(vm_12)),
    ]


def _cabecalho(pos: dict, preco, chg: float, preco_medio) -> dict[str, Any]:
    ticker = pos["ticker"]
    return {
        "ticker": ticker,
        "nome": (pos.get("nome") or ticker)[:LIMITE_NOME],
        "logo_url": url_logo(ticker),
        "preco_texto": f"R$ {_br(preco)}" if preco else "—",
        "variacao": _variacao(chg),
        "variacao_custo": _variacao_custo(variacao_sobre_custo(pos, preco, preco_medio)),
    }


# ── Cards ────────────────────────────────────────────────────────────────────

def card_acao(pos: dict, fd: dict, price_info: dict, alertas: list) -> dict[str, Any]:
    """Card de uma ação: cabeçalho, chips e seções com o tom de cada número."""
    T = fund.THR
    peso = float(pos.get("pct_carteira", 0))
    custo = float(pos.get("total_investido", 0))
    pm = float(pos.get("preco_medio", 0))
    preco = fd.get("cotacao") or price_info.get("price")
    chg = price_info.get("change_pct", 0.0)

    pl, pvp, psr = fd.get("pl"), fd.get("pvp"), fd.get("psr")
    p_ebit, ev_ebit, ev_ebitda = fd.get("p_ebit"), fd.get("ev_ebit"), fd.get("ev_ebitda")
    roe, roic, ml = fd.get("roe"), fd.get("roic"), fd.get("marg_liq")
    cresc_r, div_p, div_liq = fd.get("cresc_rec_5a"), fd.get("div_brut_patrim"), fd.get("div_liquida")
    liq_c, patrim = fd.get("liq_corr"), fd.get("patrim_liq")
    receita, lucro, dy = fd.get("receita_liq"), fd.get("lucro_liq"), fd.get("dy")
    setor = fd.get("setor") or "—"
    subsetor = fd.get("subsetor") or ""

    chips = []
    if pvp and pvp < 1.0:
        chips.append(_chip("P/VP < 1", "green"))
    if pl and pl < 10:
        chips.append(_chip("P/L baixo", "green"))
    if roe and roe > 20:
        chips.append(_chip("ROE alto ▲", "green"))
    if roic and roic > 15:
        chips.append(_chip("ROIC alto ▲", "green"))
    if ml is not None and ml < 0:
        chips.append(_chip("Prejuízo", "red"))
    if div_p and div_p > T["stock_divida_alta"]:
        chips.append(_chip("Alavancagem ⚠", "red"))
    if peso > T["stock_conc_max"]:
        chips.append(_chip("Concentrada", "yellow"))
    if any(a[0] == "red" for a in alertas):
        chips.append(_chip("Revisar", "red"))
    if not chips:
        chips.append(_chip("Monitorando", "blue"))

    posicao = [_linha("Peso na carteira", f"{peso:.1f}%"),
               _linha("Custo investido", _brs(custo, 0))]
    if pm:
        posicao.append(_linha("Preço médio", _brs(pm)))
    dy_custo = dy_sobre_custo(dy, preco, pm)
    if dy_custo is not None:
        posicao.append(_linha("DY sobre o custo", f"{dy_custo:.2f}%"))

    valuation = []
    if pl:
        valuation.append(_linha("P/L", f"{pl:.1f}x",
                                "atencao" if pl > T["stock_pl_alto"] else
                                "positivo" if pl < T["stock_pl_baixo"] else "neutro"))
    if pvp:
        valuation.append(_linha("P/VP", f"{pvp:.2f}x",
                                "atencao" if pvp > T["stock_pvp_alto"] else "neutro"))
    if psr:
        valuation.append(_linha("PSR", f"{psr:.2f}x"))
    if p_ebit:
        valuation.append(_linha("P/EBIT", f"{p_ebit:.2f}x"))
    if ev_ebitda:
        valuation.append(_linha("EV/EBITDA", f"{ev_ebitda:.2f}x"))
    if ev_ebit:
        valuation.append(_linha("EV/EBIT", f"{ev_ebit:.2f}x"))
    if dy:
        valuation.append(_linha("Dividend Yield", f"{dy:.2f}%",
                                "atencao" if dy > T["stock_dy_alto"] else "positivo"))

    rentab = []
    if roe:
        rentab.append(_linha("ROE", f"{roe:.1f}%", _tom_pct(roe - T["stock_roe_baixo"])))
    if roic:
        rentab.append(_linha("ROIC", f"{roic:.1f}%", _tom_pct(roic - T["stock_roic_baixo"])))
    if fd.get("marg_bruta") is not None:
        rentab.append(_linha("Margem Bruta", f"{fd['marg_bruta']:.1f}%", _tom_pct(fd["marg_bruta"])))
    if ml is not None:
        rentab.append(_linha("Margem Líq.", f"{ml:.1f}%",
                             "negativo" if ml < 0 else ("atencao" if ml < 5 else "positivo")))
    if cresc_r is not None:
        rentab.append(_linha("Cresc. Receita 5a", f"{cresc_r:+.1f}%", _tom_pct(cresc_r)))

    divida = []
    if div_p:
        divida.append(_linha("Dív.Bruta/Patrim.", f"{div_p:.2f}x",
                             "negativo" if div_p > T["stock_divida_alta"] else "neutro"))
    if div_liq is not None:
        divida.append(_linha("Dívida Líquida", _big(div_liq),
                             "negativo" if div_liq > 0 else "positivo"))
    if liq_c:
        divida.append(_linha("Liq. Corrente", f"{liq_c:.2f}x",
                             "positivo" if liq_c > 1 else "negativo"))
    if patrim:
        divida.append(_linha("Patrimônio Líq.", _big(patrim)))

    demonstr = []
    if receita:
        demonstr.append(_linha("Receita Líq.", _big(receita)))
    if lucro is not None:
        demonstr.append(_linha("Lucro Líq.", _big(lucro), "positivo" if lucro > 0 else "negativo"))

    preco_var = _linhas_variacao(price_info.get("hist")) + [_linha("Setor", setor)]
    if subsetor:
        preco_var.append(_linha("Subsetor", subsetor))

    return {
        **_cabecalho(pos, preco, chg, pm),
        "chips": chips,
        "secoes": [
            {"titulo": "Posição", "linhas": posicao},
            {"titulo": "Valuation", "linhas": valuation},
            {"titulo": "Rentabilidade", "linhas": rentab},
            {"titulo": "Endividamento e Liquidez", "linhas": divida},
            {"titulo": "Demonstrativos LTM", "linhas": demonstr},
            {"titulo": "Preço e Variação", "linhas": preco_var},
        ],
    }


def card_fii(pos: dict, fd: dict, price_info: dict, renda_recebida: float,
             alertas: list) -> dict[str, Any]:
    """Card de um FII. ``alertas`` não muda o card hoje; fica pela simetria com o de ação."""
    del alertas
    T = fund.THR
    ticker = pos["ticker"]
    peso = float(pos.get("pct_carteira", 0))
    custo = float(pos.get("total_investido", 0))
    qty = float(pos.get("quantidade", 0))
    preco = fd.get("cotacao") or price_info.get("price")
    chg = price_info.get("change_pct", 0.0)

    pvp, dy_f = fd.get("pvp"), fd.get("dy")
    vac = fd.get("vacancia_media") or fd.get("vacancia_fisica")
    vac_fin, qtd_im, qtd_cot = fd.get("vacancia_financ"), fd.get("qtd_imoveis"), fd.get("qtd_cotistas")
    vp_cota, patrim = fd.get("vp_cota"), fd.get("patrim_liq")
    ult_rend, data_rend = fd.get("ult_rendimento"), fd.get("data_rendimento") or ""
    liq = fd.get("liq_diaria")
    seg_raw = fd.get("segmento") or ""
    fii_tipo = fund.get_fii_tipo(ticker, seg_raw)
    yoc = (renda_recebida / custo * 100) if (renda_recebida > 0 and custo > 0) else None

    chips = []
    if fii_tipo:
        chips.append(_chip(fii_tipo, "purple"))
    if pvp and pvp < T["fii_pvp_desconto"]:
        chips.append(_chip("P/VP descontado", "green"))
    if pvp and pvp > T["fii_pvp_premium"]:
        chips.append(_chip("P/VP c/ prêmio", "yellow"))
    if vac is not None and vac > T["fii_vacancia_alta"]:
        chips.append(_chip(f"Vacância {vac:.0f}%", "red"))
    if vac == 0:
        chips.append(_chip("100% ocupado ✓", "green"))
    if dy_f and 8 <= dy_f <= 13:
        chips.append(_chip("DY saudável", "green"))
    if dy_f and dy_f > T["fii_dy_alto"]:
        chips.append(_chip("DY elevado ⚠", "yellow"))
    if qtd_im is not None and qtd_im <= 3:
        chips.append(_chip("Poucos imóveis ⚠", "yellow"))
    if peso > T["fii_conc_max"]:
        chips.append(_chip("Concentrado", "yellow"))
    if not chips:
        chips.append(_chip("Monitorando", "blue"))

    posicao = [_linha("Peso na carteira", f"{peso:.1f}%"),
               _linha("Custo investido", _brs(custo, 0)),
               _linha("Cotas", _br(qty, 0))]
    pm_fii = float(pos.get("preco_medio") or 0) or (custo / qty if qty > 0 else 0)
    if pm_fii and pos.get("custo_fonte") not in CUSTO_NAO_CONHECIDO:
        posicao.append(_linha("Preço médio", _brs(pm_fii)))
    dy_custo = dy_sobre_custo(dy_f, preco, pm_fii)
    if dy_custo is not None:
        posicao.append(_linha("DY sobre o custo", f"{dy_custo:.2f}%"))

    indic = []
    if pvp:
        indic.append(_linha("P/VP", f"{pvp:.2f}x",
                            "atencao" if pvp > T["fii_pvp_premium"] else
                            "positivo" if pvp < T["fii_pvp_desconto"] else "neutro"))
    if vp_cota:
        indic.append(_linha("VP/Cota", _brs(vp_cota)))
    if dy_f:
        indic.append(_linha("Dividend Yield", f"{dy_f:.2f}%",
                            "atencao" if dy_f > T["fii_dy_alto"] else "positivo"))
    if ult_rend:
        rotulo = f"Últ. Rendimento{' (' + data_rend + ')' if data_rend else ''}"
        indic.append(_linha(rotulo, _brs(ult_rend, 4)))
    if yoc:
        indic.append(_linha("YoC 12M (renda/custo)", f"{yoc:.1f}%", "positivo"))
    if renda_recebida > 0:
        indic.append(_linha("Renda recebida (12M)", _brs(renda_recebida, 0), "positivo"))

    ocup = []
    if fii_tipo:
        ocup.append(_linha("Tipo de FII", fii_tipo, "positivo"))
    ocup.append(_linha("Segmento", seg_raw or "—"))
    if vac is not None:
        ocup.append(_linha("Vacância Média", f"{vac:.1f}%",
                           "negativo" if vac > T["fii_vacancia_alta"] else
                           "positivo" if vac == 0 else "atencao" if vac > 5 else "neutro"))
    if vac_fin is not None:
        ocup.append(_linha("Vacância Financeira", f"{vac_fin:.1f}%"))
    if qtd_im is not None:
        ocup.append(_linha("Nº de Imóveis", str(int(qtd_im)), "atencao" if qtd_im <= 3 else "neutro"))
    if qtd_cot is not None:
        ocup.append(_linha("Nº de Cotistas", _br(qtd_cot, 0)))
    if patrim:
        ocup.append(_linha("Patrimônio Líq.", _big(patrim)))
    if liq:
        ocup.append(_linha("Liq. Diária", _big(liq)))

    return {
        **_cabecalho(pos, preco, chg, pm_fii),
        "chips": chips,
        "secoes": [
            {"titulo": "Posição", "linhas": posicao},
            {"titulo": "Indicadores", "linhas": indic},
            {"titulo": "Ocupação e Diversificação", "linhas": ocup},
            {"titulo": "Variação de Preço", "linhas": _linhas_variacao(price_info.get("hist"))},
        ],
    }


def cards_acoes(acoes: list[dict], fd_por_base: dict, precos: dict) -> list[dict]:
    saida = []
    for pos in acoes:
        base = ticker_base(pos["ticker"])
        fd = fd_por_base.get(base, {})
        saida.append(card_acao(pos, fd, precos.get(base, {}), fund.alerts_stock(pos, fd)))
    return saida


def cards_fiis(fiis: list[dict], fd: dict, precos: dict, renda_por_ticker: dict) -> list[dict]:
    saida = []
    for pos in fiis:
        t = pos["ticker"]
        f = fd.get(t, {})
        saida.append(card_fii(pos, f, precos.get(t, {}), renda_por_ticker.get(t, 0.0),
                              fund.alerts_fii(pos, f)))
    return saida


# ── Alertas ──────────────────────────────────────────────────────────────────

def alertas_consolidados(alertas: list) -> list[dict]:
    """Os alertas na ordem da tela: risco, atenção, oportunidade e informação."""
    return [{"nivel": a[0], "classe_rotulo": a[1], "rotulo": a[2], "mensagem": a[3]}
            for nivel in NIVEIS_ALERTA for a in alertas if a[0] == nivel]


def alertas_da_carteira(acoes: list[dict], fd_acoes_por_base: dict,
                        fiis: list[dict], fd_fiis: dict) -> list[dict]:
    """Alertas de ações e FIIs com os mesmos fundamentos que os cards leem."""
    todos = []
    for pos in acoes:
        todos.extend(fund.alerts_stock(pos, fd_acoes_por_base.get(ticker_base(pos["ticker"]), {})))
    for pos in fiis:
        todos.extend(fund.alerts_fii(pos, fd_fiis.get(pos["ticker"], {})))
    return alertas_consolidados(todos)


# ── Cobertura: o Fundamentus fora do ar devolve dicionários vazios, sem lançar ─

# Os campos que ``fund.alerts_stock`` e ``fund.alerts_fii`` leem. Um ativo sem
# nenhum deles não foi avaliado, mesmo que o dicionário exista (o lote de FIIs
# devolve o ticker com tudo ``None``; a vitrine pode preencher só a vacância
# financeira, que os alertas não leem).
CAMPOS_ALERTA = {
    "acoes": ("pl", "pvp", "dy", "roe", "roic", "marg_liq", "div_brut_patrim"),
    "fiis": ("pvp", "dy", "vacancia_media", "vacancia_fisica", "qtd_imoveis"),
}


def _tem_fundamento(fd: dict | None, classe: str) -> bool:
    return any((fd or {}).get(c) not in (None, "") for c in CAMPOS_ALERTA[classe])


def carga_tem_fundamentos(classe: str, fd: dict) -> bool:
    """Se a carga trouxe ao menos um valor que os alertas leem (vale guardar em cache)."""
    return any(_tem_fundamento(v, classe) for v in (fd or {}).values())


def sem_fundamentos(acoes: list[dict], fd_acoes_por_base: dict,
                    fiis: list[dict], fd_fiis: dict) -> list[str]:
    """Tickers das posições que ficaram sem nenhum fundamento que os alertas leem."""
    faltam = [p["ticker"] for p in acoes
              if not _tem_fundamento(fd_acoes_por_base.get(ticker_base(p["ticker"])), "acoes")]
    faltam += [p["ticker"] for p in fiis if not _tem_fundamento(fd_fiis.get(p["ticker"]), "fiis")]
    return faltam


def aviso_sem_fundamentos(faltam: list[str]) -> str | None:
    if not faltam:
        return None
    return f"Sem fundamentos para {', '.join(faltam)}: os alertas não cobrem esses ativos."


def resumo_sem_alertas(faltam: list[str]) -> tuple[str, bool]:
    """O texto da lista vazia e se a avaliação cobriu toda a carteira.

    "Dentro dos parâmetros" só vale quando todo ativo teve fundamentos.
    """
    if faltam:
        return TEXTO_SEM_ALERTAS_INCOMPLETO, False
    return TEXTO_SEM_ALERTAS, True
