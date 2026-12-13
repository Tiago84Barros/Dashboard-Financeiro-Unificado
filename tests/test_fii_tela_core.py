"""Regras puras da tela Seleção de FIIs (core/fii_tela.py), com dados sintéticos.

A view Streamlit e a API web chamam estas funções; os testes garantem que o
filtro, a ordem dos cards e os textos não dependem de quem chama.
"""
from __future__ import annotations

from types import SimpleNamespace

import pandas as pd

import views.fiis as fiis
from core import fii_tela
from core.fii_methodology import METHODOLOGY_VERSION
from core.fii_taxonomy import ORDEM_CATEGORIAS_FII


def _ranked() -> pd.DataFrame:
    cat_a, cat_b = ORDEM_CATEGORIAS_FII[0], ORDEM_CATEGORIAS_FII[1]
    return pd.DataFrame([
        {"Ticker": "CCCC11", "Categoria": cat_b, "Tipo": "tijolo", "Score": 80.0,
         "DY_12m": 0.10, "P/VP": 0.90},
        {"Ticker": "DDDD11", "Categoria": cat_a, "Tipo": "papel", "Score": 50.0,
         "DY_12m": 0.12, "P/VP": 1.00},
        {"Ticker": "FFFF11", "Categoria": cat_a, "Tipo": "papel", "Score": 70.0,
         "DY_12m": None, "P/VP": None},
        {"Ticker": "GGGG11", "Categoria": "Categoria inventada", "Tipo": "fof",
         "Score": 90.0, "DY_12m": 0.08, "P/VP": 1.40},
    ])


def test_view_usa_as_funcoes_do_core():
    assert fiis._methodology_inputs_to_vitrine is fii_tela.methodology_inputs_to_vitrine
    assert fiis._fii_data_health_metrics is fii_tela.fii_data_health_metrics
    assert fiis._publication_gate_message is fii_tela.publication_gate_message
    assert fiis._metadado_do_excesso is fii_tela.metadado_do_excesso
    assert fiis._selection_status_copy is fii_tela.selection_status_copy
    assert fiis._fii_logo_url is fii_tela.fii_logo_url
    assert fiis._FII_DISPONIVEIS_PAGE_SIZE == fii_tela.TAMANHO_PAGINA_DISPONIVEIS == 80


def test_opcoes_de_filtro_seguem_a_ordem_canonica():
    opcoes = fii_tela.opcoes_de_filtro(_ranked())
    assert opcoes["categorias"] == [ORDEM_CATEGORIAS_FII[0], ORDEM_CATEGORIAS_FII[1]]
    assert opcoes["tipos"] == ["fof", "papel", "tijolo"]


def test_filtro_padrao_corta_pvp_acima_de_1_3_e_mantem_pvp_ausente_fora():
    view = fii_tela.filtrar_disponiveis(_ranked())
    # P/VP ausente vira 99 e sai; P/VP 1,40 sai pelo teto padrão 1,3.
    assert sorted(view["Ticker"]) == ["CCCC11", "DDDD11"]


def test_filtro_por_categoria_tipo_e_dy_minimo():
    ranked = _ranked()
    assert list(fii_tela.filtrar_disponiveis(
        ranked, categoria=ORDEM_CATEGORIAS_FII[0], pvp_max=1.5)["Ticker"]) == ["DDDD11"]
    assert list(fii_tela.filtrar_disponiveis(ranked, tipo="tijolo")["Ticker"]) == ["CCCC11"]
    assert list(fii_tela.filtrar_disponiveis(ranked, dy_min=11.0)["Ticker"]) == ["DDDD11"]


def test_ordem_dos_cards_categoria_canonica_depois_score():
    ordenado = fii_tela.ordenar_disponiveis(_ranked())
    assert list(ordenado["Ticker"]) == ["FFFF11", "DDDD11", "CCCC11", "GGGG11"]
    assert "_categoria_sort" not in ordenado.columns


