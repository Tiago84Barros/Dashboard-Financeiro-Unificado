"""Seleção integrada de FIIs na API web (etapa 7c2). Dado sintético.

As regras são conferidas nos testes de ``core.fii_integrated_model`` e afins.
Aqui se confere o caminho gêmeo da tela ``views.fiis._carteira_integrada``:
as mesmas ``preferences`` dos controles da tela, a mesma composição por tipo,
a montagem de ponta a ponta com um universo sintético, os estados de falha,
os limites das entradas e o que a API não pode fazer (gravar lacuna ou a
carteira).
"""
from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

import api.fiis_carteira_integrada as integrada
from api.main import app
from core.macro_cenario import CenarioObservado
from tests.fii_rich_preview import synthetic_rows
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from views import fiis as view

# views.fiis é importado no topo, antes de qualquer monkeypatch: o `from
# design.lacunas import aviso_lacuna` feito durante um teste com a escrita de
# lacuna proibida prenderia a função falsa no módulo para o resto da suíte.

cliente = TestClient(app, base_url="http://127.0.0.1")

OBSERVADO = CenarioObservado(ano=2025, selic=15.0, ipca=4.0, fonte="fixture sintética")


def _padrao_params() -> dict:
    spec = integrada.montar_spec_integrada()
    params = {c["chave"]: c["padrao"] for c in spec["carteira"]}
    params["incerteza_pct"] = spec["incerteza"]["padrao"]
    params.update({c["chave"]: c["padrao"] for c in spec["macro"]})
    params["macro_mode"] = spec["macro_modo_padrao"]
    return params


def _prefs(**troca) -> dict:
    valores = {**_padrao_params(), "pvp_abaixo_1": False, "regioes": False,
               "imoveis": False, "multicategoria": False, **troca}
    return integrada.preferencias(**valores, observado=OBSERVADO)


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    integrada._limpar_cache_integrada()
    monkeypatch.setattr(integrada, "cenario_observado", lambda: OBSERVADO)
    yield
    integrada._limpar_cache_integrada()


def _universo(monkeypatch, modo: str = "full", parcial: bool = False):
    """O mesmo universo sintético do preview da tela (``tests/fii_rich_preview``)."""
    rows = synthetic_rows(modo)
    datas = pd.date_range("2022-01-31", periods=36, freq="ME")
    precos = pd.DataFrame(
        {r["ticker"]: [100 + i + j for j in range(36)] for i, r in enumerate(rows)}
        | {"XFIX11": [100 + j for j in range(36)], "BOVA11": [100 - j / 10 for j in range(36)]},
        index=datas)
    gravou: list[str] = []
    monkeypatch.setattr(integrada._mr, "load_fii_methodology_inputs",
                        lambda *_a, **_k: pd.DataFrame(rows))
    monkeypatch.setattr(integrada._mr, "load_fii_validation_status", lambda *_a: {})
    monkeypatch.setattr(integrada._mr, "load_precos_mensais",
                        lambda tickers: precos.reindex(columns=list(tickers)))
    monkeypatch.setattr(integrada, "apply_integrated_eligibility",
                        lambda linhas, *_a, **_k: (list(linhas), {
                            "eligible_count": len(linhas),
                            "universe_count": len(rows), "policy": {}}))
    monkeypatch.setattr(integrada, "score_fiis_by_type", lambda linhas, **_k: linhas)
    monkeypatch.setattr(integrada, "get_macro_source", lambda: None)
    monkeypatch.setattr(integrada, "evaluate_publication_gate",
                        lambda *_a, **_k: SimpleNamespace(
                            median_confidence=.9, can_publish_recommendation=False,
                            reasons=["PIT pendente"]))
    monkeypatch.setattr("core.fii_portfolio_model.load_active_fii_portfolio_model",
                        lambda: {})

    def _avaliar(tk):
        raise RuntimeError("avaliação sintética indisponível")
    monkeypatch.setattr(integrada, "_avaliar", _avaliar)
    for nome in ("save_fii_portfolio_model", "restore_fii_portfolio_model"):
        monkeypatch.setattr(f"core.fii_portfolio_model.{nome}",
                            lambda *_a, _n=nome, **_k: gravou.append(_n))
    if parcial:
        def _forca_parcial(*_a, **kwargs):
            kwargs["optimizer_kwargs"](rows)
            return {"items": [], "blockers": ["Metas estritas inviáveis (teste)"]}
        monkeypatch.setattr(integrada, "montar_carteira_com_concessao", _forca_parcial)
    return rows, gravou


