"""Regras puras da tela Portfólio Global (core/portfolio_global_tela.py).

Dados sintéticos: o repositório é público. A web (API) e o Streamlit usam
estas mesmas funções; o teste de equivalência no fim garante que a view
não guardou uma cópia própria.
"""
from __future__ import annotations

from core import portfolio_global_tela as tela
from core.global_portfolio import concentration, metrics
from core.global_portfolio.aggregate import montar_posicoes
from views import portfolio_global


def _snaps() -> dict:
    return {
        "b3": {
            "AAAA3": {"identity": {"symbol": "AAAA3", "name": "Alfa SA",
                                   "sector": "Financeiro"},
                      "metrics": {"weight": 0.6, "P/L": 10.0, "P/VP": 2.0,
                                  "DY": 0.05, "score": 70.0}},
            "BBBB4": {"identity": {"symbol": "BBBB4", "name": "Beta SA",
                                   "sector": "Setor Inexistente"},
                      "metrics": {"weight": 0.4, "P/L": 20.0, "P/VP": 1.0,
                                  "DY": 0.10, "score": 50.0}},
        },
        "fii": {
            "CCCC11": {"identity": {"symbol": "CCCC11", "name": "Fundo C",
                                    "sector": "Logística"},
                       "metrics": {"weight": 1.0, "pvp": 1.0, "dy_12m": 0.08}},
        },
        "us": {
            "USAA": {"identity": {"symbol": "USAA", "name": "Usa A Inc",
                                  "sector": "Tecnologia"},
                     "metrics": {"weight": 1.0, "pe": 25.0, "entry_score": 80.0}},
        },
    }


_ALVOS = {"b3": 0.5, "fii": 0.25, "us": 0.25}


def test_sem_snapshot_vira_indisponivel_com_o_motivo_nos_avisos():
    r = tela.montar_leitura({"b3": {}, "fii": {}, "us": {}}, _ALVOS)
    assert r == {"info": tela.MSG_INDISPONIVEL, "avisos": [tela.MSG_SEM_SNAPSHOT],
                 "detalhes": []}


def test_sem_alvo_mostra_o_pedido_de_alocacao():
    r = tela.montar_leitura(_snaps(), {})
    assert r == {"info": tela.MSG_SEM_ALVO, "avisos": [], "detalhes": []}


def test_concentracao_igual_ao_resumo_do_core():
    snaps = _snaps()
    df = montar_posicoes(snaps, _ALVOS)
    resumo = concentration.resumo(df)
    r = tela.montar_leitura(snaps, _ALVOS)
    cartoes = {c["id"]: c for c in r["concentracao"]}
    assert list(cartoes) == ["posicoes", "setores", "paises", "classes", "gini"]
    for ident, _titulo, dim, cor in tela.CARTOES_CONCENTRACAO:
        assert cartoes[ident]["valor"] == tela.fmt(resumo[dim]["numero_efetivo"], casas=1)
        assert cartoes[ident]["detalhe"] == tela.delta_concentracao(dim, resumo[dim])
        assert cartoes[ident]["cor"] == cor
        assert cartoes[ident]["ajuda"] == tela.AJUDA_EFETIVO
    assert cartoes["gini"]["valor"] == tela.fmt(concentration.gini(df["weight_global"]),
                                                casas=2)
    assert cartoes["gini"]["detalhe"] is None


def test_top_n_so_os_que_cabem_na_carteira():
    r = tela.montar_leitura(_snaps(), _ALVOS)
    assert [c["titulo"] for c in r["top_n"]] == ["Top 1", "Top 3"]
    df = montar_posicoes(_snaps(), _ALVOS)
    assert r["top_n"][1]["valor"] == tela.fmt(concentration.top_n(df, 3) * 100, "%", casas=1)
    assert r["top_n"][0]["ajuda"] == tela.ajuda_top_n(1)


