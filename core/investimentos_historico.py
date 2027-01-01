"""Investimentos > Histórico, sem Streamlit.

Saiu de views/investimentos.py (etapa 4d da migração web) sem mudar de conta:
o recorte da evolução, os cartões de crescimento, as três parcelas de ganho,
os avisos, a série de proventos, a comparação por ativo e a posição anterior
ao extrato. A view desenha a partir daqui; a API web lê o mesmo conteúdo.

Os textos são puros: onde o Streamlit põe negrito ou itálico, a view acrescenta
o markdown.
"""
from __future__ import annotations

from datetime import date

from core.investimentos import (
    _base_ticker,
    _custo_confiavel,
    crescimento_patrimonio,
    crescimento_proventos,
)
from core.proventos import (
    SITUACOES_ATIVO,
    _como_data,
    filtrar_por_situacao,
    media_por_periodo,
    serie_por_ativo,
    tickers_em_carteira,
)
from core.utils import fmt_moeda

PERIODOS_EVOLUCAO = ("Anos", "12 M", "Tudo")

# Paleta para até 10 séries (cores distintas, contraste com fundo escuro)
PALETA = [
    "#4A9EFF", "#00C896", "#F6C90E", "#9B59B6", "#FC5C7D",
    "#FF6B35", "#48BB78", "#ED8936", "#38B2AC", "#E94560",
]

SEM_HISTORICO = "Sem dados históricos de transações para exibir."
SEM_PROVENTOS = "Sem histórico de proventos."
SEM_PROVENTOS_POR_ATIVO = "Sem proventos por ativo para comparar."
ESCOLHA_UM_ATIVO = "Escolha ao menos um ativo para comparar."

CODIGO_GANHO_METODOLOGIA = "investimentos.ganho_total.metodologia"
CODIGO_VENDAS_SEM_CUSTO = "tela.investimentos.vendas_sem_custo_pre_extrato"
CODIGO_SEM_CUSTO_EM_FOTOS = "tela.investimentos.valor_investido_sem_custo_em_fotos"
CODIGO_PROVENTOS_SEM_CARTEIRA = "tela.investimentos.proventos_sem_carteira_atual"

PROCEDENCIA_NEGOCIACOES = (
    "Sem extrato de posição da B3, o histórico é remontado no fim de cada mês "
    "pelos extratos de Negociação e Movimentação: quantidade e custo médio com "
    "desdobramentos, grupamentos, bonificações e trocas de código. Ações e FIIs "
    "valem o fechamento do último pregão do mês na fita oficial da B3 "
    "(COTAHIST, sem retroajuste); Tesouro Direto, o preço de resgate do "
    "Tesouro Transparente no último dia do mês. O ponto de hoje é a carteira "
    "atual. Dinheiro de venda ainda não reinvestido sai da curva."
)
PROCEDENCIA_RELATORIOS = (
    "O histórico vem dos relatórios consolidados da Área do Investidor da B3, "
    "ações emprestadas incluídas, como na Evolução Patrimonial da B3. "
    "Cada ponto soma também o exterior (Nomad), que a B3 não mostra: quantidade "
    "pelas notas de corretagem até a data, preço e dólar do fechamento da data."
)
LEGENDA_CRESCIMENTO = (
    "Crescimento anual é a taxa por ano (juros compostos) que leva o valor de "
    "mercado da primeira foto ao de hoje. Inclui os aportes, então não é "
    "rentabilidade: mede quanto o patrimônio cresceu, não quanto o dinheiro "
    "rendeu. Proventos usam a mesma taxa, entre o primeiro e o último ano "
    "civil completo. Ficam de fora o ano corrente e o primeiro ano, se ele "
    "não começou em janeiro. Os aportes também puxam essa taxa."
)
LEGENDA_PARCELAS = (
    "Três parcelas, sem soma: o não realizado é da carteira de hoje, o realizado "
    "vem das vendas já feitas (só renda variável) e os proventos são "
    "pagamentos em dinheiro."
)
METODOLOGIA_GANHO = (
    "O realizado vem do extrato de negociação da B3. Somar as parcelas misturava "
    "populações e contradizia a TIR. Renda fixa, fundos e FIP rendem dentro do valor "
    "de mercado e, quando a foto da corretora não traz custo real, aparecem como "
    "'sem marcação' em vez de 0,0%."
)

