"""Caminho da tela do modo "Diversificada por liquidez" -- só dados sintéticos."""
import pytest
from streamlit.testing.v1 import AppTest

from core import fii_metodo_liquidez as fml
from tests.fii_liquidez_preview import linhas_do_cenario


def _abrir(cenario="normal", fonte_carteira="real", rodar=True):
    app = AppTest.from_string(
        "from tests.fii_liquidez_preview import render_liquidez_preview\n"
        f"render_liquidez_preview({cenario!r}, {fonte_carteira!r})",
        default_timeout=60).run()
    assert not app.exception
    app.radio(key="fii_carteira_modo").set_value(fml.METODO_NOME).run()
    assert not app.exception
    if rodar:
        app.button(key="fii_liq_rodar").click().run()
        assert not app.exception
    return app


def _textos(app, tipo):
    return " ".join(item.value for item in getattr(app, tipo))


def _tabela_com(app, coluna):
    return next(df.value for df in app.dataframe if coluna in df.value.columns)


def test_modo_padrao_continua_sendo_a_selecao_integrada():
    app = AppTest.from_string(
        "from tests.fii_liquidez_preview import render_liquidez_preview\n"
        "render_liquidez_preview('normal')", default_timeout=60).run()
    assert not app.exception
    assert app.radio(key="fii_carteira_modo").value == "Seleção integrada"
    assert [b.key for b in app.button if b.key == "fii_carteira_rodar"]
    assert not [b.key for b in app.button if b.key == "fii_liq_rodar"]


def test_nada_roda_antes_do_botao():
    app = _abrir(rodar=False)
    assert "Montar carteira por liquidez" in _textos(app, "info")
    assert not app.dataframe


def test_caminho_normal_monta_20_fundos_com_pesos_iguais_e_tetos_respeitados():
    app = _abrir()
    assert "Carteira completa" in _textos(app, "success")
    carteira = _tabela_com(app, "Peso-alvo (%)")
    assert len(carteira) == 20
    assert carteira["Peso-alvo (%)"].tolist() == pytest.approx([5.0] * 20)
    # A ordem da tabela é a da fila de liquidez.
    assert carteira["Posição na fila"].is_monotonic_increasing
    pesos = {tk: p / 100 for tk, p in zip(carteira["Ticker"], carteira["Peso-alvo (%)"])}
    linhas = linhas_do_cenario("normal").to_dict("records")
    assert fml.verificar_tetos(pesos, linhas, fml.RegraDiversificada()) == []
    # Critérios operacionais aparecem com o motivo.
    fora = _tabela_com(app, "Motivo")
    assert "liquidez abaixo do mínimo" in fora["Motivo"].tolist() or any(
        "liquidez abaixo do mínimo" in df.value.to_string() for df in app.dataframe)
    controles = _tabela_com(app, "Controle")
    gestora = controles[controles["Controle"] == "Gestora"]
    assert gestora["Situação"].tolist() == ["sem dados"]
    assert "Esta regra" in _textos(app, "info") and "não** promete bater o IFIX" in \
        _textos(app, "info")


def test_teto_mais_apertado_na_tela_e_respeitado_sem_afrouxar():
    app = _abrir(rodar=False)
    app.number_input(key="fii_liq_cfg_teto_administrador").set_value(10).run()
    app.button(key="fii_liq_rodar").click().run()
    assert not app.exception
    # 6 administradores × 10% = 60%: não cabem 20 fundos de 5%.
    assert "Carteira inviável" in _textos(app, "error")
    assert "não foi afrouxado" in _textos(app, "error")
    assert not [df for df in app.dataframe if "Peso-alvo (%)" in df.value.columns]
    assert not [b for b in app.button if b.key == "fii_save_model_liquidez"]


def test_carteira_inviavel_explica_e_nao_gera_pesos():
    app = _abrir("inviavel")
    erro = _textos(app, "error")
    assert "Carteira inviável" in erro and "Nenhum peso foi gerado" in erro
    assert "Só 6 de 20" in erro
    assert not [df for df in app.dataframe if "Peso-alvo (%)" in df.value.columns]
    assert not [b for b in app.button if b.key == "fii_save_model_liquidez"]


def test_dados_ausentes_aparecem_como_sem_dados_e_medida_de_6_meses_avisada():
    app = _abrir("sem_dados")
    assert "próxima publicação" in _textos(app, "warning")
    controles = _tabela_com(app, "Controle")
    admin = controles[controles["Controle"] == "Administrador"]
    assert admin["Situação"].tolist() == ["sem dados"]
    assert "Administrador" in _textos(app, "caption")
    # O motivo da gravação registra o teto não aplicado.
    assert "tetos não aplicados por falta de dado" in _textos(app, "warning")


