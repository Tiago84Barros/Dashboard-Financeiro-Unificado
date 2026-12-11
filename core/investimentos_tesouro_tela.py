"""Sub-aba Tesouro da Análise de Investimentos: regras sem Streamlit.

A view do Streamlit e a API web desenham a partir daqui. Este módulo decide
quais posições são do Tesouro, se o painel de venda se aplica, monta os
indicadores do caminho sem marcação, os cards por título, as médias da classe e
a conjuntura. As lacunas saem como dados (``lacuna``); quem desenha as registra
no próprio módulo, porque ``design.lacunas`` tira o ``modulo`` do frame.
"""
from __future__ import annotations

from core.investimentos_classe_tela import lacuna
from core.portfolio_valuations import aggregate_tesouro, texto_marcacao_tesouro
from core.tesouro_analysis import (
    analise_suficiencia_tesouro,
    retorno_mercado_sobre_custo,
    tesouro_meta,
)
from core.utils import fmt_moeda

TEXTO_SEM_TITULOS = "Sem títulos do Tesouro Direto na carteira."
AVISO_SEM_MTM = (
    "MtM real indisponível: o banco não tem a taxa contratada nem a data de "
    "liquidação de cada lote, e sem elas a diferença entre mercado e custo mistura "
    "carrego com marcação. Importar o Extrato Analítico em Configurações → "
    "Importar dados de investimentos libera a marcação a mercado e o "
    "veredito de manter × trocar."
)
CODIGO_SEM_MTM = "tela.investimentos.tesouro_sem_mtm"
ALERTA_SEM_MTM = "Marcação a mercado não disponível para estes títulos."
DETALHE_MTM = (
    "MtM real exige comparar o preço de mercado de hoje com o preço teórico "
    "de hoje pela taxa contratada em cada lote, que é o que o Extrato "
    "Analítico traz."
)
CODIGO_DETALHE_MTM = "investimentos.tesouro.mtm_exige_extrato_analitico"
TITULO_KPIS = "Tesouro Direto — Retorno e Marcação a Mercado"
TITULO_CARDS = "Análise por Título"
NOTA_CARDS = (
    "💡 Retorno mercado/custo inclui carrego, juros e variação de preço — não é "
    "marcação a mercado."
)
NOTA_PAINEL = "O painel levar até o vencimento × vender antes ainda está no Streamlit."
NOTA_CHAT = "O chat da classe ainda está no Streamlit."

TITULO_MEDIAS = "📐 Médias do Tesouro Direto na carteira"
NOTA_MEDIAS = (
    'Título público não tem lucro nem patrimônio, logo não tem P/L, P/VP '
    'nem DY comparável — inventar um múltiplo aqui seria pior que declarar '
    'a ausência. O que se agrega é prazo, retorno e indexador.'
)
TITULO_CONJUNTURA = "🏦 Conjuntura no banco"
ERRO_CONJUNTURA = "A conjuntura não está disponível no momento."
NOTA_CONJUNTURA = (
    "Não existe nota de Tesouro Direto: o emissor é único e não há corte "
    "transversal para ranquear."
)
_CAMPOS_CONJUNTURA = (("selic", "Selic"), ("ipca", "IPCA"),
                      ("juros_real_ex_ante", "Juro real ex post"), ("cambio", "Câmbio"))


def posicoes_tesouro(posicoes: list[dict]) -> list[dict]:
    return [p for p in posicoes if "tesouro" in str(p.get("classe") or "").lower()]


def titulos_do_painel(engine, owner, diagnostico: dict | None = None) -> list:
    """Lotes que sustentam o painel de venda; lista vazia quando ele não se aplica.

    Sem a taxa contratada de cada lote (Extrato Analítico ou Movimentação) não
    há marcação, e a tela cai no caminho de mercado × custo.
    """
    if engine is None or not owner:
        return []
    from core.tesouro_posicao import carregar_titulos

    return carregar_titulos(engine, owner, diagnostico=diagnostico)


class LotesDoTesouroIlegiveis(RuntimeError):
    """A leitura dos lotes falhou: lista vazia aqui não quer dizer "não há"."""


def painel_venda_aplica(engine, owner) -> bool:
    """Se o painel levar × vender se aplica.

    ``carregar_titulos`` engole a falha de leitura e devolve lista vazia, com
    a causa só no ``diagnostico``. Sem lote nenhum e com falha anotada, a
    resposta honesta é "não deu para ler", então levanta: quem chama nomeia a
    fonte indisponível em vez de afirmar que falta o extrato. Com lotes lidos
    apesar de uma falha (a Movimentação remontou o que o extrato não leu), o
    painel se aplica, como no Streamlit.
    """
    diagnostico: dict = {}
    titulos = titulos_do_painel(engine, owner, diagnostico=diagnostico)
    if not titulos and diagnostico.get("falhas"):
        raise LotesDoTesouroIlegiveis("; ".join(diagnostico["falhas"]))
    return bool(titulos)


