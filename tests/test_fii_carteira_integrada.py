"""Regras da Seleção integrada de FIIs em ``core.fii_carteira_integrada``.

A tela Streamlit e a API web leem as mesmas funções. Estes testes conferem
que a tela antiga continua a desenhar o mesmo texto e o mesmo HTML depois de
passar a delegar ao módulo comum. Dados sintéticos apenas.
"""

from __future__ import annotations

import pandas as pd
import pytest

from core import fii_carteira_integrada as fci
from views import fiis


def _kpi_html_esperado(card: dict) -> str:
    return fiis._kpi_html(card["label"], card["value"], sub=card["sub"],
                          sub_color=card["sub_color"], accent=card["accent"])


def test_aliases_da_tela_apontam_para_o_modulo_comum():
    assert fiis._universo_vazio_por_ausencia is fci.universo_vazio_por_ausencia
    assert fiis._mensagem_de_universo_vazio is fci.mensagem_de_universo_vazio
    assert fiis._avisos_de_cessao_de_protecao is fci.avisos_de_cessao_de_protecao
    assert fiis._universo_exibido is fci.universo_exibido
    assert fiis._aviso_de_tetos_inativos is fci.aviso_de_tetos_inativos
    assert fiis._aviso_de_concentracao_livre is fci.aviso_de_concentracao_livre
    assert fiis._posicao_no_ranking is fci.posicao_no_ranking
    assert fiis._fii_specific_metrics_frame is fci.fii_specific_metrics_frame
    assert fiis._enrich_portfolio_view is fci.enrich_portfolio_view
    assert fiis._portfolio_return_correlation is fci.portfolio_return_correlation


def test_card_de_renda_recorrente_tem_o_mesmo_html():
    casos = [
        {"recurrent_yield_12m": None, "trailing_yield_12m": 0.1},
        {"recurrent_yield_12m": 0.108, "recurrent_yield_coverage": 0.5,
         "trailing_yield_12m": 0.11},
        {"recurrent_yield_12m": 0.09, "recurrent_yield_coverage": 1.0,
         "trailing_yield_12m": None},
    ]
    for result in casos:
        card = fci.card_de_renda_recorrente(result)
        assert fiis._card_de_renda_recorrente(result) == _kpi_html_esperado(card)
    assert fci.card_de_renda_recorrente(casos[0])["value"] == "—"
    assert "50%" in fci.card_de_renda_recorrente(casos[1])["sub"]


def test_card_do_protocolo_pit_tem_o_mesmo_html():
    metricas = {"backtest": {"periods": 10, "concession_periods": 3,
                             "concession_period_fraction": 0.3}}
    for status in ("passed", "unvalidated"):
        card = fci.card_do_protocolo_pit(status, metricas)
        assert fiis._card_do_protocolo_pit(status, metricas) == _kpi_html_esperado(card)
        assert card["label"] == "Protocolo PIT"
        assert "com cessão" in card["value"]


def test_linhas_de_factibilidade_viram_tabelas_na_tela():
    result = {"feasibility_diagnostics": {
        "available_by_type": {"tijolo": 3, "papel": 1},
        "effective_type_bands": {"tijolo": {"min": 0.2, "max": 0.6}},
        "portfolio_limits": {"max_assets": 8, "min_assets": 4},
    }}
    categorias, controles = fci.linhas_de_factibilidade(result)
    tab_categorias, tab_controles = fiis._linhas_de_factibilidade(result)
    pd.testing.assert_frame_equal(tab_categorias, pd.DataFrame(categorias))
    pd.testing.assert_frame_equal(tab_controles, pd.DataFrame(controles))
    assert controles[0] == {"Limite aplicado": "Máximo de FIIs", "Valor": 8}
    assert [linha["Categoria"] for linha in categorias] == ["Tijolo", "Papel"]
    vazio, _ = fiis._linhas_de_factibilidade({})
    assert vazio.empty


def test_cenarios_usam_o_mesmo_rotulo():
    html = fiis._scenario_cards_html({"juros_altos": -0.02, "base": 0.01})
    assert fci.rotulo_de_cenario("juros_altos") == "Juros Altos"
    assert "Juros Altos" in html and "-2.0%" in html
    assert fci.cenarios({"base": 0.01}) == [{"nome": "Base", "impacto": 0.01}]


def test_textos_da_composicao_e_do_criterio():
    assert fci.texto_de_composicao(5, 0) == "5 elegíveis estritos"
    assert fci.texto_de_composicao(5, 2) == (
        "5 estritos + 2 readmitidos por cessão de proteção")
    assert fci.texto_do_criterio(parcial=False, pode_publicar=True).endswith(
        "Os destaques passaram pelos gates vigentes.")
    parcial = fci.texto_do_criterio(parcial=True, pode_publicar=False)
    assert "composição ajustada" in parcial
    assert parcial.endswith("Os destaques permanecem prioridades de diligência.")


