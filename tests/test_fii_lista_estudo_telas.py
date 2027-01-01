"""A lista do estudo de FIIs nas telas: leitura, Streamlit e API. Só dado sintético."""
from __future__ import annotations

import json
import re
from datetime import date
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

import api.fiis_carteira_payload as fc
import core.market_read as mr
from api.main import app as api_app
from core import fii_lista_estudo as fle
from core import fii_metodo_liquidez as fml
from design import fii_carteira_explicada as explicada
from tests.fii_liquidez_preview import linhas_do_cenario, rendimentos_sinteticos
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from views import fiis as _view  # noqa: F401 - importado antes de qualquer monkeypatch

cliente = TestClient(api_app, base_url="http://127.0.0.1")


# ── Leitura dos rendimentos ────────────────────────────────────────────────

def _limpar():
    mr._load_fii_rendimentos_cached.clear()


def test_leitor_filtra_ticker_e_janela_e_devolve_so_renda(monkeypatch):
    _limpar()
    visto = {}

    def _q(sql, params=None, engine=None):
        visto.update(sql=sql, params=params)
        return pd.DataFrame([
            {"ticker": "SINT0111", "type": "RENDIMENTO", "ex_date": date(2026, 3, 31),
             "payment_date": date(2026, 4, 14), "event_date": date(2026, 3, 31),
             "amount": 1.0, "created_at": pd.Timestamp("2026-04-01")},
            {"ticker": "SINT0111", "type": "AMORTIZAÇÃO", "ex_date": date(2026, 4, 30),
             "payment_date": date(2026, 5, 14), "event_date": date(2026, 4, 30),
             "amount": 9.0, "created_at": pd.Timestamp("2026-05-01")}])

    monkeypatch.setattr(mr, "_q", _q)
    out = mr.load_fii_rendimentos(("SINT0111",), date(2025, 12, 1), date(2026, 11, 30))
    assert "market.dividends" in visto["sql"]
    assert visto["params"]["tickers"] == ["SINT0111"]
    assert visto["params"]["inicio"] == date(2025, 12, 1)
    assert visto["params"]["fim"] == date(2026, 11, 30)
    assert out["amount"].tolist() == [1.0]


def test_leitor_nao_guarda_a_falha(monkeypatch):
    _limpar()
    ruim = pd.DataFrame()
    ruim.attrs["load_error"] = "query_failed"
    monkeypatch.setattr(mr, "_q", lambda *a, **k: ruim)
    args = (("SINT0111",), date(2025, 12, 1), date(2026, 11, 30))
    assert mr.load_fii_rendimentos(*args).attrs["load_error"] == "query_failed"
    monkeypatch.setattr(mr, "_q", lambda *a, **k: pd.DataFrame([
        {"ticker": "SINT0111", "type": "RENDIMENTO", "ex_date": date(2026, 3, 31),
         "payment_date": date(2026, 4, 14), "event_date": date(2026, 3, 31),
         "amount": 1.0, "created_at": pd.Timestamp("2026-04-01")}]))
    assert len(mr.load_fii_rendimentos(*args)) == 1
    _limpar()


# ── Streamlit ──────────────────────────────────────────────────────────────
# A criação de carteira tem uma só lista, a de 10 fundos. As demais saíram da
# tela (pedido do usuário: só o portfólio para comprar).

def _abrir(cenario="normal", rodar=True, fonte_carteira="real", posicoes=None):
    tela = AppTest.from_string(
        "from tests.fii_liquidez_preview import render_liquidez_preview\n"
        f"render_liquidez_preview({cenario!r}, {fonte_carteira!r})", default_timeout=60)
    if posicoes is not None:
        tela.session_state["_teste_posicoes"] = posicoes
    tela.run()
    assert not tela.exception
    if rodar:
        tela.button(key="fii_estudo_rodar").click().run()
        assert not tela.exception
    return tela


def _textos(tela, tipo):
    return " ".join(item.value for item in getattr(tela, tipo))


def _tudo_o_que_se_le(tela):
    partes = [str(item.value) for tipo in ("markdown", "caption", "info", "warning", "success",
                                           "error", "subheader", "title")
              for item in getattr(tela, tipo)]
    partes += [w.label for tipo in ("button", "checkbox", "number_input", "expander")
               for w in getattr(tela, tipo)]
    for tabela in tela.dataframe:
        partes += [str(c) for c in tabela.value.columns]
    return " ".join(partes)


def _tabela(tela, coluna="Peso-alvo (%)"):
    return next(d.value for d in tela.dataframe if coluna in d.value.columns)