def test_texto_metodologia_ranking_conta_os_fundos_sem_score():
    df = pd.DataFrame({"Ticker": ["CCCC11", "DDDD11", "FFFF11"], "updated_at": [None] * 3})
    ranked = df.head(2)
    texto = fii_tela.texto_metodologia_ranking(df, ranked)
    assert texto.startswith(f"Metodologia Integrada {METHODOLOGY_VERSION}:")
    assert "1 fundos ficaram sem score" in texto


def test_lacunas_do_universo_vazio_e_da_divergencia():
    vazio = pd.DataFrame()
    assert fii_tela.lacuna_universo_vazio(vazio)["codigo"] == "tela.fii.universo_vazio"
    vazio.attrs["load_error"] = "x"
    assert fii_tela.lacuna_universo_vazio(vazio)["codigo"] == "tela.fii.universo_falha_leitura"
    assert fii_tela.lacuna_divergencia({"vitrine_rows": 3, "snapshot_rows": 3}) is None
    lacuna = fii_tela.lacuna_divergencia({"vitrine_rows": 2, "snapshot_rows": 3})
    assert lacuna["codigo"] == "tela.fii.vitrine_snapshot_divergentes"
    assert "contém 2 fundos" in lacuna["texto"]


def test_textos_de_qualidade_e_rotulo_de_validacao():
    metrics = {"snapshot_rows": 3, "required_coverage": .9, "scoreable_rows": 3,
               "ranked_rows": 2, "ready_count": 1, "median_confidence": .8,
               "snapshot_version": "sintetico.v1"}
    assert fii_tela.texto_qualidade_resumo(metrics) == (
        "Qualidade dos dados · prontidão 1/3 · confiança mediana 80% · campos essenciais 90%")
    pendente = SimpleNamespace(reasons=("backtest pendente",))
    aprovado = SimpleNamespace(reasons=())
    assert "não forem aprovadas" in fii_tela.texto_qualidade_detalhe(metrics, pendente)
    assert "foi aprovada" in fii_tela.texto_qualidade_detalhe(metrics, aprovado)
    assert fii_tela.rotulo_validacao(True) == "Point-in-time aplicável"
    assert fii_tela.rotulo_validacao(False) == "Motor atual pendente"


def test_montar_universo_vazio_devolve_none():
    assert fii_tela.montar_universo(pd.DataFrame(), False) is None


def test_faixa_do_score_segue_os_cortes_da_tela():
    assert [fii_tela.faixa_do_score(s) for s in (70, 69.9, 40, 39.9)] == [
        "alto", "medio", "medio", "baixo"]


def test_card_disponivel_formata_como_o_card_html():
    linha = pd.Series({"Ticker": "ABCD11", "Nome": "Fundo Sintético de Nome Bem Comprido",
                       "Categoria": "Logística", "Score": 71.6, "DY_12m": .123,
                       "P/VP": .97, "Liquidez_Diaria": 1_500_000})
    card = fii_tela.card_disponivel(linha)
    assert card["ticker"] == "ABCD11" and len(card["nome"]) <= 26
    assert (card["score"], card["faixa"]) == ("72", "alto")
    assert (card["dy"], card["pvp"], card["liquidez"]) == ("12.3%", "0.97", "R$ 1500k")
    vazio = fii_tela.card_disponivel(pd.Series({"Ticker": "ABCD11", "Score": 10.0}))
    assert (vazio["dy"], vazio["pvp"], vazio["liquidez"]) == ("—", "—", "—")
    assert vazio["categoria"] == fii_tela.ROTULO_SEM_CATEGORIA


def test_grupos_disponiveis_contam_a_categoria_inteira():
    ordenado = fii_tela.ordenar_disponiveis(_ranked())
    grupos = fii_tela.grupos_disponiveis(ordenado, 1)
    assert len(grupos) == 1 and len(grupos[0]["cards"]) == 1
    assert grupos[0]["total"] == int((ordenado["Categoria"] == grupos[0]["titulo"]).sum())
    assert fii_tela.texto_contagem_filtro(3) == "3 FIIs no universo com os filtros atuais."