# ── Caminho sem marcação ─────────────────────────────────────────────────────

def _sinal(valor: float) -> str:
    return "+" if valor >= 0 else ""


def montar_kpis_tesouro(tesouros: list[dict]) -> dict:
    """Mercado × custo da classe — o que o banco permite dizer sem o extrato."""
    total_mv = sum(p["valor_mercado"] for p in tesouros)
    total_vi = sum(p["total_investido"] for p in tesouros)
    resultado = total_mv - total_vi
    retorno = retorno_mercado_sobre_custo(total_mv, total_vi)
    retorno_pct = retorno * 100 if retorno is not None else None
    tom_resultado = "positivo" if resultado >= 0 else "negativo"
    n = len(tesouros)
    return {
        "titulo": TITULO_KPIS,
        "subtitulo": (f"{n} títulos · resultado de mercado sobre custo "
                      f"{fmt_moeda(resultado)}"),
        "kpis": [
            {"id": "valor_mercado", "titulo": "Valor de Mercado",
             "valor": fmt_moeda(total_mv), "detalhe": f"{n} títulos em carteira",
             "tom": "texto"},
            {"id": "custo", "titulo": "Custo Investido", "valor": fmt_moeda(total_vi),
             "detalhe": "Valor de compra acumulado", "tom": "info"},
            {"id": "resultado", "titulo": "Resultado de Mercado",
             "valor": f"{_sinal(resultado)}{fmt_moeda(resultado)}",
             "detalhe": "Mercado − custo; inclui carrego e não é MtM isolado",
             "tom": tom_resultado},
            {"id": "retorno", "titulo": "Retorno Mercado/Custo",
             "valor": f"{retorno_pct:+.2f}%" if retorno_pct is not None else "Indisponível",
             "detalhe": "Retorno de preço acumulado; não inclui imposto",
             "tom": tom_resultado if retorno_pct is not None else "neutro"},
        ],
    }


def _prazo(meta, ano_atual: int) -> str:
    # Data de conversão do Educa+ não é tratada como vencimento.
    papel = "Conversão" if meta.papel_ano == "conversao" else "Vencimento"
    if not meta.ano_referencia:
        return "Data de referência não identificada"
    anos = meta.ano_referencia - ano_atual
    if anos > 0:
        return f"{papel} {meta.ano_referencia} ({anos} ano{'s' if anos != 1 else ''} a frente)"
    if anos == 0:
        return f"{papel} {meta.ano_referencia} (este ano)"
    return f"{papel} em {meta.ano_referencia} já ocorreu"


def montar_cards_titulos(tesouros: list[dict], mtm_por_chave: dict, *,
                         tem_mtm: bool, ano_atual: int) -> list[dict]:
    """Peso na carteira e suficiência de dado, título por título.

    Ordena só para leitura pelo retorno de mercado/custo, sem inferir
    oportunidade. A cor do resultado é a do próprio título, não a da classe.
    A célula de marcação só existe quando há marcação: "—" em toda linha
    pareceria dado faltando, quando o que falta é o extrato.
    """
    ordenados = sorted(
        tesouros,
        key=lambda p: ((p["valor_mercado"] - p["total_investido"]) / p["total_investido"] * 100
                       if p["total_investido"] > 0 else 0),
        reverse=True,
    )
    cards = []
    for p in ordenados:
        meta = tesouro_meta(p["ticker"])
        mv = float(p["valor_mercado"])
        vi = float(p["total_investido"])
        resultado = mv - vi
        retorno = retorno_mercado_sobre_custo(mv, vi)
        retorno_pct = retorno * 100 if retorno is not None else None
        mtm = mtm_por_chave.get(str(p["ticker"]).upper())
        rec = analise_suficiencia_tesouro(meta.tipo, mtm)
        celulas = [
            {"rotulo": "CUSTO", "valor": fmt_moeda(vi), "tom": None},
            {"rotulo": "MERCADO", "valor": fmt_moeda(mv), "tom": None},
            {"rotulo": "RESULTADO R$", "valor": f"{_sinal(resultado)}{fmt_moeda(resultado)}",
             "tom": "positivo" if resultado >= 0 else "negativo"},
            {"rotulo": "% NA CARTEIRA", "valor": f"{p['pct_carteira']:.2f}%", "tom": None},
        ]
        if tem_mtm:
            celulas.append({
                "rotulo": "MARCAÇÃO",
                "valor": "—" if mtm is None else f"{mtm * 100:+.2f}%",
                "tom": ("neutro" if mtm is None
                        else ("positivo" if mtm >= 0 else "negativo")),
            })
        cards.append({
            "ticker": p["ticker"],
            "titulo": f"{meta.label} {meta.ano_referencia or ''}",
            "sub": f"{p['ticker']} · {_prazo(meta, ano_atual)}",
            "retorno": f"{retorno_pct:+.2f}%" if retorno_pct is not None else "—",
            "tom": rec["nivel"] if rec["nivel"] in ("info", "alerta", "neutro") else "neutro",
            "celulas": celulas,
            "suficiencia": {"icone": rec["icone"], "label": rec["label"], "msg": rec["msg"]},
        })
    return cards


