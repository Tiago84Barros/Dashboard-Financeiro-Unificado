"""Estratégia "Líder de cada segmento" na API web. Sem dado real.

A regra da líder mora em ``core.b3_lider_selecao`` e é conferida contra a
tela em ``tests/test_b3_lider_selecao.py``. Aqui se confere o caminho: a API
monta a seção sem parecer qualitativo (não chama IA), com o filtro nota +
fatores só quando a caixa está ligada e com a camada macro da tela (``lider.aplicar_macro``); falha vira só o
nome do tipo do erro.
"""
from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_criacao as ebc
import core.b3_aprovacao_segmento as aprov
import core.b3_data as db
import core.b3_lider_selecao as lider
import core.b3_nota_fatores as nf
import core.b3_nota_fatores_tela as nft
from api.main import app
from tests.test_api_empresas_b3_criacao import (  # noqa: F401
    RODAR,
    _isolado,
    geracao_falsa,
)

cliente = TestClient(app, base_url="http://127.0.0.1")

PARAMS = {"max_anos_lideranca": 3, "piso_qualidade": True, "diversificar_corr": True,
          "corr_threshold": 0.7, "corr_alpha": 0.5, "teto_setor": 0.4,
          "teto_ciclico": 0.6, "macro_mode": "moderate"}


def _item(tk: str, setor: str, seg: str, score: float) -> dict:
    return {"tk": tk, "nome": f"EMPRESA TESTE {tk}", "score": score, "peso": 1.0,
            "setor": setor, "subsetor": "Sub", "segmento": seg, "motivos": []}


@pytest.fixture
def cenario(monkeypatch):
    """Dois líderes sintéticos; registra o que a API pediu ao core."""
    pedido: dict = {}
    monkeypatch.setattr(aprov, "marcar_fdr", lambda _r: None)
    monkeypatch.setattr(aprov, "aprovado_pelos_params", lambda *_a: True)

    def _selecionar(aprovados, **k):
        pedido["selecionar"] = k
        return [_item("AAAA3", "Energia", "Geração", 2.0),
                _item("BBBB4", "Bancos", "Bancos", 1.0)]
    monkeypatch.setattr(lider, "selecionar_por_segmento", _selecionar)
    monkeypatch.setattr(db, "load_giro_diario", lambda **_k: {})
    monkeypatch.setattr(db, "load_classes_irmas", lambda: {})

    def _correlacao(itens, aprovados, precos, guarda, **k):
        pedido["correlacao"] = k
        return itens, [{"entra": "AAAA3", "sai": "CCCC3", "segmento": "Geração",
                        "rho": 0.91}], {
            "aplicado": True, "motivo_pulado": None, "avg_corr_antes": 0.6,
            "avg_corr_apos_substituicao": 0.4, "div_index_antes": 0.5,
            "div_index_depois": 0.55, "markowitz_convergiu": False,
            "reponderacao_pulada": None,
            "pares_alta_correlacao_restantes": [("AAAA3", "BBBB4", 0.82)]}
    monkeypatch.setattr(lider, "aplicar_correlacao", _correlacao)
    geracao = SimpleNamespace(resultados=[{}, {}], entry_guard={},
                              df_mult_todos=pd.DataFrame({"Ticker": []}),
                              df_set_atual=pd.DataFrame(),
                              df_precos_all=pd.DataFrame())
    universo = SimpleNamespace(taxa_selic_aa=0.1, trocas={}, mapa_troca={})
    return pedido, geracao, universo


def _rodar(cenario, params=PARAMS, **k):
    pedido, geracao, universo = cenario
    out = {"detalhes": []}
    return pedido, ebc._lider(geracao, universo, dict(params), out, **k), out


#: A carteira nota + fatores de hoje: CCCC3 e EEEE3 estão entre os piores.
ESTADO_NF = {"perfil": "Perfil de teste",
             "tabela": pd.DataFrame({"fica": [True, False, False]},
                                    index=["AAAA3", "CCCC3", "EEEE3"])}