def _esperada(cenario="normal"):
    linhas = linhas_do_cenario(cenario).to_dict("records")
    return fle.montar_da_vitrine(linhas, rendimentos_sinteticos, date.today())


def _sem_jargao(texto):
    assert "não provada" not in texto
    assert not re.search(r"\bIC\b|intervalo", texto, re.IGNORECASE)
    assert "estudo" not in texto.lower()


def test_tela_sem_seletor_de_metodo_e_sem_os_modos_retirados():
    tela = _abrir(rodar=False)
    assert not tela.radio and not tela.slider
    assert [b.key for b in tela.button] == ["fii_estudo_rodar"]
    assert [s.value for s in tela.subheader] == ["Carteira de FIIs: até 10 fundos"]
    assert not tela.dataframe
    assert not hasattr(_view, "_carteira_por_liquidez")


@pytest.mark.parametrize("cenario", ["normal", "inviavel"])
def test_tela_nao_mostra_limites_nem_jargao(cenario):
    tela = _abrir(cenario)
    _sem_jargao(_tudo_o_que_se_le(tela))


def test_texto_tecnico_fica_registrado_em_restricoes(monkeypatch):
    registros = {}
    monkeypatch.setattr(_view, "detalhe_tecnico",
                        lambda texto, *, codigo, **_: registros.setdefault(codigo, texto))
    _abrir(rodar=False)
    registrado = " ".join(registros.values())
    for texto in (*fle.LIMITES, fle.RESTRICAO, fle.TEXTO_METODO):
        assert texto in registrado


def test_tela_monta_a_mesma_lista_da_regra_com_um_botao_de_salvar():
    tela = _abrir()
    tabela, esperado = _tabela(tela), _esperada()
    assert tabela["Ticker"].tolist() == [c["ticker"] for c in esperado["carteira"]]
    assert len(tabela) == 10
    assert tabela["Peso-alvo (%)"].tolist() == pytest.approx([10.0] * 10)
    salvar = [b for b in tela.button if b.key and b.key.startswith("fii_save_model")]
    assert [b.key for b in salvar] == ["fii_save_model_estudo"]
    # A Retrospectiva lê a carteira montada daqui.
    assert tela.session_state["fii_port"] == pytest.approx(esperado["pesos"])
    # A ressalva da regra liga a ciência; o motivo não é escrito na tela.
    assert salvar[0].disabled
    tela.checkbox(key="fii_save_model_estudo_ciente").check().run()
    assert not tela.button(key="fii_save_model_estudo").disabled


def test_lista_incompleta_diz_quantos_passaram():
    tela = _abrir("inviavel")
    aviso = _textos(tela, "warning")
    assert "Carteira incompleta" in aviso and "Só 6 fundos" in aviso


def test_tela_separa_rendimento_nao_lido_de_fundo_que_nao_pagou():
    tela = _abrir("sem_rendimentos")
    assert fle.FALHA_RENDIMENTOS["titulo"] in _textos(tela, "markdown")
    assert not tela.dataframe
    assert "fii_port" not in tela.session_state


def test_falha_de_leitura_nao_vira_carteira_vazia():
    tela = _abrir("falha")
    assert not tela.dataframe
    assert "falha ao ler os dados" in _textos(tela, "markdown").lower()


def test_lista_montada_nao_muda_quando_a_vitrine_muda_sem_novo_clique():
    tela = _abrir()
    antes = _tabela(tela)["Ticker"].tolist()
    tela.session_state["_teste_cenario_vitrine"] = "inviavel"
    tela.run()
    assert not tela.exception
    assert _tabela(tela)["Ticker"].tolist() == antes
    assert "montada em" in _textos(tela, "caption")
    tela.button(key="fii_estudo_rodar").click().run()
    assert len(_tabela(tela)) == 6


def _posicoes():
    """Um fundo da lista muito acima do peso, um abaixo e sem cotação do dia, um de fora."""
    primeiro, segundo = [c["ticker"] for c in _esperada()["carteira"][:2]]
    return primeiro, segundo, [
        {"ticker": primeiro, "classe": "FII", "valor_mercado": 4000.0, "cotacao_fonte": "live"},
        {"ticker": segundo, "classe": "FII", "valor_mercado": 100.0,
         "cotacao_fonte": "snapshot", "data_referencia": "2026-11-20"},
        {"ticker": "FORA9911", "classe": "FII", "valor_mercado": 800.0, "cotacao_fonte": "live"},
    ]