def test_metricas_e_cobertura_vao_para_avisos_ou_detalhes():
    snaps = _snaps()
    df = montar_posicoes(snaps, _ALVOS)
    r = tela.montar_leitura(snaps, _ALVOS)
    cartoes = {c["id"]: c for c in r["metricas"]["cartoes"]}
    assert cartoes["pl"]["valor"] == tela.fmt(metrics.valuation_agregado(df, "pe").valor)
    assert cartoes["pvp"]["valor"] == tela.fmt(metrics.valuation_agregado(df, "pvp").valor)
    dy = metrics.dy_consolidado(df)
    assert cartoes["dy"]["valor"] == tela.fmt(tela.fracao_para_percentual(dy.valor), "%")
    assert r["metricas"]["nota"] == tela.NOTA_METRICAS

    for rotulo, m in (("P/L agregado", metrics.valuation_agregado(df, "pe")),
                      ("P/VP agregado", metrics.valuation_agregado(df, "pvp")),
                      ("Dividend yield", dy)):
        texto = f"{rotulo}: {tela.detalhe_cobertura(m)}"
        destino = r["avisos"] if tela.cobertura_e_restricao(m) else r["detalhes"]
        assert texto in destino


def test_qualidade_por_classe_com_cobertura():
    snaps = _snaps()
    df = montar_posicoes(snaps, _ALVOS)
    r = tela.montar_leitura(snaps, _ALVOS)
    por_classe = metrics.qualidade_por_classe(df)
    assert [i["id"] for i in r["qualidade"]["itens"]] == sorted(por_classe)
    assert r["qualidade"]["vazio"] is None
    assert r["qualidade"]["nota"] == tela.NOTA_QUALIDADE
    todos = r["avisos"] + r["detalhes"]
    assert any(t.startswith("Qualidade ") for t in todos)


def test_qualidade_sem_score_mostra_traco_como_no_streamlit():
    snaps = _snaps()
    for classe in snaps.values():
        for payload in classe.values():
            payload["metrics"].pop("score", None)
            payload["metrics"].pop("entry_score", None)
    r = tela.montar_leitura(snaps, _ALVOS)
    assert [i["valor"] for i in r["qualidade"]["itens"]] == ["—", "—", "—"]
    assert r["qualidade"]["vazio"] is None
    sem_dado = [t for t in r["avisos"] if t.startswith("Qualidade ")]
    assert len(sem_dado) == 3


def test_setor_sem_mapa_entra_nos_avisos():
    r = tela.montar_leitura(_snaps(), _ALVOS)
    assert tela.texto_setores_sem_mapa([("b3", "Setor Inexistente")]) in r["avisos"]


def test_classe_com_alvo_e_sem_posicao_entra_nos_avisos():
    snaps = _snaps()
    snaps["us"] = {}
    r = tela.montar_leitura(snaps, _ALVOS)
    assert any("Empresas Americanas" in a for a in r["avisos"])


def test_composicao_por_classe_ordem_e_textos():
    snaps = _snaps()
    df = montar_posicoes(snaps, _ALVOS)
    r = tela.montar_leitura(snaps, _ALVOS, total_brl=100000.0)
    secoes = tela.secoes_por_classe(montar_posicoes(snaps, _ALVOS, total_brl=100000.0))
    classes = r["composicao"]["classes"]
    assert [c["id"] for c in classes] == [s[0] for s in secoes]
    b3 = next(c for c in classes if c["id"] == "b3")
    assert b3["titulo"] == tela.titulo_de_classe("b3", 0.5, 2)
    assert [a["symbol"] for a in b3["ativos"]] == ["AAAA3", "BBBB4"]
    aaaa = b3["ativos"][0]
    linha = df[df["symbol"] == "AAAA3"].iloc[0]
    assert aaaa["peso"] == tela.fmt(linha["weight_global"] * 100, "%", casas=2)
    assert aaaa["peso_num"] == linha["weight_global"]
    assert "Alfa SA" in aaaa["apoio"]
    assert aaaa["logo"] == tela.logo_url_ativo("b3", "AAAA3")


def test_titulo_de_classe_sem_marcacao_e_com_plural():
    assert tela.titulo_de_classe("fii", 0.25, 1) == "FIIs · 25,0% do patrimônio · 1 ativo"
    assert tela.titulo_de_classe("b3", 0.5, 2).endswith("2 ativos")


def test_tabelas_de_setor_e_pais():
    snaps = _snaps()
    df = montar_posicoes(snaps, _ALVOS)
    setores = tela.tabela_por_setor(df)
    assert list(setores.columns) == ["Setor", "Peso %", "Ativos"]
    assert round(setores["Peso %"].sum(), 2) == 100.0
    paises = tela.tabela_por_pais(df)
    assert list(paises.columns) == ["País", "Peso %", "Ativos"]
    r = tela.montar_leitura(snaps, _ALVOS)
    linhas = r["composicao"]["setores"]
    assert [lin["rotulo"] for lin in linhas] == list(setores["Setor"])
    assert [lin["peso"] for lin in linhas] == list(setores["Peso %"])
    assert [lin["n_ativos"] for lin in linhas] == list(setores["Ativos"])