@pytest.fixture
def sem_medicao(monkeypatch):
    monkeypatch.setattr("core.b3_oos_carteira.carregar", lambda *_a, **_k: None)


def _seleciona_com_trocas(pedido, trocas):
    def _selecionar(aprovados, **k):
        pedido["selecionar"] = k
        k["logs"].filtro_nf.extend(trocas)
        return [_item("AAAA3", "Energia", "Geração", 2.0),
                _item("BBBB4", "Bancos", "Bancos", 1.0)]
    return _selecionar


def test_filtro_desligado_nao_filtra_nem_com_a_carteira(cenario, sem_medicao):
    pedido, secao, _out = _rodar(cenario, estado_nf=ESTADO_NF)
    assert pedido["selecionar"]["piores_nf"] is None
    assert pedido["correlacao"]["barra_nf"] is None
    assert secao["filtro_nf"] is None


def test_filtro_ligado_passa_os_piores_e_mostra_as_trocas(cenario, sem_medicao,
                                                         monkeypatch):
    trocas = [{"sai": "CCCC3", "entra": "DDDD3", "segmento": "Geração"},
              {"sai": "EEEE3", "entra": None, "segmento": "Lojas"}]
    monkeypatch.setattr(lider, "selecionar_por_segmento",
                        _seleciona_com_trocas(cenario[0], trocas))
    pedido, secao, _out = _rodar(cenario, filtro_nf=True, estado_nf=ESTADO_NF)
    assert pedido["selecionar"]["piores_nf"] == frozenset({"CCCC3", "EEEE3"})
    barra = pedido["correlacao"]["barra_nf"]
    assert barra("CCCC3") and not barra("AAAA3")
    f = secao["filtro_nf"]
    assert f["trocas"] == trocas
    assert f["titulo"] == nft.titulo_trocas(trocas) and f["sem_trocas"] is None
    assert f["medicao"].startswith("Ainda não medido")
    assert nft.aviso_vaga_perdida(trocas[1]) in secao["avisos"]
    assert nft.aviso_vaga_perdida(trocas[0]) not in secao["avisos"]


def test_filtro_ligado_sem_trocas_diz_quantos_eram_os_piores(cenario, sem_medicao):
    _p, secao, _out = _rodar(cenario, filtro_nf=True, estado_nf=ESTADO_NF)
    f = secao["filtro_nf"]
    assert f["trocas"] == [] and f["titulo"] is None
    assert f["sem_trocas"] == nft.texto_sem_trocas(2)


@pytest.mark.parametrize("estado", [None, {"tabela": pd.DataFrame()}])
def test_filtro_ligado_sem_a_carteira_roda_sem_filtro_e_avisa(cenario, estado):
    pedido, secao, _out = _rodar(cenario, filtro_nf=True, estado_nf=estado)
    assert pedido["selecionar"]["piores_nf"] is None
    assert secao["filtro_nf"] is None
    assert nft.AVISO_FILTRO_SEM_CARTEIRA in secao["avisos"]


@pytest.mark.parametrize("ligado, estado, gravado", [
    (False, ESTADO_NF, False), (True, None, False), (True, ESTADO_NF, True)])
def test_salvar_grava_o_filtro_so_quando_rodou(cenario, sem_medicao, monkeypatch,
                                               ligado, estado, gravado):
    _viavel(monkeypatch)
    trocas = [{"sai": "CCCC3", "entra": "DDDD3", "segmento": "Geração"}]
    if ligado:
        monkeypatch.setattr(lider, "selecionar_por_segmento", lambda _a, **k: (
            k["logs"].filtro_nf.extend(trocas) or _viavel_itens()))
    pedido: dict = {}

    def _params(**k):
        pedido.update(k)
        return {}
    monkeypatch.setattr(ebc._bgr, "params_modelo", _params)
    params = {**SEM_TETOS, "thr_selic_pct": 0.0, "thr_ew_pct": 0.0,
              "usar_ew_como_criterio": False, "aporte_mensal": 1000.0,
              "ano_inicio": 2015, "min_anos_dre": 5}
    _rodar(cenario, params, filtro_nf=ligado, estado_nf=estado)
    assert pedido["filtro_nf_ligado"] is gravado
    assert pedido["filtro_nf_versao"] == nf.VERSAO_FILTRO_LIDER
    assert pedido["filtro_nf_log"] == (trocas if ligado else [])


