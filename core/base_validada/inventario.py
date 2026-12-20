"""Inventário das tabelas que os estudos usam, com a fonte de cada uma.

É a lista fechada do que entra numa versão congelada. Tabela fora daqui não
é lida pelo leitor único (``versao.LeitorBase``): o estudo que precisa dela
pede a inclusão por PR, com fonte e checagem.

``copiar``: a tabela muda depois de gravada (a rotina reescreve linhas
antigas: retroajuste da brapi/Yahoo, rederivação do mensal). A versão
guarda uma CÓPIA dela no esquema ``base_validada`` do armazém; o estudo lê a
cópia. Tabela que só recebe linhas novas (COTAHIST, que é a fita do pregão)
não é copiada: o corte por data mais a soma de conferência bastam, e o leitor
falha se uma linha antiga mudar.

``prices_daily`` (5,8 GB) não é copiada por tamanho: o disco C: tem pouca
folga. Ela é conferida pela soma; se a rotina a reescrever, o leitor falha
e a saída é congelar uma versão nova, nunca ler a tabela viva.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TabelaEstudo:
    nome: str            # esquema.tabela no armazém local
    coluna_data: str | None  # corte da versão; None: tabela sem data, entra inteira
    chave_ativo: str     # coluna usada nas exclusões (ticker/symbol)
    fonte: str           # de onde o dado vem
    uso: str             # para que os estudos usam
    copiar: bool         # cópia física na versão (tabela que muda)
    no_supabase: bool    # também existe na nuvem (vitrine)


TABELAS: tuple[TabelaEstudo, ...] = (
    # --- B3: ações e ETFs
    TabelaEstudo("market.b3_security_history", "trade_date", "ticker",
                 "COTAHIST da B3 (fita oficial do pregão, preço bruto), 2010→",
                 "preço diário bruto de ações e ETFs; base da série mensal B3",
                 False, False),
    TabelaEstudo("market.b3_security_history_pre2010", "trade_date", "ticker",
                 "COTAHIST da B3, antes de 2010", "janela longa de preço B3",
                 False, False),
    TabelaEstudo("market.historical_prices", "date", "ticker",
                 "mistura: b3_cotahist, brapi_legacy_quote, brapi_fii_v2 e os "
                 "índices oficiais b3_official_ibov/idiv/ifix (mensal)",
                 "preço mensal B3 e FII dos estudos; índices oficiais", True, True),
    TabelaEstudo("market.price_adjustment_factor", "date", "ticker",
                 "derivada: brapi ajustada ÷ COTAHIST bruto",
                 "fator de retroajuste por desdobramento", True, False),
    TabelaEstudo("market.dividends", "ex_date", "ticker",
                 "brapi (proventos B3 e FII)", "retorno total B3 e FII", True, True),
    # Mapa de trocas de código (código antigo → atual). Sem data: entra
    # inteiro e copiado, para o estudo ler o mesmo mapa que a validação usou
    # na véspera dos proventos; a impressão dele barra o congelamento se uma
    # troca entrar depois da validação.
    TabelaEstudo("market.ticker_alias", None, "brapi_symbol",
                 "curadoria: trocas de código provadas (CVM, B3) e pendentes",
                 "código antigo → atual na série B3 e nos proventos", True, False),
    # --- FIIs
    TabelaEstudo("market.fii_b3_security_history", "trade_date", "ticker",
                 "COTAHIST da B3, recorte de FIIs", "preço diário de FII",
                 False, False),
    # --- EUA
    TabelaEstudo("market_us.prices_monthly", "month_end", "symbol",
                 "derivada de prices_daily (Yahoo)", "painel anual EUA", True, False),
    TabelaEstudo("market_us.prices_daily", "date", "symbol",
                 "Yahoo Finance (yfinance)", "preço diário EUA", False, False),
    TabelaEstudo("market_us.score_vintages", "as_of_date", "symbol",
                 "derivada: score PIT por safra", "fotos do painel EUA", False, False),
    TabelaEstudo("market_us.splits", "split_date", "symbol",
                 "Yahoo Finance", "desdobramentos EUA", True, False),
    TabelaEstudo("market_us.dividends", "ex_date", "symbol",
                 "Yahoo Finance", "proventos EUA", True, False),
    # Preço mensal das saídas: o Yahoo não serve ticker morto. Busca lenta (25
    # por dia, chave gratuita) por scripts/buscar_precos_saidas_eua.py. Copiada:
    # cada dia entra ativo novo com meses antigos, e o corte por data não a fixa.
    TabelaEstudo("market_us.saidas_av_precos_mensais", "month_date", "symbol",
                 "Alpha Vantage (TIME_SERIES_MONTHLY_ADJUSTED)",
                 "preço mensal dos ativos EUA que saíram da bolsa", True, False),
    TabelaEstudo("market_us.saidas_av_busca", "delisted_date", "symbol",
                 "desfecho da busca na Alpha Vantage (ok, ticker reusado...)",
                 "quais saídas têm preço e por que as outras não", True, False),
    TabelaEstudo("market_us.delistings", "delisted_date", "symbol",
                 "SEC EDGAR (ausência de relatório anual)",
                 "saídas de bolsa (viés de sobrevivência)", True, False),
    # --- Macro
    TabelaEstudo("public.info_economica_mensal", "data", "data",
                 "BCB/SGS e IBGE (Selic, câmbio, IPCA)", "macro mensal e câmbio",
                 True, True),
)

# Fora do armazém, em arquivo publicado no repositório (versionado pelo git):
ARQUIVOS: dict[str, str] = {
    "data/public/cdi_diario.json.gz": "BCB/SGS 12: CDI diário, 2010→ (régua de caixa)",
    "data/public/calendario_pregao.json": "calendário de pregão B3 e NYSE",
}

POR_NOME = {t.nome: t for t in TABELAS}