TITULO_POSICAO_ANTERIOR = "🗂️ Posição anterior ao extrato da B3"
EXPLICACAO_POSICAO_ANTERIOR = (
    "Informe a quantidade e o custo total que você tinha de cada ativo "
    "antes de nov/2019. É a linha dele em Bens e Direitos da declaração "
    "de IR de 2019 (situação em 31/12/2018). O app usa esse valor como "
    "ponto de partida do preço médio. O lucro dessas vendas entra no Ganho "
    "total e na conta do IR. A carteira atual não muda."
)
NOTA_PENDENTES = (
    "A quantidade vendida está nas unidades da data da venda: se houve "
    "desdobramento ou grupamento depois de 2018, declare a quantidade "
    "de 2018 — o app aplica os eventos da Movimentação por cima."
)


# ══════════════════════════════════════════════════════════════════════════════
# Formatos
# ══════════════════════════════════════════════════════════════════════════════

def fmt_pct_aa(v) -> str:
    if v is None:
        return "—"
    return f"{v * 100:+.2f}".replace(".", ",") + "% a.a."


def fmt_cobertura(c) -> str:
    return "—" if c is None else f"{c:.0f}%"


def fmt_brl(v: float, casas: int = 2) -> str:
    return f"R$ {v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ══════════════════════════════════════════════════════════════════════════════
# Evolução patrimonial
# ══════════════════════════════════════════════════════════════════════════════

def meses_por_ativo(snapshots: list, campo: str) -> str:
    """``"TPRE2029 (jun/23 a ago/26, 39 meses); LCI (jun/26 a set/26, 4 meses)"``."""
    por_ativo: dict[str, list[str]] = {}
    for s in snapshots:
        for tk in s.get(campo) or []:
            por_ativo.setdefault(tk, []).append(s["label"])
    partes = []
    for tk in sorted(por_ativo):
        meses = por_ativo[tk]
        faixa = meses[0] if len(meses) == 1 else f"{meses[0]} a {meses[-1]}"
        partes.append(f"{tk} ({faixa}, {len(meses)} {'mês' if len(meses) == 1 else 'meses'})")
    return "; ".join(partes)


def recorte_evolucao(snapshots: list, periodo: str) -> list:
    """Pontos do gráfico conforme o período, no formato da Área do Investidor.

    "Anos": uma foto por ano -- a última de cada ano, com o ano como rótulo
    (o ano corrente fica com a foto de hoje). É o que a B3 mostra, e evita
    misturar fotos anuais e mensais no mesmo eixo, onde um ano ocupava o
    espaço de um mês. "12 M": as fotos dos 12 meses até a mais recente.
    "Tudo": todas as fotos, como antes.
    """
    com_mes = [s for s in snapshots if s.get("mes_str")]
    if periodo == "Tudo" or len(com_mes) != len(snapshots):
        return list(snapshots)
    if periodo == "12 M":
        ano, mes = map(int, com_mes[-1]["mes_str"].split("-"))
        corte = f"{ano - 1:04d}-{mes:02d}"
        return [s for s in com_mes if s["mes_str"] > corte]
    por_ano: dict[str, dict] = {}
    for s in com_mes:
        por_ano[s["mes_str"][:4]] = s
    return [{**s, "label": ano} for ano, s in sorted(por_ano.items())]


