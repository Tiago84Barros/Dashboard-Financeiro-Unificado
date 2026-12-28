"""O que a IA lê sobre "quanto de bolsa": a mesma conta e os mesmos avisos da tela."""
from __future__ import annotations

import pytest

from core.estrategia import aporte_tempo_llm, carteira_referencia_llm
from core.estrategia import encaixe_llm as enc
from core.estrategia import encaixe_queda as eq
from core.estrategia import encaixe_tela as tela
from core.estrategia import politica as pol
from core.estrategia import repositorio as repo
from tests.test_encaixe_fluxo import CARTEIRA


def _politica(**valores):
    nova, erros = pol.aplicar({}, valores, fonte="manual")
    assert not erros, erros
    return nova


def _completa(queda):
    """Política que passa na conclusão: só ela vale como vigente."""
    return _politica(
        objective="renda_passiva", time_horizon="longo", risk_profile="moderado",
        liquidity_need="baixa", predominant_strategy="dividendos",
        asset_class_targets={"renda_fixa": 90, "acoes_br": 10}, max_drawdown_tolerance_pct=queda)


def _registro(politica, versao=1, status="COMPLETED"):
    return repo.Registro(id="r1", version=versao, status_gravado=status,
                         schema_version=pol.SCHEMA_VERSION, politica=politica, entrevista=[],
                         completion_pct=100, completed_at=None, created_at=None, updated_at=None)


def test_texto_traz_a_mesma_conta_da_tela():
    t = enc.texto(_politica(max_drawdown_tolerance_pct=20), CARTEIRA)
    r = eq.avaliar(20.0, eq.composicao_da_carteira(CARTEIRA["posicoes"]))
    assert r.motivo in t and tela.texto_da_queda(r) in t and tela.texto_do_teto(20.0) in t


def test_avisos_fixos_acompanham_sempre():
    for politica, carteira in (({}, None), (_politica(max_drawdown_tolerance_pct=20), CARTEIRA)):
        t = enc.texto(politica, carteira)
        assert all(a in t for a in eq.AVISOS_FIXOS)


def test_sem_resposta_manda_perguntar_e_nao_traz_limite():
    t = enc.texto({}, CARTEIRA)
    assert enc.SEM_RESPOSTA in t and "no máximo" not in t


def test_texto_nunca_leva_reais():
    grande = {**CARTEIRA, "total_mercado": 987654.0, "posicoes": [
        {**p, "valor_mercado": p["valor_mercado"] * 987.654, "valor_atual": p["valor_atual"] * 987.654}
        for p in CARTEIRA["posicoes"]]}
    t = enc.texto(_politica(max_drawdown_tolerance_pct=20), grande)
    assert "R$" not in t and "987" not in t and "691" not in t


def test_carteira_de_demonstracao_e_falha_ficam_de_fora_e_sao_nomeadas():
    politica = _politica(max_drawdown_tolerance_pct=20)
    demo = enc.texto(politica, {**CARTEIRA, "data_source": "mock"})
    assert enc.CARTEIRA_DEMONSTRACAO in demo and "30%" not in demo
    assert enc.CARTEIRA_NAO_LIDA in enc.texto(politica, None)
    assert enc.CARTEIRA_NAO_LIDA in enc.texto(politica, {"data_source": "error"})


def test_composicao_para_a_entrevista_sem_julgar():
    t = enc.texto_composicao(CARTEIRA)
    assert "30%" in t and "70%" in t


def test_composicao_com_posicao_sem_valor_nao_da_percentual():
    furada = {**CARTEIRA, "posicoes": CARTEIRA["posicoes"] + [
        {"ticker": "FALTA3", "classe": "Ações BR", "moeda": "BRL", "valor_mercado": None,
         "valor_atual": None}]}
    t = enc.texto_composicao(furada)
    assert t and "30%" not in t and "70%" not in t


def test_bloco_le_a_versao_concluida(monkeypatch):
    estado = repo.Estado(vigente=_registro(_completa(20)),
                         rascunho=_registro(_completa(50), 2, "IN_PROGRESS"))
    monkeypatch.setattr(repo, "carregar", lambda **_k: estado)
    t = enc.bloco(CARTEIRA)
    assert tela.texto_do_teto(20.0) in t and tela.texto_do_teto(50.0) not in t


def test_bloco_nao_usa_os_limites_da_estrategia_que_precisa_de_revisao(monkeypatch):
    estado = repo.Estado(vigente=_registro(_completa(20), status="NEEDS_REVIEW"))
    monkeypatch.setattr(repo, "carregar", lambda **_k: estado)
    t = enc.bloco(CARTEIRA)
    assert enc.ESTRATEGIA_EM_REVISAO in t and tela.texto_do_teto(20.0) not in t
    # Ela respondeu; dizer que não respondeu seria falso.
    assert enc.SEM_RESPOSTA not in t and "30%" in t