def test_falha_de_leitura_nao_vira_carteira_vazia():
    app = _abrir("falha")
    assert not [df for df in app.dataframe if "Peso-alvo (%)" in df.value.columns]
    assert "falha ao ler os dados" in " ".join(m.value for m in app.markdown).lower()


def test_aporte_so_compra_e_nao_vende_quem_esta_fora():
    app = _abrir()
    app.number_input(key="fii_liq_aporte").set_value(1000.0).run()
    assert not app.exception
    compras = _tabela_com(app, "Comprar (R$)")
    assert compras["Comprar (R$)"].sum() == pytest.approx(1000.0)
    assert "SINT0011" not in compras["Ticker"].tolist()  # já acima do peso
    assert (compras["Peso depois (%)"] <= compras["Peso-alvo (%)"] + 1e-9).all()
    assert "nenhuma venda sugerida" in _textos(app, "caption")
    assert "FORA9911" in _textos(app, "caption")


def test_aporte_sem_carteira_real_nao_supoe_posicoes():
    app = _abrir(fonte_carteira="mock")
    app.number_input(key="fii_liq_aporte").set_value(1000.0).run()
    assert "Sem sugestão de aporte" in _textos(app, "warning")
    assert not [df for df in app.dataframe if "Comprar (R$)" in df.value.columns]


def test_gravacao_pede_ciencia_de_que_a_regra_nao_foi_validada_contra_o_ifix():
    app = _abrir()
    assert "sem validação de desempenho contra o IFIX" in _textos(app, "warning")
    salvar = next(b for b in app.button if b.key == "fii_save_model_liquidez")
    assert salvar.disabled


def test_lista_montada_nao_muda_quando_a_vitrine_muda_sem_novo_clique():
    app = _abrir()
    antes = _tabela_com(app, "Peso-alvo (%)")["Ticker"].tolist()
    assert len(antes) == 20
    # A vitrine passa a ter só 6 fundos; sem clique, a lista é a mesma.
    app.session_state["_teste_cenario_vitrine"] = "inviavel"
    app.run()
    assert not app.exception
    assert _tabela_com(app, "Peso-alvo (%)")["Ticker"].tolist() == antes
    assert "montada em" in _textos(app, "caption")
    # Novo clique relê a vitrine e remonta.
    app.button(key="fii_liq_rodar").click().run()
    assert "Carteira inviável" in _textos(app, "error")


def test_revisao_conta_da_data_da_montagem():
    from datetime import date

    app = _abrir()
    montagem = app.session_state["fii_liq_montagem"]
    formacao = date.fromisoformat(montagem["data_formacao"])
    revisao = fml.proxima_revisao(formacao)
    assert revisao.strftime("%d/%m/%Y") in _textos(app, "caption")
    assert montagem["snapshot_as_of"] == "2026-11-28"


def test_aporte_nomeia_posicao_sem_cotacao_do_dia():
    app = _abrir()
    app.number_input(key="fii_liq_aporte").set_value(1000.0).run()
    aviso = _textos(app, "warning")
    assert "não usam a cotação do dia" in aviso
    assert "SINT0111 (sem cotação atual (última foto ou custo), de 2026-11-20)" in aviso
    assert "SINT0011" not in aviso.split("não usam a cotação do dia")[1].split(".")[0]
    compras = _tabela_com(app, "Comprar (R$)")
    precos = dict(zip(compras["Ticker"], compras["Preço da posição"]))
    assert precos["SINT0111"].startswith("sem cotação atual")
    assert precos["SINT0211"] == "sem posição"


def test_origem_da_liquidez_aparece_na_carteira():
    app = _abrir("sem_dados")
    carteira = _tabela_com(app, "Peso-alvo (%)")
    assert set(carteira["Origem da liquidez"]) <= {"fita da B3", "cadastro"}
    assert "cadastro" in set(carteira["Origem da liquidez"])
    assert "da fita da B3" in _textos(app, "warning")


def test_gravacao_leva_dy_pvp_e_datas_da_montagem():
    from unittest.mock import patch

    with patch("views.fiis._render_save_portfolio") as salvar:
        _abrir()
    port, params = salvar.call_args.args[:2]
    assert all(item["dy_12m"] is not None and item["pvp"] == pytest.approx(.95)
               for item in port)
    assert params["data_formacao"] and params["proxima_revisao"]
    assert params["snapshot_as_of"] == "2026-11-28"