def cartoes_evolucao(evolucao: dict, proventos: dict | None) -> list[dict]:
    """Os três cartões do topo: valor de mercado e os dois crescimentos anuais."""
    snapshots = evolucao.get("snapshots", [])
    proventos = proventos or {}

    cp = crescimento_patrimonio(snapshots)
    pagamentos = [d for e in proventos.get("eventos") or []
                  if (d := _como_data(e.get("payment_date"))) is not None]
    cd = crescimento_proventos(proventos.get("historico_anual") or [],
                               min(pagamentos) if pagamentos else None)

    def _tom(c):
        return ("positivo" if c["taxa"] >= 0 else "negativo") if c else "neutro"

    return [
        {"id": "mercado", "titulo": "Valor de Mercado Atual",
         "valor": evolucao["total_mercado"], "formato": "moeda",
         "detalhe": "Carteira consolidada atual", "tom": "positivo"},
        {"id": "crescimento_patrimonio", "titulo": "Crescimento anual do patrimônio",
         "valor": cp["taxa"] if cp else None, "formato": "pct_aa",
         "detalhe": (f"Média de {cp['de']} a {cp['ate']}, aportes incluídos" if cp
                     else "Menos de 12 meses de histórico"),
         "tom": _tom(cp)},
        {"id": "crescimento_proventos", "titulo": "Crescimento anual dos proventos",
         "valor": cd["taxa"] if cd else None, "formato": "pct_aa",
         "detalhe": (f"Média de {cd['de']} ({fmt_moeda(cd['valor_de'])}) a "
                     f"{cd['ate']} ({fmt_moeda(cd['valor_ate'])})" if cd
                     else "Menos de dois anos completos de proventos"),
         "tom": _tom(cd)},
    ]


def parcelas_ganho(g: dict | None) -> dict | None:
    """Ganho em três parcelas, cada uma com a cobertura (INV-A2).

    Não há total: as parcelas vêm de populações diferentes (carteira de hoje,
    vendas do extrato da B3, proventos pagos) e somá-las contradizia a TIR.
    """
    if not g:
        return None
    nr, rz, pv = g["nao_realizado"], g["realizado"], g["proventos"]

    if rz["valor"] is None:
        realizado = {"id": "realizado", "titulo": "Ganho realizado em vendas",
                     "valor": None, "detalhe": str(rz["nota"]), "tom": "neutro"}
    else:
        sem_custo = rz.get("valor_sem_custo") or 0.0
        realizado = {
            "id": "realizado", "titulo": "Ganho realizado em vendas",
            "valor": rz["valor"],
            "detalhe": (f"Cobertura {fmt_cobertura(rz['cobertura_pct'])} do valor vendido"
                        + (f" · {fmt_moeda(sem_custo)} vendidos sem custo no extrato"
                           if sem_custo else "")),
            "tom": "positivo" if rz["valor"] >= 0 else "negativo",
        }

    devol = pv.get("devolucao_capital")
    return {
        "parcelas": [
            {"id": "nao_realizado", "titulo": "Ganho não realizado",
             "valor": nr["valor"],
             "detalhe": (f"Cobertura {fmt_cobertura(nr['cobertura_pct'])} do valor, "
                         "com custo confiável"),
             "tom": "positivo" if nr["valor"] >= 0 else "negativo"},
            realizado,
            {"id": "proventos", "titulo": "Proventos recebidos",
             "valor": pv["valor"],
             "detalhe": (f"Classes com provento: {fmt_cobertura(pv['cobertura_pct'])} "
                         "do patrimônio"
                         + (f" · {fmt_moeda(devol)} de amortização à parte "
                            "(devolução de capital)" if devol else "")),
             "tom": "info"},
        ],
        "legenda": LEGENDA_PARCELAS,
        "metodologia": {"texto": METODOLOGIA_GANHO, "codigo": CODIGO_GANHO_METODOLOGIA},
    }


