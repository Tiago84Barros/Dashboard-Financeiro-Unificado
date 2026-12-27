"""Leitura do plano de correção dos trimestres. Números fictícios."""
import json

import pytest

from data_pipeline.market import correcao_trimestral as ct
from scripts import corrigir_trimestres_b3 as cmd


def _item(id_=1, **troca):
    base = {"id": id_, "ticker": "AAAA3", "year": 2020, "quarter": 1, "errado": 0,
            "motivo": ct.MOTIVO_LUCRO, "escopo": "con", "novo": {"net_income": 10.0}}
    return {**base, **troca}


def _grava(tmp_path, linhas):
    arq = tmp_path / "plano.json"
    arq.write_text(json.dumps(linhas), encoding="utf-8")
    return str(arq)


def test_plano_valido_e_devolvido_inteiro(tmp_path):
    linhas = [_item(1), _item(2, motivo=ct.MOTIVO_ALHEIA),
              _item(1, tabela="balance_sheets", quarter=0)]  # id é por tabela
    assert cmd.ler_plano(_grava(tmp_path, linhas)) == linhas


@pytest.mark.parametrize("linhas", [
    [],
    [_item(motivo="palpite")],
    [_item(sobra=1)],
    [{k: v for k, v in _item().items() if k != "errado"}],
    [_item(1), _item(1)],
    [_item(1), _item(1, tabela="income_statements")],
    [_item(tabela="prices_daily")],
])
def test_plano_invalido_e_recusado(tmp_path, linhas):
    with pytest.raises(ValueError):
        cmd.ler_plano(_grava(tmp_path, linhas))