def test_lider_sem_ia_sem_nota_fatores_e_macro_indisponivel(cenario):
    pedido, secao, _out = _rodar(cenario)
    k = pedido["selecionar"]
    assert k["gate_quali"] is None and k["parecer_quali"] is None
    assert k["piores_nf"] is None
    assert k["avaliador_intel"] is ebc._avaliar_b3
    assert pedido["correlacao"]["barra_nf"] is None
    assert ebc.AVISO_GATE_QUALI in secao["avisos"]
    # Dois ativos não fecham nos limites: a rota relaxada não roda a macro.
    assert secao["macro"] is None
    assert lider.MACRO_INDISPONIVEL not in secao["avisos"]


#: Sem tetos de setor e de ciclo: o cenário não traz a tabela de setores.
SEM_TETOS = {**PARAMS, "teto_setor": 1.0, "teto_ciclico": 1.0}


def _viavel_itens() -> list[dict]:
    return [_item("AAAA3", "Energia", "Geração", 2.0),
            _item("BBBB4", "Bancos", "Bancos", 1.0),
            _item("CCCC3", "Saúde", "Hospitais", 1.5),
            _item("DDDD3", "Comunicações", "Telecom", 1.2),
            _item("EEEE3", "Varejo", "Lojas", 1.1)]


def _viavel(monkeypatch):
    """Cinco líderes: a carteira fecha no limite de 25% e ainda deixa folga."""
    monkeypatch.setattr(lider, "selecionar_por_segmento",
                        lambda _a, **_k: _viavel_itens())


def test_lider_viavel_sem_fonte_macro_avisa(cenario, monkeypatch):
    _viavel(monkeypatch)
    _p, secao, _out = _rodar(cenario, SEM_TETOS)
    # Sem Docker e sem arquivo publicado (o conftest desliga os dois).
    assert lider.MACRO_INDISPONIVEL in secao["avisos"]
    assert secao["macro"] is None
    assert all(c["impacto_macro"] is None for c in secao["cartoes"])


def _com_macro(monkeypatch):
    _viavel(monkeypatch)
    from datetime import datetime, timezone

    import core.macro_data.database as mdb
    import core.macro_data.portfolio_context as mpc
    pedido: dict = {}

    def _carregar(fonte, **k):
        pedido.update(k)
        return mpc.PortfolioMacroSnapshot(
            {"AAAA3": 100, "BBBB4": -100}, (),
            datetime(2026, 1, 2, tzinfo=timezone.utc), 5, 2, 1)
    monkeypatch.setattr(mdb, "get_macro_source", lambda: object())
    monkeypatch.setattr(mpc, "load_portfolio_macro_snapshot", _carregar)
    return pedido


def test_lider_aplica_a_camada_macro(cenario, monkeypatch):
    pedido = _com_macro(monkeypatch)
    _p, secao, out = _rodar(cenario, SEM_TETOS)
    assert pedido == {"asset_class": "b3",
                      "assets": {"AAAA3": "Energia", "BBBB4": "Bancos",
                                 "CCCC3": "Saúde", "DDDD3": "Comunicações",
                                 "EEEE3": "Varejo"}}
    assert lider.MACRO_INDISPONIVEL not in secao["avisos"]
    trajetoria = secao["macro"].pop("trajetoria")
    assert secao["macro"] == {"contexto": lider.MACRO_NAO_PREVISAO, "modo": "moderate"}
    # O expander da trajetória abre só com a camada macro, como no Streamlit, e
    # parte da carteira que a tela mostrou (guardada sob o id).
    import api.empresas_b3_trajetoria as ebt
    import core.trajetoria_macro as tm
    assert {k: trajetoria[k] for k in ("titulo", "legenda", "botao")} == {
        "titulo": tm.TITULO, "legenda": tm.LEGENDA, "botao": tm.BOTAO}
    guardada = ebt._ler(trajetoria["execucao"])
    assert [r["symbol"] for r in guardada["linhas"]] == [c["ticker"] for c in secao["cartoes"]]
    assert [r["weight"] for r in guardada["linhas"]] == [c["peso"] for c in secao["cartoes"]]
    assert guardada["modo"] == "moderate" and guardada["teto_setor"] == SEM_TETOS["teto_setor"]
    a, b = secao["cartoes"][:2]
    assert a["peso"] > a["peso_fundamental"] and b["peso"] < b["peso_fundamental"]
    assert a["impacto_macro"] is not None
    assert sum(c["peso"] for c in secao["cartoes"]) == pytest.approx(1.0)
    assert any(d.startswith("Macro Docker local · corte 02/01/2026")
               for d in out["detalhes"])