def procedencia(evolucao: dict) -> dict:
    if evolucao.get("procedencia") == "negociacoes":
        return {"texto": PROCEDENCIA_NEGOCIACOES,
                "codigo": "investimentos.historico.procedencia_negociacoes"}
    return {"texto": PROCEDENCIA_RELATORIOS,
            "codigo": "investimentos.historico.procedencia"}


def aviso_vendas_sem_custo(realizado: dict | None) -> dict | None:
    """Aviso das vendas de ativos comprados antes do primeiro extrato da B3."""
    pendentes = (realizado or {}).get("sem_custo_por_ticker") or {}
    if not pendentes:
        return None
    total = sum(d["valor"] for d in pendentes.values())
    return {
        "codigo": CODIGO_VENDAS_SEM_CUSTO,
        "texto": ("Vendas de ativos comprados antes do primeiro extrato da B3 (nov/2019) "
                  "ficaram fora do lucro de vendas: sem o custo de compra, o ganho delas "
                  "não é conhecido."),
        "legenda": (f"{fmt_moeda(total)} em vendas sem custo de compra conhecido ficaram "
                    "fora do lucro de vendas. Informe abaixo."),
    }


def avisos_historico(evolucao: dict, realizado: dict | None,
                     tem_usuario: bool) -> list[dict]:
    """Avisos da Evolução Patrimonial, na ordem em que o Streamlit os mostra."""
    snapshots = evolucao.get("snapshots", [])
    avisos: list[dict] = []

    if evolucao.get("exterior_historico_ok") is False:
        avisos.append({
            "codigo": "tela.investimentos.exterior_historico_nao_recomposto",
            "texto": ("Não foi possível recompor o exterior (Nomad) nos meses passados; "
                      "só o ponto de hoje o inclui."),
            "legenda": "O exterior só está incluído no ponto de hoje.",
        })
    ext_sem_preco = [f"{s['label']} ({', '.join(s['exterior_sem_preco'])})"
                     for s in snapshots if s.get("exterior_sem_preco")]
    if ext_sem_preco:
        avisos.append({
            "codigo": "tela.investimentos.exterior_sem_cotacao_na_data",
            "texto": "Exterior sem cotação na data, fora da soma: " + "; ".join(ext_sem_preco) + ".",
            "legenda": "Em algumas datas o exterior ficou fora da soma.",
        })

    if evolucao.get("procedencia") == "negociacoes":
        if evolucao.get("tesouro_historico_ok") is False:
            avisos.append({
                "codigo": "tela.investimentos.tesouro_historico_nao_recomposto",
                "texto": ("Não foi possível remontar o Tesouro Direto nos meses passados; "
                          "só o ponto de hoje o inclui."),
                "legenda": "O Tesouro Direto só está incluído no ponto de hoje.",
            })
        custo: list[dict] = []
        sem_preco = meses_por_ativo(snapshots, "sem_preco")
        if sem_preco:
            custo.append({
                "codigo": "tela.investimentos.historico_sem_fechamento_b3",
                "texto": "Sem fechamento da B3 no mês, avaliado pelo custo: " + sem_preco + ".",
                "legenda": None,
            })
        a_custo = meses_por_ativo(snapshots, "a_custo")
        if a_custo:
            custo.append({
                "codigo": "tela.investimentos.historico_avaliado_pelo_custo",
                "texto": ("Sem preço publicado no mês (renda fixa, ou Tesouro antes da série "
                          "do Tesouro Transparente), avaliado pelo custo: " + a_custo + "."),
                "legenda": None,
            })
        if custo:
            custo[-1]["legenda"] = "Alguns meses têm ativos avaliados pelo custo."
        avisos.extend(custo)

    if tem_usuario:
        vendas = aviso_vendas_sem_custo(realizado)
        if vendas:
            avisos.append(vendas)

    sem_custo = [s["label"] for s in snapshots if s.get("valor_investido") is None]
    if sem_custo:
        avisos.append({
            "codigo": CODIGO_SEM_CUSTO_EM_FOTOS,
            "texto": (f"Valor Investido sem linha em {len(sem_custo)} foto(s) "
                      f"({sem_custo[0]} a {sem_custo[-1]}): o relatório da corretora não "
                      "trouxe o custo de todas as posições, e uma soma parcial pareceria "
                      "custo menor que o real."),
            "legenda": None,
        })
    return avisos


