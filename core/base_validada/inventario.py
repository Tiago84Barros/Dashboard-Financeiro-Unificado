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
    # Incluída na base_2026-12-19_lacunas: Fiagros (BDI 13 até 2024, BDI 14
    # de 2025) ficavam sem preço na rodada FII. Tabela própria, só de
    # acréscimo, para não mexer na soma de fii_b3_security_history que as
    # versões anteriores conferem.
    TabelaEstudo("market.fundos_b3_security_history", "trade_date", "ticker",
                 "COTAHIST da B3, BDIs 13 e 14 (Fiagros, ETFs, FIDCs), 2016→",
                 "preço diário de Fiagro e de fundo listado fora do BDI 12",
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
    # Linha anual: a do ano corrente tem data no fim do ano (depois do corte)
    # e é a que a aba lê; entra inteira.
    TabelaEstudo("public.macro", None, "data",
                 "BCB/SGS e IBGE, anual (Selic, IPCA, câmbio, PIB...)",
                 "macro anual da aba Portfólio B3 (régua B3)", True, True),

    # === Incluídas na base_2026-12-20: o que a régua B3 e a rodada FII leem ===
    # Todas copiadas: a rotina noturna reescreve linhas antigas. Tabela sem
    # data de negócio entra inteira; a impressão barra o congelamento se a
    # rotina a mudar entre a validação e a cópia.
    # --- B3: fundamentos, cadastro e disponibilidade (régua B3)
    TabelaEstudo("market.calculated_metrics", None, "ticker",
                 "derivada dos demonstrativos brapi/CVM (última versão)",
                 "múltiplos e indicadores da aba Portfólio B3", True, True),
    TabelaEstudo("market.calculated_metric_vintages", "available_at", "ticker",
                 "derivada: cada versão do indicador com a data em que ficou disponível",
                 "indicadores ponto no tempo (sem olhar o futuro)", True, True),
    # period_end_date tem nulos (~0,6%): o corte por ela os tiraria sem aviso;
    # as tabelas entram inteiras e o estudo filtra por first_seen_at.
    TabelaEstudo("market.income_statements", None, "ticker",
                 "brapi/CVM (DRE)", "lucro, receita e LPA da régua B3", True, True),
    TabelaEstudo("market.balance_sheets", None, "ticker",
                 "brapi/CVM (balanço)", "patrimônio, dívida e caixa da régua B3",
                 True, True),
    TabelaEstudo("market.cash_flow_statements", None, "ticker",
                 "brapi/CVM (fluxo de caixa)", "FCO e FCL da régua B3", True, True),
    TabelaEstudo("market.assets", None, "ticker", "cadastro do app (brapi/B3)",
                 "universo de ativos B3", True, True),
    TabelaEstudo("market.companies", None, "cnpj", "CVM (cadastro de companhias)",
                 "empresa de cada ativo, setor", True, True),
    TabelaEstudo("public.setores", None, "ticker", "B3 (classificação setorial)",
                 "setor, subsetor e segmento da régua B3", True, True),
    TabelaEstudo("market.ticker_cvm", None, "ticker", "CVM (código de cada ticker)",
                 "liga o ticker às entregas da CVM", True, True),
    TabelaEstudo("market.cvm_filing_publications", "disponivel_em", "codigo_cvm",
                 "CVM (ZIP de DFP/ITR: data da primeira entrega)",
                 "quando cada balanço ficou público (disponibilidade)", True, True),
    TabelaEstudo("market.regua_series", None, "estrategia",
                 "derivada: séries mensais das estratégias da régua",
                 "reler rodadas da régua sem refazer a conta", True, False),
    TabelaEstudo("public.assets", None, "ticker", "cadastro do app",
                 "ativos com cotação de índice", True, True),
    TabelaEstudo("public.asset_quotes", "timestamp", "asset_id",
                 "cotações de índices do app", "índice de comparação da régua B3",
                 True, True),
    # --- FIIs: observações ponto no tempo e a rodada 71
    TabelaEstudo("market.fii_metric_observations", "reference_date", "ticker",
                 "CVM (informe mensal) e brapi, com a data de disponibilidade",
                 "métricas ponto no tempo do otimizador FII", True, False),
    TabelaEstudo("market.fii_exposures", "reference_date", "ticker",
                 "CVM (carteira dos FIIs: imóveis, CRI, cotas)",
                 "exposições ponto no tempo do otimizador FII", True, False),
    TabelaEstudo("market.fii_metrics_monthly", "ref_month", "ticker",
                 "CVM (informe mensal), 2024→", "VPA, PL e DY mensal dos FIIs",
                 True, True),
    TabelaEstudo("market.fiis", None, "ticker", "cadastro do app (CVM e brapi)",
                 "universo e segmento dos FIIs", True, True),
    TabelaEstudo("market.fii_backtest_runs", None, "id",
                 "derivada: rodadas do backtest FII", "reler a rodada 71", True, True),
    TabelaEstudo("market.fii_backtest_periods", "decision_date", "backtest_run_id",
                 "derivada: períodos do backtest FII", "reler a rodada 71", True, True),
    TabelaEstudo("market.fii_backtest_positions", "decision_date", "ticker",
                 "derivada: carteiras do backtest FII", "reler a rodada 71", True, True),
)

# Ficam FORA, de propósito:
# - market.brapi_raw_payloads (~2 GB): o payload bruto da brapi. Os estudos
#   leem as tabelas normalizadas dele (demonstrativos, preços); copiá-lo
#   lotaria o disco C:. Estudo que precise do bruto lê a versão por outra via.
# - market.b3_cotacao_atual: cotação ao vivo, não é dado histórico.

# Fora do armazém, em arquivo publicado no repositório (versionado pelo git):
ARQUIVOS: dict[str, str] = {
    "data/public/cdi_diario.json.gz": "BCB/SGS 12: CDI diário, 2010→ (régua de caixa)",
    "data/public/calendario_pregao.json": "calendário de pregão B3 e NYSE",
}

POR_NOME = {t.nome: t for t in TABELAS}
