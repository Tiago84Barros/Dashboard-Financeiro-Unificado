"""O app web mostra os mesmos números do Streamlit.

Mesma entrada sintética; de um lado o montador da API, do outro as funções de
``core.pj`` e ``core.previstos`` chamadas direto, do jeito que a view as chama.
Se a conta de uma das pontas mudar sozinha, aqui quebra.
"""
from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

import api.controle_cnpj_payload as cp
from core.pj import painel
from core.pj import relatorios as rel
from core.pj import repositorio as repo_real
from core.pj.plano_contas import PLANO_PADRAO
from core.pj.simples import estimar_das
from core.previstos import projetar_saldo, resumir
from core.utils import fmt_moeda

HOJE = date(2026, 6, 20)
EMPRESA = {"cnpj": "12345678000190", "razao_social": "Empresa Teste Ltda", "anexo_simples": "V",
           "saldo_inicial": 5000.0, "data_saldo_inicial": date(2025, 6, 30)}


def _l(i, data, valor, categoria, status="pago", desc="x"):
    return {"id": str(i), "data": data, "descricao": desc, "valor": valor, "categoria": categoria,
            "status": status, "origem": "manual", "contraparte": None, "chave": None,
            "parcela": 1, "total_parcelas": 1, "grupo_categoria": None}


def _lancs() -> list[dict]:
    """Quinze meses de movimento sintético, com folha, DAS, aporte, previstos e um sem categoria."""
    out, n = [], 0
    for k in range(15):
        a, m = divmod(2025 * 12 + 3 + k - 1, 12)
        a, m = a, m + 1
        base = 8000.0 + 700.0 * (k % 5)
        for valor, cat in ((base, "receita_servicos"), (-0.07 * base, "das"), (-2400.0, "pro_labore"),
                           (-900.0, "aluguel"), (-150.0, "software")):
            n += 1
            out.append(_l(n, date(a, m, 10), round(valor, 2), cat, desc=f"mov {n}"))
    out += [
        _l(900, date(2026, 5, 3), 10_000.0, "aporte_socio", desc="aporte"),
        _l(901, date(2026, 6, 2), -77.7, None, desc="pix sem nome"),
        _l(902, date(2026, 6, 10), -1200.0, "aluguel", "previsto", "aluguel vencido"),
        _l(903, date(2026, 7, 5), -450.0, "software", "previsto", "assinatura"),
        _l(904, date(2026, 7, 25), 3000.0, "receita_servicos", "previsto", "cliente"),
        _l(905, date(2026, 12, 1), -999.0, "aluguel", "previsto", "longe"),
    ]
    return out


LANCS = _lancs()
SALDOS = [{"data": date(2026, 4, 30), "saldo": 12345.67, "arquivo": "x.ofx"}]


@pytest.fixture(autouse=True)
def _fontes(monkeypatch):
    monkeypatch.setattr(cp, "repo", SimpleNamespace(
        obter_empresa=lambda: EMPRESA, listar_lancamentos=lambda: LANCS,
        plano_de_contas=lambda: PLANO_PADRAO, listar_saldos_extrato=lambda: SALDOS,
        saldo_calculado=repo_real.saldo_calculado, ANEXO_PADRAO=repo_real.ANEXO_PADRAO))


def test_dre_do_mes_do_ano_e_de_12_meses_batem_com_rel_dre():
    for periodo, escolha in (("mes", "Mês"), ("ano", "Ano"), ("12m", "Últimos 12 meses")):
        direto = rel.dre(LANCS, painel.periodos_da_escolha(escolha, 2026, 4))
        api = cp.montar_dre(2026, 4, periodo, HOJE)
        linhas = {x["chave"]: x["valor"] for x in api["linhas"]}
        assert linhas["resultado"] == direto["resultado"]
        assert linhas["receita_liquida"] == direto["receita_liquida"]
        assert linhas["lucro_bruto"] == direto["lucro_bruto"]
        assert linhas["resultado_operacional"] == direto["resultado_operacional"]
        for grupo in ("receita_bruta", "deducoes", "custos", "despesas_operacionais", "pessoal", "financeiro"):
            assert linhas[grupo] == direto["grupos"][grupo]
        for cod, v in direto["categorias"].items():
            if v and PLANO_PADRAO.por_codigo[cod].grupo != "fora_do_resultado":
                assert linhas[cod] == v
        fora = {x["rotulo"]: x["valor"] for x in api["fora_do_resultado"]}
        assert fora == {PLANO_PADRAO.rotulo(c): v for c, v in direto["categorias"].items()
                        if v and PLANO_PADRAO.por_codigo[c].grupo == "fora_do_resultado"}
        assert api["margem"] == direto["margem"]
        assert (api["sem_categoria_n"], api["sem_categoria_total"]) == (
            direto["sem_categoria_n"], direto["sem_categoria_total"])