@pytest.mark.parametrize("politica", [{}, {"max_drawdown_tolerance_pct": 20}])
def test_aviso_de_cotacao_velha_acompanha_a_carteira(politica):
    aviso = "2 cotação(ões) excedem o limite de frescor e foram marcadas como desatualizadas."
    velha = {**CARTEIRA, "avisos_dados": [aviso]}
    assert enc.texto(_politica(**politica), velha).count(aviso) == 1


def test_aviso_de_cotacao_velha_chega_a_entrevista():
    assert "cotação velha" in enc.texto_composicao({**CARTEIRA, "avisos_dados": ["cotação velha"]})


def _com_cdb(**extra):
    return {**CARTEIRA, "posicoes": CARTEIRA["posicoes"] + [
        {"ticker": "CDB TESTE", "nome": "CDB TESTE", "classe": "Renda Fixa", "moeda": "BRL",
         "valor_mercado": 100.0, "valor_atual": 100.0, **extra}]}


def test_parte_calma_leva_o_aviso_de_vender_antes_do_prazo():
    carteira = _com_cdb()
    assert eq.AVISO_NA_CURVA in eq.composicao_da_carteira(carteira["posicoes"]).avisos
    assert eq.AVISO_NA_CURVA in enc.texto_composicao(carteira)
    assert eq.AVISO_NA_CURVA in enc.texto({}, carteira)
    # Com a resposta, o aviso já vem da conta: uma vez só.
    respondida = enc.texto(_politica(max_drawdown_tolerance_pct=20), carteira)
    assert respondida.count(eq.AVISO_NA_CURVA) == 1


def test_aviso_de_prazo_aparece_mesmo_sem_percentual():
    carteira = _com_cdb()
    carteira["posicoes"].append({"ticker": "FALTA3", "classe": "Ações BR", "moeda": "BRL",
                                 "valor_mercado": None, "valor_atual": None})
    t = enc.texto_composicao(carteira)
    assert eq.AVISO_SEM_VALOR in t and eq.AVISO_NA_CURVA in t


def test_bloco_sem_estrategia_diz_que_falta(monkeypatch):
    monkeypatch.setattr(repo, "carregar", lambda **_k: repo.Estado())
    t = enc.bloco(CARTEIRA)
    assert enc.SEM_ESTRATEGIA in t and "30%" in t


@pytest.mark.parametrize("ruim", ["excecao", "tabela"])
def test_bloco_nomeia_a_estrategia_que_nao_foi_lida(monkeypatch, ruim):
    def carregar(**_k):
        if ruim == "excecao":
            raise RuntimeError("host=segredo")
        return repo.Estado(tabela_ausente=True)
    monkeypatch.setattr(repo, "carregar", carregar)
    t = enc.bloco(CARTEIRA)
    assert enc.ESTRATEGIA_NAO_LIDA in t and "segredo" not in t


def test_bloco_sem_carteira_dada_le_a_do_app(monkeypatch):
    monkeypatch.setattr(repo, "carregar", lambda **_k: repo.Estado())
    monkeypatch.setattr("core.investimentos.get_carteira", lambda: CARTEIRA)
    assert "30%" in enc.bloco()

    def quebra():
        raise RuntimeError("fora do ar")
    monkeypatch.setattr("core.investimentos.get_carteira", quebra)
    assert enc.CARTEIRA_NAO_LIDA in enc.bloco()


# -- onde a IA lê -------------------------------------------------------------------

def test_entrevista_recebe_o_plano_e_a_regra():
    from core import llm_estrategia as ent
    politica = _politica(max_drawdown_tolerance_pct=20)
    msgs = ent._mensagens(politica, [], "oi", "")
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert enc.REGRA_ENCAIXE in msgs[0]["content"]
    assert carteira_referencia_llm.REGRA_DIVISAO_ESTUDOS in msgs[0]["content"]
    assert carteira_referencia_llm.texto_do_plano() in msgs[0]["content"]
    assert tela.texto_do_teto(20.0) in msgs[0]["content"]


def test_contexto_da_entrevista_traz_o_que_oscila_na_carteira(monkeypatch):
    from core.estrategia import apresentacao as apr
    monkeypatch.setattr("core.metas.get_metas", lambda: {})
    monkeypatch.setattr("core.investimentos.get_carteira", lambda: CARTEIRA)
    assert enc.texto_composicao(CARTEIRA) in apr.montar_contexto(lambda: "", lambda: "")
    monkeypatch.setattr("core.investimentos.get_carteira",
                        lambda: {**CARTEIRA, "data_source": "mock"})
    assert "oscila" not in apr.montar_contexto(lambda: "", lambda: "")


