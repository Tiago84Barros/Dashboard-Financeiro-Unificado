"""Encaixe entre a queda tolerada e o que oscila na divisão do dinheiro."""
from __future__ import annotations

import pytest

from core.estrategia import encaixe_queda as eq
from core.estrategia import politica

PLANO = {"renda_fixa": 70, "acoes_br": 15, "fiis": 5, "exterior": 10}


def _plano(rf, oscila, rf_oscila=0):
    return eq.avaliar(20, eq.composicao_do_plano(
        {"renda_fixa": rf, "acoes_br": oscila}, rf_oscila_pct=rf_oscila))


# -- a pergunta sem resposta ---------------------------------------------------

@pytest.mark.parametrize("queda", [None, "", "abc", float("nan"), -1, 101, True])
def test_sem_queda_valida_pergunta_em_vez_de_supor(queda):
    r = eq.avaliar(queda, eq.composicao_do_plano(PLANO, rf_oscila_pct=0))
    assert r.situacao == eq.FALTA_RESPOSTA
    assert r.teto_pct is None and r.excesso_pp is None
    assert "queda" in r.motivo.lower()


@pytest.mark.parametrize("divisao", [None, {}, {"renda_fixa": 50, "acoes_br": 20}, {"cripto": 100}])
def test_sem_divisao_valida_pergunta_em_vez_de_supor(divisao):
    r = eq.avaliar(20, eq.composicao_do_plano(divisao, rf_oscila_pct=0))
    assert r.situacao == eq.FALTA_RESPOSTA and r.motivo


# -- a regra -------------------------------------------------------------------

def test_no_limite_cabe_e_um_passo_acima_passa():
    assert _plano(80, 20).situacao == eq.CABE
    r = _plano(79, 21)
    assert r.situacao == eq.PASSA and r.excesso_pp == 1.0 and r.teto_pct == 20


def test_soma_tudo_que_oscila():
    r = eq.avaliar(20, eq.composicao_do_plano(PLANO, rf_oscila_pct=0))
    assert r.oscila_pct == 30 and r.situacao == eq.PASSA


def test_queda_zero_so_cabe_sem_nada_que_oscile():
    assert eq.avaliar(0, eq.composicao_do_plano({"renda_fixa": 100}, rf_oscila_pct=0)).situacao == eq.CABE
    assert eq.avaliar(0, eq.composicao_do_plano({"renda_fixa": 99, "fiis": 1}, rf_oscila_pct=0)).situacao == eq.PASSA


def test_mais_do_que_oscila_nunca_mostra_queda_menor():
    quedas = [eq.queda_passada(x / 10) for x in range(0, 1001)]
    for a, b in zip(quedas, quedas[1:]):
        assert b.brasil_pct >= a.brasil_pct and b.outros_paises_pct >= a.outros_paises_pct


def test_quedas_do_brasil_na_fatia_permitida_cabem_no_limite():
    for limite in range(0, 101):
        q = eq.queda_passada(eq.teto_do_que_oscila(limite))
        assert q.brasil_pct <= limite and q.outros_paises_pct <= limite


def test_tabela_bate_com_a_conta_feita_por_outro_caminho():
    # calibrar.py (Ibovespa + CDI, série única) contra a tabela, que veio das classes.
    outro = {10: 4.6, 20: 11.1, 30: 18.5, 40: 25.7, 50: 32.3, 60: 38.6,
             70: 44.5, 80: 50.0, 90: 55.1, 100: 60.0}
    for fatia, queda in outro.items():
        assert eq.queda_passada(fatia).brasil_pct == pytest.approx(queda, abs=0.05)


# -- renda fixa ----------------------------------------------------------------

def test_renda_fixa_sem_detalhe_nao_e_dada_como_segura():
    comp = eq.composicao_do_plano({"renda_fixa": 90, "acoes_br": 10})
    r = eq.avaliar(20, comp)
    assert r.situacao == eq.INDEFINIDO and r.incompleto
    assert r.oscila_pct == 10 and r.oscila_max_pct == 100


def test_ja_passa_mesmo_sem_saber_da_renda_fixa():
    r = eq.avaliar(20, eq.composicao_do_plano({"renda_fixa": 70, "acoes_br": 30}))
    assert r.situacao == eq.PASSA and r.incompleto and r.excesso_pp == 10


def test_cabe_mesmo_no_pior_caso_da_renda_fixa():
    r = eq.avaliar(100, eq.composicao_do_plano({"renda_fixa": 70, "acoes_br": 30}))
    assert r.situacao == eq.CABE and r.incompleto


