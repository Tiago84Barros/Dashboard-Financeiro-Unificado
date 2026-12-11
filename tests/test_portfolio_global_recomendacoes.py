"""Regra única do painel "Recomendações do motor de movimentação".

core/portfolio_global_recomendacoes.py serve o Streamlit (views/portfolio_global.py)
e a API web (api/portfolio_global_payload.py). Dados sintéticos.
"""
from __future__ import annotations

import inspect
import json
import math

import pandas as pd
import pytest

from core import portfolio_global_recomendacoes as rec
from core.global_portfolio.advisor import Acao
from core.portfolio_global_tela import MSG_INDISPONIVEL


def _acao(**kw) -> Acao:
    base = dict(symbol="AAAA3", acao="reduzir", peso_atual=0.12, peso_sugerido=0.08,
                score=-0.412, componentes={"risco": -0.02, "concentracao": -0.8},
                analisadores=frozenset({"risk", "concentration"}),
                custo_estimado=30.0, custo_calibrado=True, macro_delta=-2.5)
    base.update(kw)
    return Acao(**base)


def _macro(falha=None):
    return rec.MacroCarteiras(impactos={"AAAA3": 1.0}, textos=["macro texto"],
                              limitacoes=["macro limitação"], falha=falha)


def _df():
    return pd.DataFrame([
        {"asset_class": "b3", "symbol": "AAAA3", "weight_global": 0.6, "payload": {}},
        {"asset_class": "fii", "symbol": "CCCC11", "weight_global": 0.4, "payload": {}},
    ])


def _montar(acoes=None, *, erro=None, macro=None, **kw):
    chamadas = []

    def gerar(df, ret, pesos, alvos, total_brl, **opts):
        chamadas.append(opts)
        if erro:
            raise erro
        return list(acoes or [])

    out = rec.montar_recomendacoes(_df(), pd.DataFrame(), {"AAAA3": 0.6}, {}, 1000.0,
                                   macro=macro or _macro(), gerar=gerar, **kw)
    return out, chamadas


# ---- textos: os mesmos que a view manda ao log de lacunas ------------------

def test_textos_de_aviso_do_streamlit_sao_os_do_core():
    """A view mantém as linhas de aviso_lacuna literais (guarda de lacunas);
    o core tem de produzir o mesmo texto."""
    from views import portfolio_global as view

    src = inspect.getsource(view._painel_recomendacoes)
    assert f'"{rec.TEXTO_FALHA_MOTOR}"' in src
    assert '"Sem série mensal suficiente para o motor combinar sinais e "' in src
    assert rec.TEXTO_SEM_SERIE == ("Sem série mensal suficiente para o motor combinar "
                                   "sinais e recomendar movimentos.")
    assert 'f"Contexto macro indisponível nesta consulta ({macro.falha})."' in src
    assert rec.texto_macro_indisponivel("x") == "Contexto macro indisponível nesta consulta (x)."
    assert '"mantidas em vez de executadas: "' in src
    a, b = _acao(symbol="AAAA3"), _acao(symbol="BBBB4")
    assert rec.texto_nao_calibrados([a, b]) == (
        "2 recomendação(ões) com custo não calibrado, mantidas em vez de executadas: "
        "AAAA3, BBBB4")
    assert '"nenhum produziu sinal para este ativo"' in src
    assert rec.texto_analisadores(_acao()) == "analisadores: concentration, risk"
    assert rec.texto_analisadores(_acao(analisadores=frozenset())) == (
        "analisadores: nenhum produziu sinal para este ativo")


def test_view_reexporta_as_funcoes_do_core():
    from views import portfolio_global as view

    assert view._gerar_recomendacoes is rec.gerar_recomendacoes
    assert view._carregar_macro_carteiras is rec.carregar_macro_carteiras
    assert view.MacroCarteiras is rec.MacroCarteiras
    assert view.texto_de_custo is rec.texto_de_custo
    assert view._texto_de_limiares_motor is rec.texto_de_limiares_motor
    assert view._POLITICA_REBALANCEAMENTO is rec.POLITICA_REBALANCEAMENTO
    assert view._ROTULO_ACAO is rec.ROTULO_ACAO
    assert view._ACCENT_ACAO is rec.ACCENT_ACAO
    assert view._ALVO_TILT == rec.ALVO_TILT and view._ALVO_BL == rec.ALVO_BL


# ---- card -------------------------------------------------------------------

def test_card_tem_o_conteudo_do_html_do_streamlit():
    from design.portfolio_global_cards import card_recomendacao_html

    acao = _acao()
    card = rec.card_recomendacao(acao)
    assert card["rotulo"] == "Reduzir" and card["accent"] == "#F97316"
    assert card["pesos"] == "12.00% → 8.00%"
    assert card["score"] == "score -0.412"
    assert card["componentes"] == [{"nome": "concentracao", "valor": "-0.800"},
                                   {"nome": "risco", "valor": "-0.020"}]
    assert card["macro"] == {"texto": "macro desde a criação: -2.50/100", "tom": "negativo"}
    assert card["aviso_nao_calibrado"] is None
    html = card_recomendacao_html(acao, card["rotulo"], card["accent"], card["custo"])
    for trecho in (card["pesos"], card["score"], card["macro"]["texto"], card["custo"]):
        assert trecho in html


