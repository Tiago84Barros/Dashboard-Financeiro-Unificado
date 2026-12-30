"""Liquidez de cada abril na medição da carteira de 20 empresas da B3."""
from datetime import date

import pandas as pd

from scripts.medir_rota_valor_20_b3 import volumes_e_parados


def _mensal(linhas):
    return pd.DataFrame(linhas, columns=["ticker", "mes", "financeiro"])


def test_serie_mensal_nao_marca_todo_papel_como_parado():
    """O armazém guarda uma barra por mês: contar pregões zerava a carteira."""
    meses = [date(2024, 10, 1), date(2024, 11, 1), date(2024, 12, 1),
             date(2025, 1, 1), date(2025, 2, 1), date(2025, 3, 1)]
    linhas = [("CMIG4", m, 2100.0) for m in meses]
    linhas += [("SUMI3", date(2024, 6, 1), 500.0)]
    linhas += [("CMIG4", date(2025, 4, 1), 9e9)]  # depois de abril: não se vê
    volumes, parados = volumes_e_parados(_mensal(linhas), 2025)
    assert parados >= {"SUMI3"}
    assert "CMIG4" not in parados
    assert volumes == {"CMIG4": 100.0}  # mediana de 6 meses ÷ 21 pregões


def test_volume_e_mediana_e_nao_media():
    linhas = [("AAAA3", date(2025, 1, 1), 210.0), ("AAAA3", date(2025, 2, 1), 210.0),
              ("AAAA3", date(2025, 3, 1), 2.1e6)]
    assert volumes_e_parados(_mensal(linhas), 2025)[0] == {"AAAA3": 10.0}


def test_unica_fonte_fora_da_base_tem_o_corte_da_versao():
    from datetime import date

    from scripts.medir_rota_valor_20_b3 import externas_do_corte

    assert externas_do_corte(date(2026, 12, 19)) == {
        "market.brapi_raw_payloads": "fetched_at < DATE '2026-12-20'"}
