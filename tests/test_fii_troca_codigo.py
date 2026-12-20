"""Troca de código de FII e preço de Fiagro na remedição da rodada FII."""
from __future__ import annotations

import pandas as pd

from core import b3_troca_codigo as b3
from core import fii_troca_codigo as F
from scripts import estudo_remedicao_cotahist_b3_fii as E


def test_pares_fii_nao_colidem_com_os_da_b3():
    assert not set(F.PARES_FII_CONHECIDOS) & set(b3.PARES_CONHECIDOS)
    # nenhum código atual é também antigo (cadeia aberta)
    assert not set(F.PARES_FII_CONHECIDOS.values()) & set(F.PARES_FII_CONHECIDOS)


def test_antigos_de_so_traz_o_par_pedido():
    assert F.antigos_de(["PMLL11", "XPTO11"]) == ["MALL11"]
    assert F.antigos_de([]) == []


class _Leitor:
    """LeitorBase de mentira: só as tabelas e linhas dadas."""

    def __init__(self, tabelas: dict[str, pd.DataFrame]):
        self.t = tabelas
        self.pedidos: list[tuple[str, list[str]]] = []

    def tem(self, tabela):
        return tabela in self.t

    def ler(self, tabela, colunas=None, onde=None, params=None):
        self.pedidos.append((tabela, list(params["t"])))
        d = self.t[tabela]
        return d[d["ticker"].isin(params["t"])][colunas].reset_index(drop=True)


def _linhas(ticker, datas, closes, vol=1.0):
    return pd.DataFrame({"ticker": ticker, "trade_date": pd.to_datetime(datas),
                         "close": closes, "financial_volume": vol})


def test_preco_do_codigo_antigo_vai_ao_atual_e_o_atual_prevalece():
    fii = pd.concat([_linhas("MALL11", ["2025-07-18", "2025-07-21", "2025-07-22"], [99.0, 100.0, 1.0]),
                     _linhas("PMLL11", ["2025-07-22", "2025-07-23"], [99.7, 99.9])])
    b = _Leitor({"market.fii_b3_security_history": fii})
    px = E.precos_fii(b, ["PMLL11"], "2025-01-01")
    pm = px[px["ticker"] == "PMLL11"].set_index("trade_date")["close"]
    assert list(pm.index.strftime("%Y-%m-%d")) == ["2025-07-18", "2025-07-21", "2025-07-22",
                                                   "2025-07-23"]
    assert pm["2025-07-22"] == 99.7  # dia dos dois: vale o código atual
    assert b.pedidos[0][1] == ["MALL11", "PMLL11"]


def test_fiagro_vem_da_tabela_de_fundos_so_quando_falta_e_a_versao_tem():
    fii = _linhas("HGLG11", ["2024-01-02"], [160.0])
    fundos = pd.concat([_linhas("RZAG11", ["2024-01-02"], [9.5]),
                        _linhas("HGLG11", ["2024-01-02"], [1.0])])
    tabelas = {"market.fii_b3_security_history": fii, E.FUNDOS_B3: fundos}
    px = E.precos_fii(_Leitor(tabelas), ["HGLG11", "RZAG11"], "2024-01-01")
    assert dict(zip(px["ticker"], px["close"])) == {"HGLG11": 160.0, "RZAG11": 9.5}
    # versão antiga, sem a tabela de fundos: o Fiagro segue sem preço, sem erro
    px = E.precos_fii(_Leitor({"market.fii_b3_security_history": fii}),
                      ["HGLG11", "RZAG11"], "2024-01-01")
    assert list(px["ticker"]) == ["HGLG11"]


def test_novos_pares_b3_encadeiam_parc3_ate_wizc3():
    mapa = b3.mapa_de_trocas(None, None)
    assert mapa["PARC3"] == "WIZC3" and mapa["WIZS3"] == "WIZC3"
    for a, n in {"BVMF3": "B3SA3", "KROT3": "COGN3", "BRDT3": "VBBR3", "MRFG3": "MBRF3"}.items():
        assert mapa[a] == n
    # incorporação e conversão de classe não são troca de código
    assert not {"FIBR3", "SUZB5", "ALSC3"} & set(mapa)


class _LeitorQuebras(_Leitor):
    def __init__(self, tabelas, quebras):
        super().__init__(tabelas)
        self.q = quebras

    def quebras(self, tabela):
        return pd.DataFrame(self.q.get(tabela, []), columns=["chave", "data"])


def test_quebras_seguem_a_fonte_do_preco_e_o_codigo_atual():
    """Fiagro lido da tabela de fundos leva as quebras dela; código antigo passa ao atual."""
    fii = _linhas("HGLG11", ["2024-01-02"], [160.0])
    fundos = pd.concat([_linhas("RZAG11", ["2024-01-02"], [9.5]),
                        _linhas("HGLG11", ["2024-01-02"], [1.0])])
    d = pd.Timestamp
    q = {"market.fii_b3_security_history": [("MALL11", d("2024-03-01"))],
         E.FUNDOS_B3: [("RZAG11", d("2024-02-01")), ("HGLG11", d("2024-02-05"))]}
    b = _LeitorQuebras({"market.fii_b3_security_history": fii, E.FUNDOS_B3: fundos}, q)
    px = E.precos_fii(b, ["HGLG11", "RZAG11"], "2024-01-01")
    qb = E.quebras_fii(b, px.attrs["de_fundos"])
    assert qb == {"RZAG11": [d("2024-02-01")], "PMLL11": [d("2024-03-01")]}
    # HGLG11 veio da tabela de FII: a quebra da tabela de fundos não vale para ele
    assert "HGLG11" not in qb
