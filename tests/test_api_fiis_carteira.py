"""Carteira-modelo de FIIs por liquidez na API web (etapa 7c1). Dado sintético.

A regra é conferida em ``tests/test_fii_metodo_liquidez.py``. Aqui se confere o
caminho: o payload sai da mesma regra e dos mesmos textos da tela do
Streamlit, os estados de falha, os limites das entradas, a sugestão de aporte
e o que a API não pode fazer (gravar lacuna ou a carteira).
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.fiis_carteira_payload as fc
from api.main import app
from core import fii_carteira_liquidez as fcl
from core import fii_metodo_liquidez as fml
from tests.fii_liquidez_preview import carteira_sintetica, linhas_do_cenario
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from views import fiis as view

# views.fiis é importado no topo, antes de qualquer monkeypatch: o `from design.lacunas import aviso_lacuna` feito
# durante um teste com a escrita de lacuna proibida prenderia a função falsa no módulo para o resto da suíte.

cliente = TestClient(app, base_url="http://127.0.0.1")

_PADRAO = fc.montar_spec()["padrao"]


def _params(**troca) -> dict:
    return {**_PADRAO, **troca}


def _vitrine(monkeypatch, cenario: str = "normal", **attrs) -> None:
    def ler(*_a, **_k):
        tabela = linhas_do_cenario(cenario)
        tabela.attrs.update(attrs)
        return tabela
    monkeypatch.setattr(fc._mr, "load_fii_methodology_inputs", ler)


def _carteira(monkeypatch, fonte: str = "real") -> None:
    monkeypatch.setattr("core.investimentos.get_carteira",
                        lambda: carteira_sintetica(fonte))


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    _vitrine(monkeypatch)
    _carteira(monkeypatch)


def test_spec_traz_padroes_da_regra_e_textos_da_tela():
    r = cliente.get("/api/fiis/carteira/liquidez")
    assert r.status_code == 200
    spec = r.json()
    padrao = fml.RegraDiversificada()
    assert spec["padrao"]["n_alvo"] == padrao.n_alvo
    assert spec["padrao"]["liquidez_mi"] == pytest.approx(padrao.liquidez_minima / 1e6)
    assert spec["padrao"]["teto_fundo"] == round(100 * padrao.teto_fundo)
    assert [t["campo"] for t in spec["tetos"]] == [c for c, _ in fcl.CAMPOS_TETO]
    assert spec["texto_metodo"] == fcl.TEXTO_METODO
    assert spec["o_que_nao_faz"] == fcl.O_QUE_A_REGRA_NAO_FAZ
    assert spec["modos"] == [fc.MODO_INTEGRADO, fml.METODO_NOME]


def test_montar_igual_a_regra_do_streamlit():
    r = cliente.get("/api/fiis/carteira/liquidez/montar", params=_params())
    assert r.status_code == 200
    out = r.json()
    assert out["falha"] is None
    esperado = fml.montar_carteira(linhas_do_cenario("normal").to_dict("records"),
                                   fml.RegraDiversificada())
    assert out["resultado"]["pesos"] == pytest.approx(esperado["pesos"])
    assert [c["ticker"] for c in out["resultado"]["carteira"]] == [
        c["ticker"] for c in esperado["carteira"]]
    assert out["resultado"]["status"] == esperado["status"] == "completa"
    assert out["textos"]["rotulo_status"] == "Carteira completa"
    assert out["snapshot_as_of"] == "2026-11-28"
    hoje = date.today()
    assert out["data_formacao"] == hoje.isoformat()
    assert out["textos"]["proxima_revisao"] == fml.proxima_revisao(hoje, 12).isoformat()
    assert out["textos"]["cabecalho"].startswith("Fila ordenada por **")
    assert {e["ticker"] for e in out["resultado"]["excluidos"]} == {"SINT9011", "SINT9111"}


def test_parametros_mudam_a_carteira():
    out = cliente.get("/api/fiis/carteira/liquidez/montar",
                      params=_params(n_alvo=10, teto_fundo=10)).json()
    assert len(out["resultado"]["pesos"]) == 10
    assert all(p == pytest.approx(.1) for p in out["resultado"]["pesos"].values())


def test_montar_guarda_para_o_botao_a_mesma_carteira_da_tela(monkeypatch):
    """O bloco ``gravacao`` aponta para a carteira mostrada; nada é gravado."""
    from api import fiis_gravacao
    from core import fii_carteira_gravacao as fgr
    fiis_gravacao.limpar()
    monkeypatch.setattr(fiis_gravacao, "resumo", lambda port: None)
    gravou: list[int] = []
    monkeypatch.setattr("core.fii_portfolio_model.save_fii_portfolio_model",
                        lambda *_a, **_k: gravou.append(1))
    out = cliente.get("/api/fiis/carteira/liquidez/montar", params=_params()).json()
    bloco = out["gravacao"]
    assert bloco is not None and bloco["textos"]["botao"] == fgr.ROTULO_SALVAR
    guardado = fiis_gravacao.ler(bloco["execucao"])
    assert [i["ticker"] for i in guardado["port"]] == [
        c["ticker"] for c in out["resultado"]["carteira"]]
    assert guardado["params"]["data_formacao"] == out["data_formacao"]
    assert guardado["motivos"] == bloco["motivos"]
    assert gravou == []
    fiis_gravacao.limpar()


def test_inviavel_lista_os_motivos_sem_pesos(monkeypatch):
    _vitrine(monkeypatch, "inviavel")
    out = cliente.get("/api/fiis/carteira/liquidez/montar", params=_params()).json()
    assert out["resultado"]["status"] == "inviavel"
    assert out["gravacao"] is None
    assert out["resultado"]["pesos"] == {}
    assert out["textos"]["texto_status"] == "Nenhum peso foi gerado."
    assert out["textos"]["lista_status"]
    assert out["textos"]["revisao"] is None


def test_sem_dados_nomeia_os_tetos_nao_aplicados(monkeypatch):
    _vitrine(monkeypatch, "sem_dados")
    out = cliente.get("/api/fiis/carteira/liquidez/montar", params=_params()).json()
    assert "Administrador" in out["textos"]["sem_dados"]
    assert out["textos"]["aviso_medida"]


def test_falha_de_leitura_nao_vira_reprovacao(monkeypatch):
    _vitrine(monkeypatch, "falha")
    out = cliente.get("/api/fiis/carteira/liquidez/montar", params=_params()).json()
    assert out["resultado"] is None
    assert out["falha"]["titulo"] == fcl.TITULO_FALHA_LEITURA
    assert "nenhum filtro reprovou nada" in out["falha"]["texto"]
    assert out["detalhes"]


def test_vitrine_velha_vai_para_detalhes(monkeypatch):
    _vitrine(monkeypatch, snapshot_stale_warning=True, snapshot_age_days=20,
             snapshot_max_age_days=8, snapshot_hard_max_age_days=45)
    out = cliente.get("/api/fiis/carteira/liquidez/montar", params=_params()).json()
    assert out["resultado"] is not None
    assert any(d.startswith("Vitrine fora do prazo") for d in out["detalhes"])


def test_excecao_na_leitura_vira_aviso(monkeypatch):
    def quebra(*_a, **_k):
        raise RuntimeError("x")
    monkeypatch.setattr(fc._mr, "load_fii_methodology_inputs", quebra)
    out = cliente.get("/api/fiis/carteira/liquidez/montar", params=_params()).json()
    assert out["avisos"] == [fc.AVISO_FALHA_INESPERADA]
    assert out["resultado"] is None


@pytest.mark.parametrize("troca", [
    {"n_alvo": 0}, {"n_alvo": 61}, {"liquidez_mi": -1}, {"historico": 241},
    {"teto_fundo": 0}, {"teto_devedor": 101}, {"n_alvo": "x"},
])
def test_entrada_fora_do_limite_e_422(troca):
    r = cliente.get("/api/fiis/carteira/liquidez/montar", params=_params(**troca))
    assert r.status_code == 422


def test_parametro_faltando_e_422():
    params = _params()
    params.pop("teto_tipo")
    assert cliente.get("/api/fiis/carteira/liquidez/montar",
                       params=params).status_code == 422


def _alvo() -> dict:
    return {"tickers": "SINT0011,SINT0111,SINT0211,SINT0311",
            "pesos": "0.25,0.25,0.25,0.25"}


def test_aporte_igual_ao_do_streamlit():
    r = cliente.get("/api/fiis/carteira/liquidez/aporte",
                    params={**_alvo(), "valor": 1000})
    assert r.status_code == 200
    out = r.json()
    posicoes, _motivo, origens = fcl.posicoes_fii_do_usuario(
        lambda: carteira_sintetica("real"))
    alvo = dict.fromkeys(["SINT0011", "SINT0111", "SINT0211", "SINT0311"], .25)
    esperado = fml.sugerir_aporte(alvo, posicoes, 1000)
    assert [c["ticker"] for c in out["compras"]] == [
        c["ticker"] for c in esperado["compras"]]
    assert sum(c["valor"] for c in out["compras"]) == pytest.approx(1000)
    assert "SINT0111" in out["aviso_cotacao"]
    assert "FORA9911" in out["mantidos_fora"]
    preco = {c["ticker"]: c["preco_da_posicao"] for c in out["compras"]}
    assert preco.get("SINT0211") == "sem posição"


def test_aporte_zero_pede_valor():
    out = cliente.get("/api/fiis/carteira/liquidez/aporte", params=_alvo()).json()
    assert out["motivo"].startswith("Informe um valor")
    assert out["compras"] == []


@pytest.mark.parametrize("fonte", ["mock", "error"])
def test_aporte_sem_carteira_real_nao_supoe(monkeypatch, fonte):
    _carteira(monkeypatch, fonte)
    out = cliente.get("/api/fiis/carteira/liquidez/aporte",
                      params={**_alvo(), "valor": 500}).json()
    assert out["motivo"].startswith("Sem sugestão de aporte:")
    assert out["compras"] == []


@pytest.mark.parametrize("params", [
    {"tickers": "SINT0011,SINT0111", "pesos": "0.5"},
    {"tickers": "SINT0011,SINT0011", "pesos": "0.5,0.5"},
    {"tickers": "SINT0011", "pesos": "1.5"},
    {"tickers": "SINT0011,SINT0111", "pesos": "0.7,0.7"},
    {"tickers": "SINT0011", "pesos": "nan"},
    {"tickers": "A;B", "pesos": "0.5"},
    {"tickers": "", "pesos": ""},
    # Pesos que somam menos de 100% não são uma carteira-alvo: o aporte inteiro iria para eles.
    {"tickers": "SINT0011", "pesos": "0.5"},
    {"tickers": "SINT0011,SINT0111", "pesos": "0.3,0.3"},
])
def test_alvo_invalido_e_422(params):
    r = cliente.get("/api/fiis/carteira/liquidez/aporte", params={**params, "valor": 10})
    assert r.status_code == 422


def test_alvo_aceita_pesos_iguais_de_uma_montagem():
    # O 1/N que a tela devolve (13 fundos: dízima) soma 100% só a menos do arredondamento.
    n = 13
    alvo = fc.ler_alvo(",".join(f"X{i:03d}11" for i in range(n)), ",".join([str(1 / n)] * n))
    assert len(alvo) == n
    with pytest.raises(ValueError, match="somar 100%"):
        fc.ler_alvo("SINT0011,SINT0111", "0.5,0.49")


def test_core_falha_de_leitura_e_idade():
    assert fcl.falha_de_leitura({}, False) is None
    falha = fcl.falha_de_leitura({"load_error": "snapshot_hash_invalid",
                                  "snapshot_as_of": "2026-11-01",
                                  "snapshot_age_days": 3}, True)
    assert "o universo de FIIs não pôde ser carregado" in falha["texto"]
    assert falha["detalhe"] == " A última publicação é de 2026-11-01, há 3 dia(s)."
    assert fcl.texto_idade_vitrine({}) is None


def test_core_posicoes_somam_e_guardam_origem_mais_fraca():
    def carteira():
        return {"data_source": "real", "posicoes": [
            {"ticker": "cccc11", "classe": "FII", "valor_mercado": 10.0,
             "cotacao_fonte": "live"},
            {"ticker": "CCCC11", "classe": "FII", "valor_mercado": 5.0,
             "cotacao_fonte": "stale", "data_referencia": "2026-11-20T00:00"},
            {"ticker": "DDDD11", "classe": "FII", "valor_mercado": "x"},
        ]}
    posicoes, motivo, origens = fcl.posicoes_fii_do_usuario(carteira)
    assert motivo is None
    assert posicoes == {"CCCC11": 15.0}
    assert origens == {"CCCC11": "cotação antiga, de 2026-11-20"}
    assert fcl.fundos_sem_cotacao_do_dia(posicoes, {"CCCC11": .5}, origens) == ["CCCC11"]


def test_streamlit_e_api_usam_os_mesmos_textos():
    assert view._O_QUE_A_REGRA_NAO_FAZ is fcl.O_QUE_A_REGRA_NAO_FAZ
    assert view._ROTULO_STATUS is fcl.ROTULO_STATUS
    assert view._SAIDA_DE_FALHA is fcl.SAIDA_DE_FALHA
    assert isinstance(linhas_do_cenario("normal"), pd.DataFrame)
