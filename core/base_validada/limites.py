"""Margens das checagens da base, fixadas ANTES de olhar o resultado.

Regra: um número aqui só muda por PR próprio, com o motivo escrito, e nunca no
mesmo PR que mostra a checagem passando. Margem ajustada depois de ver o dado
deixa de ser margem e vira descrição do dado.

Cada margem diz de onde saiu. Quando a fonte é uma convenção nossa, isso está
dito.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

# --- Cruzamento de preço entre duas fontes independentes -------------------
# Compara RETORNO diário, não nível: a brapi entrega preço retroajustado por
# desdobramento e o COTAHIST entrega o bruto, então o nível difere por um
# fator e o retorno não (fora o dia do evento, que sai da conta).
CRUZAMENTO_TOL_RETORNO = 0.005      # 0,5 p.p. de diferença no retorno do dia
CRUZAMENTO_MIN_CONCORDANCIA = 0.98  # 98% dos pares dentro da tolerância
CRUZAMENTO_MIN_PARES = 200          # menos que isso: "inconclusivo", não "passou"
CRUZAMENTO_MAX_INTERVALO_DIAS = 5  # par só conta se o anterior em comum está a até 5 dias


@dataclass(frozen=True)
class MargemIndice:
    """Margem de um par ETF × índice oficial.

    ``taxa_aa`` é a taxa de administração do fundo (o ETF rende o índice menos
    ela). ``tol_aa`` é a folga de rastreio aceita além da taxa, por ano.
    ``corr_min`` é a correlação mínima dos retornos mensais.
    """
    etf: str
    indice: str
    taxa_aa: float
    tol_aa: float
    corr_min: float
    soma_proventos: bool  # ETF que distribui: somar os proventos ao preço


# Taxas: regulamento dos fundos (BOVA11 0,10%; DIVO11 0,50%; XFIX11 0,30%;
# SPY 0,0945%). Nenhum dos quatro distribui: o regulamento do XFIX11 (2020)
# veda pagar rendimentos aos cotistas e reinveste os dos FIIs -- a premissa
# antiga de somar proventos deixava a checagem inconclusiva por falta de um
# provento que não existe. Folgas: convenção nossa, largas o bastante para empréstimo de
# ativos, caixa e diferença de calendário, estreitas o bastante para pegar um
# fator de escala errado ou um mês faltando (que custam pontos inteiros).
MARGENS_INDICE: tuple[MargemIndice, ...] = (
    MargemIndice("BOVA11", "IBOV", 0.0010, 0.010, 0.98, False),
    MargemIndice("DIVO11", "IDIV", 0.0050, 0.015, 0.97, False),
    MargemIndice("XFIX11", "IFIX", 0.0030, 0.020, 0.90, False),
    MargemIndice("SPY", "SP500", 0.000945, 0.005, 0.995, False),
)
MARGEM_POR_ETF = {m.etf: m for m in MARGENS_INDICE}
INDICE_MIN_MESES = 24  # menos que isso: inconclusivo

# --- Saltos impossíveis ------------------------------------------------------
# Retorno diário acima de +100% ou abaixo de -60% sem evento societário a
# até 5 pregões. O assimétrico é de propósito: cair 60% num dia acontece
# (recuperação judicial), subir 100% sem evento é quase sempre escala trocada.
SALTO_ALTA_MAX = 1.00
SALTO_BAIXA_MAX = -0.60
SALTO_JANELA_EVENTO_DIAS = 5
FATORES_DESDOBRAMENTO = (2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 50, 100)
SALTO_GROSSEIRO_FATOR = 20  # x20 ou /20 num pregão: erro de dado, não mercado

# --- Datas -------------------------------------------------------------------
DATA_MINIMA_PLAUSIVEL = date(1960, 1, 1)
# Dia útil que a fonte deveria ter e não tem, para um ativo líquido de
# referência (ETF de índice). Zero é a meta; 0,5% cobre o pregão perdido pela
# coleta e recuperado depois.
LACUNA_MAX_FRACAO = 0.005

# --- Eventos conhecidos ------------------------------------------------------
@dataclass(frozen=True)
class EventoConhecido:
    serie: str
    mes: str          # "AAAA-MM"
    retorno_min: float
    retorno_max: float
    fonte: str


# Faixas de ±3 p.p. em torno do valor publicado. Valor publicado na fonte.
EVENTOS_CONHECIDOS: tuple[EventoConhecido, ...] = (
    EventoConhecido("IBOV", "2020-03", -0.329, -0.269,
                    "B3: Ibovespa caiu 29,90% em março de 2020"),
    EventoConhecido("BOVA11", "2020-03", -0.329, -0.269,
                    "segue o Ibovespa (-29,90% em março de 2020)"),
    EventoConhecido("SP500", "2020-03", -0.155, -0.095,
                    "S&P Dow Jones: S&P 500 caiu 12,51% em março de 2020"),
    EventoConhecido("SPY", "2020-03", -0.155, -0.095,
                    "segue o S&P 500 (-12,51% em março de 2020)"),
    EventoConhecido("IBOV", "2008-10", -0.278, -0.218,
                    "B3: Ibovespa caiu 24,80% em outubro de 2008"),
)

# --- Sobrevivência ------------------------------------------------------------
# Fração mínima de ativos que saíram da bolsa e continuam com preço na base
# até perto da saída. Base só com sobreviventes reprova.
SAIDAS_MIN_FRACAO_COM_PRECO = 0.80
SAIDAS_JANELA_DIAS = 45  # último preço a até 45 dias da data de saída
# EUA: a data de saída vem da SEC com precisão de ANO -- é 31/12 do primeiro
# ano sem relatório anual (core/us_delistings.py::Saida.data_saida). A saída
# real cai entre o último relatório (no ano anterior) e essa data. Por isso a
# janela é assimétrica: até 2 anos antes, até 92 dias depois. A fração mínima
# de 80% é a mesma das saídas com data exata.
SAIDAS_EUA_ANTES_DIAS = 730
SAIDAS_EUA_DEPOIS_DIAS = 92

# --- Horizonte do painel EUA --------------------------------------------------
# O retorno "de 12 meses" tem de medir 12 meses. Um mês a mais em 27% das
# linhas inflou o EW de 14,1% para 15,4% a.a. (ver eua-painel-horizonte-13-meses).
HORIZONTE_MESES = 12
HORIZONTE_MAX_FRACAO_FORA = 0.0

# --- Proventos ----------------------------------------------------------------
MORTO_SEM_PRECO_DIAS = 365  # ativo sem preço há mais de 1 ano conta como morto

PROVENTO_MAX_FRACAO_PRECO = 0.50  # provento acima de 50% do preço: suspeito
# provento sem preço na véspera não foi checado; acima desta fração, a
# checagem é inconclusiva (não deu para olhar não é estar certo)
PROVENTO_SEM_PRECO_MAX_FRACAO = 0.05
