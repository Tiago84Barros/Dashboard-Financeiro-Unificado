"""COTAHIST antigo (1986-2009): moeda, codigo do papel e leitura do ZIP.

Fixtures sinteticas. Nenhum numero real de mercado.
"""
import io
import zipfile
from datetime import date

import pytest

from data_pipeline.market import b3_cotahist
from data_pipeline.market import b3_precos_historico as h


def _linha(*, ticker="PETR4", data="20000103", fechamento="0000000010500",
           isin="BRPETRACNPR6", fator="0000001"):
    linha = list(" " * 245)
    for inicio, fim, valor in (
        (0, 2, "01"), (2, 10, data), (10, 12, "02"), (12, 24, ticker),
        (24, 27, "010"), (27, 39, "EMPRESA"), (39, 49, "PN"),
        (56, 69, "0000000010000"), (69, 82, "0000000011000"),
        (82, 95, "0000000009000"), (95, 108, "0000000010000"),
        (108, 121, fechamento), (147, 152, "00010"),
        (152, 170, "000000000000001000"), (170, 188, "000000000010500000"),
        (210, 217, fator), (230, 242, isin),
    ):
        linha[inicio:fim] = list(str(valor).ljust(fim - inicio)[:fim - inicio])
    return "".join(linha)


def _zip(nome, *linhas, cabecalho="00COTAHIST.2000BOVESPA 20000103"):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as compactado:
        compactado.writestr(nome, "\n".join([cabecalho, *linhas]))
    return buffer.getvalue()


def test_zip_sem_extensao_e_lido():
    # Os anuais de 1986 a 2001 trazem o membro sem ".TXT".
    conteudo = _zip("COTAHIST.A1994", _linha(data="19940104"))
    assert [x["trade_date"] for x in b3_cotahist.ler_linhas(conteudo)] == ["1994-01-04"]


def test_zip_com_varios_membros_sem_txt_nao_e_lido():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as compactado:
        compactado.writestr("a.bin", _linha())
        compactado.writestr("b.bin", _linha())
    assert b3_cotahist.ler_linhas(buffer.getvalue()) == []


@pytest.mark.parametrize("dia,moeda,fator", [
    (date(2000, 1, 3), "BRL", 1),
    (date(1994, 7, 1), "BRL", 1),
    (date(1994, 6, 30), "CRR", 2_750),
    (date(1993, 8, 1), "CRR", 2_750),
    (date(1993, 7, 30), "CRZ", 2_750_000),
    (date(1990, 3, 16), "CRZ", 2_750_000),
    (date(1990, 3, 15), "NCZ", 2_750_000),
    (date(1989, 1, 16), "NCZ", 2_750_000),
    (date(1989, 1, 13), "CZ", 2_750_000_000),
    (date(1986, 2, 28), "CZ", 2_750_000_000),
    (date(1986, 2, 27), "CRZ_ANTIGO", 2_750_000_000_000),
])
def test_moeda_do_dia(dia, moeda, fator):
    assert h.moeda_do_dia(dia) == (moeda, fator)


def test_preco_convertido_para_real():
    linhas = h.preparar(b3_cotahist.ler_linhas(
        _zip("COTAHIST.A1994", _linha(ticker="PET 4", data="19940630",
                                      fechamento="0000000275000",
                                      isin="PETRACPN"))))
    (linha,) = linhas
    assert linha["moeda"] == "CRR"
    assert linha["close_unitario"] == 2750.0
    assert linha["close_unitario_brl"] == pytest.approx(1.0)


@pytest.mark.parametrize("ticker,isin,esperado", [
    ("BBD 4", "BBDCACPN", "BBDC4"),
    ("PET 4", "PETRACPN", "PETR4"),
    ("ACE 3", "BRACESACNOR5", "ACES3"),
    ("PETR4", "BRPETRACNPR6", None),       # ja moderno: nada a inferir
    ("BBD 4", None, None),                 # sem ISIN: ausencia, nao chute
    ("BBD 4", "12", None),                 # campo sem quatro letras de emissor
])
def test_equivalente_moderno(ticker, isin, esperado):
    assert h.equivalente_moderno(ticker, isin) == esperado


def test_data_de_geracao_vem_do_cabecalho():
    conteudo = _zip("COTAHIST.A1994", _linha(data="19940104"),
                    cabecalho="00COTAHIST.1994BOVESPA 19991210")
    assert h.data_de_geracao(conteudo) == date(1999, 12, 10)


def test_data_de_geracao_ausente():
    assert h.data_de_geracao(_zip("COTAHIST.A1994", cabecalho="lixo")) is None


def test_duplicados_sao_apontados():
    linhas = [{"ticker": "A", "trade_date": "2000-01-03"},
              {"ticker": "A", "trade_date": "2000-01-03"},
              {"ticker": "A", "trade_date": "2000-01-04"}]
    assert h.duplicados(linhas) == [("A", "2000-01-03")]


def test_ano_fora_do_intervalo_e_recusado():
    with pytest.raises(ValueError):
        h.ingerir_ano(object(), 2010, conteudo=b"")