def test_visao_geral_bate_com_a_dre_do_ano_e_com_o_saldo_calculado():
    v = cp.montar_visao_geral(HOJE)
    d = rel.dre(LANCS, [(2026, m) for m in range(1, HOJE.month + 1)])
    k = v["kpis"]
    assert k["receita_bruta_ano"] == d["grupos"]["receita_bruta"]
    assert k["resultado_ano"] == d["resultado"] and k["margem"] == d["margem"]
    assert k["saldo"] == repo_real.saldo_calculado(EMPRESA, LANCS, HOJE)
    assert (k["sem_categoria_n"], k["sem_categoria_total"]) == (d["sem_categoria_n"], d["sem_categoria_total"])
    serie = rel.serie_mensal(LANCS, date(2026, HOJE.month, 1))
    assert [(s["ano"], s["mes"], s["entradas"], s["saidas"], s["resultado"]) for s in v["serie"]] == [
        (s["ano"], s["mes"], s["entradas"], s["saidas"], s["resultado"]) for s in serie]
    conf = painel.conferencia_saldo(SALDOS, EMPRESA, LANCS)
    assert v["conferencia"]["saldo_app"] == conf["saldo_app"]
    assert v["conferencia"]["diferenca"] == conf["diferenca"]
    assert v["conferencia"]["tom"] == ("positivo" if conf["fecha"] else "alerta")


def test_conferencia_que_fecha_bate_com_o_painel_e_com_o_texto_da_view(monkeypatch):
    app = repo_real.saldo_calculado(EMPRESA, LANCS, date(2026, 4, 30))
    saldos = [{"data": date(2026, 4, 30), "saldo": app, "arquivo": "x.ofx"}]
    monkeypatch.setattr(cp, "repo", SimpleNamespace(
        obter_empresa=lambda: EMPRESA, listar_lancamentos=lambda: LANCS,
        plano_de_contas=lambda: PLANO_PADRAO, listar_saldos_extrato=lambda: saldos,
        saldo_calculado=repo_real.saldo_calculado, ANEXO_PADRAO=repo_real.ANEXO_PADRAO))
    conf = painel.conferencia_saldo(saldos, EMPRESA, LANCS)
    assert conf["fecha"] is True
    c = cp.montar_visao_geral(HOJE)["conferencia"]
    assert c["tom"] == "positivo"
    assert (c["saldo_banco"], c["saldo_app"], c["diferenca"]) == (app, app, 0.0)
    assert c["data"] == "2026-04-30"
    assert c["texto"] == ("Conferência: o saldo do app fecha com o do banco em 30/04/2026 "
                          f"({fmt_moeda(app)}).")


@pytest.mark.parametrize("ano,mes", [(2026, 5), (2026, 1), (2025, 12), (2025, 4)])
def test_impostos_batem_com_estimar_das_na_conta_original_da_view(ano, mes):
    """A conta como a view a fazia antes de subir para o painel (cópia da original)."""
    serie = rel.serie_mensal(LANCS, date(ano, mes, 1), meses=13)
    anteriores, atual = serie[:-1], serie[-1]
    historico = rel.meses_desde_o_inicio(anteriores, LANCS)
    est = estimar_das("V", [s["receita_simples"] for s in historico], atual["receita_simples"],
                      folhas_12m_anteriores=[s["folha"] for s in historico])
    seguinte = (ano, mes + 1) if mes < 12 else (ano + 1, 1)
    das_pago = rel.serie_mensal(LANCS, date(*seguinte, 1), meses=1)[0]["das_pago"]

    i = cp.montar_impostos(ano, mes, HOJE)
    k = i["kpis"]
    assert k["receita_mes"] == est.receita_mes
    assert k["rbt12"] == est.rbt12 and k["rbt12_proporcional"] == est.rbt12_proporcional
    # texto da view (views/controle_cnpj.py, card RBT12)
    assert k["rbt12_detalhe"] == ("proporcional (menos de 12 meses)" if est.rbt12_proporcional
                                  else "12 meses anteriores")
    assert k["aliquota_efetiva"] == est.aliquota_efetiva
    assert k["das_estimado"] == est.das_estimado
    assert k["anexo_aplicado"] == est.anexo_aplicado and k["faixa"] == est.faixa
    assert i["fator_r"] == est.fator_r
    assert i["aviso_estimativa"] == est.aviso
    assert i["das_pago"] == (das_pago or None)