# ------------------------------------------------------------------ controles

def _preferences_da_tela(monkeypatch, **widgets) -> dict:
    """Roda ``_integrated_preference_controls`` no AppTest e devolve o dict."""
    monkeypatch.setattr(view, "_cenario_macro_observado", lambda: OBSERVADO)
    # A tela registra lacuna; a trava da fixture vale só para a API.
    for alvo in ("design.lacunas.registrar_lacuna", "core.lacunas.registrar_lacuna",
                 "design.lacunas.aviso_lacuna"):
        monkeypatch.setattr(alvo, lambda *_a, **_k: None)

    def script():
        import streamlit as st

        import views.fiis as v
        st.session_state["prefs"] = v._integrated_preference_controls()

    at = AppTest.from_function(script)
    at.run()
    for chave, valor in widgets.items():
        alvo = [w for w in at.number_input if w.key == chave]
        alvo[0].set_value(valor)
    if widgets:
        at.run()
    assert not at.exception
    return at.session_state["prefs"]


def test_preferences_iguais_as_da_tela_no_padrao(monkeypatch):
    tela = _preferences_da_tela(monkeypatch)
    api = _prefs()
    assert api == tela


def test_premissa_do_usuario_tem_a_mesma_procedencia_da_tela(monkeypatch):
    tela = _preferences_da_tela(monkeypatch, fii_pref_integrated_selic=11.0)
    api = _prefs(selic=11.0)
    assert api["scenario_provenance"] == tela["scenario_provenance"]
    assert api["scenario"] == tela["scenario"]
    assert api["scenario_provenance"]["selic"] != _prefs()["scenario_provenance"]["selic"]


def test_preferencias_recusa_valor_fora_da_faixa():
    with pytest.raises(ValueError):
        _prefs(n_ativos=30)
    with pytest.raises(ValueError):
        _prefs(selic=float("nan"))
    with pytest.raises(ValueError):
        _prefs(macro_mode="agressivo")


def test_spec_traz_os_textos_da_tela():
    r = cliente.get("/api/fiis/carteira/integrada")
    assert r.status_code == 200
    spec = r.json()
    assert spec["titulo_carteira"] == "⚙️ Carteira e elegibilidade"
    assert spec["titulo_macro"] == "🌐 Cenário macroeconômico e estresse"
    assert spec["macro_modo_rotulo"] == "Uso do histórico macro nos pesos"
    assert spec["macro_modo_padrao"] == "moderate"
    assert [m["valor"] for m in spec["macro_modos"]] == ["fundamental", "moderate", "scenario"]
    macro = {c["chave"]: c["padrao"] for c in spec["macro"]}
    assert macro["selic"] == OBSERVADO.padrao_selic
    assert macro["ipca"] == OBSERVADO.ipca


def test_rota_recusa_entrada_fora_da_faixa():
    assert cliente.get("/api/fiis/carteira/integrada/montar",
                       params={"n_ativos": 30}).status_code == 422
    assert cliente.get("/api/fiis/carteira/integrada/montar",
                       params={"selic": 45}).status_code == 422
    r = cliente.get("/api/fiis/carteira/integrada/montar",
                    params={"macro_mode": "agressivo"})
    assert r.status_code == 422
    assert "macro" in r.json()["detail"]


def test_rota_sem_cenario_usa_o_padrao_observado(monkeypatch):
    recebido: list[dict] = []
    monkeypatch.setattr(integrada, "montar_integrada",
                        lambda prefs: recebido.append(prefs) or {"ok": True})
    r = cliente.get("/api/fiis/carteira/integrada/montar")
    assert r.status_code == 200
    assert recebido[0] == _prefs()
    r = cliente.get("/api/fiis/carteira/integrada/montar",
                    params={"acompanhamento": "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"})
    assert r.status_code == 200
    assert recebido[1] == _prefs()


# ----------------------------------------------------------------- composição

def test_composicao_igual_a_do_grafico_da_tela():
    items = [{"tipo": "tijolo", "weight": .3}, {"tipo": "papel", "weight": .25},
             {"tipo": "tijolo", "weight": .15}, {"tipo": "fof", "weight": .1}]
    result = {"unallocated_weight": .2}
    linhas = integrada._composicao(items, result, parcial=True)
    pf = pd.DataFrame([{"tipo": i["tipo"], "peso": i["weight"]} for i in items]
                      + [{"tipo": "Não alocado", "peso": .2}])
    esperado = (pf.groupby("tipo")["peso"].sum() * 100).sort_values(ascending=True)
    assert [x["tipo"] for x in linhas] == list(esperado.index)
    assert [x["valor"] for x in linhas] == pytest.approx(list(esperado.values))
    assert [x["texto"] for x in linhas] == [f"{v:.0f}%" for v in esperado.values]
    sem_livre = integrada._composicao(items, result, parcial=False)
    assert "Não alocado" not in [x["tipo"] for x in sem_livre]


