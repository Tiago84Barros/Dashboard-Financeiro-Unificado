"""Os três fundos de índice do estudo como carteira de Empresas Americanas."""
from __future__ import annotations

from datetime import date

import pytest

from core import avaliacao_portfolio_eua as apf
from core import chat_portfolio_eua_fluxo as chat
from core import us_lista_estudo as le
from core import us_portfolio_model as usm
from core.estrategia import carteira_referencia as cr
from core.market_companies import translate_us_industry, translate_us_sector


def _modelo() -> dict:
    p = le.payload(date(2026, 12, 30))
    return {"name": p["name"], "ano_compra": p["params"]["ano_compra"],
            "params_json": p["params"], "metrics_json": p["metrics"],
            "items": usm._sem_nota_nos_fundos([
                {"symbol": i["symbol"], "ticker": i["symbol"], "nome": i["name"],
                 "setor": i["sector_group"], "industria": i["industry_group"],
                 "weight": i["weight"], "entry_score": 0.0, "fundamental_score": 0.0,
                 "coverage": 0.0} for i in p["items"]])}


def test_payload_tem_os_fundos_e_os_pesos_do_estudo():
    p = le.payload(date(2026, 12, 30))
    assert [(i["symbol"], round(i["weight"] * 100)) for i in p["items"]] == list(cr.ETFS)
    assert sum(i["weight"] for i in p["items"]) == pytest.approx(1.0)
    assert p["params"]["metodo"] == le.METODO_ID
    assert p["params"]["ano_compra"] == 2026
    assert p["name"] == "Fundos de índice 2026"


def test_payload_passa_pela_normalizacao_da_gravacao():
    pesos = usm._normalize_weight(le.payload()["items"])
    assert pesos == pytest.approx({"SPY": 0.6, "IEFA": 0.2, "IEMG": 0.2})


def test_secao_mostra_parte_da_carteira_e_do_patrimonio():
    s = le.secao()
    assert s["tabela"][0] == {"ticker": "SPY", "nome": cr.NOME_ETF["SPY"],
                              "carteira_pct": 60.0, "patrimonio_pct": 24.0}
    assert [linha["patrimonio_pct"] for linha in s["tabela"]] == [24.0, 8.0, 8.0]
    assert "limites" not in s
    assert s["salvar"]["botao"] and s["salvar"]["ajuda"]


def test_texto_visivel_so_diz_o_que_comprar():
    visivel = " ".join([le.TITULO, le.LEGENDA, le.NOTA_CARTAO, le.SALVAR_BOTAO, le.SALVAR_AJUDA,
                        le.payload()["name"], str(le.secao())]).lower()
    for proibido in ("estudo", "provada", "ic 95", "p-valor"):
        assert proibido not in visivel


def test_o_limite_vai_para_os_detalhes_e_a_ia_continua_avisada():
    assert any("não provada" in t for t in le.DETALHES_TECNICOS)
    assert "estudo" in le.AVISO_IA


def test_rotulo_do_fundo_atravessa_a_traducao_de_setor():
    assert translate_us_sector(le.SETOR, "países emergentes") == le.SETOR
    assert translate_us_industry(cr.NOME_ETF["IEMG"]).casefold() == cr.NOME_ETF["IEMG"].casefold()


def test_nota_zero_do_banco_volta_a_ser_sem_nota_so_nos_fundos():
    itens = usm._sem_nota_nos_fundos([
        {"symbol": "SPY", "setor": le.SETOR, "entry_score": 0.0, "fundamental_score": 0.0, "coverage": 0.0},
        {"symbol": "USAA", "setor": "Tecnologia", "entry_score": 0.0, "fundamental_score": 1.0, "coverage": 2.0}])
    assert itens[0]["entry_score"] is None and itens[0]["coverage"] is None
    assert itens[1]["entry_score"] == 0.0 and itens[1]["coverage"] == 2.0


def test_cards_da_avaliacao_falam_de_fundos_e_nao_dao_nota():
    cards = apf.cards_carteira(_modelo())
    assert [(c["rotulo"], c["valor"]) for c in cards] == [
        ("Fundos de índice", "3"), ("Ano-base", "2026"),
        ("Score de entrada", "—"), ("Setores", "—")]
    assert "não" in cards[2]["sub"]


def test_contexto_da_ia_diz_que_sao_fundos_e_nao_inventa_nota():
    m = _modelo()
    texto = chat.contexto_base(m, {}, {}, {i["ticker"]: i["weight"] for i in m["items"]})
    assert "score_entrada" not in texto and "cobertura=" not in texto
    assert le.AVISO_IA in texto
    assert "Nº de fundos de índice: 3" in texto


def test_relatorio_da_ia_avisa_que_sao_fundos():
    from core.analise_portfolio_us_llm import contexto_da_carteira
    texto = contexto_da_carteira(_modelo()["items"])
    assert "3 fundos de índice" in texto and le.AVISO_IA in texto
    normal = contexto_da_carteira([{"symbol": "USAA", "setor": "Tecnologia", "entry_score": 70.0}])
    assert "1 empresas" in normal and le.AVISO_IA not in normal


def test_tela_streamlit_mostra_os_fundos_e_salva(monkeypatch):
    from streamlit.testing.v1 import AppTest

    from views import empresas_americanas as tela
    feitas: list[dict] = []

    def gravar(items, params, metrics=None, name=""):
        feitas.append({"items": items, "params": params, "metrics": metrics, "name": name})
        return "abcdef12-0000"

    monkeypatch.setattr(usm, "save_us_portfolio_model", gravar)
    monkeypatch.setattr(tela, "_mostrar_carteira_us_salva", lambda simbolos: None)
    registrados: list[str] = []
    monkeypatch.setattr(tela, "detalhe_tecnico", lambda texto, **k: registrados.append(texto))

    def app():
        from views.empresas_americanas import _render_carteira_estudo_us
        _render_carteira_estudo_us()

    at = AppTest.from_function(app, default_timeout=60).run()
    assert not at.exception
    assert any(le.TITULO in m.value for m in at.markdown)
    assert list(at.dataframe[0].value["Fundo"]) == ["SPY", "IEFA", "IEMG"]
    assert not at.info
    visivel = " ".join(e.value for e in [*at.markdown, *at.caption]).lower()
    assert "estudo" not in visivel and "provada" not in visivel
    assert all(t in " ".join(registrados) for t in le.DETALHES_TECNICOS)
    at.button(key="us_estudo_salvar").click().run()
    assert not at.exception
    assert feitas == [le.payload()]