def test_ipca_na_renda_fixa_conta_como_oscila():
    r = eq.avaliar(20, eq.composicao_do_plano({"renda_fixa": 80, "acoes_br": 20}, rf_oscila_pct=50))
    assert r.oscila_pct == 60 and r.situacao == eq.PASSA


@pytest.mark.parametrize("ruim", [-1, 101, "x"])
def test_parte_da_renda_fixa_invalida_vira_desconhecida(ruim):
    assert eq.composicao_do_plano({"renda_fixa": 100}, rf_oscila_pct=ruim).desconhecido_pct == 100


def test_divisao_aceita_exatamente_o_que_a_estrategia_aceita():
    for divisao in (PLANO, {"renda_fixa": 99.7, "acoes_br": 0.1}, {"renda_fixa": 60, "acoes_br": 60}):
        _, erro = politica.normalizar("asset_class_targets", divisao)
        assert bool(erro) == bool(eq.composicao_do_plano(divisao, rf_oscila_pct=0).erro)


# -- carteira real ---------------------------------------------------------------

def _pos(classe, nome, valor, ticker="", **k):
    return {"classe": classe, "nome": nome, "ticker": ticker or nome, "valor_mercado": valor, **k}


@pytest.mark.parametrize("pos,campo", [
    (_pos("Tesouro Direto", "Tesouro Selic 2029", 100), "calmo_pct"),
    (_pos("Renda Fixa", "CDB Banco X 110% CDI", 100), "calmo_pct"),
    (_pos("Tesouro Direto", "Tesouro IPCA+ 2045", 100), "oscila_pct"),
    (_pos("Tesouro Direto", "Tesouro Prefixado 2031", 100), "oscila_pct"),
    (_pos("Tesouro Direto", "Tesouro sem nome claro", 100), "desconhecido_pct"),
    (_pos("Renda Fixa", "Debenture ACME CDI+2", 100), "desconhecido_pct"),
    (_pos("Fundo RF", "Fundo Qualquer", 100), "desconhecido_pct"),
    (_pos("Ações BR", "Empresa", 100), "oscila_pct"),
    (_pos("FII", "Fundo", 100), "oscila_pct"),
    (_pos("Ações EUA", "Company", 100, moeda="USD"), "oscila_pct"),
    (_pos("Outros", "Coisa", 100), "sem_historico_pct"),
])
def test_cada_posicao_cai_no_grupo_certo(pos, campo):
    comp = eq.composicao_da_carteira([pos])
    grupos = ("calmo_pct", "oscila_pct", "desconhecido_pct", "sem_historico_pct")
    assert {g: getattr(comp, g) for g in grupos} == {g: (100 if g == campo else 0) for g in grupos}


def test_classe_sem_historico_avisa_e_nunca_diz_que_cabe():
    r = eq.avaliar(50, eq.composicao_da_carteira([
        _pos("Tesouro Direto", "Tesouro Selic 2029", 95), _pos("Outros", "Coisa", 5)]))
    assert r.situacao == eq.INDEFINIDO and r.incompleto
    assert any("hist" in a for a in r.avisos)


def test_carteira_vazia_pergunta():
    assert eq.avaliar(20, eq.composicao_da_carteira([])).situacao == eq.FALTA_RESPOSTA


def test_posicao_sem_valor_deixa_a_conta_incompleta():
    r = eq.avaliar(50, eq.composicao_da_carteira([
        _pos("Tesouro Direto", "Tesouro Selic 2029", 100), _pos("Ações BR", "Empresa", None)]))
    assert r.incompleto and r.situacao == eq.INDEFINIDO


def test_posicao_excluida_da_leitura_deixa_a_conta_incompleta():
    selic = [_pos("Tesouro Direto", "Tesouro Selic 2029", 100)]
    assert eq.avaliar(20, eq.composicao_da_carteira(selic, excluidas=[])).situacao == eq.CABE
    r = eq.avaliar(20, eq.composicao_da_carteira(selic, excluidas=["SPY"]))
    assert r.incompleto and r.situacao == eq.INDEFINIDO
    assert eq.AVISO_SEM_VALOR in r.avisos


def test_posicao_sem_valor_impede_afirmar_que_passa():
    """30% do que foi lido pode ser bem menos da carteira inteira: não é um mínimo."""
    r = eq.avaliar(20, eq.composicao_da_carteira([
        _pos("Ações BR", "Empresa", 30), _pos("Tesouro Direto", "Tesouro Selic 2029", 70),
        _pos("Tesouro Direto", "Tesouro Selic 2031", None)]))
    assert r.situacao == eq.INDEFINIDO and r.incompleto
    assert (r.oscila_pct, r.oscila_max_pct, r.excesso_pp) == (None, None, None)
    assert (r.queda_passada, r.queda_passada_max) == (None, None)
    assert "30%" not in r.motivo and eq.AVISO_SEM_VALOR in r.avisos