def lacunas_sem_mtm() -> tuple[dict, dict]:
    """O aviso que abre e o detalhe que fecha o caminho sem marcação."""
    return (lacuna("aviso", AVISO_SEM_MTM, CODIGO_SEM_MTM),
            lacuna("detalhe", DETALHE_MTM, CODIGO_DETALHE_MTM))


# ── Médias da classe ─────────────────────────────────────────────────────────

def montar_medias_tesouro(positions: list[dict], ano_atual: int) -> dict:
    """Prazo, retorno e composição por indexador — o que é agregável em renda fixa.

    Título público não tem P/L nem P/VP: inventar um múltiplo seria pior que
    declarar a ausência.
    """
    resumo = aggregate_tesouro(positions, ano_atual)
    prazo = resumo['prazo_medio_anos']
    retorno = resumo['retorno_pct']
    composicao = resumo['por_indexador']
    principal = next(iter(composicao.items()), None)
    cards = [
        {"titulo": "Títulos distintos", "valor": str(resumo['titulos']),
         "detalhe": "posições agregadas por código", "tom": "texto"},
        {"titulo": "Prazo médio", "valor": '—' if prazo is None else f'{prazo:.1f} anos',
         "detalhe": "ponderado pelo valor", "tom": "texto"},
        {"titulo": "Retorno mercado/custo",
         "valor": '—' if retorno is None else f'{retorno:+.2f}%',
         "detalhe": "acumulado desde o aporte, não taxa ao ano",
         "tom": "positivo" if (retorno or 0) >= 0 else "negativo"},
        {"titulo": "Maior indexador",
         "valor": '—' if principal is None else f'{principal[1]:.0%}',
         "detalhe": '—' if principal is None else principal[0], "tom": "info"},
    ]
    lacunas = [lacuna(
        "detalhe",
        f"Prazo médio: cobertura {resumo['cobertura_prazo']:.0%} do valor"
        + (' · Educa+ usa o ano de conversão' if 'Educa+' in composicao else ''),
        'carteira.tesouro_prazo_cobertura')]
    if resumo['valor_sem_ano'] > 0:
        lacunas.append(lacuna(
            "aviso",
            'Parte do valor está em títulos sem ano identificável no código '
            'e ficou fora do prazo médio.',
            'tela.carteira.tesouro_titulo_sem_ano'))
    marcacao = texto_marcacao_tesouro(resumo['marcacao'])
    if marcacao:
        lacunas.append(lacuna("detalhe", marcacao, 'carteira.tesouro_valor_de_mercado'))
    return {
        "titulo": TITULO_MEDIAS,
        "nota": NOTA_MEDIAS,
        "cards": cards,
        "composicao": ('Composição por indexador: ' + ' · '.join(
            f'{nome} {peso:.1%}' for nome, peso in composicao.items())) if composicao else None,
        "lacunas": lacunas,
        "resumo": resumo,
    }


# ── Conjuntura ───────────────────────────────────────────────────────────────

def montar_conjuntura(dados: dict) -> dict | None:
    """Conjuntura que precifica o título público — não há score de Tesouro."""
    if not dados:
        return None
    if dados.get("erro"):
        return {"titulo": TITULO_CONJUNTURA, "erro": ERRO_CONJUNTURA, "cards": [],
                "anos": [], "nota": None,
                "lacunas": [lacuna("aviso", str(dados["erro"]),
                                   "tela.carteira.db_macro_indisponivel")]}
    atual = dados.get("atual") or {}
    cards = []
    for chave, rotulo in _CAMPOS_CONJUNTURA:
        valor = atual.get(chave)
        cards.append({"rotulo": rotulo,
                      "valor": "—" if valor is None else f"{float(valor):.2f}",
                      "ano": str(atual.get("ano", "—"))})
    anos = dados.get("anos") or []
    return {
        "titulo": TITULO_CONJUNTURA,
        "erro": None,
        "cards": cards,
        "anos": [{"ano": a["ano"], "selic": a["selic"], "ipca": a["ipca"],
                  "juros_real_ex_ante": a["juros_real_ex_ante"], "cambio": a["cambio"]}
                 for a in anos] if len(anos) > 1 else [],
        "nota": NOTA_CONJUNTURA,
        "lacunas": [lacuna(
            "detalhe",
            f"Fonte: {dados.get('fonte', 'public.macro')}. As unidades são as "
            "gravadas na tabela — confira a escala antes de comparar com a taxa "
            "contratada no seu extrato.",
            "carteira.db_macro_fonte")],
    }
