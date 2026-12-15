"""Regras de apresentação dos cards de posição por classe, sem Streamlit.

A tela Streamlit (``views.investimentos``) e a API web usam estas funções;
o HTML do Streamlit fica igual byte a byte (golden em
``tests/fixtures/cards_posicoes_golden.json``). Aqui só há dados e tons
("positivo", "negativo"...); a cor de cada tom é decisão de cada tela.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable

from core.utils import fmt_moeda

ICONES_B3_CDN = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones"

# cotacao_fonte -> (ícone, rótulo); fonte desconhecida cai em ("🟡", "snapshot").
FONTES_COTACAO = {
    "live": ("🟢", "mercado atual"),
    "stale": ("🟠", "mercado desatualizado"),
    "curva_tesouro": ("🟢", "curva do Tesouro"),
    "curva_tesouro_antiga": ("🟠", "curva do Tesouro desatualizada"),
}
_FONTE_PADRAO = ("🟡", "snapshot")


def url_logo(ticker: str) -> str:
    """Logo no CDN icones-b3; fracionário (PETR3F) usa o ticker-base (PETR3)."""
    clean = ticker.removesuffix(".SA")
    base = clean[:-1] if clean.endswith("F") and len(clean) > 4 else clean
    return f"{ICONES_B3_CDN}/{base}.png"


def logos(tickers: Iterable[str]) -> dict[str, str]:
    return {t: url_logo(t) for t in tickers if t}


def _tom_sinal(v: float) -> str:
    return "positivo" if v >= 0 else "negativo"


def cabecalho_classe(cls_info: dict, renda: float,
                     renda_disponivel: bool = True) -> dict[str, Any]:
    """Cabeçalho da classe. O retorno inclui a renda; sem proventos ele é
    "indisponível", nunca o retorno de mercado vestido de retorno com renda."""
    n = cls_info["num_ativos"]
    vm = cls_info["valor_mercado"]
    ti = cls_info["total_investido"]
    pct = cls_info["pct_carteira"]
    resultado = vm + renda - ti
    rsc = resultado / ti * 100 if ti > 0 else 0.0
    return {
        "nome": cls_info["nome"],
        "cor": cls_info.get("cor"),
        "n": n,
        "rotulo_n": f'{n} ativo{"s" if n != 1 else ""}',
        "valor_mercado": vm,
        "valor_mercado_texto": fmt_moeda(vm),
        "pct_carteira": pct,
        "pct_texto": f"{pct:.1f}%",
        "retorno_pct": rsc if renda_disponivel else None,
        "retorno_texto": f"{abs(rsc):.2f}%" if renda_disponivel else "indisponível",
        "seta": ("▲" if rsc >= 0 else "▼") if renda_disponivel else "",
        "tom": _tom_sinal(rsc) if renda_disponivel else "neutro",
    }


def _quantidade_texto(q: float) -> str:
    return (f"{q:,.6f}".rstrip("0").rstrip(".") if "." in f"{q:.6f}"
            else f"{q:,.0f}".replace(",", "."))


# Posições, na lista ``metricas`` de ``card_ativo``, de "Peso na carteira",
# "Valor de mercado atual" e "Retorno mercado/custo".
_METRICAS_RESUMO = frozenset({0, 5, 7})


def card_ativo(pos: dict, renda: float, renda_disponivel: bool = True) -> dict[str, Any]:
    """Card de uma posição. ``renda_disponivel=False`` (proventos falharam) mostra
    renda "Indisponível" e "—" no yield e no resultado com renda, nunca zero."""
    rentab = pos.get("rentab_pct")
    rentab_ok = rentab is not None
    tom_r = (_tom_sinal(rentab) if rentab_ok else "neutro")
    seta_r = ("▲" if rentab >= 0 else "▼") if rentab_ok else ""
    tom_vm = _tom_sinal(pos["valor_mercado"] - pos["total_investido"])
    ponto_tom = _tom_sinal(pos["preco_atual"] - pos["preco_medio"])
    ti = pos["total_investido"]
    custo_fonte = pos.get("custo_fonte", "snapshot")
    custo_ausente = custo_fonte == "mercado_fallback"
    custo_do_usuario = custo_fonte == "informado_pelo_usuario"
    moeda = str(pos.get("moeda") or "BRL").upper()
    custo_cambio_atual = custo_fonte == "cambio_atual_estimado"
    sem_marcacao = bool(pos.get("sem_marcacao"))
    comparavel = not custo_ausente and not custo_cambio_atual and not sem_marcacao
    rsc = (pos["valor_mercado"] + renda - ti) / ti * 100 if ti > 0 and comparavel else 0.0
    # Yield on Cost: renda dos últimos 12 meses sobre o custo total investido.
    yoc = renda / ti * 100 if ti > 0 and comparavel else 0.0

    if custo_cambio_atual:
        custo_label = f"Custo conhecido ({moeda})"
        custo_original = pos.get("total_investido_moeda_original")
        custo_val = f"US$ {custo_original:,.2f}" if custo_original is not None else "Não informado"
    else:
        # "Estimado" é o custo que o app calculou esticando um preço médio sobre
        # uma quantidade que a fonte do preço não afirma; o custo declarado pela
        # B3 não entra aqui. O preço médio digitado pelo usuário viaja com a
        # procedência ("informado por você"), nunca como custo da custódia.
        if custo_do_usuario:
            custo_label = "Custo informado por você"
        else:
            custo_label = (
                "Custo estimado"
                if custo_fonte in ("preco_medio_estimado", "b3_preco_medio_escalado")
                else "Custo investido"
            )
        custo_val = "Não informado" if custo_ausente else fmt_moeda(ti)
    resultado_val = ("Sem marcação" if sem_marcacao
                     else "—" if custo_ausente or not rentab_ok
                     else f"{seta_r} {abs(rentab):.2f}%")
    retorno_val = "—" if not comparavel or not renda_disponivel else f"{rsc:.2f}%"
    yoc_val = ("—" if not comparavel or not renda_disponivel or renda <= 0
               else f"{yoc:.2f}%")
    resultado_tom = "suave" if custo_ausente or sem_marcacao else tom_r
    retorno_tom = "suave" if not comparavel or not renda_disponivel else _tom_sinal(rsc)
    yoc_tom = ("sem_base" if (not comparavel or not renda_disponivel or renda <= 0)
               else "invest")
    mercado_tom = "muted" if custo_ausente else tom_vm

    icone, label = FONTES_COTACAO.get(pos.get("cotacao_fonte", "snapshot"), _FONTE_PADRAO)
    cotacao = {"icone": icone, "rotulo": f"{icone} Cotação ({label})", "ponto_tom": ponto_tom}

    diferenca = pos.get("diferenca_reais", round(pos["valor_mercado"] - ti, 2))
    sinal = "+" if diferenca >= 0 else ""
    dif_val = "—" if not comparavel else f"{sinal}{fmt_moeda(diferenca)}"
    dif_tom = _tom_sinal(diferenca) if comparavel else "suave"

    preco_medio_val = (f"US$ {pos.get('preco_medio_moeda_original', 0):,.2f}"
                       if custo_cambio_atual else fmt_moeda(pos["preco_medio"]))
    metricas = [
        ("Peso na carteira", f"{pos['pct_carteira']:.2f}%", "muted"),
        ("Quantidade", _quantidade_texto(pos["quantidade"]), "muted"),
        (cotacao["rotulo"], fmt_moeda(pos["preco_atual"]), "muted"),
        ("Preço médio (informado por você)" if custo_do_usuario else "Preço médio (custo)",
         preco_medio_val, "muted"),
        (custo_label, custo_val, "muted"),
        ("Valor de mercado atual", fmt_moeda(pos["valor_mercado"]), mercado_tom),
        ("Valoriz./Desvalorização (R$)", dif_val, dif_tom),
        (f"Retorno mercado/custo ({pos.get('rentab_moeda', 'BRL')})", resultado_val, resultado_tom),
        ("Renda recebida (12M)", fmt_moeda(renda) if renda_disponivel else "Indisponível",
         "alerta" if renda_disponivel else "suave"),
        ("Yield 12M s/ custo", yoc_val, yoc_tom),
        ("Resultado simplificado c/ renda 12M", retorno_val, retorno_tom),
    ]
    nome = pos["nome"]
    return {
        "ticker": pos["ticker"],
        "nome_curto": nome[:22] if len(nome) > 22 else nome,
        "iniciais": pos["ticker"][:5],
        "classe": pos["classe"],
        "cor": pos["cor"],
        # ``resumo`` marca as três linhas que o cartão enxuto da tela web mostra
        # antes de o usuário pedir o cartão inteiro (anotação de 15/12/2026):
        # quanto pesa, quanto vale e quanto rendeu sobre o custo.
        "metricas": [{"rotulo": r, "valor": v, "tom": t, "eh_cotacao": r == cotacao["rotulo"],
                      "resumo": i in _METRICAS_RESUMO}
                     for i, (r, v, t) in enumerate(metricas)],
        "cotacao": cotacao,
    }


def classes_com_cards(posicoes: list[dict], por_classe: list[dict],
                      renda_por_ticker: dict[str, float],
                      renda_disponivel: bool = True) -> list[dict[str, Any]]:
    """Classes na ordem de ``por_classe``, só as que têm posições, cada uma com seus cards."""
    renda_por_classe: dict[str, float] = defaultdict(float)
    pos_por_classe: dict[str, list] = defaultdict(list)
    for p in posicoes:
        renda_por_classe[p["classe"]] += renda_por_ticker.get(p["ticker"], 0.0)
        pos_por_classe[p["classe"]].append(p)
    url = logos(p["ticker"] for p in posicoes)
    saida = []
    for cls_info in por_classe:
        nome = cls_info["nome"]
        cls_pos = pos_por_classe.get(nome, [])
        if not cls_pos:
            continue
        saida.append({
            "cabecalho": cabecalho_classe(cls_info, renda_por_classe.get(nome, 0.0),
                                          renda_disponivel),
            "cards": [{**card_ativo(p, renda_por_ticker.get(p["ticker"], 0.0), renda_disponivel),
                       "logo": url.get(p["ticker"], "")} for p in cls_pos],
        })
    return saida