def test_cdb_leva_o_aviso_de_venda_antes_do_prazo():
    comp = eq.composicao_da_carteira([_pos("Renda Fixa", "CDB Banco X 110% CDI", 100)])
    assert any("antes do prazo" in a for a in comp.avisos)


def test_plano_e_carteira_iguais_dao_a_mesma_resposta():
    carteira = eq.composicao_da_carteira([
        _pos("Tesouro Direto", "Tesouro Selic 2029", 35), _pos("Tesouro Direto", "Tesouro IPCA+ 2045", 35),
        _pos("Ações BR", "E", 15), _pos("FII", "F", 5), _pos("Ações EUA", "C", 10, moeda="USD")])
    plano = eq.composicao_do_plano(PLANO, rf_oscila_pct=50)
    a, b = eq.avaliar(40, carteira), eq.avaliar(40, plano)
    assert (a.situacao, a.oscila_pct, a.excesso_pp) == (b.situacao, b.oscila_pct, b.excesso_pp)


# -- o que toda resposta carrega ---------------------------------------------------

def test_toda_resposta_com_numero_diz_que_o_passado_nao_garante():
    for divisao in ({"renda_fixa": 100}, PLANO):
        r = eq.avaliar(20, eq.composicao_do_plano(divisao, rf_oscila_pct=0))
        assert any("não garante" in a for a in r.avisos)


def test_resultado_vira_json():
    import json
    r = eq.avaliar(20, eq.composicao_do_plano(PLANO))
    d = json.loads(json.dumps(r.para_dict(), allow_nan=False))
    assert d["situacao"] == r.situacao and d["queda_passada"]["brasil_pct"] > 0


# -- o que a tela precisa ------------------------------------------------------

def test_tabela_para_a_tela_e_a_mesma_da_conta():
    linhas = eq.tabela()
    assert [x["oscila_pct"] for x in linhas] == list(range(0, 101, 5))
    for x in linhas:
        q = eq.queda_passada(x["oscila_pct"])
        assert (x["brasil_pct"], x["outros_paises_pct"]) == (q.brasil_pct, q.outros_paises_pct)


def test_avisos_fixos_dizem_passado_recomendacao_e_reserva():
    passado, recomendacao, reserva = eq.AVISOS_FIXOS
    assert passado == eq.AVISO_PASSADO
    assert "não é uma recomendação" in recomendacao.lower()
    assert "reserva de emergência" in reserva and "data" in reserva


def test_motivo_usa_virgula_decimal():
    r = eq.avaliar(20, eq.composicao_do_plano({"renda_fixa": 77.5, "acoes_br": 22.5}, rf_oscila_pct=0))
    assert "22,5%" in r.motivo and "22.5" not in r.motivo


def test_a_ordem_das_posicoes_nao_troca_os_grupos():
    # ``calculos.pesos`` devolve do maior para o menor; a conta não pode casar por posição na lista.
    acao, selic = _pos("Ações BR", "Empresa", 30), _pos("Tesouro Direto", "Tesouro Selic 2029", 70)
    for posicoes in ([acao, selic], [selic, acao]):
        comp = eq.composicao_da_carteira(posicoes)
        assert (comp.oscila_pct, comp.calmo_pct) == (30, 70)


def test_carteira_so_com_valor_investido_usa_o_valor_investido():
    comp = eq.composicao_da_carteira([
        _pos("Ações BR", "Empresa", None, total_investido=30),
        _pos("Tesouro Direto", "Tesouro Selic 2029", None, total_investido=70)])
    assert (comp.oscila_pct, comp.calmo_pct, comp.sem_valor) == (30, 70, False)


def test_faixa_acima_do_limite_diz_pelo_menos():
    """Com renda fixa não identificada, 90% é o piso da faixa, e não o total."""
    faixa = eq.avaliar(20, eq.composicao_do_plano({"renda_fixa": 10, "acoes_br": 90}))
    exato = eq.avaliar(20, eq.composicao_do_plano({"renda_fixa": 10, "acoes_br": 90}, rf_oscila_pct=0))
    assert faixa.motivo.startswith("Pelo menos 90% oscila")
    assert exato.motivo.startswith("90% oscila")