def test_aviso_de_protecao_excedida_igual_ao_texto_da_tela():
    result = {"protecao_excedida": [
        {"ticker": "CCCC11", "peso_final": 0.12, "teto_spec": 0.08},
        {"ticker": "DDDD11", "peso_final": 0.10, "teto_spec": 0.08},
    ]}
    esperado = (
        "Proteção por opacidade cedida além do custo normal do spec: "
        + " ".join(
            f"{item['ticker']} — peso final {item['peso_final']:.1%} "
            f"acima do teto do spec de {item['teto_spec']:.1%}."
            for item in result["protecao_excedida"]
        )
    )
    assert fci.aviso_de_protecao_excedida(result) == esperado
    assert fci.aviso_de_protecao_excedida({}) == ""


def test_candidatos_da_correlacao_por_tipo_sem_repetir():
    pontuadas = (
        [{"ticker": f"X{i:03d}11", "tipo": "tijolo"} for i in range(15)]
        + [{"ticker": "CCCC11", "tipo": "papel"}, {"ticker": "CCCC11", "tipo": "papel"}]
    )
    candidatos = fci.candidatos_da_correlacao(pontuadas, max_assets=5)
    assert candidatos[:12] == [f"X{i:03d}11" for i in range(12)]
    assert candidatos[12:] == ["CCCC11"]


def test_explicacoes_parciais_trocam_o_papel_e_somam_ressalva():
    explicacoes = [{"role": "Peso dentro da banda tática de tijolo", "caveats": ["a"]}]
    fci.ajustar_explicacoes_parciais(explicacoes)
    assert explicacoes[0]["role"] == "Peso na parcela investida em tijolo"
    assert explicacoes[0]["caveats"][0] == "a"
    assert explicacoes[0]["caveats"][1].startswith("Composição parcial")


def test_linhas_de_exclusao_e_universo_vazio():
    elegibilidade = {"universe_count": 3,
                     "exclusion_counts": {"dy ausente": 2, "pvp ausente": 1}}
    assert fci.universo_vazio_por_ausencia(elegibilidade)
    assert "métrica ausente" in fci.mensagem_de_universo_vazio(elegibilidade)
    assert fci.linhas_de_exclusao(elegibilidade) == [
        {"Motivo": "dy ausente", "Fundos": 2}, {"Motivo": "pvp ausente", "Fundos": 1}]
    filtro = {"universe_count": 3, "exclusion_counts": {"liquidez baixa": 3}}
    assert not fci.universo_vazio_por_ausencia(filtro)
    assert "Relaxe os filtros" in fci.mensagem_de_universo_vazio(filtro)


def test_metricas_especificas_sem_dado_nao_viram_zero():
    entrada = pd.DataFrame([{"ticker": "FFFF11", "tipo": "fof",
                             "holdings": {"CCCC11": 1.0, "DDDD11": 1.0}}])
    quadro = fci.fii_specific_metrics_frame(entrada)
    linha = quadro.iloc[0]
    assert linha["Qtd. fundos"] == 2
    assert abs(linha["Divers. FoF"] - 0.5) < 1e-9
    assert pd.isna(linha["Vacância"])


def test_chave_da_montagem_ignora_procedencia_e_muda_com_o_dado():
    class _Entrada:
        attrs = {"snapshot_as_of": "2026-01-02"}

    base = dict(
        preferences={"correlation_penalty": 0.12, "scenario_provenance": {"selic": "a"}},
        portfolio_policy="politica", eligible_rows=[{"ticker": "CCCC11", "dy": 0.1}],
        candidatos_da_concessao=(), validation_status="passed",
        previous_weights={"CCCC11": 0.5}, macro_snapshot=None, inputs=_Entrada())
    chave = fci.chave_da_montagem(**base)
    assert chave == fci.chave_da_montagem(**base)
    outra_procedencia = dict(base, preferences={"correlation_penalty": 0.12,
                                                "scenario_provenance": {"selic": "b"}})
    assert fci.chave_da_montagem(**outra_procedencia) == chave
    outra_linha = dict(base, eligible_rows=[{"ticker": "CCCC11", "dy": 0.2}])
    assert fci.chave_da_montagem(**outra_linha) != chave
    assert fiis._chave_da_montagem is fci.chave_da_montagem


def _precos_sinteticos(colunas: dict[str, list[float]]) -> pd.DataFrame:
    n = len(next(iter(colunas.values())))
    return pd.DataFrame(colunas, index=pd.date_range("2023-01-31", periods=n, freq="ME"))