# ------------------------------------------------------------------- montagem

def test_montagem_completa_com_universo_sintetico(monkeypatch):
    rows, gravou = _universo(monkeypatch, "full")
    out = integrada.montar_integrada(_prefs())
    assert out["falha"] is None and out["erro"] is None
    assert out["exclusao"] is None  # só aparece quando nenhum fundo passa
    tickers = {r["ticker"] for r in rows}
    linhas = out["tabela"]["linhas"]
    assert linhas and {linha["Ticker"] for linha in linhas} <= tickers
    assert sum(linha["Peso"] for linha in linhas) == pytest.approx(1.0, abs=1e-6)
    assert len(out["kpis"]) == 6 and len(out["gate"]) == 2
    assert out["publicavel"] == {"ok": False, "texto": "Rascunho não publicável."}
    assert any("PIT pendente" in d for d in out["detalhes"])
    assert [c["label"] for c in out["gate"]] == [
        "Prontidão do universo da carteira", "Confiança mediana do universo"]
    assert any("Camada macro indisponível" in a for a in out["avisos"])
    assert out["composicao"]["titulo"] == "Composição por tipo (%)"
    assert out["cenarios"]["itens"] and out["criterio"]["texto"]
    assert len(out["explicacoes"]) == len(linhas)
    # A avaliação que falha não veta, mas é nomeada pelo portão.
    assert out["portao"] is not None
    assert gravou == []


def test_montagem_guarda_para_o_botao_a_mesma_carteira_da_tela(monkeypatch):
    """O bloco ``gravacao`` leva o id da carteira mostrada e os motivos que a
    tela do Streamlit pediria para confirmar; nada é gravado na montagem."""
    from api import fiis_gravacao
    from core import fii_carteira_gravacao as fgr
    fiis_gravacao.limpar()
    _, gravou = _universo(monkeypatch, "full")
    out = integrada.montar_integrada(_prefs())
    bloco = out["gravacao"]
    assert bloco is not None and "PIT pendente" in bloco["motivos"]
    assert bloco["textos"]["botao"] == fgr.ROTULO_SALVAR
    assert "titulo_motivos" not in bloco["textos"]
    guardado = fiis_gravacao.ler(bloco["execucao"])
    assert sorted(i["ticker"] for i in guardado["port"]) == sorted(
        linha["Ticker"] for linha in out["tabela"]["linhas"])
    assert guardado["params"]["metodo"] == fgr.METODO_INTEGRADO
    assert guardado["motivos"] == bloco["motivos"]
    assert gravou == []
    fiis_gravacao.limpar()


def test_montagem_parcial_mostra_a_tentativa_e_o_nao_alocado(monkeypatch):
    _, gravou = _universo(monkeypatch, "partial", parcial=True)
    out = integrada.montar_integrada(_prefs())
    assert out["factibilidade"]["subtitulo"] == "Detalhamento da inviabilidade da carteira"
    if out["tabela"] is not None:
        assert out["alocacao"] is not None and out["nota_parcial"]
        tipos = [x["tipo"] for x in out["composicao"]["linhas"]]
        assert "Não alocado" in tipos or out["alocacao"][1]["value"] == "0.0%"
    else:
        assert out["revisao"] is not None
        exp = out["revisao"]["exportacao"]
        assert exp["arquivo"] == "fii_review_composicao.json"
        assert exp["conteudo"]["can_publish"] is False
    assert gravou == []


def test_montagem_guarda_o_resultado_para_os_mesmos_controles(monkeypatch):
    _universo(monkeypatch, "full")
    chamadas: list[int] = []
    original = integrada.montar_carteira_com_concessao

    def contar(*a, **k):
        chamadas.append(1)
        return original(*a, **k)
    monkeypatch.setattr(integrada, "montar_carteira_com_concessao", contar)
    primeira = integrada.montar_integrada(_prefs())
    n = len(chamadas)
    segunda = integrada.montar_integrada(_prefs())
    assert len(chamadas) == n
    assert segunda["tabela"] == primeira["tabela"]