def test_divisao_soma_cem_e_tem_as_mesmas_linhas_da_composicao():
    r = tela.montar_leitura(_snaps(), _ALVOS)
    divisao = {d["id"]: d["fatias"] for d in r["divisao"]}
    assert list(divisao) == ["classes", "setores", "paises"]
    # Cada pizza tem o cartão "efetivo" da mesma dimensão.
    assert set(divisao) <= {c["id"] for c in r["concentracao"]}
    for fatias in divisao.values():
        assert abs(sum(f["valor"] for f in fatias) - 100) < 0.1
    assert len(divisao["classes"]) == len(r["composicao"]["classes"])
    assert ([(f["nome"], f["valor"]) for f in divisao["paises"]]
            == [(p["rotulo"], p["peso"]) for p in r["composicao"]["paises"]])


def test_fatias_da_pizza_junta_as_menores_sem_perder_peso():
    linhas = [{"rotulo": f"S{i}", "peso": float(p), "n_ativos": 1}
              for i, p in enumerate([5, 30, 20, 15, 10, 8, 7, 3, 2])]
    fatias = tela.fatias_da_pizza([*linhas, {"rotulo": None, "peso": None, "n_ativos": 1}])
    assert len(fatias) == tela.MAX_FATIAS
    assert fatias[0] == {"nome": "S1", "valor": 30.0}
    assert fatias[-1] == {"nome": "Demais (3)", "valor": 10.0}
    assert sum(f["valor"] for f in fatias) == 100.0
    assert len(tela.fatias_da_pizza(linhas[:7])) == 7


def test_classe_sem_carteira_vira_fatia_e_nao_infla_as_outras():
    r = tela.montar_leitura({**_snaps(), "us": {}}, _ALVOS)
    for d in r["divisao"]:
        assert d["fatias"][-1] == {"nome": tela.FATIA_SEM_POSICAO, "valor": 25.0,
                                   "cor": "var(--cor-neutro)"}
        assert abs(sum(f["valor"] for f in d["fatias"]) - 100) < 0.1
    paises = {f["nome"]: f["valor"] for f in r["divisao"][2]["fatias"]}
    assert paises["BR"] == r["composicao"]["paises"][0]["peso"] == 75.0


def test_carteira_completa_nao_tem_fatia_sem_posicao():
    r = tela.montar_leitura(_snaps(), _ALVOS)
    assert all(f["nome"] != tela.FATIA_SEM_POSICAO for d in r["divisao"] for f in d["fatias"])


def test_carregar_snapshots_chama_cada_classe():
    vistos = []

    def carregar(classe):
        vistos.append(classe)
        return {}

    r = tela.carregar_snapshots(carregar)
    assert sorted(vistos) == ["b3", "fii", "us"]
    assert r == {"b3": {}, "fii": {}, "us": {}}


def test_view_usa_as_funcoes_do_core():
    """Regra dos gêmeos: uma só cópia de cada regra."""
    assert portfolio_global._fmt is tela.fmt
    assert portfolio_global._logo_url_ativo is tela.logo_url_ativo
    assert portfolio_global._setores_sem_mapa is tela.setores_sem_mapa
    assert portfolio_global._e_erro_de_tabela_ausente is tela.e_erro_de_tabela_ausente
    assert portfolio_global.estado_vazio is tela.estado_vazio
    assert portfolio_global.top_ns_a_exibir is tela.top_ns_a_exibir
    assert portfolio_global.secoes_por_classe is tela.secoes_por_classe
    assert portfolio_global.texto_de_apoio_do_ativo is tela.texto_de_apoio_do_ativo
    assert portfolio_global.mensagem_de_erro_ao_carregar is tela.mensagem_de_erro_ao_carregar


def test_titulo_da_view_e_o_do_core_com_marcacao():
    assert portfolio_global._titulo_de_classe("b3", 0.5, 2) == (
        "##### " + tela.titulo_de_classe("b3", 0.5, 2))