# ══════════════════════════════════════════════════════════════════════════════
# Proventos
# ══════════════════════════════════════════════════════════════════════════════

def anual_de_mensal(hist_prov: list) -> list:
    """Compatibilidade: dicionário antigo em cache ainda sem ``historico_anual``."""
    agg: dict[int, float] = {}
    for h in hist_prov:
        agg[h["ano"]] = agg.get(h["ano"], 0.0) + h["total"]
    return [{"ano": a, "label": str(a), "total": round(agg[a], 2),
             "num_eventos": 0} for a in sorted(agg)]


def legenda_media(media: dict | None, unidade: str) -> str:
    """Explica a linha tracejada: sobre quantos períodos e o que ficou fora."""
    if not media:
        return ""
    plural = "meses" if unidade == "mês" else "anos"
    partes = [f"Linha tracejada: média de {fmt_brl(media['media'])}/{unidade} "
              f"em {media['n_periodos']} {plural} fechados"]
    if media["periodos_zerados"]:
        partes.append(f"{media['periodos_zerados']} sem provento contam como zero")
    if media["excluiu_corrente"]:
        partes.append(f"o {unidade} em curso fica fora")
    return " · ".join(partes) + "."


def resumo_proventos(serie: list, visao: str) -> dict | None:
    """Série do gráfico de proventos com a média e os textos de apoio."""
    if not serie:
        return None
    media = media_por_periodo(serie, visao)
    unidade = "mês" if visao == "Mensal" else "ano"
    if visao == "Mensal":
        resumo = (f"{len(serie)} meses (últimos 12 com dados) — "
                  "escolha Anual para o histórico completo")
    else:
        resumo = f"Histórico completo · {serie[0]['label']}–{serie[-1]['label']} ({len(serie)} anos)."
    return {
        "serie": [{"rotulo": h["label"], "total": h["total"]} for h in serie],
        "media": media["media"] if media else None,
        "rotulo_media": f"Média {fmt_brl(media['media'], 0)}/{unidade}" if media else None,
        "total": sum(h["total"] for h in serie),
        "resumo": resumo,
        "legenda_media": legenda_media(media, unidade),
    }


def _base(eventos: list) -> dict:
    return serie_por_ativo(eventos, "anual")


def texto_sem_ativos_na_situacao(situacao: str) -> str:
    return ("Nenhum ativo que pagou proventos "
            + ("está na carteira hoje." if situacao == "Na carteira"
               else "saiu da carteira."))


def base_por_ativo(eventos: list, carteira: dict | None) -> dict:
    """O que a comparação por ativo oferece: ranking histórico, cores, anos e opções."""
    base = _base(eventos)
    ordem = base["ordem"]
    indisponivel = not tickers_em_carteira(carteira)
    em_carteira = tickers_em_carteira(carteira)
    return {
        "vazio": None if ordem else SEM_PROVENTOS_POR_ATIVO,
        "ordem": ordem,
        "cores": {t: PALETA[i % len(PALETA)] for i, t in enumerate(ordem)},
        "anos": sorted({int(p) for p in base["periodos"]}, reverse=True),
        "situacoes": list(SITUACOES_ATIVO),
        "carteira_indisponivel": indisponivel,
        "opcoes": {s: ([] if indisponivel and s != "Todos"
                       else filtrar_por_situacao(ordem, em_carteira, s))
                   for s in SITUACOES_ATIVO},
    }