def test_aporte_so_compra_nao_vende_e_nomeia_preco_velho():
    primeiro, segundo, posicoes = _posicoes()
    tela = _abrir(posicoes=posicoes)
    tela.number_input(key="fii_liq_aporte").set_value(1000.0).run()
    assert not tela.exception
    compras = _tabela(tela, "Comprar (R$)")
    assert compras["Comprar (R$)"].sum() == pytest.approx(1000.0)
    assert primeiro not in compras["Ticker"].tolist()
    assert (compras["Peso depois (%)"] <= compras["Peso-alvo (%)"] + 1e-9).all()
    assert "nenhuma venda sugerida" in _textos(tela, "caption")
    assert "FORA9911" in _textos(tela, "caption")
    aviso = _textos(tela, "warning")
    assert f"{segundo} (sem cotação atual (última foto ou custo), de 2026-11-20)" in aviso
    precos = dict(zip(compras["Ticker"], compras["Preço da posição"]))
    assert precos[segundo].startswith("sem cotação atual")


def test_aporte_sem_carteira_real_nao_supoe_posicoes():
    tela = _abrir(fonte_carteira="mock")
    tela.number_input(key="fii_liq_aporte").set_value(1000.0).run()
    assert "Sem sugestão de aporte" in _textos(tela, "warning")
    assert not [d for d in tela.dataframe if "Comprar (R$)" in d.value.columns]


def test_revisao_conta_da_data_da_montagem():
    tela = _abrir()
    montagem = tela.session_state["fii_estudo_montagem"]
    formacao = date.fromisoformat(montagem["data_formacao"])
    revisao = fml.proxima_revisao(formacao, fle.REVISAO_MESES)
    assert revisao.strftime("%d/%m/%Y") in _textos(tela, "caption")
    assert montagem["snapshot_as_of"] == "2026-11-28"


def test_gravacao_leva_dy_pvp_e_datas_da_montagem():
    with patch("views.fiis._render_save_portfolio") as salvar:
        _abrir()
    port, params = salvar.call_args.args[:2]
    assert all(item["dy_12m"] is not None and item["pvp"] == pytest.approx(.95)
               for item in port)
    assert params["metodo"] == fle.METODO_ID
    assert params["data_formacao"] and params["proxima_revisao"]
    assert params["snapshot_as_of"] == "2026-11-28"


# ── API ────────────────────────────────────────────────────────────────────

