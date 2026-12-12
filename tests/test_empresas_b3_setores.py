"""Regra única da aba 🏢 Empresas por Setor da B3 (Streamlit e web).

Só tickers sintéticos: o repositório é público.
"""
from __future__ import annotations

import pandas as pd

import core.empresas_b3_setores as eb
from core.b3_atualidade_trimestral import aviso_da_medida
from core.fonte_b3 import AVISO_RESERVA_TELA, detalhe_reserva


def test_eh_acao_por_sufixo():
    for tk in ("AAAA3", "BBBB4", "CCCC5", "DDDD6", "EEEE7", "FFFF8", "AAAA3.SA"):
        assert eb.eh_acao(tk) is True, tk
    for tk in ("ZZZZ34", "ZZZZ35", "AAAA1", "AAAA12", "C3", "K3", "AAA3", ""):
        assert eb.eh_acao(tk) is False, tk


def test_unit_so_com_nome_real():
    assert eb.eh_acao("CCCC11", "Empresa Sintetica SA Unit") is True
    assert eb.eh_acao("DDDD11", "DDDD11") is False
    assert eb.eh_acao("DDDD11", "") is False


def test_so_acoes_filtra_e_reindexa():
    df = pd.DataFrame({
        "ticker": ["ZZZZ34", "AAAA3", "DDDD11", "CCCC11", "BBBB4"],
        "nome_empresa": ["", "Empresa A", "DDDD11", "Empresa C Unit", "Empresa B"],
    })
    out = eb.so_acoes(df)
    assert out["ticker"].tolist() == ["AAAA3", "CCCC11", "BBBB4"]
    assert out.index.tolist() == [0, 1, 2]


def test_so_acoes_sem_coluna_ou_vazio_devolve_igual():
    vazio = pd.DataFrame()
    assert eb.so_acoes(vazio) is vazio
    sem = pd.DataFrame({"x": [1]})
    assert eb.so_acoes(sem) is sem


def test_view_usa_a_mesma_regra():
    import views.empresas_b3 as view

    assert view._eh_acao is eb.eh_acao
    assert view._so_acoes is eb.so_acoes
    assert view._logo_url is eb.logo_url


def test_logo_url():
    assert eb.logo_url(" aaaa3.sa ") == f"{eb.CDN_LOGOS}/AAAA3.png"


def test_aviso_do_cadastro():
    cheio = pd.DataFrame({"ticker": ["AAAA3"]})
    assert eb.aviso_do_cadastro(pd.DataFrame(), False) == eb.AVISO_CADASTRO_VAZIO
    assert eb.aviso_do_cadastro(pd.DataFrame(), True) == eb.AVISO_CADASTRO_VAZIO
    assert eb.aviso_do_cadastro(cheio, True) == eb.AVISO_TAXONOMIA_LEGADA
    assert eb.aviso_do_cadastro(cheio, False) is None


def test_aviso_da_medida():
    assert aviso_da_medida(None) is None
    assert aviso_da_medida({}) is None
    em_dia = {"universo": {"atrasada": False, "texto": "Base em dia."}, "score": {}}
    assert aviso_da_medida(em_dia) == ("detalhe", "Base em dia.")
    atrasada = {"universo": {"atrasada": True, "texto": "Base atrás."},
                "score": {"medidos": 2, "defasados": 1, "base_mais_comum": None}}
    tipo, texto = aviso_da_medida(atrasada)
    assert tipo == "aviso"
    assert texto.startswith("Fundamentos com trimestre defasado: Base atrás. 1 de 2 scores")
    so_score = {"universo": {"atrasada": False, "texto": "Base em dia."},
                "score": {"medidos": 2, "defasados": 1, "base_mais_comum": None}}
    tipo, texto = aviso_da_medida(so_score)
    assert tipo == "aviso" and "Base em dia" not in texto


def test_textos_da_reserva():
    assert "15/11/2026" in AVISO_RESERVA_TELA
    assert detalhe_reserva("motivo x") == "B3 lida da cópia congelada do Supabase: motivo x."
