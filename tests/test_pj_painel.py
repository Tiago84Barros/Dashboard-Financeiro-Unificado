"""core/pj/painel: o que a tela Controle CNPJ montava sozinha, agora sem Streamlit.

Dados sintéticos. ``hoje`` entra por parâmetro, então nada depende do relógio.
"""
from __future__ import annotations

from datetime import date

from core.pj import painel
from core.pj.plano_contas import PLANO_PADRAO

HOJE = date(2026, 3, 15)


def _lanc(id_, data, valor, status="pago", categoria="receita_servicos",
          parcela=1, total=1, descricao="Lançamento"):
    return {"id": id_, "data": data, "descricao": descricao, "valor": valor,
            "categoria": categoria, "status": status, "origem": "manual",
            "contraparte": None, "chave": None, "parcela": parcela, "total_parcelas": total}


LANCS = [
    _lanc("1", date(2026, 1, 10), 1000.0),
    _lanc("2", date(2026, 2, 5), 2000.0),
    _lanc("3", date(2026, 2, 20), -300.0, categoria="aluguel"),
    _lanc("4", date(2025, 12, 28), 500.0),
    _lanc("5", date(2026, 3, 30), -800.0, status="previsto", categoria="aluguel",
          parcela=2, total=12, descricao="Aluguel"),
]


def test_rotulo_mes():
    assert painel.rotulo_mes(2026, 1) == "jan/2026"
    assert painel.rotulo_mes(2025, 12) == "dez/2025"


def test_periodos_disponiveis_inclui_hoje_e_ordena_do_mais_novo():
    assert painel.periodos_disponiveis(LANCS, HOJE) == [
        (2026, 3), (2026, 2), (2026, 1), (2025, 12)]


def test_periodos_disponiveis_sem_lancamentos_so_tem_o_mes_de_hoje():
    assert painel.periodos_disponiveis([], HOJE) == [(2026, 3)]


def test_periodos_disponiveis_previsto_nao_conta_como_movimento():
    # O previsto de 30/03 não cria mês; o mês de hoje entra por regra.
    lancs = [_lanc("p", date(2026, 7, 1), -10.0, status="previsto")]
    assert painel.periodos_disponiveis(lancs, HOJE) == [(2026, 3)]


def test_periodos_da_escolha():
    assert painel.periodos_da_escolha("Mês", 2026, 2) == [(2026, 2)]
    assert painel.periodos_da_escolha("Ano", 2026, 2) == [(2026, m) for m in range(1, 13)]


def test_periodos_da_escolha_12_meses_cruza_o_ano():
    p = painel.periodos_da_escolha("Últimos 12 meses", 2026, 2)
    assert len(p) == 12
    assert p[0] == (2026, 2)
    assert p[1] == (2026, 1)
    assert p[2] == (2025, 12)
    assert p[-1] == (2025, 3)


def test_datas_do_balanco_comeca_por_hoje_e_exclui_o_mes_corrente():
    datas = painel.datas_do_balanco(LANCS, HOJE)
    assert datas[0] == ("Hoje (15/03/2026)", HOJE)
    assert datas[1:] == [
        ("Fim de fev/2026", date(2026, 2, 28)),
        ("Fim de jan/2026", date(2026, 1, 31)),
        ("Fim de dez/2025", date(2025, 12, 31)),
    ]
    assert all(d < date(2026, 3, 1) for _, d in datas[1:])


def test_previstos_de_so_pega_previstos_e_traduz_a_categoria():
    prev = painel.previstos_de(LANCS, PLANO_PADRAO)
    assert prev == [{
        "id": "5", "descricao": "Aluguel", "valor": -800.0,
        "vencimento": date(2026, 3, 30), "categoria": PLANO_PADRAO.rotulo("aluguel"),
        "parcela": 2, "total_parcelas": 12}]


def test_previstos_de_sem_previsto_devolve_lista_vazia():
    assert painel.previstos_de(LANCS[:4], PLANO_PADRAO) == []


EMPRESA = {"saldo_inicial": 1000.0, "data_saldo_inicial": date(2025, 12, 31)}


def test_conferencia_saldo_fecha_com_diferenca_zero():
    # abertura 1000 + 1000 (jan) = 2000 em 31/01
    saldos = [{"data": date(2026, 1, 31), "saldo": 2000.0, "arquivo": "x.ofx"}]
    r = painel.conferencia_saldo(saldos, EMPRESA, LANCS)
    assert r == {"fecha": True, "data": date(2026, 1, 31), "saldo_banco": 2000.0,
                 "saldo_app": 2000.0, "diferenca": 0.0}


def test_conferencia_saldo_com_diferenca():
    saldos = [{"data": date(2026, 1, 31), "saldo": 2012.34, "arquivo": "x.ofx"}]
    r = painel.conferencia_saldo(saldos, EMPRESA, LANCS)
    assert r["fecha"] is False
    assert r["saldo_app"] == 2000.0
    assert r["diferenca"] == 12.34


def test_conferencia_saldo_usa_o_primeiro_da_lista_o_mais_recente():
    saldos = [{"data": date(2026, 2, 28), "saldo": 3700.0, "arquivo": "b.ofx"},
              {"data": date(2026, 1, 31), "saldo": 0.0, "arquivo": "a.ofx"}]
    r = painel.conferencia_saldo(saldos, EMPRESA, LANCS)
    assert r["data"] == date(2026, 2, 28)
    assert r["fecha"] is True


def test_conferencia_saldo_sem_saldo_inicial_devolve_none():
    saldos = [{"data": date(2026, 1, 31), "saldo": 2000.0, "arquivo": "x.ofx"}]
    assert painel.conferencia_saldo(saldos, {"saldo_inicial": None}, LANCS) is None
    assert painel.conferencia_saldo(saldos, None, LANCS) is None


def test_conferencia_saldo_sem_extrato_devolve_none():
    assert painel.conferencia_saldo([], EMPRESA, LANCS) is None


# ── o que a visão geral e os impostos montavam dentro da view ────────────────

def test_periodos_do_ano_ate_vai_de_janeiro_ao_mes_de_hoje():
    assert painel.periodos_do_ano_ate(HOJE) == [(2026, 1), (2026, 2), (2026, 3)]
    assert painel.periodos_do_ano_ate(date(2026, 1, 5)) == [(2026, 1)]


def test_estimativa_do_mes_bate_com_estimar_das_chamado_direto():
    from core.pj import relatorios as rel
    from core.pj.simples import estimar_das

    das = _lanc("d", date(2026, 3, 20), -70.0, categoria="das")
    lancs = [*LANCS, das]
    r = painel.estimativa_do_mes(lancs, "III", 2026, 2)
    serie = rel.serie_mensal(lancs, date(2026, 2, 1), meses=13)
    hist = rel.meses_desde_o_inicio(serie[:-1], lancs)
    esperado = estimar_das("III", [s["receita_simples"] for s in hist], serie[-1]["receita_simples"],
                           folhas_12m_anteriores=[s["folha"] for s in hist])
    assert r["estimativa"] == esperado
    assert r["seguinte"] == (2026, 3)
    assert r["das_pago"] == 70.0      # o DAS de fev paga-se em março


def test_estimativa_do_mes_dezembro_vence_em_janeiro_do_ano_seguinte():
    r = painel.estimativa_do_mes(LANCS, "III", 2025, 12)
    assert r["seguinte"] == (2026, 1)