@pytest.mark.parametrize("data", [HOJE, date(2026, 4, 30), date(2025, 12, 31), date(2025, 7, 31)])
def test_balanco_bate_com_rel_balanco(data):
    b = rel.balanco(LANCS, EMPRESA["saldo_inicial"], EMPRESA["data_saldo_inicial"], data,
                    contas_em_aberto=data >= HOJE)
    api = cp.montar_balanco(data, HOJE)["balanco"]
    assert (api["total_ativo"], api["total_passivo"], api["total_pl"]) == (
        b["total_ativo"], b["total_passivo"], b["total_pl"])
    assert api["contas_em_aberto"] is b["contas_em_aberto"]
    assert [(x["nome"], x["valor"]) for x in api["ativo"]] == [(n, v) for n, v in b["ativo"] if v]
    assert [(x["nome"], x["valor"]) for x in api["passivo"]] == [(n, v) for n, v in b["passivo"] if v]
    assert [(x["nome"], x["valor"]) for x in api["patrimonio_liquido"]] == [
        (n, v) for n, v in b["patrimonio_liquido"] if v]
    assert abs(api["total_ativo"] - api["total_passivo_mais_pl"]) < 0.01      # fecha


def test_previstos_batem_com_resumir_e_projetar_saldo():
    previstos = painel.previstos_de(LANCS, PLANO_PADRAO)
    r = resumir(previstos, HOJE)
    saldo = repo_real.saldo_calculado(EMPRESA, LANCS, HOJE)
    proj = projetar_saldo(saldo, previstos, HOJE, HOJE + timedelta(days=90))
    p = cp.montar_previstos(HOJE)
    k = p["kpis"]
    assert (k["vencidos_n"], k["vencidos_total"], k["a_pagar_30d"], k["a_receber_30d"]) == (
        r["n_vencidos"], r["total_vencido"], r["a_pagar"], r["a_receber"])
    assert k["saldo_hoje"] == saldo and k["saldo_90d"] == proj[-1]["saldo_apos"]
    assert [x["id"] for x in p["linhas"]] == [x["id"] for x in proj]
    assert [x["saldo_apos"] for x in p["linhas"]] == [x["saldo_apos"] for x in proj]
    assert "999" not in " ".join(x["descricao"] for x in p["linhas"])       # o de dezembro fica fora dos 90 dias
    assert [x["id"] for x in p["linhas"]] == ["902", "903", "904"]


def test_lancamentos_batem_com_filtrar_lancamentos():
    for cats, busca in ((None, ""), (["aluguel"], ""), (["-", "software"], ""), (None, "mov 1"),
                        (["aluguel"], "vencido")):
        direto = rel.filtrar_lancamentos(LANCS, [None if c == "-" else c for c in cats] if cats else None, busca)
        api = cp.montar_lancamentos(None, None, cats, busca, HOJE)
        assert {x["id"] for x in api["linhas"]} == {x["id"] for x in direto}
        assert len(api["linhas"]) == len(direto)


def test_lancamentos_do_mes_batem_com_o_filtro_por_data_da_view():
    do_mes = [x for x in LANCS if x["data"].year == 2026 and x["data"].month == 6]
    api = cp.montar_lancamentos(2026, 6, None, "", HOJE)
    assert {x["id"] for x in api["linhas"]} == {x["id"] for x in do_mes}
    assert api["pendentes_n"] == len([x for x in do_mes if not x["categoria"]])
    assert [p["id"] for p in api["pendentes"]] == [
        x["id"] for x in do_mes if not x["categoria"]][:rel.MAX_PENDENTES]


def test_base_bate_com_os_periodos_do_painel():
    b = cp.montar_base(HOJE)
    assert [(p["ano"], p["mes"]) for p in b["periodos"]] == painel.periodos_disponiveis(LANCS, HOJE)
    assert [(d["rotulo"], d["valor"]) for d in cp.montar_balanco(None, HOJE)["datas"]] == [
        (r, d.isoformat()) for r, d in painel.datas_do_balanco(LANCS, HOJE)]


def test_view_e_api_usam_a_mesma_copia_das_contas_do_painel():
    """Gêmeos: a view importa do painel, não guarda cópia própria."""
    pytest.importorskip("streamlit")
    import views.controle_cnpj as view
    for nome in ("estimativa_do_mes", "periodos_do_ano_ate", "periodos_disponiveis",
                 "periodos_da_escolha", "datas_do_balanco", "previstos_de", "conferencia_saldo"):
        assert getattr(view, nome) is getattr(painel, nome)
        assert hasattr(cp, nome), f"a API não importa {nome} de core.pj.painel"
        assert getattr(cp, nome) is getattr(painel, nome)
