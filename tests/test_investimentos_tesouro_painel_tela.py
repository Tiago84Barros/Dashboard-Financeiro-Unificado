"""Núcleo do painel de venda do Tesouro (``core.investimentos_tesouro_painel_tela``).

O golden (``test_tesouro_painel_golden``) prova que o Streamlit desenha o mesmo
de antes. Aqui ficam os ramos novos — leitura parcial e lotes ilegíveis — e a
prova de que o payload da tela web carrega os mesmos textos e números que o
desenho do Streamlit.

Dado sintético: o repositório é público.
"""
from __future__ import annotations

import datetime as _dt
import html

import pytest

import core.tesouro_curva as _curva
import views.investimentos as vi
from core import investimentos_tesouro_painel_tela as nucleo
from core import investimentos_tesouro_tela as it
from tests.test_tesouro_painel_golden import HOJE, _ofertados, _serie, _titulos


def _preparar(monkeypatch, *, titulos, diagnostico, data_curva=HOJE):
    monkeypatch.setattr(_curva, "curva_disponivel", lambda engine: data_curva)
    monkeypatch.setattr(_curva, "titulos_ofertados", lambda engine: _ofertados())

    def _titulos_do_painel(engine, owner, diagnostico=None):
        if diagnostico is not None:
            diagnostico.update(diag)
        return titulos

    diag = diagnostico
    monkeypatch.setattr(it, "titulos_do_painel", _titulos_do_painel)
    return nucleo.preparar_painel(object(), "dono", hoje=HOJE, cotacoes_de=_serie)


def test_sem_titulo_e_sem_falha_nao_ha_painel(monkeypatch):
    assert _preparar(monkeypatch, titulos=[], diagnostico={}) is None


def test_sem_titulo_com_falha_levanta_ilegiveis(monkeypatch):
    with pytest.raises(nucleo.LotesDoTesouroIlegiveis) as erro:
        _preparar(monkeypatch, titulos=[],
                  diagnostico={"falhas": ["extrato: ValueError", "movimentação: KeyError"]})
    lac = nucleo.aviso_ilegiveis(erro.value)
    assert lac == {
        "tipo": "aviso", "codigo": "tela.investimentos.tesouro_lotes_ilegiveis",
        "texto": "Os lotes do Tesouro não puderam ser lidos (extrato: ValueError; "
                 "movimentação: KeyError): o painel de venda ficou de fora e os "
                 "números abaixo são mercado × custo."}


def test_leitura_parcial_vem_primeiro(monkeypatch):
    painel = _preparar(
        monkeypatch, titulos=_titulos(HOJE),
        diagnostico={"origem": "movimentacao", "falhas": ["extrato: ValueError"]})
    assert [lac["codigo"] for lac in painel.lacunas] == [
        "tela.investimentos.tesouro_lotes_leitura_parcial",
        "investimentos.tesouro.lotes_da_movimentacao"]
    assert painel.lacunas[0]["texto"] == (
        "Leitura parcial dos lotes do Tesouro (extrato: ValueError): o painel "
        "mostra só o que foi lido.")
    assert painel.lacunas[0]["tipo"] == "aviso"
    assert painel.lacunas[1]["tipo"] == "detalhe"


def test_payload_carrega_o_que_o_streamlit_desenha(monkeypatch):
    """Cada texto do payload aparece no HTML que o design monta do mesmo painel."""
    from design import tesouro_painel as desenho

    painel = _preparar(monkeypatch, titulos=_titulos(HOJE), diagnostico={"origem": "extrato"})
    dados = nucleo.painel_para_payload(painel)

    hero = desenho.hero_html(painel.resumo, veredito=painel.veredito,
                             manchete=painel.manchete, frase=painel.frase)
    for kpi in dados["hero"]["kpis"]:
        assert kpi["valor"] in hero
    assert dados["hero"]["manchete"] in hero

    cards = desenho.cards_html(painel.leituras)
    for card in dados["cards"]:
        assert html.escape(card["motivo"]) in cards
        for celula in card["celulas"]:
            assert celula["valor"] in cards

    barras = desenho.fig_carregar_vs_vender(painel.leituras)
    assert list(barras.data[0].y) == [b["nome"] for b in dados["barras"]]
    assert list(barras.data[2].x) == [b["liquido_vencimento"] for b in dados["barras"]]

    graficos = dados["graficos"]
    assert graficos["destaque"] == (painel.destaque or 0)
    assert [i["rotulo"] for i in graficos["itens"]] == desenho.rotulos_escolha(
        [lv for lv, _, _ in painel.graficos])
    leitura, serie, trajetoria = painel.graficos[0]
    fig = desenho.fig_titulo(leitura, serie, trajetoria)
    mercado = next(t for t in fig.data if t.name == "Valor de mercado")
    assert list(mercado.y) == [p["valor"] for p in graficos["itens"][0]["mercado"]]


def test_view_avisa_e_cai_no_caminho_pobre_quando_ilegivel(monkeypatch):
    lacunas, avisos = [], []

    class _St:
        def warning(self, texto, **k):
            avisos.append(texto)

    def _explode(*a, **k):
        raise it.LotesDoTesouroIlegiveis("extrato: ValueError")

    monkeypatch.setattr(vi, "st", _St())
    monkeypatch.setattr(vi, "_painel_tesouro_venda", _explode)
    monkeypatch.setattr(vi, "aviso_lacuna",
                        lambda texto, **k: lacunas.append((texto, k["codigo"])))
    assert vi._painel_tesouro_ou_aviso([], ano_atual=2026) is False
    texto = nucleo.aviso_ilegiveis("extrato: ValueError")["texto"]
    assert lacunas == [(texto, "tela.investimentos.tesouro_lotes_ilegiveis")]
    assert avisos == [texto]


def test_view_repassa_o_retorno_do_painel(monkeypatch):
    monkeypatch.setattr(vi, "_painel_tesouro_venda", lambda *a, **k: True)
    assert vi._painel_tesouro_ou_aviso([], ano_atual=2026) is True


def test_data_curva_velha_vira_chip_de_alerta():
    chips = nucleo.chips_estado(data_curva=HOJE - _dt.timedelta(days=9),
                                data_extrato=None, hoje=HOJE)
    assert [c["tom"] for c in chips] == ["alerta", "alerta"]
    assert chips[1]["negrito"] == "Curva desatualizada"


def test_cotacoes_do_titulo(monkeypatch):
    import pandas as pd

    assert nucleo.cotacoes_do_titulo(None, "TIPCA2029") == []
    monkeypatch.setattr(_curva, "serie_titulo", lambda engine, chave: pd.DataFrame())
    assert nucleo.cotacoes_do_titulo(object(), "TIPCA2029") == []
    monkeypatch.setattr(_curva, "serie_titulo", lambda engine, chave: pd.DataFrame(
        [{"data": HOJE, "pu": 1000.0}]))
    assert nucleo.cotacoes_do_titulo(object(), "TIPCA2029") == [{"data": HOJE, "pu": 1000.0}]


def test_nucleo_do_painel_sem_streamlit():
    import subprocess
    import sys
    from pathlib import Path

    codigo = ("import sys; import core.investimentos_tesouro_painel_tela; "
              "sys.exit(1 if 'streamlit' in sys.modules else 0)")
    raiz = Path(__file__).resolve().parents[1]
    assert subprocess.run([sys.executable, "-c", codigo], cwd=raiz).returncode == 0
