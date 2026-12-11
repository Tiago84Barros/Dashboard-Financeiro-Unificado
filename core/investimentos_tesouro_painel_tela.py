"""Painel "levar até o vencimento × vender antes" do Tesouro, sem Streamlit.

A view do Streamlit (``views/investimentos.py::_painel_tesouro_venda``), o
desenho em HTML e plotly (``design/tesouro_painel.py``) e a API web leem tudo
daqui: os lotes, as lacunas, as leituras de venda, o resumo da carteira, os
textos dos chips, dos KPIs e dos cards, as barras e os pontos de cada gráfico.
Quem desenha só traduz para a sua linguagem visual; nenhuma conta nem texto
mora em dois lugares.

As lacunas saem como dados (``lacuna``); quem desenha as registra no próprio
módulo, porque ``design.lacunas`` tira o ``modulo`` do frame.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from core import investimentos_tesouro_tela as it
from core.investimentos_classe_tela import lacuna
from core.tesouro_venda import (
    LEVAR,
    SEM_RESPOSTA,
    VENDER,
    LeituraVenda,
    frase_do_destaque,
    frase_do_veredito,
    ler_venda,
    mais_vantajoso_de_vender,
    manchete_do_veredito,
    resumo_da_carteira,
    veredito_da_carteira,
)

LotesDoTesouroIlegiveis = it.LotesDoTesouroIlegiveis

DIAS_CURVA_VELHA = 5

TITULO = "Tesouro Direto — levar até o vencimento ou vender antes"
PERGUNTA = "Levar até o vencimento ou vender antes?"
TITULO_CARDS = "Por título"
TITULO_GRAFICOS = "Título por título — levar até o fim × a marcação de hoje"
NOTA_GRAFICOS = ("escolha o papel: a linha cheia é o preço de recompra; a tracejada, "
                 "o caminho até o vencimento")
PERGUNTA_GRAFICO = "Qual título você quer ver no gráfico"
TITULO_REAIS = "Quanto você terá, em reais"
SUFIXO_INDICE = "  (o trecho futuro depende do índice projetado)"
TITULO_OSCILACAO = "Oscilação da marcação"

CODIGO_ILEGIVEIS = "tela.investimentos.tesouro_lotes_ilegiveis"
CODIGO_LEITURA_PARCIAL = "tela.investimentos.tesouro_lotes_leitura_parcial"

ICONE = {LEVAR: "✓", VENDER: "⇄", SEM_RESPOSTA: "?"}


def aviso_ilegiveis(erro: Exception | str) -> dict:
    """Sem lote nenhum e com falha de leitura: "não deu para ler", não "não há".

    ``erro`` é o ``LotesDoTesouroIlegiveis`` que ``preparar_painel`` levantou;
    a mensagem dele já é a lista de falhas.
    """
    return lacuna(
        "aviso",
        f"Os lotes do Tesouro não puderam ser lidos ({erro}): o painel "
        "de venda ficou de fora e os números abaixo são mercado × custo.",
        CODIGO_ILEGIVEIS)


def _lacunas_da_leitura(origem: dict) -> list[dict]:
    """As lacunas que a leitura dos lotes deixou, na ordem em que a tela as diz."""
    lacunas: list[dict] = []
    if origem.get("falhas"):
        lacunas.append(lacuna(
            "aviso",
            f"Leitura parcial dos lotes do Tesouro ({'; '.join(origem['falhas'])}): "
            "o painel mostra só o que foi lido.",
            CODIGO_LEITURA_PARCIAL))
    if origem.get("origem") != "movimentacao":
        return lacunas
    lacunas.append(lacuna(
        "detalhe",
        "Sem Extrato Analítico importado: os lotes do Tesouro foram remontados "
        "das compras da Movimentação da B3 e a taxa de cada lote foi deduzida "
        "do PU pago contra a taxa e o PU de compra da curva oficial no dia "
        "(erro medido de até 0,004 p.p. contra 24 lotes com extrato). "
        "Importar o Extrato Analítico substitui a dedução pela taxa impressa.",
        "investimentos.tesouro.lotes_da_movimentacao"))
    if origem.get("sem_taxa"):
        lacunas.append(lacuna(
            "aviso",
            "Sem curva do Tesouro no dia da compra de "
            f"{', '.join(origem['sem_taxa'])}: esses lotes ficam sem marcação "
            "até update_tesouro_curva recarregar a janela longa desses títulos "
            "ou o Extrato Analítico ser importado.",
            "tela.investimentos.tesouro_lote_sem_taxa"))
    if origem.get("divergentes"):
        lacunas.append(lacuna(
            "aviso",
            "Lotes da Movimentação que não fecham com a custódia do Tesouro "
            "ficaram de fora do painel: " + "; ".join(
                f"{chave} {lotes:.2f} remontado × {custodia:.2f} na custódia"
                for chave, lotes, custodia in origem["divergentes"])
            + ". Importar a Movimentação completa ou o Extrato Analítico.",
            "tela.investimentos.tesouro_lotes_divergem_da_custodia"))
    return lacunas


def _lacunas_da_curva(data_curva: date | None, hoje: date) -> list[dict]:
    # Na tela, os chips de procedência já dizem de que dia é o preço; o
    # registro é para Configurações → Restrições não perder a lacuna.
    if data_curva is None:
        return [lacuna(
            "aviso",
            "A curva oficial do Tesouro ainda não foi ingerida: os valores são os do "
            "extrato, na data em que ele foi gerado. Rodar update_tesouro_curva para "
            "marcar a mercado com o preço de hoje.",
            "tela.investimentos.tesouro_sem_curva")]
    if (hoje - data_curva).days > DIAS_CURVA_VELHA:
        return [lacuna(
            "aviso",
            f"A curva mais recente é de {data_curva.strftime('%d/%m/%Y')} — "
            f"{(hoje - data_curva).days} dias atrás.",
            "tela.investimentos.tesouro_curva_velha")]
    return []


@dataclass
class PainelVenda:
    """Tudo o que o painel desenha, já calculado."""

    titulos: list
    leituras: list[LeituraVenda]
    resumo: dict
    lacunas: list[dict]
    da_movimentacao: bool
    hoje: date
    data_curva: date | None
    data_extrato: date | None
    data_movimentacao: date | None
    data_avaliacao: date
    veredito: str
    manchete: str
    frase: str
    # (leitura, serie, trajetoria) de cada título que tem o que desenhar.
    graficos: list[tuple] = field(default_factory=list)
    # Índice em ``graficos`` do papel mais vantajoso de vender; None sem ágio.
    destaque: int | None = None


def cotacoes_do_titulo(engine, security_key: str) -> list:
    """Cotações do título (``tesouro_curva.serie_titulo``) como lista de dicts.

    Lista vazia sem engine ou sem série. O Streamlit embrulha isto num cache
    de 30 minutos; a API lê direto.
    """
    if engine is None:
        return []
    from core.tesouro_curva import serie_titulo

    quadro = serie_titulo(engine, security_key)
    if quadro is None or quadro.empty:
        return []
    return quadro.to_dict("records")


def preparar_painel(engine, owner, *, hoje: date,
                    cotacoes_de: Callable[[str, date | None], list]) -> PainelVenda | None:
    """Lê os lotes, a curva e o cardápio e devolve o painel pronto.

    ``None`` quando o painel não se aplica (sem a taxa contratada de cada lote
    não há marcação, e a tela cai em mercado × custo). Sem lote nenhum **e**
    com falha anotada no diagnóstico, levanta ``LotesDoTesouroIlegiveis``: a
    resposta honesta é "não deu para ler".

    ``cotacoes_de(security_key, data_curva)`` devolve as cotações do título; o
    Streamlit passa a versão com cache de 30 minutos, a API lê direto.
    """
    from core import tesouro_curva
    from core.tesouro_historico import serie_mtm_posicao
    from core.tesouro_mtm import trajetoria_carrego

    origem: dict = {}
    titulos = it.titulos_do_painel(engine, owner, diagnostico=origem)
    if not titulos:
        if origem.get("falhas"):
            raise LotesDoTesouroIlegiveis("; ".join(origem["falhas"]))
        return None
    da_movimentacao = origem.get("origem") == "movimentacao"
    lacunas = _lacunas_da_leitura(origem)

    data_curva = tesouro_curva.curva_disponivel(engine)
    ofertados = tesouro_curva.titulos_ofertados(engine)
    lacunas += _lacunas_da_curva(data_curva, hoje)

    # Cardápio do dia: só o que está de pé. `titulos_ofertados` devolve a
    # tabela inteira, vencidos incluídos, e um vencido entraria na comparação
    # como alternativa comprável.
    cardapio = []
    if ofertados is not None and not ofertados.empty:
        cardapio = [linha for linha in ofertados.to_dict("records")
                    if linha.get("maturity_date") and linha["maturity_date"] > hoje]

    data_avaliacao = data_curva or hoje
    leituras = [ler_venda(t, data_avaliacao=data_avaliacao, cardapio=cardapio)
                for t in titulos]

    graficos = []
    for titulo, leitura in zip(titulos, leituras):
        serie = serie_mtm_posicao(
            titulo.lotes, vencimento=titulo.vencimento,
            cotacoes=cotacoes_de(titulo.security_key, data_curva),
        )
        trajetoria = trajetoria_carrego(
            leitura.projecao, data_avaliacao=data_avaliacao,
            vencimento=titulo.vencimento,
        )
        if serie or trajetoria:
            graficos.append((leitura, serie, trajetoria))

    return PainelVenda(
        titulos=titulos, leituras=leituras, resumo=resumo_da_carteira(leituras),
        lacunas=lacunas, da_movimentacao=da_movimentacao, hoje=hoje,
        data_curva=data_curva,
        data_extrato=max((t.report_date for t in titulos if t.report_date), default=None),
        data_movimentacao=origem.get("ultima_movimentacao") if da_movimentacao else None,
        data_avaliacao=data_avaliacao,
        veredito=veredito_da_carteira(leituras),
        manchete=manchete_do_veredito(leituras),
        frase=frase_do_veredito(leituras),
        graficos=graficos,
        destaque=(mais_vantajoso_de_vender([lv for lv, _, _ in graficos])
                  if graficos else None),
    )


# ── Textos e números da tela ─────────────────────────────────────────────────

def subtitulo(painel: PainelVenda) -> str:
    n = len(painel.titulos)
    return (f"{n} título{'s' if n != 1 else ''} "
            + ("com a taxa de cada compra" if painel.da_movimentacao
               else "com taxa contratada por lote"))


def reais(valor: float | None, *, sinal: bool = False) -> str:
    if valor is None:
        return "—"
    corpo = f"{abs(valor):,.2f}".replace(",", "~").replace(".", ",").replace("~", ".")
    if sinal:
        marca = "+" if valor >= 0 else "−"
        return f"{marca} R$ {corpo}"
    return f"{'−' if valor < 0 else ''}R$ {corpo}"


def chips_estado(*, data_curva: date | None, data_extrato: date | None,
                 hoje: date, dias_curva_velha: int = DIAS_CURVA_VELHA,
                 data_movimentacao: date | None = None) -> list[dict]:
    """Chips de procedência: de que dia é o preço e de que dia é a posição.

    As duas datas são diferentes e a diferença importa: a posição vem do
    Extrato Analítico que o usuário importou, o preço vem da curva do Tesouro.
    Número de mercado com cara de preço de hoje sobre extrato de um mês atrás
    foi exatamente o defeito que o campo ``fonte_preco`` existe para impedir.

    Cada chip é ``{tom, antes, negrito, depois}``; ``tom`` é ``primario``,
    ``alerta``, ``sutil`` ou ``info``.
    """
    chips = []
    if data_curva is not None:
        idade = (hoje - data_curva).days
        velha = idade > dias_curva_velha
        extra = f" · {idade} dia{'s' if idade != 1 else ''} atrás" if idade > 0 else " · hoje"
        chips.append({"tom": "alerta" if velha else "primario",
                      "antes": "Preço de mercado ", "negrito": f"{data_curva:%d/%m/%Y}",
                      "depois": extra})
        if velha:
            chips.append({"tom": "alerta", "antes": "", "negrito": "Curva desatualizada",
                          "depois": " — o ágio é o do último dia coletado"})
    else:
        chips.append({"tom": "sutil", "antes": "", "negrito": "Sem preço de mercado",
                      "depois": " — valor do extrato"})
    if data_extrato is not None:
        chips.append({"tom": "info", "antes": "Posição do extrato ",
                      "negrito": f"{data_extrato:%d/%m/%Y}", "depois": ""})
    elif data_movimentacao is not None:
        chips.append({"tom": "info", "antes": "Compras da movimentação até ",
                      "negrito": f"{data_movimentacao:%d/%m/%Y}", "depois": ""})
    return chips


def kpis_hero(resumo: dict) -> list[dict]:
    """As quatro provas do veredito da carteira, em reais."""
    nota_venc = ("projeção parcial: algum título ficou sem preço"
                 if resumo.get("projecao_parcial")
                 else "pela taxa de recompra de hoje até cada vencimento")
    if resumo.get("depende_do_indice"):
        nota_venc += "; indexado projetado pelo índice implícito"
    ganho = resumo.get("ganho_mtm_liquido")
    return [
        {"rotulo": "Se vender tudo hoje", "valor": reais(resumo.get("liquido_hoje")),
         "nota": "líquido de IR e IOF, pelo preço de recompra"},
        {"rotulo": "Se levar tudo até o vencimento",
         "valor": reais(resumo.get("liquido_vencimento")), "nota": nota_venc},
        {"rotulo": "Ganho de marcação hoje", "valor": reais(ganho, sinal=ganho is not None),
         "nota": "já descontado o IR sobre o ganho"},
        {"rotulo": "Imposto que a venda anteciparia",
         "valor": reais(resumo.get("imposto_antecipado")),
         "nota": "IR que carregar deixa para o vencimento"},
    ]


def card_titulo(leitura: LeituraVenda) -> dict:
    """Um título: o veredito, o motivo em uma frase e os dois valores.

    O motivo já carrega a taxa de indiferença e a melhor oferta do dia — a
    régua que decide.
    """
    venc = leitura.vencimento
    return {
        "titulo": leitura.titulo,
        "vencimento": f"vence em {venc:%d/%m/%Y}" if venc else "sem vencimento no extrato",
        "veredito": leitura.veredito,
        "icone": ICONE[leitura.veredito],
        "selo": leitura.veredito_rotulo,
        "motivo": leitura.veredito_motivo,
        "celulas": [
            {"rotulo": "Se vender hoje", "valor": reais(leitura.liquido_hoje),
             "nota": "líquido de IR e IOF"},
            {"rotulo": "Se levar até o fim", "valor": reais(leitura.liquido_vencimento),
             "nota": f"líquido, em {venc:%m/%Y}" if venc else "sem prazo restante"},
        ],
    }


def rotulo_curto(titulo: str) -> str:
    """"Tesouro IPCA+ 2032" → "IPCA+ 2032": o eixo não precisa repetir o emissor."""
    return str(titulo or "").replace("Tesouro ", "").strip() or "—"


def barras(leituras) -> list[dict]:
    """Investido × líquido hoje × líquido no vencimento, do menor para o maior.

    Título sem projeção fica com ``liquido_vencimento`` None — barra ausente é
    lacuna visível; barra em zero seria afirmação falsa.
    """
    ordenadas = sorted(leituras, key=lambda lv: lv.liquido_hoje or 0.0)
    return [{"nome": rotulo_curto(lv.titulo), "investido": lv.valor_investido,
             "liquido_hoje": lv.liquido_hoje,
             "liquido_vencimento": lv.liquido_vencimento,
             "texto_vencimento": reais(lv.liquido_vencimento)}
            for lv in ordenadas]


def rotulos_escolha(leituras: list[LeituraVenda]) -> list[str]:
    """Os nomes que a caixa de escolha do gráfico oferece, sem ambiguidade.

    O nome do papel basta na quase totalidade dos casos. Quando dois títulos
    da carteira repetem o nome, só ele deixaria quem escolhe no escuro — aí o
    vencimento entra para desempatar, e entra **só nos repetidos**: carregar
    a data em todos para resolver dois seria pagar no lugar errado.
    """
    nomes = [leitura.titulo for leitura in leituras]
    repetidos = {nome for nome in nomes if nomes.count(nome) > 1}
    saida = []
    for leitura in leituras:
        if leitura.titulo in repetidos and leitura.vencimento:
            saida.append(f"{leitura.titulo} · vence em "
                         f"{leitura.vencimento.strftime('%d/%m/%Y')}")
        else:
            saida.append(leitura.titulo)
    return saida


def prazo_grafico(leitura: LeituraVenda) -> str:
    venc = leitura.vencimento
    return f"vence em {venc.strftime('%d/%m/%Y')}" if venc else ""


def grafico_titulo(leitura: LeituraVenda, serie: list[dict],
                   trajetoria: list[dict]) -> dict:
    """Os pontos do gráfico de um título: o caminho em reais e a oscilação.

    ``mercado`` é o valor de mercado dia a dia; ``curva``, o que a posição
    valeria pela taxa contratada (só os dias que têm esse valor); a distância
    entre as duas *é* a marcação. ``trajetoria`` é o caminho de carregar até o
    fim, e ``final`` o líquido no vencimento. ``oscilacao`` é a marcação em
    percentual, e só existe com dois pontos ou mais — um ponto não oscila.
    """
    pontos = [p for p in serie if p.get("mtm_pct") is not None]
    com_oscilacao = len(pontos) > 1
    titulo_reais = TITULO_REAIS + (SUFIXO_INDICE if leitura.depende_do_indice else "")
    final = None
    if leitura.liquido_vencimento is not None and leitura.vencimento:
        final = {"data": leitura.vencimento, "valor": leitura.liquido_vencimento,
                 "texto": reais(leitura.liquido_vencimento)}
    return {
        "titulo_reais": titulo_reais,
        "titulo_oscilacao": TITULO_OSCILACAO if com_oscilacao else None,
        "mercado": [{"data": p["data"], "valor": p["valor_bruto"]} for p in pontos],
        "curva": [{"data": p["data"], "valor": p["valor_curva"]}
                  for p in pontos if p.get("valor_curva")],
        "trajetoria": [{"data": p["data"], "valor": p["valor_bruto"]} for p in trajetoria],
        "final": final,
        "oscilacao": ([{"data": p["data"], "pct": p["mtm_pct"] * 100} for p in pontos]
                      if com_oscilacao else []),
    }


def painel_para_payload(painel: PainelVenda) -> dict:
    """O painel em dados puros, para a API web desenhar o mesmo que o Streamlit."""
    graficos = None
    if painel.graficos:
        candidatos = [lv for lv, _, _ in painel.graficos]
        rotulos = rotulos_escolha(candidatos)
        destaque = painel.destaque
        graficos = {
            "titulo": TITULO_GRAFICOS, "nota": NOTA_GRAFICOS, "pergunta": PERGUNTA_GRAFICO,
            "destaque": destaque or 0,
            "frase_destaque": frase_do_destaque(
                candidatos[destaque] if destaque is not None else None),
            "itens": [{"rotulo": rotulo, "nome": lv.titulo, "prazo": prazo_grafico(lv),
                       **grafico_titulo(lv, serie, trajetoria)}
                      for rotulo, (lv, serie, trajetoria) in zip(rotulos, painel.graficos)],
        }
    return {
        "titulo": TITULO,
        "subtitulo": subtitulo(painel),
        "chips": chips_estado(data_curva=painel.data_curva, data_extrato=painel.data_extrato,
                              hoje=painel.hoje, data_movimentacao=painel.data_movimentacao),
        "hero": {"veredito": painel.veredito, "pergunta": PERGUNTA,
                 "manchete": painel.manchete, "frase": painel.frase,
                 "kpis": kpis_hero(painel.resumo)},
        "titulo_cards": TITULO_CARDS,
        "cards": [card_titulo(lv) for lv in painel.leituras],
        "barras": barras(painel.leituras),
        "graficos": graficos,
    }