def test_texto_cobertura_do_universo():
    from core.universo_decisao import Universo
    assert Universo("fii", nominal=5, investivel=0, apto=0).texto_cobertura() is None
    u = Universo("fii", nominal=10, investivel=8, apto=6, notas=("nota sintética",))
    assert u.texto_cobertura() == f"Cobertura da recomendacao: {u.resumo()}. Nota sintética."


# ── Busca de ativo (etapa 7b): a view e a API leem estas regras ──────────────

def test_opcoes_busca_vem_do_maior_score_e_score_vazio_por_ultimo():
    df = pd.DataFrame([
        {"Ticker": "CCCC11", "Nome": "Fundo Gama", "Score": 40.0},
        {"Ticker": "DDDD11", "Nome": "Fundo Delta", "Score": None},
        {"Ticker": "FFFF11", "Nome": "Fundo Fi", "Score": 90.0},
    ])
    assert fii_tela.opcoes_busca(df) == [
        ("FFFF11 — Fundo Fi", "FFFF11"), ("CCCC11 — Fundo Gama", "CCCC11"),
        ("DDDD11 — Fundo Delta", "DDDD11")]
    assert fii_tela.opcoes_busca(pd.DataFrame()) == []


def test_kpis_busca_tijolo_mostra_vacancia_e_datas_base():
    d = pd.Series({
        "Tipo": "Tijolo", "Preço": 100.0, "P/VP": 0.95, "DY_12m": 0.09, "VPA": 105.0,
        "Patrimonio": 1.5e9, "Cotistas": 12345, "Vacancia": 0.05, "Vacancia_Ref": "2026-11",
        "Liquidez_Diaria": 100000.0, "Liquidez_Origem": "fita_b3",
        "Price_Date": None, "Dy_Date": None, "Vpa_Ref": pd.Timestamp("2026-10-31"),
        "Pl_Ref": None, "cvm_ref_date": None,
    })
    out = fii_tela.kpis_busca(d)
    ids = [k["id"] for k in out["kpis"]]
    assert ids == ["preco", "pvp", "dy", "vpa", "patrimonio", "cotistas", "vacancia", "liquidez"]
    kpi = {k["id"]: k for k in out["kpis"]}
    assert kpi["pvp"]["valor"] == "0.95"
    assert kpi["pvp"]["sub"] == "preço ÷ VPA (CVM 10/2026)"
    assert kpi["preco"]["sub"] == "data da cotação desconhecida"
    assert kpi["cotistas"]["valor"] == "12.345"
    assert kpi["patrimonio"]["valor"].endswith(" bi")
    assert kpi["vacancia"]["sub"] == "ref. 2026-11"
    assert kpi["liquidez"]["sub"] == "mediana de 6 meses"
    assert [x["codigo"] for x in out["detalhes"]] == ["fii.vacancia_fonte", "fii.liquidez_mediana_6m"]


def test_kpis_busca_papel_nao_aplica_vacancia_e_falta_vira_traco():
    d = pd.Series({"Tipo": "papel", "P/VP": None, "Cotistas": None, "Patrimonio": None})
    out = fii_tela.kpis_busca(d)
    kpi = {k["id"]: k for k in out["kpis"]}
    assert (kpi["vacancia"]["valor"], kpi["vacancia"]["sub"]) == ("n/a", "não se aplica (papel/FoF)")
    assert kpi["pvp"]["valor"] == kpi["cotistas"]["valor"] == kpi["patrimonio"]["valor"] == "—"
    assert kpi["liquidez"]["sub"] is None
    assert out["detalhes"] == []


