"""Busca lenta de preços das saídas EUA: leitura da resposta e desfecho.

Dados sintéticos; nenhuma chamada de rede.
"""
from __future__ import annotations

import io
import json
from datetime import date

import pandas as pd
import pytest

from scripts import buscar_precos_saidas_eua as B


def _serie(meses: list[str]) -> dict:
    return {"Monthly Adjusted Time Series": {
        m: {"1. open": "10", "2. high": "11", "3. low": "9", "4. close": "10.5",
            "5. adjusted close": "10.2", "6. volume": "1000", "7. dividend amount": "0.0"}
        for m in meses}}


def test_le_serie_em_ordem():
    df = B.ler_resposta(_serie(["2020-03-31", "2020-01-31", "2020-02-28"]))
    assert list(df["month_date"]) == [date(2020, 1, 31), date(2020, 2, 28), date(2020, 3, 31)]
    assert df["adjusted_close"].iloc[0] == pytest.approx(10.2)


@pytest.mark.parametrize("chave", ["Information", "Note"])
def test_recusa_por_limite_vira_excecao_e_nao_desfecho(chave):
    # HTTP 200 com texto de limite: tratar como "sem dado" marcaria o ativo
    # como feito e ele nunca mais seria buscado.
    with pytest.raises(B.CotaEsgotada):
        B.ler_resposta({chave: "limite de 25 por dia"})


def test_codigo_desconhecido_e_sem_dado():
    df = B.ler_resposta({"Error Message": "Invalid API call"})
    assert df.empty
    assert B.julgar(df, date(2020, 6, 30)).status == "sem_dado"


def test_serie_ate_a_saida_e_ok():
    df = B.ler_resposta(_serie(["2020-04-30", "2020-05-29", "2020-06-15"]))
    d = B.julgar(df, date(2020, 6, 30))
    assert d.status == "ok" and len(d.precos) == 3


def test_serie_que_segue_depois_da_saida_e_de_outra_empresa():
    df = B.ler_resposta(_serie(["2020-05-29", "2021-01-29", "2024-08-30"]))
    d = B.julgar(df, date(2020, 6, 30))
    assert d.status == "ticker_reusado"
    assert d.precos.empty  # nada é gravado


def test_serie_que_acaba_cedo_e_gravada_mas_marcada():
    df = B.ler_resposta(_serie(["2017-01-31", "2017-12-29"]))
    d = B.julgar(df, date(2020, 12, 31))
    assert d.status == "termina_cedo" and len(d.precos) == 2


def test_saida_no_meio_do_ano_anterior_e_ok():
    # a data da SEC é 31/12 do ano sem relatório; parar em junho do ano
    # anterior ainda é a saída, não "acabou cedo"
    df = B.ler_resposta(_serie(["2019-05-31", "2019-06-28"]))
    assert B.julgar(df, date(2020, 12, 31)).status == "ok"


def test_buscar_monta_a_consulta_sem_rede():
    pedidos = []

    def abrir(url, timeout):
        pedidos.append(url)
        return io.BytesIO(json.dumps(_serie(["2020-01-31"])).encode())

    df = B.buscar("ABC", "chave-falsa", abrir=abrir)
    assert isinstance(df, pd.DataFrame) and len(df) == 1
    assert "TIME_SERIES_MONTHLY_ADJUSTED" in pedidos[0] and "symbol=ABC" in pedidos[0]


def test_resposta_nao_reconhecida_nao_vira_sem_dado():
    with pytest.raises(ValueError, match="não reconhecida"):
        B.ler_resposta({})
    assert B.ler_resposta({"Monthly Adjusted Time Series": {}}).empty