def test_card_nao_calibrado_indeterminado_e_sem_macro():
    card = rec.card_recomendacao(_acao(acao="indeterminado", score=None, componentes={},
                                       analisadores=frozenset(), custo_estimado=math.nan,
                                       custo_calibrado=False, macro_delta=None))
    assert card["score"] is None and card["componentes"] == [] and card["macro"] is None
    assert card["aviso_nao_calibrado"] == rec.AVISO_CARD_NAO_CALIBRADO
    assert "nan" not in card["custo"].lower()
    assert card["accent"] == rec.ACCENT_NEUTRO
    assert rec.card_recomendacao(_acao(macro_delta=0.0))["macro"]["tom"] == "positivo"


def test_ordem_segue_o_fluxo_de_decisao_e_o_peso():
    acoes = [_acao(symbol="CCCC11", acao="manter", peso_atual=0.5),
             _acao(symbol="BBBB4", acao="reduzir", peso_atual=0.01),
             _acao(symbol="AAAA3", acao="reduzir", peso_atual=0.10),
             _acao(symbol="DDDD11", acao="aumentar", peso_atual=0.0),
             _acao(symbol="EEEE4", acao="reduzir", peso_atual=0.01)]
    assert [a.symbol for a in rec.ordenar_acoes(acoes)] == [
        "DDDD11", "AAAA3", "BBBB4", "EEEE4", "CCCC11"]


# ---- painel inteiro ----------------------------------------------------------

def test_painel_completo_e_serializavel():
    acoes = [_acao(), _acao(symbol="CCCC11", acao="manter", custo_calibrado=False,
                            custo_estimado=math.nan, analisadores=frozenset())]
    out, chamadas = _montar(acoes)
    json.dumps(out)
    assert out["titulo"] == rec.TITULO and out["caption"] == rec.CAPTION_MACRO
    assert out["alvo"] is None and out["info"] is None
    assert [c["id"] for c in out["resumo"]] == list(rec.ORDEM_RESUMO_ACOES)
    assert {c["id"]: c["valor"] for c in out["resumo"]}["reduzir"] == "1"
    assert out["nao_calibrado"]["valor"] == "1"
    assert out["nao_calibrado"]["accent"] == rec.ACCENT_NAO_CALIBRADO
    assert out["avisos"] == [rec.texto_nao_calibrados([acoes[1]])]
    assert out["detalhes"][:2] == ["macro texto", "macro limitação"]
    assert rec.texto_de_limiares_motor() in out["detalhes"]
    assert "CCCC11: analisadores: nenhum produziu sinal para este ativo" in out["detalhes"]
    assert [c["symbol"] for c in out["cards"]] == ["AAAA3", "CCCC11"]
    assert chamadas == [{"macro_impacts": {"AAAA3": 1.0}, "pesos_alvo": None}]


def test_macro_falhou_vira_aviso_sem_caption():
    out, _ = _montar([_acao()], macro=_macro(falha="sem conexão"))
    assert out["caption"] is None
    assert out["avisos"][0] == "Contexto macro indisponível nesta consulta (sem conexão)."
    assert "macro texto" not in out["detalhes"]


def test_falha_do_motor_vira_info_e_aviso():
    out, _ = _montar(erro=RuntimeError("boom"))
    assert out["info"] == MSG_INDISPONIVEL
    assert out["avisos"] == [rec.TEXTO_FALHA_MOTOR]
    assert out["cards"] == [] and out["resumo"] == []


def test_motor_sem_serie_vira_info_e_aviso():
    out, _ = _montar([])
    assert out["info"] == MSG_INDISPONIVEL
    assert out["avisos"] == [rec.TEXTO_SEM_SERIE]
    assert out["limiares"] is None


def test_todos_calibrados_sem_aviso_e_cartao_verde():
    out, _ = _montar([_acao()])
    assert out["avisos"] == []
    assert out["nao_calibrado"]["positivo"] is True
    assert out["nao_calibrado"]["accent"] == rec.ACCENT_TODOS_CALIBRADOS


@pytest.mark.parametrize("alvo, esperado", [("tilt", None), ("bl", {"AAAA3": 0.7}),
                                            ("outro", None)])
def test_alvo_do_motor_com_black_litterman(alvo, esperado):
    out, chamadas = _montar([_acao()], pesos_bl={"AAAA3": 0.7}, alvo=alvo)
    assert chamadas[0]["pesos_alvo"] == esperado
    assert out["alvo"]["escolhido"] == ("bl" if alvo == "bl" else "tilt")
    assert [o["titulo"] for o in out["alvo"]["opcoes"]] == [rec.ALVO_TILT, rec.ALVO_BL]
    assert out["alvo"]["rotulo"] == rec.ROTULO_ALVO


def test_sem_black_litterman_nao_ha_escolha_mesmo_pedindo_bl():
    out, chamadas = _montar([_acao()], alvo="bl")
    assert out["alvo"] is None
    assert chamadas[0]["pesos_alvo"] is None