def test_vitrine_que_falha_vira_falha_nomeada(monkeypatch):
    vazio = pd.DataFrame()
    vazio.attrs.update({"fonte": "supabase", "erro": "OperationalError"})
    monkeypatch.setattr(integrada._mr, "load_fii_methodology_inputs", lambda *_a, **_k: vazio)
    out = integrada.montar_integrada(_prefs())
    assert out["falha"] is not None and out["falha"]["titulo"]
    assert out["tabela"] is None and out["detalhes"]


def test_erro_inesperado_vira_aviso_e_nao_some(monkeypatch):
    def quebra(*_a, **_k):
        raise RuntimeError("falha sintética")
    monkeypatch.setattr(integrada._mr, "load_fii_methodology_inputs", quebra)
    out = integrada.montar_integrada(_prefs())
    assert integrada.AVISO_FALHA_INESPERADA in out["avisos"]
    assert out["detalhes"] == ["Montagem da Seleção integrada: RuntimeError."]


def test_api_nao_grava_nem_registra_lacuna():
    import inspect
    fonte = inspect.getsource(integrada)
    for nome in ("registrar_lacuna", "aviso_lacuna", "detalhe_tecnico",
                 "registrar_limitacoes", "falha_de_acao", "save_fii_portfolio_model",
                 "restore_fii_portfolio_model", "_salvar_carteira_modelo_fii",
                 "persist_validation_run"):
        assert f"{nome}(" not in fonte, nome
    assert "import streamlit" not in fonte and "from streamlit" not in fonte


def test_montagem_traz_o_mesmo_mapa_de_correlacao_da_tela(monkeypatch):
    """O mapa da web sai da mesma conta e dos mesmos preços da tela."""
    _universo(monkeypatch, "full")
    out = integrada.montar_integrada(_prefs())
    corr = out["correlacao"]
    assert corr["titulo"] == "Correlação entre os FIIs selecionados"
    pesos = {linha["Ticker"]: linha["Peso"] for linha in out["tabela"]["linhas"]}
    assert set(corr["ativos"]) == set(pesos)
    assert len(corr["valores"]) == len(corr["ativos"])
    assert corr["vazio"] is None
    assert corr["legenda"].startswith("Correlação dos retornos totais mensais.")
    assert corr["detalhe"] and all(linha[i] == 1.0 for i, linha in enumerate(corr["valores"]))


def test_correlacao_sem_janela_vira_texto_da_lacuna(monkeypatch):
    monkeypatch.setattr(integrada._mr, "load_precos_mensais",
                        lambda tickers: pd.DataFrame(
                            {t: [100.0 + j for j in range(5)] for t in tickers},
                            index=pd.date_range("2024-01-31", periods=5, freq="ME")))
    corr = integrada._correlacao(integrada._mapa([{"ticker": "AAAA11", "weight": .5, "tipo": "tijolo"},
                                  {"ticker": "BBBB11", "weight": .5, "tipo": "papel"}]))
    assert corr["vazio"] == integrada._fci.CORRELACAO_SEM_JANELA
    assert corr["ativos"] == [] and corr["valores"] == [] and corr["legenda"] is None


def test_correlacao_da_api_igual_a_conta_do_core(monkeypatch):
    datas = pd.date_range("2023-01-31", periods=18, freq="ME")
    precos = pd.DataFrame({"AAAA11": [100 + j + (j % 3) for j in range(18)],
                           "BBBB11": [100 + 2 * j - (j % 2) for j in range(18)]}, index=datas)
    monkeypatch.setattr(integrada._mr, "load_precos_mensais",
                        lambda tickers: precos.reindex(columns=list(tickers)))
    items = [{"ticker": "AAAA11", "weight": .4, "tipo": "tijolo"},
             {"ticker": "BBBB11", "weight": .6, "tipo": "tijolo"}]
    corr = integrada._correlacao(integrada._mapa(items))
    mapa = integrada._fci.mapa_de_correlacao(precos, {"AAAA11": .4, "BBBB11": .6},
                                             {"AAAA11": "tijolo", "BBBB11": "tijolo"})
    assert corr["ativos"] == ["BBBB11", "AAAA11"] == list(mapa["corr"].index)
    assert corr["valores"] == [[round(float(v), 4) for v in linha]
                               for linha in mapa["corr"].to_numpy()]
    assert corr["legenda"] == mapa["legenda"]