LEGENDA_RENTABILIDADE = (
    "Rentabilidade é a renda recebida "
    "dividida pelo que você investiu na posição de hoje; não inclui a variação do preço. "
    "O traço indica ativo fora da carteira, em outra moeda ou sem custo confiável.")


def _custo_por_ativo(carteira: dict | None) -> dict[str, float | None]:
    """Custo em reais da posição de hoje por ticker-base; ``None`` se não for confiável.

    Soma as posições do mesmo papel (duas corretoras, fracionário). Basta uma
    delas ter custo estimado ou ausente para o papel inteiro ficar sem custo:
    dividir a renda toda por parte do custo inflaria a rentabilidade. Posição em
    outra moeda também fica sem custo: ele está em reais, mas a renda é gravada
    sem conversão declarada, e dividir um pelo outro misturaria moedas.
    """
    custos: dict[str, float | None] = {}
    for p in (carteira or {}).get("posicoes") or []:
        if not p.get("ticker") or float(p.get("quantidade") or 0) <= 0:
            continue
        t = _base_ticker(str(p["ticker"]))
        custo = float(p.get("total_investido") or 0)
        confiavel = (custo > 0 and _custo_confiavel(p)
                     and str(p.get("moeda") or "BRL").upper() == "BRL"
                     and p.get("custo_fonte") != "cambio_atual_estimado")
        anterior = custos.get(t, 0.0)
        custos[t] = anterior + custo if confiavel and anterior is not None else None
    return custos


def _renda_12m(eventos: list, ativos: list[str], hoje: date) -> dict[str, float]:
    """Renda recebida por ativo nos 12 meses que terminam em ``hoje``."""
    # 29/02 não existe no ano anterior: recua para 28/02.
    inicio = (hoje.replace(year=hoje.year - 1, day=28)
              if (hoje.month, hoje.day) == (2, 29) else hoje.replace(year=hoje.year - 1))
    recentes = []
    for e in eventos or []:
        pago = _como_data(e.get("payment_date"))
        if pago is not None and inicio < pago <= hoje:
            recentes.append(e)
    return serie_por_ativo(recentes, "anual", tickers=ativos)["totais"]