def test_analise_de_ativo_recebe_o_encaixe():
    from core.inteligencia_ativos import contexto
    politica = _completa(20)
    ctx = contexto.montar(_registro(politica), CARTEIRA)
    assert ctx.texto_encaixe == enc.texto(politica, CARTEIRA)
    assert ctx.texto_divisao == carteira_referencia_llm.texto(politica, CARTEIRA)


def test_portfolio_fit_recebe_o_bloco_e_nao_so_a_regra():
    import tests.test_inteligencia_ativos_portfolio_fit as base
    from core.inteligencia_ativos import portfolio_fit as pf
    ctx = base._ctx()
    assert enc.TITULO in ctx.texto_encaixe
    c = pf.contexto(base._analise("TAEE11", ctx), ctx)
    assert c["risk_fit"] == ctx.texto_encaixe
    assert carteira_referencia_llm.TITULO in c["split_progress"]
    assert enc.TITULO in pf.mensagens(c, None)[1]["content"]


def test_chat_da_carteira_recebe_o_encaixe_da_propria_carteira(monkeypatch):
    from core import chat_carteira_fluxo as chat
    monkeypatch.setattr("core.carteira_atribuicao.get_atribuicao_carteira", lambda: None)
    monkeypatch.setattr("core.carteira_risco.get_risco_carteira", lambda: None)
    monkeypatch.setattr("core.contexto_mercado.bloco_contexto_mercado", lambda *_a, **_k: "MERCADO")
    monkeypatch.setattr("core.llm_context_carteira.build_carteira_geral_context",
                        lambda *_a, **_k: "CARTEIRA")
    monkeypatch.setattr("core.llm_context_global_armazem.bloco_detalhe_armazem", lambda *_a: "")
    monkeypatch.setattr(enc, "bloco", lambda carteira: f"ENCAIXE {carteira is CARTEIRA}")
    monkeypatch.setattr(aporte_tempo_llm, "bloco", lambda carteira: f"APORTE {carteira is CARTEIRA}")
    monkeypatch.setattr(carteira_referencia_llm, "bloco", lambda carteira: f"DIVISAO {carteira is CARTEIRA}")
    t = chat.contexto_geral(CARTEIRA, None, [], "oi")
    assert (t.index("CARTEIRA") < t.index("ENCAIXE True") < t.index("APORTE True")
            < t.index("DIVISAO True") < t.index("MERCADO"))


def test_chat_do_portfolio_global_avisa_que_o_modelo_fica_fora_da_conta(monkeypatch):
    import pandas as pd

    from core import chat_portfolio_global_fluxo as chat
    monkeypatch.setattr(chat, "build_global_portfolio_context", lambda *_a, **_k: "PORTFOLIO")
    monkeypatch.setattr(chat, "itens_do_veredito", lambda *_a: [])
    monkeypatch.setattr(chat.veredito, "anexar", lambda texto, _itens: (texto, {}))
    monkeypatch.setattr("core.contexto_mercado.bloco_contexto_mercado", lambda *_a, **_k: "MERCADO")
    monkeypatch.setattr("core.llm_context_global_armazem.bloco_detalhe_armazem", lambda *_a: "")
    monkeypatch.setattr(enc, "bloco", lambda: "ENCAIXE")
    monkeypatch.setattr(aporte_tempo_llm, "bloco", lambda: "APORTE")
    monkeypatch.setattr(carteira_referencia_llm, "bloco", lambda: "DIVISAO")
    t, _ = chat.contexto(pd.DataFrame(), "oi", alvos={}, total_brl=None, ret=pd.DataFrame(),
                         cob=None, pesos={}, papeis=[], acoes=[])
    ordem = [t.index(x) for x in ("PORTFOLIO", "ENCAIXE", enc.FORA_DO_MODELO, "APORTE", "DIVISAO", "MERCADO")]
    assert ordem == sorted(ordem)


def test_chats_recebem_a_regra():
    import inspect

    from core import llm_carteira, llm_global
    from core.inteligencia_ativos import portfolio_fit
    for modulo in (llm_carteira, llm_global, portfolio_fit):
        assert "{REGRA_ENCAIXE}" in inspect.getsource(modulo), modulo.__name__
        assert "{REGRA_DIVISAO_ESTUDOS}" in inspect.getsource(modulo), modulo.__name__


def test_regra_so_avisa():
    r = enc.REGRA_ENCAIXE.lower()
    for trecho in ("compra", "venda", "não suponha", "ganho", "divisão salva"):
        assert trecho in r
