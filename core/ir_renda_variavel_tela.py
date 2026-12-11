"""Tela "Imposto de Renda" de Investimentos, sem Streamlit.

Fonte única dos rótulos, tabelas, cards, fichas e textos da aba que o
Streamlit (``views/ir_renda_variavel.py``) e a API web
(``api/investimentos_payload.py::montar_ir``) desenham. O cálculo continua em
``core/ir_renda_variavel.py`` (apuração) e ``core/irpf_declaracao.py`` (layout
das fichas); aqui só se recorta, formata e explica.

Texto com ênfase usa ``**negrito**`` e ``*itálico*`` e o cifrão puro ("R$"):
quem desenha em markdown do Streamlit escapa o ``$``; a web quebra a ênfase em
elementos, sem HTML. ``None`` é o que o app não sabe: vira "—", nunca 0,00.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Callable

from core.ir_renda_variavel import CESTAS, CODIGO_DARF, ROTULO_CESTA, apurar
from core.irpf_declaracao import (
    DIGITAR,
    DIGITAR_EM_JANEIRO,
    DIGITAR_FII,
    LINHAS_FII,
    LINHAS_RV,
    LINHAS_RV_CONSOLIDACAO,
    _fmt_qtd,
    anos_disponiveis,
    carregar_insumos,
    montar,
)
from core.utils import fmt_moeda

MESES = ["", "jan", "fev", "mar", "abr", "mai", "jun",
         "jul", "ago", "set", "out", "nov", "dez"]
DIGITA = "✍️ "
VISAO_GERAL = "geral"

TITULO = "Imposto de Renda — renda variável"
SUBTITULO = (
    "As fichas da declaração do ano-calendário escolhido, prontas para digitar, e a "
    "apuração mês a mês daquele ano (DARF código 6015), a partir dos extratos da B3 e "
    "da posição da corretora."
)
SEM_BANCO_LACUNA = "A apuração precisa do banco com as operações importadas."
SEM_BANCO_INFO = "Esta análise não está disponível no momento."
SEM_DADOS = "Nenhuma venda, provento ou posição no extrato importado."
SEM_VENDAS_GERAL = "Nenhuma venda no extrato importado: não há imposto a apurar."
FALHA_CARGA = "Não foi possível carregar as operações."

COLUNAS_MENSAL = ["Mês", "Vendas de ações", "Isenção", "Ganho isento", "Comum", "Day trade",
                  "FII", "Prejuízo usado", "Imposto", "IRRF est.", "DARF", "Situação"]
COLUNAS_MENSAL_TEXTO = ("Mês", "Isenção", "Situação")
COLUNAS_ANUAL = ["Ano", "Ganho isento (ações até R$ 20 mil)", "DARFs do ano",
                 "Prejuízo comum em 31/12", "Prejuízo day trade em 31/12",
                 "Prejuízo FII em 31/12", "IRRF a declarar (est.)", "Meses incompletos"]
COLUNAS_ANUAL_NAO_MOEDA = ("Ano", "Meses incompletos")
COLUNA_LINHA_FICHA = "Linha da ficha"

DETALHE_VENDA_SEM_CUSTO = (
    "Ativos comprados antes do início do extrato da B3 (nov/2019): o ganho "
    "dessas vendas não foi tratado nem como lucro nem como prejuízo."
)
DETALHE_CODIGOS_A_CONFERIR = (
    "Códigos marcados conferir=True no IRPF: Isentos 20 e 99 (FII, FIP-IE), "
    "Bens 04-04 (BDR/direito), 07-05 (ETF/FIP) e 07-06 (FIP-IE)."
)
LEGENDA_CODIGO_A_CONFERIR = (
    "* Código que as fontes oficiais não confirmam por inteiro: confira se a "
    "descrição bate com a da lista do programa."
)
LIMITACOES_DECLARACAO = (
    "Bonificação em ações (Isentos 18) não é calculada.",
    "FIP e FIP-IE saem sem CNPJ: a posição consolidada não traz o do fundo.",
    "Tributação Exclusiva 06 (Tesouro/CDB resgatados) não é calculada: vem do informe.",
)
LIMITACOES_CALCULO = (
    "O IRRF é estimado (0,005% da venda, 1% do ganho em day trade): o extrato da B3 "
    "não traz as notas de corretagem.",
    "O fisco só reconhece day trade na mesma corretora; o extrato consolida as "
    "corretoras, então compra numa e venda noutra no mesmo dia aparece como day trade.",
    "O app não lê DARFs pagos: 'em aberto' quer dizer 'calculado e ainda não vencido'.",
    "Aluguel de ações, opções, termo, futuros e ativos no exterior ficam de fora.",
    "Incorporação e transferência de outra corretora continuam sem custo conhecido.",
)
TITULO_REGRAS = "Como o cálculo é feito"
# Uma regra por linha: o markdown do Streamlit e a lista da web leem igual.
REGRAS_CALCULO = "\n".join((
    "**Regras** (Lei 11.033/2004 e IN RFB 1.585/2015):",
    "- Operações comuns em ações, units, ETF e BDR: **15%** sobre o ganho líquido do mês.",
    "- Day trade: **20%**. FII, comum ou day trade: **20%**.",
    "- Ganho em **ações** é isento no mês em que o total vendido de ações fica em até "
    "R$ 20 mil. ETF, BDR, FII, day trade e direito de subscrição não têm isenção. No mês "
    "isento, as ações se compensam entre si primeiro, e só o prejuízo líquido passa adiante.",
    "- O prejuízo só compensa dentro da mesma cesta (comum, day trade, FII), sem prazo.",
    "- Direito de subscrição recebido da empresa (GMAT1, HGLG12) tem custo zero: a venda é "
    "ganho integral, sem isenção.",
    f"- DARF código **{CODIGO_DARF}**, até o último dia útil do mês seguinte. Abaixo de "
    "R$ 10 o valor acumula para o próximo DARF.",
    "- Custo: preço médio ponderado, com a corretagem da compra no custo e a da venda "
    "descontada da receita. Desdobro, grupamento, bonificação e subscrição da Movimentação "
    "entram pelas mesmas regras do preço médio da carteira.",
    "- IR fonte: cada ficha tem o seu saldo, zerado em janeiro. O de day-trade abate "
    "primeiro, depois o da Lei 11.033; o de FII só abate imposto de FII. A sobra da Lei "
    "11.033 em dezembro vai para Imposto Pago/Retido (03).",
    "- Bens e Direitos: custo médio em 31/12; ativo vendido no ano continua com a situação "
    "final zerada. Tesouro, CDB e FIP saem do valor investido da posição da corretora em "
    "dezembro.",
))


# ─────────────────────────────────────────────────────────────────────────────
# Rótulos e números
# ─────────────────────────────────────────────────────────────────────────────

def rotulo_mes(mes: str) -> str:
    return f"{MESES[int(mes[5:7])]}/{mes[:4]}"


def rotulo_ano(ano) -> str:
    if ano == VISAO_GERAL:
        return "Visão geral · todos os anos"
    return f"{ano} · declaração {ano + 1}"


def do_ano(meses: list[dict], ano: int) -> list[dict]:
    return [m for m in meses if m["mes"].startswith(f"{ano:04d}")]


def _f(v: Decimal) -> float:
    return float(v or 0)


def num(v) -> str:
    """Valor como o programa mostra e aceita colar: 1.234,56. ``None`` é o
    que o app não sabe: "—", nunca 0,00."""
    if v is None:
        return "—"
    return f"{_f(v):_.2f}".replace(".", ",").replace("_", ".")


def situacao(m: dict) -> str:
    if m["em_curso"]:
        return "Mês em curso"
    if m["incompleto"]:
        return "Incompleto: venda sem custo"
    if m["darf"] > 0:
        return f"DARF até {m['vencimento'].strftime('%d/%m/%Y')}"
    if m["acumulado_proximo"] > 0:
        return "Abaixo de R$ 10: acumula"
    return "Nada a pagar"


def linhas_mensais(meses: list[dict]) -> list[dict[str, Any]]:
    """Apuração mês a mês, do mais recente ao mais antigo (colunas de ``COLUNAS_MENSAL``)."""
    linhas = []
    for m in reversed(meses):
        c = m["cestas"]
        linhas.append({
            "Mês": rotulo_mes(m["mes"]),
            "Vendas de ações": _f(m["vendas_acoes"]),
            "Isenção": "Sim" if m["isento_acoes"] else "Não",
            "Ganho isento": _f(c["comum"]["ganho_isento"]),
            "Comum": _f(c["comum"]["resultado"]),
            "Day trade": _f(c["day_trade"]["resultado"]),
            "FII": _f(c["fii"]["resultado"]),
            "Prejuízo usado": _f(sum((c[k]["prejuizo_compensado"] for k in CESTAS), Decimal(0))),
            "Imposto": _f(m["imposto"]),
            "IRRF est.": _f(m["irrf_deduzido"]),
            "DARF": _f(m["darf"]),
            "Situação": situacao(m),
        })
    return linhas


def linhas_anuais(anos: list[dict]) -> list[dict[str, Any]]:
    """Resumo por ano, do mais recente ao mais antigo (colunas de ``COLUNAS_ANUAL``)."""
    return [{
        "Ano": str(a["ano"]),
        "Ganho isento (ações até R$ 20 mil)": _f(a["ganho_isento"]),
        "DARFs do ano": _f(a["darf"]),
        "Prejuízo comum em 31/12": _f(a["prejuizo_fim"]["comum"]),
        "Prejuízo day trade em 31/12": _f(a["prejuizo_fim"]["day_trade"]),
        "Prejuízo FII em 31/12": _f(a["prejuizo_fim"]["fii"]),
        "IRRF a declarar (est.)": _f(a["irrf_a_declarar"]),
        "Meses incompletos": len(a["meses_incompletos"]),
    } for a in reversed(anos)]


# ─────────────────────────────────────────────────────────────────────────────
# Fichas da declaração
# ─────────────────────────────────────────────────────────────────────────────

def rotulo_linha(chave: str, rotulo: str, digitar: set[str]) -> str:
    if chave in digitar:
        return DIGITA + rotulo
    if chave in DIGITAR_EM_JANEIRO:
        return f"{rotulo} ({DIGITA.strip()} só em JAN)"
    return rotulo


def celula(m: dict, chave: str, v) -> str:
    if chave == "aliquota":
        return f"{_f(v) * 100:.0f}%"
    if chave == "imposto_pago" and v is None:
        # O app não sabe o que foi recolhido; mostra o DARF que o mês gera
        return f"confirmar: DARF {num(m['darf_calculado'])}" if m["darf_calculado"] else "—"
    return num(v)


def grade(meses: list[dict], linhas: tuple, valores: Callable[[dict], dict],
          digitar: set[str]) -> dict[str, list]:
    """Linhas da ficha x 12 meses, como o programa as lista:
    ``{"colunas": ["Linha da ficha", "JAN", ...], "linhas": [{coluna: texto}]}``."""
    rotulos = [m["rotulo"] for m in meses]
    dados: dict[str, list[str]] = {}
    for chave, rotulo in linhas:
        dados[rotulo_linha(chave, rotulo, digitar)] = [
            celula(m, chave, valores(m)[chave]) for m in meses]
    return {
        "colunas": [COLUNA_LINHA_FICHA, *rotulos],
        "linhas": [{COLUNA_LINHA_FICHA: r, **dict(zip(rotulos, vs))} for r, vs in dados.items()],
    }


def fichas_rv(rv: list[dict]) -> dict[str, dict[str, list]]:
    return {
        "comum": grade(rv, LINHAS_RV, lambda m: m["comum"], DIGITAR),
        "day_trade": grade(rv, LINHAS_RV, lambda m: m["day_trade"], DIGITAR),
        "consolidacao": grade(rv, LINHAS_RV_CONSOLIDACAO, lambda m: m["consolidacao"], DIGITAR),
    }


def ha_valor(meses: list[dict], valores: Callable[[dict], dict]) -> bool:
    return any(v is not None and v != 0
               for m in meses for k, v in valores(m).items() if k != "aliquota")


def codigo(item: dict) -> str:
    return (item["codigo"] or "?") + ("*" if item.get("conferir") else "")


COLUNAS_FONTES = ["Beneficiário", "CNPJ da fonte pagadora", "Nome da fonte pagadora",
                  "Ativos", "Valor"]


def fontes_pagadoras(item: dict) -> list[dict[str, str]]:
    return [{
        "Beneficiário": "Titular",
        "CNPJ da fonte pagadora": x["cnpj"] or "— (consta no informe)",
        "Nome da fonte pagadora": x["nome"] or "",
        "Ativos": ", ".join(x["tickers"]),
        "Valor": num(x["valor"]),
    } for x in item["linhas"]]


def observacao_bem(b: dict) -> str:
    obs = []
    if b["sem_custo"]:
        obs.append("custo incompleto: venda de cota anterior ao extrato")
    elif b["situacao_atual"] is None or b["situacao_anterior"] is None:
        obs.append("custo não informado pela corretora: copie do informe")
    elif b["situacao_atual"] == 0:
        obs.append("vendido no ano: situação final zerada")
    if b["codigo"] is None:
        obs.append("código do fundo pelo informe do administrador")
    if b.get("amortizacao"):
        obs.append(f"amortização de R$ {num(b['amortizacao'])} recebida: confira o custo")
    return "; ".join(obs)


def colunas_bens(ano: int) -> list[str]:
    return ["Grupo", "Código", "Discriminação", "CNPJ", "Código de negociação",
            f"Situação em 31/12/{ano - 1}", f"Situação em 31/12/{ano}", "Observação"]


def linhas_bens(bens: list[dict], ano: int) -> list[dict[str, str]]:
    cols = colunas_bens(ano)
    return [dict(zip(cols, (
        b["grupo"], codigo(b), b["discriminacao"], b["cnpj"] or "—",
        b["codigo_negociacao"] or "", num(b["situacao_anterior"]),
        num(b["situacao_atual"]), observacao_bem(b),
    ))) for b in bens]


def conferencias(d: dict) -> list[str]:
    """O que precisa de olho humano antes de transmitir, em frases."""
    tipos = {b["ticker"]: b["tipo"] for b in d["bens"]}

    def un(t: str) -> str:
        # Ação, unit e BDR em "ações"; fundo em "cotas"
        return "ações" if tipos.get(t, "acao") in ("acao", "bdr", "direito") else "cotas"

    out = []
    for p in d["proventos_a_classificar"]["linhas"]:
        if p.get("tipo") == "lending_reimbursement":
            out.append(
                f"**{', '.join(p['tickers'])}** — R$ {num(p['valor'])} de *reembolso de "
                "aluguel de ações (BTC)*: o que o tomador pagou no lugar do provento. "
                "Não é o dividendo nem o JCP; a ficha sai do informe de rendimentos da "
                "corretora, por isso não entrou em nenhuma.")
            continue
        out.append(
            f"**{', '.join(p['tickers'])}** — R$ {num(p['valor'])} lançados no extrato da B3 como "
            "*Rendimento*. O informe de rendimentos da empresa diz se é dividendo "
            "(Isentos 09) ou JCP (Exclusiva 10); por isso não entrou em nenhuma ficha.")
    for c in d["custodia_maior"]:
        if c["troca_de_codigo"]:
            novo, antigo = c["ticker"], c["troca_de_codigo"]
            out.append(
                f"**{antigo} → {novo}**: a corretora tem {_fmt_qtd(c['custodia'])} {un(novo)} de "
                f"{novo} em 31/12; a apuração tem {_fmt_qtd(c['apurado'])} de {novo} e as "
                f"outras {_fmt_qtd(c['custodia'] - c['apurado'])} ainda como {antigo}. Troca "
                "de código sem o evento na Movimentação: declare tudo num item só, com o "
                "código novo e a soma dos dois custos.")
        else:
            out.append(
                f"**{c['ticker']}**: a corretora tem {_fmt_qtd(c['custodia'])} "
                f"{un(c['ticker'])} em 31/12 e a apuração, {_fmt_qtd(c['apurado'])}. A diferença "
                "foi comprada antes do extrato da B3 e está sem custo em Bens e Direitos.")
    for c in d["custodia_menor"]:
        out.append(
            f"**{c['ticker']}**: a apuração tem {_fmt_qtd(c['apurado'])} {un(c['ticker'])} em "
            "31/12 e a posição da corretora não mostra nenhuma. Confira se houve venda ou "
            "transferência fora do extrato antes de declarar o saldo.")
    for b in d["bens"]:
        em_carteira = b["situacao_atual"] is None or b["situacao_atual"] > 0 or b["qtd_atual"] > 0
        if not b["cnpj"] and em_carteira:
            out.append(f"**{b['ticker']}**: sem CNPJ "
                       + ("no cadastro da CVM" if b["negociado_em_bolsa"]
                          else "na posição da corretora")
                       + "; copie do informe de rendimentos.")
        if b["situacao_atual"] is None or b["situacao_anterior"] is None:
            out.append(f"**{b['ticker']}**: a posição da corretora não traz o valor investido; "
                       "o custo de aquisição está no informe de rendimentos.")
        if b["codigo"] is None:
            out.append(f"**{b['ticker']}**: fundo sem tipo no nome. O código do grupo 07 "
                       "depende do tipo e da tributação; está no informe do administrador.")
        if b.get("amortizacao"):
            fonte = ("a apuração não a desconta" if b["negociado_em_bolsa"]
                     else "a corretora pode ou não já tê-la descontado")
            out.append(f"**{b['ticker']}**: R$ {num(b['amortizacao'])} de amortização recebida "
                       f"até 31/12/{d['ano']}. Amortização devolve capital e reduz o custo, e "
                       f"{fonte}: confira a situação com o informe do administrador.")
    darfs = [(m, f) for f, meses in (("Renda Variável", d["renda_variavel"]),
                                     ("FII", d["fii"]))
             for m in meses if m["darf_calculado"]]
    if darfs:
        out.append("DARF calculado em "
                   + ", ".join(f"{m['rotulo']} ({f}, R$ {num(m['darf_calculado'])})"
                               for m, f in darfs)
                   + ". O app não sabe se foi pago: em *Imposto pago* digite o valor de cada "
                   "DARF efetivamente recolhido, pelo comprovante.")
    if d["pago_retido"]["valor"] or any(
            m["consolidacao"]["irrf_lei_mes"] or m["consolidacao"]["irrf_dt_mes"]
            for m in d["renda_variavel"]) or any(m["linhas"]["retido_mes"] for m in d["fii"]):
        out.append("IR fonte **estimado** (0,005% das vendas, 1% do ganho no day-trade), na "
                   "ficha mensal e em Imposto Pago/Retido. O retido de verdade está nas notas "
                   "de corretagem e no informe da corretora: digite o deles.")
    if d["meses_incompletos"]:
        out.append("Meses com venda sem custo de aquisição: "
                   + ", ".join(rotulo_mes(m) for m in d["meses_incompletos"])
                   + ". O resultado desses meses está subestimado. Informe a posição que "
                   "você tinha antes do extrato em Evolução Patrimonial › **Posição "
                   "anterior ao extrato da B3**.")
    return out


# Blocos de uma subaba da declaração, na ordem de desenho:
#   {"tipo": "legenda" | "texto" | "subtitulo", "texto": str}
#   {"tipo": "tabela", "colunas": [...], "linhas": [{coluna: valor}], "larga": coluna | None}
#   {"tipo": "lista", "itens": [str]}

def _leg(texto: str) -> dict:
    return {"tipo": "legenda", "texto": texto}


def _txt(texto: str) -> dict:
    return {"tipo": "texto", "texto": texto}


def _sub(texto: str) -> dict:
    return {"tipo": "subtitulo", "texto": texto}


def _tab(g: dict, larga: str | None = None) -> dict:
    return {"tipo": "tabela", "colunas": g["colunas"], "linhas": g["linhas"], "larga": larga}


def _rendimento(item: dict, vazio: str) -> list[dict]:
    blocos = [_txt(f"**{codigo(item)} — {item['descricao']}** · total **R$ {num(item['total'])}**")]
    if item["linhas"]:
        blocos.append(_tab({"colunas": COLUNAS_FONTES, "linhas": fontes_pagadoras(item)}))
    else:
        blocos.append(_leg(vazio))
    return blocos


def declaracao(d: dict, ano: int, falhas: list[str] | tuple = ()) -> dict[str, Any]:
    """A declaração do ano-calendário ``ano`` (``d`` = ``montar(...)``), subaba a subaba.

    ``lacunas_antes`` sai antes das subabas; ``rodape`` e ``lacunas_depois``, depois.
    """
    conferir = conferencias(d)
    rv, fii = d["renda_variavel"], d["fii"]

    tabs = fichas_rv(rv)
    b_rv = [
        _leg("Ficha **Renda Variável › Operações Comuns / Day-Trade**, mês a mês. "
             "No programa, abra cada mês e copie a coluna dele."),
        _sub("Operações comuns"), _tab(tabs["comum"], COLUNA_LINHA_FICHA),
        _sub("Day-trade"),
        (_tab(tabs["day_trade"], COLUNA_LINHA_FICHA) if ha_valor(rv, lambda m: m["day_trade"])
         else _leg(f"Nenhuma operação de day-trade em {ano}: os campos ficam zerados.")),
        _sub("Consolidação do mês"), _tab(tabs["consolidacao"], COLUNA_LINHA_FICHA),
        _leg("IR fonte estimado pelas vendas: confira nas notas de corretagem. "
             "*Imposto pago* é o que foi recolhido; o app só sabe o DARF que o mês gera."),
    ]
    isento = d["isentos"]["acoes_ate_20mil"]["valor"]
    if isento:
        b_rv.append(_leg(f"Ganho isento das vendas de ações até R$ 20 mil no mês: R$ {num(isento)}. "
                         "Não entra nesta ficha: vai em Rendimentos Isentos, código 20."))
    oi = d["outras_informacoes"]
    b_rv += [
        _txt("**Outras informações** (o programa soma sozinho)"),
        _tab({"colunas": ["Linha", "Valor"], "linhas": [
            {"Linha": "Total do imposto devido", "Valor": num(oi["imposto_devido"])},
            {"Linha": "Total do imposto pago",
             "Valor": (f"confirmar: DARFs de {num(oi['darf_calculado'])}"
                       if oi["darf_calculado"] else "—")},
            {"Linha": "Imposto retido na fonte (Lei nº 11.033/2004)",
             "Valor": num(oi["irrf_lei_11033"])},
        ]}),
    ]

    b_fii = [_leg("Ficha **Renda Variável › Fundos de Investimento Imobiliário ou nas Cadeias "
                  "Produtivas Agroindustriais**, mês a mês.")]
    if ha_valor(fii, lambda m: m["linhas"]):
        b_fii.append(_tab(grade(fii, LINHAS_FII, lambda m: m["linhas"], DIGITAR_FII),
                          COLUNA_LINHA_FICHA))
    else:
        b_fii.append(_leg(f"Nenhuma venda de FII ou Fiagro em {ano} e nenhum prejuízo a carregar."))

    ac = d["isentos"]["acoes_ate_20mil"]
    b_isentos = [
        _leg("Ficha **Rendimentos Isentos e Não Tributáveis**. Uma linha por fonte pagadora."),
        _txt(f"**{codigo(ac)} — {ac['descricao']}** · valor **R$ {num(ac['valor'])}**"),
        *_rendimento(d["isentos"]["dividendos"], f"Nenhum dividendo recebido em {ano}."),
        *_rendimento(d["isentos"]["fii"], f"Nenhum rendimento de FII ou Fiagro em {ano}."),
    ]
    if d["isentos"]["fip_ie"]["linhas"]:
        b_isentos += _rendimento(d["isentos"]["fip_ie"], "")

    b_exclusiva = [
        _leg("Ficha **Rendimentos Sujeitos à Tributação Exclusiva/Definitiva**."),
        *_rendimento(d["exclusiva"]["jcp"], f"Nenhum juro sobre capital próprio recebido em {ano}."),
        _leg("JCP vai pelo valor líquido (já descontados os 15% retidos). Os rendimentos "
             "de Tesouro Direto e CDB resgatados (código 06) vêm do informe de "
             "rendimentos da corretora."),
    ]

    pr = d["pago_retido"]
    b_pago = [
        _leg("Ficha **Imposto Pago/Retido**."),
        _txt(f"**{codigo(pr)} — {pr['descricao']}** · valor **estimado** **R$ {num(pr['valor'])}**"),
        _leg("É o IR fonte que sobrou em dezembro sem abater imposto de renda variável "
             "nem de FII, estimado em 0,005% das vendas. O retido de verdade está nas "
             "notas de corretagem e no informe da corretora: digite o deles."),
    ]
    if d["irrf_day_trade_restituir"]:
        b_pago.append(_txt(f"IR fonte de day-trade que sobrou no ano: "
                           f"**R$ {num(d['irrf_day_trade_restituir'])}**. Não vai nesta ficha: "
                           "recupera-se por pedido de restituição (PER/DCOMP)."))

    b_bens = [_leg("Ficha **Bens e Direitos**, a custo de aquisição (nunca a valor de mercado). "
                   "Em ações e fundos marque *negociados em bolsa* e informe o código de "
                   "negociação.")]
    if d["bens"]:
        b_bens.append(_tab({"colunas": colunas_bens(ano), "linhas": linhas_bens(d["bens"], ano)},
                           "Discriminação"))
    else:
        b_bens.append(_leg(f"Nenhum bem em 31/12/{ano - 1} nem em 31/12/{ano}."))

    b_conferir = ([{"tipo": "lista", "itens": conferir}] if conferir else
                  [_leg("Nada a conferir: custódia, proventos, CNPJs, custos, DARFs e IR fonte "
                        "fecham com a apuração.")])

    lacunas_antes: list[dict] = []
    aviso_falha = None
    if falhas:
        lacunas_antes.append({"tipo": "aviso", "codigo": "tela.ir.fonte_da_declaracao",
                              "texto": "IRPF: fonte não carregou: " + ", ".join(falhas),
                              "entidade": None})
        aviso_falha = ("Parte dos dados não carregou (" + ", ".join(falhas)
                       + "); as fichas que dependem dela estão incompletas.")

    rodape: list[str] = []
    lacunas_depois: list[dict] = []
    if any(i.get("conferir") for i in [*d["isentos"].values(), d["pago_retido"], *d["bens"]]):
        rodape.append(LEGENDA_CODIGO_A_CONFERIR)
        lacunas_depois.append({"tipo": "detalhe", "codigo": "ir.codigos_a_conferir",
                               "texto": DETALHE_CODIGOS_A_CONFERIR, "entidade": None})
    lacunas_depois += [{"tipo": "detalhe", "codigo": "ir.limitacoes_declaracao",
                        "texto": t, "entidade": None} for t in LIMITACOES_DECLARACAO]

    return {
        "titulo": f"Declaração IRPF {ano + 1}",
        "subtitulo": (f"Ano-calendário {ano}. As fichas do programa da Receita, na ordem e com "
                      f"o nome de cada linha. {DIGITA.strip()} marca o que você digita; o resto "
                      "o programa calcula sozinho."),
        "aviso_falha": aviso_falha,
        "abas": [
            {"id": "renda_variavel", "rotulo": "Renda Variável", "blocos": b_rv},
            {"id": "fii", "rotulo": "FII / Fiagro", "blocos": b_fii},
            {"id": "isentos", "rotulo": "Rendimentos Isentos", "blocos": b_isentos},
            {"id": "exclusiva", "rotulo": "Tributação Exclusiva", "blocos": b_exclusiva},
            {"id": "pago_retido", "rotulo": "Imposto Pago/Retido", "blocos": b_pago},
            {"id": "bens", "rotulo": "Bens e Direitos", "blocos": b_bens},
            {"id": "conferir", "rotulo": f"Conferir antes de enviar ({len(conferir)})",
             "blocos": b_conferir},
        ],
        "rodape": rodape,
        "lacunas_antes": lacunas_antes,
        "lacunas_depois": lacunas_depois,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Topo, lacunas e apuração
# ─────────────────────────────────────────────────────────────────────────────

def opcoes_ano(ins: dict, hoje: date) -> tuple[list, int]:
    """Opções do seletor (anos com dado e a visão geral) e o índice sugerido:
    o ano passado, quando há dado dele; senão o primeiro."""
    res = ins["apuracao"]
    anos = anos_disponiveis(res, ins["proventos"], ins["posicoes"])
    padrao = anos.index(hoje.year - 1) if hoje.year - 1 in anos else 0
    return [*anos, VISAO_GERAL], padrao


def lacunas_apuracao(res: dict) -> list[dict]:
    """O que a apuração não sabe, em qualquer ano escolhido, na ordem de registro.
    ``tipo`` "aviso" é ``aviso_lacuna``; "detalhe" é ``detalhe_tecnico``."""
    out: list[dict] = []
    meses = res["meses"]
    if meses:
        n_incompletos = sum(1 for m in meses if m["incompleto"])
        prej_incerto = any(meses[-1]["cestas"][c]["prejuizo_incerto"] for c in CESTAS)
        if n_incompletos:
            sem = sorted({t for m in meses for c in CESTAS for t in m["cestas"][c]["sem_custo"]})
            out.append({"tipo": "detalhe", "codigo": "ir.venda_sem_custo_origem",
                        "texto": DETALHE_VENDA_SEM_CUSTO, "entidade": None})
            out += [{"tipo": "aviso", "codigo": "tela.ir.venda_sem_custo",
                     "texto": f"Venda de {t} sem custo de aquisição conhecido.", "entidade": t}
                    for t in sem]
        elif prej_incerto:
            out.append({"tipo": "aviso", "codigo": "tela.ir.prejuizo_incerto",
                        "texto": "O prejuízo acumulado herda uma venda sem custo de meses anteriores.",
                        "entidade": None})
    alertas = [a for a in res["alertas"] if a.get("type") != "fora_do_escopo"]
    out += [{"tipo": "aviso", "codigo": "tela.ir.evento_nao_aplicado",
             "texto": f"Evento da Movimentação não aplicado: {a.get('detail')}",
             "entidade": str(a.get("ticker") or "") or None}
            for a in alertas[:30]]
    return out


def _card(id_: str, titulo: str, valor: str, detalhe: str, positivo: bool | None,
          ajuda: str | None = None) -> dict:
    return {"id": id_, "titulo": titulo, "valor": valor, "detalhe": detalhe,
            "positivo": positivo, "ajuda": ajuda}


def cards_darf(res: dict, ano: int | None, hoje: date) -> list[dict]:
    """Os quatro números do topo. Sem ``ano`` (visão geral), a situação de
    hoje; com ``ano``, a daquele ano-calendário: até hoje no ano em curso, em
    31/12 nos anteriores. ``positivo``: True verde, False vermelho, None neutro."""
    ref = hoje.year if ano is None else ano
    corrente = ref == hoje.year
    meses = [m for m in res["meses"] if m["mes"] <= f"{ref:04d}-12"]
    pend = res["pendente"]
    if ano is not None and pend and not pend["mes"].startswith(f"{ano:04d}"):
        pend = None
    resumo = next((a for a in res["anos"] if a["ano"] == ref), None)
    ultimo = meses[-1] if meses else None
    prej = {c: ultimo["cestas"][c]["prejuizo_a_compensar"] if ultimo else Decimal(0)
            for c in CESTAS}
    prej_incerto = bool(ultimo) and any(ultimo["cestas"][c]["prejuizo_incerto"] for c in CESTAS)

    vence = (f"{rotulo_mes(pend['mes'])} · vence {pend['vencimento'].strftime('%d/%m/%Y')}"
             if pend else "")
    if corrente and pend:
        c1 = _card("darf", "DARF em aberto", fmt_moeda(_f(pend["darf"])), vence, False,
                   "Último mês fechado com imposto cujo vencimento ainda não passou. "
                   "Confira se já foi pago: o app não lê pagamentos.")
    elif corrente:
        c1 = _card("darf", "DARF em aberto", "Nenhum", "sem mês fechado com imposto a vencer", True)
    else:
        # Ano fechado fica no total do ano; o DARF de dezembro que ainda não
        # venceu (em janeiro) vai no subtítulo, sem trocar o card
        n_darf = sum(1 for m in do_ano(meses, ref) if m["darf"] > 0)
        c1 = _card("darf", f"DARFs de {ref}", fmt_moeda(_f(resumo["darf"]) if resumo else 0),
                   f"em aberto: {vence}" if pend
                   else f"{n_darf} mês(es) com imposto a recolher" if n_darf
                   else "nenhum mês com imposto a recolher",
                   False if pend else None,
                   "Soma dos DARFs que a apuração calcula para o ano. O app não lê "
                   "pagamentos: confira com os comprovantes.")
    if corrente:
        em_curso = ultimo if ultimo and ultimo["em_curso"] else None
        c2 = _card("mes", "Mês em curso",
                   fmt_moeda(_f(em_curso["imposto"])) if em_curso else "Sem vendas",
                   (f"vendas de ações {fmt_moeda(_f(em_curso['vendas_acoes']))} de "
                    f"{fmt_moeda(20000)} isentos") if em_curso else "nenhuma venda neste mês",
                   None, "Imposto parcial do mês corrente, antes da compensação do IRRF.")
    else:
        c2 = _card("irrf", "IR fonte a declarar",
                   fmt_moeda(_f(resumo["irrf_a_declarar"]) if resumo else 0),
                   "ficha Imposto Pago/Retido · estimado", None,
                   "IR fonte que sobrou em dezembro sem abater imposto, estimado em "
                   "0,005% das vendas. O retido de verdade está no informe da corretora.")
    total_prej = sum(prej.values(), Decimal(0))
    c3 = _card("prejuizo", "Prejuízo a compensar" if corrente else f"Prejuízo em 31/12/{ref}",
               fmt_moeda(_f(total_prej)),
               " · ".join(f"{ROTULO_CESTA[c]} {fmt_moeda(_f(v))}" for c, v in prej.items() if v)
               or "nenhum",
               None,
               "Só compensa dentro da mesma cesta. "
               + ("Valor incerto: há venda sem custo conhecido no histórico." if prej_incerto
                  else ""))
    c4 = _card("isento", f"Ganho isento em {ref}",
               fmt_moeda(_f(resumo["ganho_isento"])) if resumo else fmt_moeda(0),
               "vai na ficha de rendimentos isentos da declaração", True)
    return [c1, c2, c3, c4]


def apuracao(res: dict, ano: int | None) -> dict[str, Any]:
    """Sem ``ano``, a apuração inteira e o resumo por ano; com ``ano``, só os meses dele."""
    meses = res["meses"] if ano is None else do_ano(res["meses"], ano)
    return {
        "titulo": "Apuração mensal" if ano is None else f"Apuração mensal de {ano}",
        "subtitulo": "Do mês mais recente para o mais antigo.",
        "colunas": COLUNAS_MENSAL,
        "linhas": linhas_mensais(meses),
        "vazio": (None if meses
                  else f"Nenhuma venda em {ano}: não há imposto de renda variável a apurar."),
        "resumo": ({"titulo": "Resumo por ano", "colunas": COLUNAS_ANUAL,
                    "linhas": linhas_anuais(res["anos"])} if ano is None else None),
        "regras_titulo": TITULO_REGRAS,
        "regras": REGRAS_CALCULO,
        "lacunas": [{"tipo": "detalhe", "codigo": "ir.limitacoes_calculo", "texto": t,
                     "entidade": None} for t in LIMITACOES_CALCULO],
    }


def montar_tela(ins: dict, escolha, hoje: date) -> dict[str, Any]:
    """Tudo o que a tela desenha depois do seletor, para o ano ``escolha``
    (um ano ou ``VISAO_GERAL``). Pressupõe ``ins`` com dado (``tem_dado``)."""
    res = ins["apuracao"]
    meses = res["meses"]
    if escolha == VISAO_GERAL:
        if not meses:
            return {"info": None, "vazio": SEM_VENDAS_GERAL, "cards": [], "declaracao": None,
                    "apuracao": None}
        return {"info": None, "vazio": None, "cards": cards_darf(res, None, hoje),
                "declaracao": None, "apuracao": apuracao(res, None)}
    ano = int(escolha)
    d = montar(res, ano, ins["proventos"], ins["posicoes"], ins["emissores"],
               ins["mercado"], ins["etfs"], ins["nomes_fii"])
    return {
        "info": (f"{ano} ainda não terminou: a tela mostra o ano até hoje."
                 if ano == hoje.year else None),
        "vazio": None,
        "cards": cards_darf(res, ano, hoje) if meses else [],
        "declaracao": declaracao(d, ano, ins["falhas"]),
        "apuracao": apuracao(res, ano),
    }


def tem_dado(ins: dict) -> bool:
    return bool(ins["apuracao"]["meses"] or ins["proventos"] or ins["posicoes"])


def cortes_31_12(ins: dict, hoje: date) -> tuple[str, ...]:
    """A foto de 31/12 de cada ano, do anterior ao primeiro dado até hoje."""
    datas = ([str(t["transaction_date"]) for t in ins["transacoes"]]
             + [str(p["data"]) for p in ins["proventos"] + ins["posicoes"]])
    primeiro = int(min(datas)[:4]) if datas else hoje.year
    return tuple(f"{a:04d}-12-31" for a in range(primeiro - 1, hoje.year + 1))


def carregar(engine, user_id: str, hoje: date) -> dict:
    """Insumos da declaração + a apuração com a foto de 31/12 de cada ano.

    Ponto único de carga: a view do Streamlit e a API web passam por aqui.
    """
    ins = carregar_insumos(engine, user_id)
    ins["apuracao"] = apurar(ins["transacoes"], ins["eventos"], hoje=hoje,
                             cortes=cortes_31_12(ins, hoje))
    return ins