def proventos_por_ativo(eventos: list, carteira: dict | None, situacao: str,
                        periodo: str, agrup: str, ativos: list[str] | None,
                        *, base: dict | None = None, hoje: date | None = None) -> dict:
    """Comparação dos pagadores, ativo a ativo, no histórico todo ou num ano.

    ``rentabilidade`` é a renda recebida no ano escolhido (ou nos últimos 12
    meses, no histórico todo) sobre o custo da posição de hoje, em %. Fica
    ``None`` para quem saiu da carteira, posição em outra moeda e custo não confiável.
    """
    base = base or base_por_ativo(eventos, carteira)

    if situacao not in SITUACOES_ATIVO:
        situacao = "Todos"
    aviso = None
    if situacao != "Todos" and base["carteira_indisponivel"]:
        aviso = {"codigo": CODIGO_PROVENTOS_SEM_CARTEIRA,
                 "texto": ("Carteira atual indisponível: não dá para separar quem está "
                           "e quem saiu."),
                 "legenda": "Mostrando todos os ativos."}
        situacao = "Todos"
    periodo = str(periodo)
    if periodo != "Todo o histórico" and periodo not in {str(a) for a in base["anos"]}:
        periodo = "Todo o histórico"
    ano = None if periodo == "Todo o histórico" else int(periodo)
    if ano is not None:
        agrup = "Mensal"
    elif agrup not in ("Anual", "Mensal"):
        agrup = "Anual"

    opcoes = base["opcoes"][situacao]
    if ativos is None:
        # Sem escolha do usuário, entram todos os que pagaram (FIIs inclusive).
        ativos = list(opcoes)
    else:
        ativos = [a for a in ativos if a in opcoes]

    saida = {
        "situacao": situacao, "periodo": periodo, "agrup": agrup, "ativos": ativos,
        "aviso": aviso, "vazio": None, "periodos": [], "series": [], "ranking": [],
        "rotulo_media": "Média por ano" if agrup == "Anual" else "Média por mês",
        "rotulo_rentabilidade": ("Rentabilidade em 12 meses" if ano is None
                                 else f"Rentabilidade em {ano}"),
        "legenda": "",
    }
    if base["vazio"]:
        saida["vazio"] = base["vazio"]
        return saida
    if not opcoes:
        saida["vazio"] = texto_sem_ativos_na_situacao(situacao)
        return saida
    if not ativos:
        saida["vazio"] = ESCOLHA_UM_ATIVO
        return saida
    dados = serie_por_ativo(eventos, agrup.lower(), ano=ano, tickers=ativos)
    if not dados["ordem"]:
        saida["vazio"] = f"Nenhum dos ativos escolhidos pagou proventos em {periodo}."
        return saida

    cores = base["cores"]
    x = dados["periodos"]
    total = sum(dados["totais"].values()) or 1.0
    n_periodos = len(x)
    custos = _custo_por_ativo(carteira)
    renda = (dados["totais"] if ano is not None
             else _renda_12m(eventos, dados["ordem"], hoje or date.today()))
    ranking = []
    for t in dados["ordem"]:
        custo = custos.get(_base_ticker(t))
        vals = dados["series"][t]
        pagos = sum(1 for v in vals if v > 0)
        ranking.append({
            "ativo": t,
            "total": dados["totais"][t],
            "pct": dados["totais"][t] / total * 100,
            "media": dados["totais"][t] / n_periodos,
            "rentabilidade": renda.get(t, 0.0) / custo * 100 if custo else None,
            "pagos": f"{pagos}/{n_periodos}",
        })
    saida.update({
        "periodos": x,
        "series": [{"ticker": t, "cor": cores[t], "valores": dados["series"][t]}
                   for t in dados["ordem"]],
        "ranking": ranking,
        "legenda": (
            f"{periodo} · {len(dados['ordem'])} ativo(s) · total "
            f"{fmt_brl(sum(dados['totais'].values()))}. "
            "Conta só renda (dividendos, JCP e rendimentos de FII); amortização e "
            "venda de direitos ficam de fora. Períodos sem pagamento aparecem zerados. "
            + LEGENDA_RENTABILIDADE
        ),
    })
    return saida


# ══════════════════════════════════════════════════════════════════════════════
# Posição anterior ao extrato
# ══════════════════════════════════════════════════════════════════════════════

def posicao_anterior(realizado: dict | None, declarados: dict) -> dict | None:
    """A parte de leitura do editor: pendentes sem custo e o que o usuário declarou."""
    pendentes = (realizado or {}).get("sem_custo_por_ticker") or {}
    if not pendentes and not declarados:
        return None
    titulo = TITULO_POSICAO_ANTERIOR
    if pendentes:
        titulo += f" · {len(pendentes)} ativo{'s' if len(pendentes) != 1 else ''} sem custo"
    else:
        titulo += f" · {len(declarados)} declarado{'s' if len(declarados) != 1 else ''}"
    return {
        "titulo": titulo,
        "explicacao": EXPLICACAO_POSICAO_ANTERIOR,
        "pendentes": [
            {"ativo": t, "quantidade": d["qtd"], "valor": d["valor"],
             # Valor cru, como a tela do Streamlit sempre mostrou.
             "primeira_venda": d.get("primeira_venda")}
            for t, d in sorted(pendentes.items(), key=lambda x: -x[1]["valor"])
        ],
        "nota_pendentes": NOTA_PENDENTES,
        "declarados": [
            {"ativo": t, "quantidade": d["quantidade"], "custo_total": d["custo_total"],
             "nota": d.get("nota") or None}
            for t, d in sorted(declarados.items())
        ],
    }