@pytest.fixture
def _api(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(fc._mr, "load_fii_methodology_inputs",
                        lambda *a, **k: linhas_do_cenario("normal"))
    monkeypatch.setattr(fc._mr, "load_fii_rendimentos", rendimentos_sinteticos)


def test_spec_descreve_uma_carteira_so_sem_texto_tecnico():
    spec = cliente.get("/api/fiis/carteira/liquidez").json()
    assert "modos" not in spec and "modo_padrao" not in spec
    assert spec["estudo"] == {"metodo_nome": fle.METODO_NOME, "subtitulo": fle.SUBTITULO}
    _sem_jargao(json.dumps({k: v for k, v in spec.items() if k != "detalhes"},
                           ensure_ascii=False).replace('"estudo":', ""))
    registrado = " ".join(spec["detalhes"])
    for texto in (*fle.LIMITES, fle.RESTRICAO, fle.TEXTO_METODO):
        assert texto in registrado


def test_api_monta_a_mesma_lista_e_devolve_o_bloco_de_gravar(_api):
    out = cliente.get("/api/fiis/carteira/estudo/montar").json()
    esperado = fle.montar_da_vitrine(linhas_do_cenario("normal").to_dict("records"),
                                     rendimentos_sinteticos, date.today())
    assert out["falha"] is None and out["avisos"] == []
    assert out["resultado"]["pesos"] == pytest.approx(esperado["pesos"])
    assert [c["ticker"] for c in out["resultado"]["carteira"]] == [
        c["ticker"] for c in esperado["carteira"]]
    assert out["gravacao"]
    _sem_jargao(json.dumps(out["textos"], ensure_ascii=False))
    registrado = " ".join(out["detalhes"])
    assert fle.RESTRICAO in registrado and fle.LIMITES[0] in registrado
    assert out["textos"]["cabecalho"] == fle.textos_resultado(
        esperado, date.today(), "2026-11-28")["cabecalho"]


def test_api_nomeia_o_rendimento_que_nao_veio(_api, monkeypatch):
    vazio = pd.DataFrame()
    vazio.attrs["load_error"] = "query_failed"
    monkeypatch.setattr(fc._mr, "load_fii_rendimentos", lambda *a: vazio)
    out = cliente.get("/api/fiis/carteira/estudo/montar").json()
    assert out["falha"]["titulo"] == fle.FALHA_RENDIMENTOS["titulo"]
    assert out["detalhes"] == [fle.FALHA_RENDIMENTOS["detalhe"]]
    assert out["resultado"] is None and out["gravacao"] is None


def test_api_falha_de_vitrine_nao_vira_lista_vazia(_api, monkeypatch):
    monkeypatch.setattr(fc._mr, "load_fii_methodology_inputs",
                        lambda *a, **k: linhas_do_cenario("falha"))
    out = cliente.get("/api/fiis/carteira/estudo/montar").json()
    assert out["falha"]["titulo"] and out["resultado"] is None


def test_textos_dizem_a_data_da_proxima_revisao():
    linhas = linhas_do_cenario("normal").to_dict("records")
    hoje = date(2026, 12, 30)
    textos = fle.textos_resultado(
        fle.montar_da_vitrine(linhas, rendimentos_sinteticos, hoje), hoje, "")
    assert "30/12/2027" in textos["revisao"]
    assert "data não informada" in textos["cabecalho"]


def test_cabecalho_mostra_a_data_dos_dados_no_formato_do_leitor():
    resultado = {"status": "incompleta", "regra": {"revisao_meses": 12}, "n_elegiveis": 1,
                 "n_universo": 9, "pesos": {}, "motivos_inviavel": [], "avisos": []}
    for bruta, lida in (("2026-12-27", "27/12/2026"), ("2026-12-27T03:00:00", "27/12/2026"),
                        ("", "data não informada")):
        cabecalho = fle.textos_resultado(resultado, date(2026, 12, 30), bruta)["cabecalho"]
        assert cabecalho.endswith(f"com os dados de {lida}")


# ── O porquê de cada fundo, desenhado ─────────────────────────────────────

def _rendimentos_com_um_mes_de_atraso(tickers, inicio, fim):
    eventos = rendimentos_sinteticos(tickers, inicio, fim)
    ultimo_mes = pd.Timestamp(date.today()).to_period("M") - 1
    return eventos[eventos["event_date"].dt.to_period("M") < ultimo_mes]


def test_tela_mostra_o_porque_de_cada_fundo_antes_da_tabela():
    tela = _abrir()
    lido = _tudo_o_que_se_le(tela)
    explicacao = _esperada()["explicacao"]
    assert explicacao["fundos"]
    for fundo in explicacao["fundos"]:
        assert fundo["resumo"] in lido
    for passo in explicacao["caminho"]:
        assert passo["titulo"] in lido
    titulos = [m.value for m in tela.markdown]
    assert titulos.index("#### Por que cada fundo entrou") < titulos.index("#### A carteira em números")
    assert tela.get("plotly_chart")


def test_carteira_montada_antes_da_explicacao_continua_abrindo():
    tela = _abrir()
    montagem = tela.session_state["fii_estudo_montagem"]
    montagem["resultado"] = {k: v for k, v in montagem["resultado"].items()
                             if k not in ("explicacao", "periodo_renda")}
    tela.session_state["fii_estudo_montagem"] = montagem
    tela.run()
    assert not tela.exception
    assert not _tabela(tela).empty
    assert "#### Por que cada fundo entrou" not in [m.value for m in tela.markdown]


def test_api_leva_a_explicacao_e_registra_o_atraso_dos_rendimentos(_api, monkeypatch):
    em_dia = cliente.get("/api/fiis/carteira/estudo/montar").json()
    assert [f["ticker"] for f in em_dia["resultado"]["explicacao"]["fundos"]] == [
        c["ticker"] for c in em_dia["resultado"]["carteira"]]
    assert "de atraso" not in " ".join(em_dia["detalhes"])

    monkeypatch.setattr(fc._mr, "load_fii_rendimentos", _rendimentos_com_um_mes_de_atraso)
    atrasado = cliente.get("/api/fiis/carteira/estudo/montar").json()
    assert atrasado["resultado"]["pesos"] == em_dia["resultado"]["pesos"]
    assert "1 mês de atraso" in " ".join(atrasado["detalhes"])
    assert "atraso" not in json.dumps(atrasado["textos"], ensure_ascii=False)


def test_desenho_escapa_o_nome_do_fundo():
    fundo = {**_esperada()["explicacao"]["fundos"][0], "nome": "<script>x</script>"}
    assert "<script>" not in explicada.fundos_html([fundo])


def test_mapa_separa_quem_entrou_de_quem_ficou_fora():
    explicacao = _esperada()["explicacao"]
    figura = explicada.figura_do_mapa(explicacao)
    por_nome = {t.name: {c[0] for c in t.customdata} for t in figura.data}
    assert por_nome[explicada.ENTROU] == {f["ticker"] for f in explicacao["fundos"]}
    assert not por_nome[explicada.ENTROU] & por_nome[explicada.FORA]
