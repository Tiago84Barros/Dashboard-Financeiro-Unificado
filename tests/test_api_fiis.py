"""Seleção de FIIs na API web (etapa 7a: cabeçalho e FIIs Disponíveis). Dado sintético.

As regras são as de ``core.fii_tela`` (conferidas em
``tests/test_fii_tela_core.py``). Aqui se confere o caminho: o payload sai das
mesmas funções que a tela do Streamlit usa, os estados de falha, os filtros, a
paginação, a rota e o que a API não pode fazer (gravar lacuna).
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.fiis_payload as fp
from api.main import app
from core import fii_tela
from core.glossario import INTERVALO_95_EXCESSO_IFIX
from design.componentes import AVISO_ESCALA_NAO_COMPARAVEL
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")

_FUNDOS = [
    ("CCCC11", "papel", "Recebíveis"),
    ("DDDD11", "tijolo", "Logística"),
    ("FFFF11", "fof", "Títulos e Val. Mob."),
    ("GGGG11", "tijolo", "Shoppings"),
]


def _inputs(n_extra: int = 0) -> pd.DataFrame:
    linhas = []
    fundos = _FUNDOS + [(f"X{i:03d}11", "tijolo", "Logística") for i in range(n_extra)]
    for i, (tk, tipo, setor) in enumerate(fundos):
        linhas.append({
            "ticker": tk, "name": f"Fundo {tk}", "tipo": tipo, "sector": setor,
            "price": 100.0, "pvp": .9 + (i % 4) * .05, "dy_12m": .08 + (i % 4) * .01,
            "liquidez_diaria": 1_000_000 * (i + 1), "history_months": 36,
            "max_drawdown": -.2, "vacancia_fisica": .05, "property_count": 8,
            "region_count": 2,
            "snapshot_metadata": {"schema_version": "fii_selection_inputs.v1",
                                  "coverage": {"coverage_pct": 90.0}},
        })
    return pd.DataFrame(linhas)


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    fp._cobertura_cache.clear()
    monkeypatch.setattr(fp._mr, "load_fii_validation_status", lambda *_a, **_k: {})
    monkeypatch.setattr(fp._mr, "load_fii_methodology_inputs", lambda *_a, **_k: _inputs())
    import core.universo_decisao as ud
    monkeypatch.setattr(ud, "universo_fii", lambda: ud.Universo(
        modulo="fii", nominal=10, investivel=8, apto=6, notas=("nota sintética",)))


def test_payload_usa_as_mesmas_regras_da_tela():
    out = fp.montar_disponiveis()
    json.dumps(out)
    universo = fii_tela.montar_universo(_inputs(), False)
    assert out["titulo"] == fii_tela.TITULO and out["subtitulo"] == fii_tela.SUBTITULO
    assert out["legenda"] == INTERVALO_95_EXCESSO_IFIX
    assert out["aviso_escala"] == AVISO_ESCALA_NAO_COMPARAVEL
    assert out["metadados"] == [
        {"rotulo": "Validação", "valor": fii_tela.rotulo_validacao(False)},
        {"rotulo": "Excesso vs IFIX", "valor": fii_tela.metadado_do_excesso({})},
    ]
    assert out["filtros"] == fii_tela.opcoes_de_filtro(universo.ranked)
    assert out["detalhes"][:4] == [
        fii_tela.texto_versao_metodologia(),
        fii_tela.texto_qualidade_resumo(universo.metrics),
        fii_tela.publication_gate_message(universo.metrics, universo.gate),
        fii_tela.texto_qualidade_detalhe(universo.metrics, universo.gate),
    ]
    assert fii_tela.texto_metodologia_ranking(universo.df, universo.ranked) in out["detalhes"]
    import core.universo_decisao as ud
    assert out["detalhes"][-1] == ud.universo_fii().texto_cobertura()
    assert out["detalhes"][-1].endswith(" Nota sintética.")
    assert out["rodape"] == fii_tela.selection_status_copy(
        validation_applicable=False, can_publish=False)["footer"]
    assert out["aprovado"] is None and out["vazio"] is None and out["avisos"] == []


def test_cards_agrupados_na_ordem_da_tela():
    out = fp.montar_disponiveis()
    universo = fii_tela.montar_universo(_inputs(), False)
    ordenado = fii_tela.ordenar_disponiveis(fii_tela.filtrar_disponiveis(universo.ranked))
    assert out["grupos"] == fii_tela.grupos_disponiveis(ordenado, fii_tela.TAMANHO_PAGINA_DISPONIVEIS)
    assert out["contagem"] == fii_tela.texto_contagem_filtro(4)
    assert (out["total"], out["mostradas"], out["restantes"]) == (4, 4, 0)
    card = out["grupos"][0]["cards"][0]
    assert set(card) == {"ticker", "nome", "categoria", "score", "faixa", "dy", "pvp",
                         "liquidez", "logo"}


def test_filtros_e_paginacao():
    out = fp.montar_disponiveis(tipo="tijolo", dy_min=10.0)
    tickers = [c["ticker"] for g in out["grupos"] for c in g["cards"]]
    assert tickers == ["GGGG11"]
    out = fp.montar_disponiveis(pvp_max=0.5)
    assert out["contagem"] == fii_tela.TEXTO_SEM_FILTRO and out["grupos"] == []


def test_paginacao_conta_o_grupo_inteiro(monkeypatch):
    monkeypatch.setattr(fp._mr, "load_fii_methodology_inputs", lambda *_a, **_k: _inputs(6))
    out = fp.montar_disponiveis(limite=3)
    assert (out["total"], out["mostradas"], out["restantes"]) == (10, 3, 7)
    assert out["pagina"] == fii_tela.TAMANHO_PAGINA_DISPONIVEIS  # o "Mostrar mais" soma uma página
    assert sum(len(g["cards"]) for g in out["grupos"]) == 3


def test_aprovado_quando_o_gate_publica(monkeypatch):
    real = fii_tela.montar_universo

    def aprovado(inputs, validation_applicable):
        u = real(inputs, validation_applicable)
        gate = SimpleNamespace(**{**vars(u.gate), "can_publish_recommendation": True}) \
            if hasattr(u.gate, "__dict__") else u.gate
        return fii_tela.UniversoFii(u.df, u.ranked, u.scored, gate, u.metrics)

    monkeypatch.setattr(fp.fii_tela, "montar_universo", aprovado)
    out = fp.montar_disponiveis()
    assert out["aprovado"] == fii_tela.TEXTO_APROVADO


def test_universo_vazio_vira_aviso_sem_gravar(monkeypatch):
    vazio = pd.DataFrame()
    vazio.attrs["load_error"] = "RuntimeError"
    monkeypatch.setattr(fp._mr, "load_fii_methodology_inputs", lambda *_a, **_k: vazio)
    out = fp.montar_disponiveis()
    assert out["vazio"] == fii_tela.TEXTO_INDISPONIVEL
    assert out["avisos"] == [fii_tela.lacuna_universo_vazio(vazio)["texto"]]
    assert out["grupos"] == []


def test_falha_de_leitura_nomeia_a_fonte(monkeypatch):
    def quebra(*_a, **_k):
        raise RuntimeError("segredo")

    monkeypatch.setattr(fp._mr, "load_fii_methodology_inputs", quebra)
    monkeypatch.setattr(fp._mr, "load_fii_validation_status", quebra)
    out = fp.montar_disponiveis()
    assert out["avisos"] == [fp.AVISO_FALHA_VALIDACAO, fp.AVISO_FALHA_LEITURA]
    assert "Leitura do universo: RuntimeError." in out["detalhes"]
    assert "segredo" not in json.dumps(out)
    assert out["metadados"][0]["valor"] == fii_tela.rotulo_validacao(False)


def test_cobertura_que_falha_nao_derruba_a_tela(monkeypatch):
    import core.universo_decisao as ud

    def quebra():
        raise RuntimeError("x")

    monkeypatch.setattr(ud, "universo_fii", quebra)
    out = fp.montar_disponiveis()
    assert out["vazio"] is None
    assert not any(d.startswith("Cobertura da recomendacao") for d in out["detalhes"])


def test_rota_http_e_validacao_dos_parametros():
    r = cliente.get("/api/fiis/disponiveis", params={"tipo": "papel"})
    assert r.status_code == 200
    assert [c["ticker"] for g in r.json()["grupos"] for c in g["cards"]] == ["CCCC11"]
    assert cliente.get("/api/fiis/disponiveis", params={"dy_min": 21}).status_code == 422
    assert cliente.get("/api/fiis/disponiveis", params={"pvp_max": 2}).status_code == 422
    assert cliente.get("/api/fiis/disponiveis", params={"limite": 0}).status_code == 422
    assert cliente.post("/api/fiis/disponiveis").status_code == 405


# ── Etapa 7b: aba 🔎 Busca de ativo ──────────────────────────────────────────

def _detalhe(tk: str = "DDDD11", tipo: str = "Tijolo") -> pd.Series:
    return pd.Series({
        "Ticker": tk, "Nome": f"Fundo {tk}", "Segmento": "Logística", "Tipo": tipo,
        "Preço": 100.0, "P/VP": .95, "DY_12m": .09, "Liquidez_Diaria": 1_500_000.0,
        "Patrimonio": 2.5e9, "VPA": 105.0, "Cotistas": 123456, "Gestao": "Ativa",
        "Pct_Imoveis": .8, "Pct_Papel": .1, "Pct_Caixa": .1, "Pct_Fundos": None,
        "Vacancia": .05, "Vacancia_Ref": "06/2026", "Num_Imoveis": 3, "Score": 70.0,
    })


def _mensal(pvp: bool = True) -> pd.DataFrame:
    df = pd.DataFrame({
        "Data": pd.to_datetime(["2026-01-31", "2026-02-28", "2026-03-31"]),
        "VPA": [100.0, 101.0, 102.0],
        "P/VP": [.9, .92, .94] if pvp else [None, None, None],
    })
    return df


def _imoveis() -> pd.DataFrame:
    return pd.DataFrame({
        "Imóvel": ["Galpão A", "Galpão B", "Galpão C"], "Área_m2": [1000.0, 2000.0, None],
        "Vacância": [0.0, .1, None], "Cidade": ["Cidade X", "Cidade Y", "Cidade Z"],
        "UF": ["SP", "SP", "MG"], "Região": ["Sudeste", "Sudeste", None],
        "Segmento": ["Logística"] * 3, "Pct_Receita": [.5, .3, .2], "Fonte": ["sintética"] * 3,
    })


@pytest.fixture
def busca(monkeypatch):
    chamados = {"imoveis": 0}

    def imoveis(_tk):
        chamados["imoveis"] += 1
        return _imoveis()

    monkeypatch.setattr(fp._mr, "load_fii_one", lambda tk: _detalhe(tk))
    monkeypatch.setattr(fp._mr, "load_fii_metrics_mensal", lambda _tk: _mensal())
    monkeypatch.setattr(fp._mr, "load_fii_series", lambda tks: {"dividendos": {
        tks[0]: [(pd.Timestamp("2026-02-15"), .8), (pd.Timestamp("2026-01-15"), .7)]}})
    monkeypatch.setattr(fp._mr, "load_fii_imoveis", imoveis)
    return chamados


def test_busca_usa_as_mesmas_regras_da_tela(busca):
    out = fp.montar_busca("DDDD11")
    json.dumps(out)
    universo = fii_tela.montar_universo(_inputs(), False)
    assert [(o["rotulo"], o["valor"]) for o in out["opcoes"]] == fii_tela.opcoes_busca(universo.df)
    assert out["ticker"] == "DDDD11"
    assert out["legenda"] == fii_tela.TEXTO_BUSCA_LEGENDA
    assert out["cabecalho"] == "DDDD11 · Fundo DDDD11"
    assert out["tags"] == "Tijolo · Logística · Ativa"
    d = fii_tela.kpis_da_vitrine(_detalhe(), universo.df, "DDDD11")
    painel = fii_tela.kpis_busca(d)
    assert out["kpis"] == json.loads(json.dumps(fp._json_seguro(painel["kpis"])))
    assert [k["id"] for k in out["kpis"]] == [
        "preco", "pvp", "dy", "vpa", "patrimonio", "cotistas", "vacancia", "liquidez"]
    for det in painel["detalhes"]:
        assert det["texto"] in out["detalhes"]
    assert out["historico"]["vazio"] is None
    assert [p["valor"] for p in out["historico"]["pvp"]] == [.9, .92, .94]
    assert out["historico"]["vpa"][0] == {"data": "2026-01-31", "valor": 100.0}
    assert out["proventos"] == [{"data": "2026-01-15", "valor": .7},
                                {"data": "2026-02-15", "valor": .8}]
    assert out["composicao"] == [{"classe": k, "valor": v}
                                 for k, v in fii_tela.composicao_busca(d).items()]
    im = out["imoveis"]
    assert im["detem"] is True and busca["imoveis"] == 1
    assert im["resumo"]["n"] == 3 and im["resumo"]["regioes"] == 1
    assert im["linhas"][0]["vacancia"] == "0.00%" and im["linhas"][2]["area"] == "—"
    assert im["por_regiao"] == [{"regiao": "Sudeste", "n": 2}]
    assert out["avisos"] == []


def test_busca_sem_escolha_valida_nao_carrega_fundo(busca, monkeypatch):
    def inesperado(tk):
        raise AssertionError(f"Leitura sem escolha: {tk}")

    monkeypatch.setattr(fp._mr, "load_fii_one", inesperado)
    for ticker in (None, " ", "ZZZZ11"):
        out = fp.montar_busca(ticker)
        assert out["opcoes"] and out["ticker"] is None
        assert out["kpis"] == [] and out["cabecalho"] is None
        assert out["vazio"] is None
        if ticker == "ZZZZ11":
            assert fp.AVISO_TICKER_FORA.format(tk=ticker) in out["avisos"]
        else:
            assert not out["avisos"]


def test_busca_fii_de_papel_nao_le_imoveis(busca, monkeypatch):
    monkeypatch.setattr(fp._mr, "load_fii_one", lambda tk: _detalhe(tk, tipo="Papel"))
    out = fp.montar_busca("CCCC11")
    assert out["imoveis"] == {"detem": False, "texto": fii_tela.texto_sem_imoveis("papel"),
                              "resumo": None, "linhas": [], "por_regiao": []}
    assert busca["imoveis"] == 0
    vac = next(k for k in out["kpis"] if k["id"] == "vacancia")
    assert vac["valor"] == "n/a"


def test_busca_lacunas_viram_avisos_sem_gravar(busca, monkeypatch):
    monkeypatch.setattr(fp._mr, "load_fii_metrics_mensal", lambda _tk: _mensal(pvp=False))
    monkeypatch.setattr(fp._mr, "load_fii_imoveis", lambda _tk: pd.DataFrame())
    monkeypatch.setattr(fp._mr, "load_fii_series", lambda _t: {"dividendos": {}})
    out = fp.montar_busca("DDDD11")
    assert fii_tela.lacuna_pvp_mensal(False)["texto"] in out["avisos"]
    assert out["historico"]["pvp_indisponivel"] == fii_tela.TEXTO_SERIE_INDISPONIVEL
    assert fii_tela.lacuna_imoveis_nao_coletados()["texto"] in out["avisos"]
    assert out["imoveis"]["resumo"]["regioes"] == "—"
    assert out["proventos"] == []

    vazio = pd.DataFrame(columns=["Data", "VPA", "P/VP"])
    monkeypatch.setattr(fp._mr, "load_fii_metrics_mensal", lambda _tk: vazio)
    out = fp.montar_busca("DDDD11")
    assert out["historico"]["vazio"] == fii_tela.TEXTO_SEM_HISTORICO
    assert fii_tela.lacuna_sem_serie_mensal()["texto"] in out["avisos"]

    monkeypatch.setattr(fp._mr, "load_fii_one", lambda _tk: pd.Series(dtype=object))
    out = fp.montar_busca("DDDD11")
    assert out["vazio"] == fii_tela.TEXTO_INDISPONIVEL
    assert out["avisos"] == [fii_tela.lacuna_sem_dados("DDDD11")["texto"]]


def test_busca_falhas_de_leitura_nomeiam_a_fonte(busca, monkeypatch):
    def falha(*_a, **_k):
        raise RuntimeError("sintético")

    monkeypatch.setattr(fp._mr, "load_fii_metrics_mensal", falha)
    monkeypatch.setattr(fp._mr, "load_fii_series", falha)
    monkeypatch.setattr(fp._mr, "load_fii_imoveis", falha)
    out = fp.montar_busca("DDDD11")
    assert "Leitura do histórico mensal: RuntimeError." in out["detalhes"]
    assert "Leitura dos proventos: RuntimeError." in out["detalhes"]
    assert "Leitura dos imóveis: RuntimeError." in out["detalhes"]
    assert out["kpis"]

    monkeypatch.setattr(fp._mr, "load_fii_methodology_inputs", falha)
    out = fp.montar_busca("DDDD11")
    assert out["vazio"] == fii_tela.TEXTO_INDISPONIVEL
    assert out["avisos"] == [fp.AVISO_FALHA_LEITURA]


def test_busca_universo_vazio(busca, monkeypatch):
    monkeypatch.setattr(fp._mr, "load_fii_methodology_inputs", lambda *_a, **_k: pd.DataFrame())
    out = fp.montar_busca()
    assert out["vazio"] == fii_tela.TEXTO_INDISPONIVEL
    assert out["avisos"] == [fii_tela.lacuna_busca_sem_fiis()["texto"]]


def test_rota_http_da_busca(busca):
    r = cliente.get("/api/fiis/busca", params={"ticker": "DDDD11"})
    assert r.status_code == 200 and r.json()["ticker"] == "DDDD11"
    assert cliente.get("/api/fiis/busca", params={"ticker": "X" * 17}).status_code == 422
    assert cliente.post("/api/fiis/busca").status_code == 405


def test_busca_falha_dos_imoveis_nao_vira_zero_nem_lacuna_de_coleta(busca, monkeypatch):
    """Falha de leitura não é carteira vazia: o número fica desconhecido."""
    def falha(_tk):
        raise RuntimeError("fonte fora")

    def detalhe(tk):
        d = _detalhe(tk)
        d["Num_Imoveis"] = None
        return d

    monkeypatch.setattr(fp._mr, "load_fii_one", detalhe)
    monkeypatch.setattr(fp._mr, "load_fii_imoveis", falha)
    out = fp.montar_busca("DDDD11")
    json.dumps(out)
    im = out["imoveis"]
    assert im["detem"] is True
    assert im["resumo"] == {"n": "—", "regioes": "—", "area": "—"}
    assert im["linhas"] == [] and im["por_regiao"] == []
    assert fii_tela.lacuna_imoveis_nao_coletados()["texto"] not in out["avisos"]
    assert fp.AVISO_FALHA_IMOVEIS in out["avisos"]


def test_busca_falha_dos_imoveis_mantem_o_numero_da_ficha(busca, monkeypatch):
    def detalhe(tk):
        d = _detalhe(tk)
        d["Num_Imoveis"] = 7
        return d

    def falha(_tk):
        raise RuntimeError("fonte fora")

    monkeypatch.setattr(fp._mr, "load_fii_one", detalhe)
    monkeypatch.setattr(fp._mr, "load_fii_imoveis", falha)
    out = fp.montar_busca("DDDD11")
    assert out["imoveis"]["resumo"]["n"] == 7


def _marcado(tipo=pd.DataFrame):
    """O que ``market_read._q`` devolve com o banco fora: vazio e marcado."""
    vazio = tipo(dtype=object) if tipo is pd.Series else tipo()
    vazio.attrs["load_error"] = "query_failed"
    return vazio


def test_busca_imoveis_vazios_com_marca_de_falha_nao_viram_zero(busca, monkeypatch):
    def detalhe(tk):
        d = _detalhe(tk)
        d["Num_Imoveis"] = None
        return d

    monkeypatch.setattr(fp._mr, "load_fii_one", detalhe)
    monkeypatch.setattr(fp._mr, "load_fii_imoveis", lambda _tk: _marcado())
    out = fp.montar_busca("DDDD11")
    assert out["imoveis"]["resumo"] == {"n": "—", "regioes": "—", "area": "—"}
    assert fii_tela.lacuna_imoveis_nao_coletados()["texto"] not in out["avisos"]
    assert fp.AVISO_FALHA_IMOVEIS in out["avisos"]


def test_busca_detalhe_vazio_com_marca_de_falha_nao_vira_sem_dados(busca, monkeypatch):
    monkeypatch.setattr(fp._mr, "load_fii_one", lambda _tk: _marcado(pd.Series))
    out = fp.montar_busca("DDDD11")
    assert out["vazio"] == fii_tela.TEXTO_INDISPONIVEL
    assert fii_tela.lacuna_sem_dados("DDDD11")["texto"] not in out["avisos"]
    assert fii_tela.AVISO_FALHA_DETALHE.format(tk="DDDD11") in out["avisos"]
