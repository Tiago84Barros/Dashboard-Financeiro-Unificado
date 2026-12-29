"""``tr_mensal``: tenta a REST duas vezes, cai no SOAP e lê uma vez por dia."""
from datetime import date
from decimal import Decimal as D

import pytest
import requests

from core import bcb_sgs

INICIO, HOJE = date(2030, 1, 14), date(2030, 3, 20)
LINHAS = [{"data": "14/01/2030", "dataFim": "31/01/2030", "valor": "0.05"},
          {"data": "14/01/2030", "dataFim": "14/02/2030", "valor": "0.10"},
          {"data": "14/02/2030", "dataFim": "14/03/2030", "valor": "0.20"}]
LIDA = {date(2030, 1, 14): D("0.10"), date(2030, 2, 14): D("0.20")}


class _Resp:
    def raise_for_status(self):
        pass

    def json(self):
        return LINHAS


@pytest.fixture
def rede(monkeypatch):
    """Cada item de ``falhas`` diz se aquela consulta à REST estoura o tempo."""
    estado = {"consultas": 0, "falhas": [], "soap": ({}, "fora do ar")}

    def get(*_a, **_k):
        n, estado["consultas"] = estado["consultas"], estado["consultas"] + 1
        if n < len(estado["falhas"]) and estado["falhas"][n]:
            raise requests.ReadTimeout
        return _Resp()
    monkeypatch.setattr(bcb_sgs, "_tr_lida", {})
    monkeypatch.setattr(bcb_sgs, "_tr_falhou_em", {})
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(bcb_sgs, "baixar_sgs_soap", lambda *a, **k: estado["soap"])
    return estado


def test_vale_a_ultima_linha_da_data_e_le_uma_vez_por_dia(rede):
    assert bcb_sgs.tr_mensal(INICIO, HOJE) == LIDA
    assert bcb_sgs.tr_mensal(INICIO, HOJE) == LIDA
    assert rede["consultas"] == 1


def test_primeira_consulta_lenta_nao_perde_a_correcao(rede):
    rede["falhas"] = [True]
    assert bcb_sgs.tr_mensal(INICIO, HOJE) == LIDA
    assert rede["consultas"] == 2


def test_rest_fora_do_ar_usa_o_soap(rede):
    rede.update(falhas=[True, True], soap=({date(2030, 1, 14): 0.1}, ""))
    assert bcb_sgs.tr_mensal(INICIO, HOJE) == {date(2030, 1, 14): D("0.1")}


def test_tudo_fora_do_ar_volta_vazio_e_espera_para_tentar_de_novo(rede):
    rede["falhas"] = [True, True]
    assert bcb_sgs.tr_mensal(INICIO, HOJE) == {}
    assert bcb_sgs.tr_mensal(INICIO, HOJE) == {}
    assert rede["consultas"] == 2


def test_falha_do_dia_seguinte_mantem_a_ultima_leitura(rede):
    bcb_sgs.tr_mensal(INICIO, HOJE)
    rede["falhas"] = [False, True, True]
    assert bcb_sgs.tr_mensal(INICIO, date(2030, 3, 21)) == LIDA