def test_montagem_traz_os_diagnosticos_da_tela(monkeypatch):
    """Retrospectiva vs. mercado e curva de risco saem da mesma conta da tela."""
    _universo(monkeypatch, "full")
    datas = pd.date_range("2022-01-31", periods=36, freq="ME")
    mercado = pd.DataFrame({"IFIX": [0.006 + 0.004 * ((j % 3) - 1) for j in range(36)],
                            "Universo": [0.005 + 0.002 * ((j % 2) - .5) for j in range(36)]},
                           index=datas)
    monkeypatch.setattr(integrada._mr, "load_mercado_retorno_mensal", lambda: mercado)
    out = integrada.montar_integrada(_prefs())
    diag = out["diagnosticos"]
    retro, curva = diag["retrospectiva"], diag["curva"]
    assert retro["titulo"] == "Retrospectiva da seleção vs. mercado"
    assert [c["label"] for c in retro["cards"]] == [
        "Seleção atual", "IFIX", "Mercado (mediana)", "vs. IFIX"]
    assert "detalhe" not in retro
    assert curva["titulo"] == "Risco × número de fundos" and curva["vazio"] is None
    assert curva["referencia"]["rotulo"].startswith("Vol. IFIX ")
    assert "legenda" not in curva
    pesos = {linha["Ticker"]: linha["Peso"] for linha in out["tabela"]["linhas"]}
    assert [p["n"] for p in curva["pontos"]] == list(range(1, len(curva["pontos"]) + 1))
    assert len(curva["pontos"]) <= len(pesos)


def test_diagnosticos_da_api_iguais_a_conta_do_core(monkeypatch):
    datas = pd.date_range("2023-01-31", periods=18, freq="ME")
    retornos = pd.DataFrame({"AAAA11": [0.01 + 0.003 * ((j % 3) - 1) for j in range(18)],
                             "BBBB11": [0.008 - 0.004 * ((j % 2) - .5) for j in range(18)]},
                            index=datas)
    mercado = pd.DataFrame({"IFIX": [0.007 + 0.005 * ((j % 2) - .5) for j in range(18)],
                            "Universo": [0.006] * 18}, index=datas)
    monkeypatch.setattr(integrada._mr, "load_mercado_retorno_mensal", lambda: mercado)
    items = [{"ticker": "AAAA11", "weight": .4, "tipo": "tijolo"},
             {"ticker": "BBBB11", "weight": .6, "tipo": "tijolo"}]
    diag = integrada._diagnosticos(items, retornos)
    pesos = {"AAAA11": .4, "BBBB11": .6}
    retro = integrada._fci.retrospectiva_vs_mercado(pesos, retornos, mercado)
    curva = integrada._fci.curva_de_risco(retornos, pesos, retro["ifix_volatilidade"])
    assert diag["retrospectiva"]["cards"] == retro["cards"]
    assert diag["curva"]["pontos"] == [{"n": p["n"], "vol": round(p["vol"], 4)}
                                       for p in curva["pontos"]]
    assert diag["curva"]["referencia"] == curva["referencia"]


def test_diagnosticos_sem_historico_viram_texto_da_lacuna(monkeypatch):
    monkeypatch.setattr(integrada._mr, "load_mercado_retorno_mensal", lambda: pd.DataFrame())
    diag = integrada._diagnosticos([{"ticker": "AAAA11", "weight": 1.0, "tipo": "tijolo"}],
                                   pd.DataFrame())
    assert diag["retrospectiva"] is None
    assert diag["curva"]["vazio"] == integrada._fci.CURVA_RISCO_SEM_HISTORICO
    assert diag["curva"]["pontos"] == []


def test_revisao_traz_o_arquivo_do_botao_de_baixar():
    """O "Baixar composição para revisão" da web baixa o mesmo arquivo do Streamlit."""
    import json

    import core.revisao_carteira as rc
    from core.fii_tela import fii_logo_url
    review = {"items": [{"ticker": "CCCC11", "weight": 0.3, "tipo": "Tijolo"}],
              "allocated_weight": 0.3, "unallocated_weight": 0.7,
              "category_targets": {"Tijolo": {"minimum": 0.2, "maximum": 0.6, "actual": 0.3}},
              "reasons": ["Bandas não fecham."]}
    out = integrada._revisao(review)
    json.dumps(out, allow_nan=False)
    assert out["exportacao"] == rc.exportacao(review, chave="fii_review")
    assert out["cards"][0]["logo"] == fii_logo_url("CCCC11")
    assert out["exportacao"]["conteudo"]["items"] == [{"ticker": "CCCC11", "weight": 0.3}]