def test_mapa_de_correlacao_ordena_por_tipo_e_peso():
    """A ordem do mapa é a da tela: tipo, depois o maior peso."""
    weights = {"AAAA11": 0.2, "BBBB11": 0.5, "CCCC11": 0.3}
    tipos = {"AAAA11": "tijolo", "BBBB11": "tijolo", "CCCC11": "papel"}
    assert fci.ordem_da_correlacao(weights, tipos) == ["CCCC11", "BBBB11", "AAAA11"]
    precos = _precos_sinteticos({
        "AAAA11": [100 + j + (j % 3) for j in range(20)],
        "BBBB11": [100 + 2 * j - (j % 2) for j in range(20)],
        "CCCC11": [100 - j / 2 + (j % 4) for j in range(20)],
    })
    mapa = fci.mapa_de_correlacao(precos, weights, tipos)
    assert not mapa["sem_janela"]
    assert list(mapa["corr"].index) == ["CCCC11", "BBBB11", "AAAA11"]
    assert f"**{mapa['media']:.2f}**" in mapa["legenda"]
    assert mapa["legenda"].endswith("rosa indica maior correlação.")


def test_mapa_de_correlacao_sem_janela_comum_nao_tem_legenda():
    """Menos de 12 meses coincidentes: lacuna, sem média nem legenda."""
    weights = {"AAAA11": 0.5, "BBBB11": 0.5}
    precos = _precos_sinteticos({"AAAA11": [100 + j for j in range(6)],
                                 "BBBB11": [100 + 2 * j for j in range(6)]})
    mapa = fci.mapa_de_correlacao(precos, weights, None)
    assert mapa["sem_janela"] is True
    assert mapa["media"] is None and mapa["legenda"] is None


def _retornos_sinteticos(n: int = 24) -> pd.DataFrame:
    datas = pd.date_range("2023-01-31", periods=n, freq="ME")
    return pd.DataFrame({
        "AAAA11": [0.01 + 0.004 * ((j % 3) - 1) for j in range(n)],
        "BBBB11": [0.008 - 0.006 * ((j % 4) - 1.5) / 1.5 for j in range(n)],
        "CCCC11": [0.012 + 0.005 * ((j % 5) - 2) / 2 for j in range(n)],
    }, index=datas)


def _mercado_sintetico(n: int = 24) -> pd.DataFrame:
    datas = pd.date_range("2023-01-31", periods=n, freq="ME")
    return pd.DataFrame({"IFIX": [0.007 + 0.01 * ((j % 2) - .5) for j in range(n)],
                         "Universo": [0.006 + 0.002 * ((j % 3) - 1) for j in range(n)]},
                        index=datas)


def test_retrospectiva_vs_mercado_tem_os_quatro_cartoes_da_tela():
    weights = {"AAAA11": .5, "BBBB11": .3, "CCCC11": .2}
    retro = fci.retrospectiva_vs_mercado(weights, _retornos_sinteticos(), _mercado_sintetico())
    assert [c["label"] for c in retro["cards"]] == [
        "Seleção atual", "IFIX", "Mercado (mediana)", "vs. IFIX"]
    assert retro["meses"] == 24
    assert retro["cards"][0]["sub"] == "a.a. · 24 meses"
    carteira = sum(_retornos_sinteticos()[t] * w for t, w in weights.items())
    anos = 24 / 12
    esperado = (1 + float((1 + carteira).prod() - 1)) ** (1 / anos) - 1
    assert retro["cards"][0]["value"] == f"{esperado:.1%}"
    ifix = _mercado_sintetico()["IFIX"]
    assert retro["ifix_volatilidade"] == pytest.approx(float(ifix.std(ddof=0) * 12 ** .5))


def test_retrospectiva_vs_mercado_some_com_menos_de_seis_meses():
    weights = {"AAAA11": .5, "BBBB11": .5}
    assert fci.retrospectiva_vs_mercado(weights, _retornos_sinteticos(5),
                                        _mercado_sintetico(5)) is None


def test_retrospectiva_sem_mercado_mostra_traco():
    weights = {"AAAA11": .5, "BBBB11": .5}
    retro = fci.retrospectiva_vs_mercado(weights, _retornos_sinteticos(), pd.DataFrame())
    assert [c["value"] for c in retro["cards"][1:]] == ["—", "—", "—"]
    assert retro["ifix_volatilidade"] is None


def test_curva_de_risco_tem_legenda_e_referencia_do_ifix():
    weights = {"AAAA11": .5, "BBBB11": .3, "CCCC11": .2}
    curva = fci.curva_de_risco(_retornos_sinteticos(), weights, 0.05)
    assert curva["sem_historico"] is False
    assert [p["n"] for p in curva["pontos"]] == [1, 2, 3]
    assert curva["referencia"] == {"valor": pytest.approx(5.0), "rotulo": "Vol. IFIX 5.0%"}
    assert curva["legenda"].startswith(
        "Efeito incremental da diversificação na mesma janela comum de 24 meses.")
    assert "Número efetivo:" in curva["legenda"] and curva["legenda"].endswith("de 3.")


def test_curva_de_risco_sem_historico():
    curva = fci.curva_de_risco(pd.DataFrame(), {"AAAA11": 1.0}, None)
    assert curva == {"sem_historico": True, "pontos": [], "referencia": None, "legenda": None}