def test_composicao_busca_e_fracao_e_classe_vazia_sai():
    d = pd.Series({"Pct_Imoveis": 0.9, "Pct_Papel": None, "Pct_Caixa": 0.1, "Pct_Fundos": float("nan")})
    assert fii_tela.composicao_busca(d) == {"Imóveis": 0.9, "Caixa": 0.1}


def test_resumo_imoveis_conta_regioes_e_soma_area():
    imoveis = pd.DataFrame([
        {"Região": "Sudeste", "Área_m2": 10000.0},
        {"Região": "Sudeste", "Área_m2": 20000.0},
        {"Região": None, "Área_m2": None},
    ])
    assert fii_tela.resumo_imoveis(pd.Series({"Num_Imoveis": None}), imoveis) == {
        "n": 3, "regioes": 1, "area": "30.000"}
    # Número declarado pelo fundo vale mais que a contagem da lista.
    assert fii_tela.resumo_imoveis(pd.Series({"Num_Imoveis": 7}), imoveis)["n"] == 7
    assert fii_tela.resumo_imoveis(pd.Series({"Num_Imoveis": None}), pd.DataFrame()) == {
        "n": 0, "regioes": 0, "area": "—"}
    assert fii_tela.imoveis_por_regiao(imoveis).to_dict() == {"Sudeste": 2}


def test_texto_sem_imoveis_igual_na_view_e_na_web():
    assert fii_tela.detem_imoveis("") and fii_tela.detem_imoveis("tijolo")
    assert not fii_tela.detem_imoveis("papel")
    web = fii_tela.texto_sem_imoveis("papel")
    assert fii_tela.texto_sem_imoveis("papel", "**") == web.replace("papel", "**papel**", 1)


def _marcado(tipo=pd.DataFrame, erro="query_failed"):
    vazio = tipo(dtype=object) if tipo is pd.Series else tipo()
    vazio.attrs["load_error"] = erro
    return vazio


def test_leitura_marcada_pelo_q_e_falha_nao_ausencia():
    import pytest

    assert fii_tela.leitura_falhou(_marcado())
    assert fii_tela.leitura_falhou(_marcado(pd.Series))
    assert not fii_tela.leitura_falhou(pd.DataFrame())
    assert not fii_tela.leitura_falhou(None)
    limpo = pd.DataFrame({"a": [1]})
    assert fii_tela.exigir_leitura(limpo) is limpo
    with pytest.raises(fii_tela.FalhaDeLeitura, match="database_unavailable"):
        fii_tela.exigir_leitura(_marcado(erro="database_unavailable"))


def test_resumo_dos_imoveis_em_falha_nao_vira_zero():
    ficha = pd.Series({"Num_Imoveis": None})
    assert fii_tela.resumo_imoveis(ficha, _marcado()) == {
        "n": "—", "regioes": "—", "area": "—"}
    ficha = pd.Series({"Num_Imoveis": 7})
    assert fii_tela.resumo_imoveis(ficha, _marcado())["n"] == 7
    # Vazio sem marca segue sendo carteira vazia.
    assert fii_tela.resumo_imoveis(pd.Series({"Num_Imoveis": None}),
                                   pd.DataFrame())["n"] == 0


def test_detalhe_do_fii_vazio_por_falha_guarda_a_marca(monkeypatch):
    """`load_fii_one` não pode trocar o vazio marcado do `_q` por um vazio limpo."""
    import core.market_read as mr

    monkeypatch.setattr(mr, "_q", lambda *a, **k: _marcado())
    mr.load_fii_one.clear()
    try:
        d = mr.load_fii_one("ZZZZ11")
        assert d.empty and fii_tela.leitura_falhou(d)
        monkeypatch.setattr(mr, "_q", lambda *a, **k: pd.DataFrame())
        mr.load_fii_one.clear()
        assert not fii_tela.leitura_falhou(mr.load_fii_one("ZZZZ11"))
    finally:
        mr.load_fii_one.clear()