def test_lider_macro_que_quebra_vira_detalhe(cenario, monkeypatch):
    import core.macro_data.database as mdb
    _viavel(monkeypatch)

    def _quebra():
        raise RuntimeError("x")
    monkeypatch.setattr(mdb, "get_macro_source", _quebra)
    _p, secao, out = _rodar(cenario, SEM_TETOS)
    assert "Camada macro da Líder: RuntimeError." in out["detalhes"]
    assert lider.MACRO_INDISPONIVEL in secao["avisos"]
    assert sum(c["peso"] for c in secao["cartoes"]) == pytest.approx(1.0)


def test_lider_monta_os_cartoes(cenario):
    _p, secao, _out = _rodar(cenario)
    assert [c["ticker"] for c in secao["cartoes"]] == ["AAAA3", "BBBB4"]
    assert secao["cartoes"][0]["motivos"] == [ebc.MOTIVO_PADRAO_LIDER]
    assert [c["logo"] for c in secao["cartoes"]] == [ebc.logo_url("AAAA3"), ebc.logo_url("BBBB4")]
    assert sum(c["peso"] for c in secao["cartoes"]) == pytest.approx(1.0)
    assert secao["vazio"] is None
    assert str(secao["ano"]) in secao["titulo"]


def test_lider_liquidez_sem_dado_e_nomeada(cenario):
    _p, secao, _out = _rodar(cenario)
    assert secao["liquidez"] is None
    assert any("negociabilidade" in a.lower() for a in secao["avisos"])


def test_lider_correlacao(cenario):
    _p, secao, _out = _rodar(cenario)
    c = secao["correlacao"]
    assert c["trocas"] == ["🔁 AAAA3 herda a vaga de CCCC3 (Geração) — correlação 0.91"]
    assert c["detalhes"] == [ebc.AVISO_MARKOWITZ]
    corr, div = c["cartoes"]
    assert (corr["valor"], corr["delta"], corr["positivo"]) == ("0.40", "-0.20 vs 0.60 antes", True)
    assert (div["valor"], div["delta"], div["positivo"]) == ("0.55", "+0.05 vs 0.50 antes", True)
    assert c["pares"]["linhas"] == ["• AAAA3 × BBBB4: ρ = 0.82"]


def test_cartao_antes_depois_neutro_e_sem_dado():
    neutro = ebc._cartao_antes_depois("X", 0.5, 0.502, menor_melhor=True, ajuda="a")
    assert neutro["positivo"] is None
    pior = ebc._cartao_antes_depois("X", 0.3, 0.5, menor_melhor=True, ajuda="a")
    assert pior["positivo"] is False
    sem = ebc._cartao_antes_depois("X", None, float("nan"), menor_melhor=False, ajuda="a")
    assert (sem["valor"], sem["delta"], sem["positivo"]) == ("N/D", None, None)


def test_lider_correlacao_desligada(cenario):
    _p, secao, _out = _rodar(cenario, {**PARAMS, "diversificar_corr": False})
    assert secao["correlacao"] is None


def test_lider_liquidez_troca_formatada():
    secao = ebc._secao_liquidez([{"sai": "AAAA3", "entra": "AAAA4",
                                  "giro_sai": 50_000.0, "giro_entra": 1_000_000.0}])
    sai, entra = secao["cartoes"]
    assert (sai["titulo"], sai["positivo"], sai["delta"]) == ("Saiu · AAAA3", False, None)
    assert sai["valor"].endswith("mil/dia")
    assert (entra["titulo"], entra["positivo"]) == ("Entrou · AAAA4", True)
    assert entra["delta"] == "20× mais negociável"


def test_lider_falha_vira_tipo_do_erro(cenario, monkeypatch):
    def _quebra(*_a, **_k):
        raise RuntimeError("segredo do banco")
    monkeypatch.setattr(lider, "selecionar_por_segmento", _quebra)
    _p, secao, out = _rodar(cenario)
    assert secao["vazio"] == ebc.FALHA_LIDER
    assert out["detalhes"] == ["Líder: RuntimeError."]
    assert "segredo" not in str(secao)


def test_lider_liquidez_que_quebra_e_nomeada(cenario, monkeypatch):
    def _quebra(**_k):
        raise OSError("segredo")
    monkeypatch.setattr(db, "load_giro_diario", _quebra)
    _p, secao, out = _rodar(cenario)
    assert "Liquidez da Líder: OSError." in out["detalhes"]
    assert secao["cartoes"]


def test_lider_sem_lider(cenario, monkeypatch):
    monkeypatch.setattr(lider, "selecionar_por_segmento", lambda *_a, **_k: [])
    _p, secao, _out = _rodar(cenario)
    assert secao["vazio"] == ebc.SEM_LIDER
    assert secao["cartoes"] == []


def test_avaliador_usa_regras_e_cache(monkeypatch):
    from core.inteligencia_ativos import veredito
    ebc._avaliacao_cache.clear()
    chamadas = []

    def _avaliar(tk, nome=None, setor=None):
        chamadas.append((tk, setor))
        return object()
    monkeypatch.setattr(veredito, "avaliar_acao_b3", _avaliar)
    a = ebc._avaliar_b3("aaaa3.SA", "Energia")
    assert ebc._avaliar_b3("AAAA3", "Energia") is a
    assert chamadas == [("AAAA3", "Energia")]
    ebc._avaliacao_cache.clear()


def test_rodar_entrega_a_secao_lider(geracao_falsa, monkeypatch):  # noqa: F811
    pedido: dict = {}

    def _lider(*_a, **k):
        pedido.update(k)
        return {"titulo": "Líder"}
    monkeypatch.setattr(ebc, "_lider", _lider)
    corpo = cliente.get(RODAR).json()
    assert corpo["lider"] == {"titulo": "Líder"}
    assert pedido["filtro_nf"] is False


def test_rodar_com_o_filtro_ligado_gera_de_novo(geracao_falsa, monkeypatch):  # noqa: F811
    pedido: list = []

    def _lider(*_a, **k):
        pedido.append(k["filtro_nf"])
        return {"titulo": "Líder"}
    monkeypatch.setattr(ebc, "_lider", _lider)
    cliente.get(RODAR)
    cliente.get(RODAR, params={"pb3_filtro_nf": "true"})
    cliente.get(RODAR, params={"pb3_filtro_nf": "true"})
    # O segundo pedido ligado vem do cache; o primeiro não aproveita o desligado.
    assert pedido == [False, True]
    assert geracao_falsa["gerar"] == 2


def test_rodar_recusa_filtro_invalido(geracao_falsa):  # noqa: F811
    r = cliente.get(RODAR, params={"pb3_filtro_nf": "talvez"})
    assert r.status_code == 422 and geracao_falsa["preparar"] == 0


def test_rodar_com_falha_traz_lider_vazio(geracao_falsa, monkeypatch):  # noqa: F811
    import core.b3_geracao_runner as runner

    def _quebra(**_k):
        raise RuntimeError("x")
    monkeypatch.setattr(runner, "preparar_universo", _quebra)
    assert cliente.get(RODAR).json()["lider"] is None
