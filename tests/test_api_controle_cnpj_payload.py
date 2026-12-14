"""Montadores do Controle CNPJ: o JSON de cada rota, com o repositório trocado por fakes.

Só dado sintético. O ``repo`` do módulo da API é trocado por um objeto com as
mesmas funções de leitura; nada toca banco nem rede.
"""
from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace

import pytest

import api.controle_cnpj_payload as cp
from api.comum import TelaIndisponivel
from core.pj import repositorio as repo_real
from core.pj.plano_contas import PLANO_PADRAO, Categoria, PlanoDeContas

HOJE = date(2026, 3, 15)


def _l(id_, data, valor, categoria="receita_servicos", status="pago", origem="manual",
       chave=None, descricao="Lançamento", parcela=1, total=1, grupo=None):
    return {"id": id_, "data": data, "descricao": descricao, "valor": valor,
            "categoria": categoria, "status": status, "origem": origem,
            "contraparte": None, "chave": chave, "parcela": parcela, "total_parcelas": total,
            "grupo_categoria": grupo}


EMPRESA = {"cnpj": "12345678000190", "razao_social": "Empresa Teste Ltda", "anexo_simples": "III",
           "saldo_inicial": 1000.0, "data_saldo_inicial": date(2025, 12, 31)}
LANCS = [
    _l("1", date(2026, 1, 10), 1000.0, origem="extrato", chave="k1", descricao="Cliente Alfa"),
    _l("2", date(2026, 2, 5), 2000.0, descricao="Cliente Beta"),
    _l("3", date(2026, 2, 20), -300.0, categoria="aluguel", origem="extrato", chave="k3",
       descricao="Aluguel fevereiro"),
    _l("4", date(2025, 12, 28), 500.0, descricao="Cliente Gama"),
    _l("5", date(2026, 3, 10), -50.0, categoria=None, origem="extrato", chave="k5",
       descricao="Pix sem nome"),
    _l("6", date(2026, 3, 30), -800.0, categoria="aluguel", status="previsto",
       descricao="Aluguel", parcela=2, total=12),
    _l("7", date(2026, 3, 1), -200.0, categoria="software", status="previsto",
       descricao="Assinatura"),
    _l("8", date(2026, 2, 25), -100.0, categoria="software", chave="c1",
       descricao="Software conciliado"),
]
SALDOS_QUE_FECHAM = [{"data": date(2026, 2, 28), "saldo": 3600.0, "arquivo": "x.ofx"}]
SALDOS_QUE_NAO_FECHAM = [{"data": date(2026, 2, 28), "saldo": 3612.34, "arquivo": "x.ofx"}]


def _fake(empresa=EMPRESA, lancs=LANCS, plano=PLANO_PADRAO, saldos=SALDOS_QUE_FECHAM):
    def _lanca(valor):
        def f():
            if isinstance(valor, Exception):
                raise valor
            return valor
        return f
    return SimpleNamespace(
        obter_empresa=_lanca(empresa), listar_lancamentos=_lanca(lancs),
        plano_de_contas=_lanca(plano), listar_saldos_extrato=_lanca(saldos),
        saldo_calculado=repo_real.saldo_calculado, ANEXO_PADRAO=repo_real.ANEXO_PADRAO)


@pytest.fixture
def fontes(monkeypatch):
    monkeypatch.setattr(cp, "repo", _fake())


def _troca(monkeypatch, **kw):
    monkeypatch.setattr(cp, "repo", _fake(**kw))


MONTADORES = [
    lambda: cp.montar_base(HOJE),
    lambda: cp.montar_visao_geral(HOJE),
    lambda: cp.montar_lancamentos(None, None, None, "", HOJE),
    lambda: cp.montar_previstos(HOJE),
    lambda: cp.montar_dre(2026, 3, "mes", HOJE),
    lambda: cp.montar_balanco(None, HOJE),
    lambda: cp.montar_impostos(2026, 3, HOJE),
]


# ── contrato geral ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("montar", MONTADORES)
def test_toda_resposta_e_serializavel_e_traz_avisos(fontes, montar):
    out = montar()
    json.dumps(out)
    assert out["avisos"] == []


@pytest.mark.parametrize("fonte", ["empresa", "lancs", "plano"])
@pytest.mark.parametrize("montar", MONTADORES)
def test_falha_da_fonte_base_vira_tela_indisponivel(monkeypatch, montar, fonte):
    _troca(monkeypatch, **{fonte: RuntimeError("segredo-do-banco")})
    with pytest.raises(TelaIndisponivel) as e:
        montar()
    assert "financeiro da empresa" in str(e.value)
    assert "segredo-do-banco" not in str(e.value)


# ── /base ────────────────────────────────────────────────────────────────────

def test_base_traz_empresa_periodos_e_contagem(fontes):
    b = cp.montar_base(HOJE)
    assert b["empresa"] == {"razao_social": "Empresa Teste Ltda", "cnpj": "12345678000190",
                            "cnpj_formatado": "12.345.678/0001-90", "anexo_simples": "III"}
    assert b["n_lancamentos"] == 8
    assert b["periodos"][0] == {"ano": 2026, "mes": 3, "rotulo": "mar/2026"}
    assert [(p["ano"], p["mes"]) for p in b["periodos"]] == [(2026, 3), (2026, 2), (2026, 1), (2025, 12)]
    assert b["mensagem_sem_lancamentos"] is None


def test_base_sem_empresa_e_sem_lancamentos(monkeypatch):
    _troca(monkeypatch, empresa=None, lancs=[])
    b = cp.montar_base(HOJE)
    assert b["empresa"] is None
    assert b["n_lancamentos"] == 0
    assert b["periodos"] == [{"ano": 2026, "mes": 3, "rotulo": "mar/2026"}]   # o mês de hoje sempre entra
    assert b["mensagem_sem_lancamentos"].startswith("Nenhum lançamento da empresa ainda.")


def test_base_anexo_padrao_quando_a_empresa_nao_tem(monkeypatch):
    _troca(monkeypatch, empresa={**EMPRESA, "anexo_simples": None, "cnpj": None})
    e = cp.montar_base(HOJE)["empresa"]
    assert e["anexo_simples"] == "III"
    assert e["cnpj"] is None and e["cnpj_formatado"] is None


# ── /visao-geral ─────────────────────────────────────────────────────────────

def test_visao_geral_kpis_do_ano_ate_hoje(fontes):
    v = cp.montar_visao_geral(HOJE)
    assert v["periodo_rotulo"] == "jan–mar/2026"
    k = v["kpis"]
    # jan 1000 + fev 2000 (receita); aluguel -300, software -100; sem categoria fora da DRE
    assert k["receita_bruta_ano"] == 3000.0
    assert k["resultado_ano"] == 2600.0
    assert k["margem"] == pytest.approx(2600.0 / 3000.0, abs=1e-4)
    assert k["sem_categoria_n"] == 1
    assert k["sem_categoria_total"] == -50.0
    assert k["saldo"] == 1000.0 + 1000 + 2000 - 300 - 100 - 50     # abertura + pagos até hoje
    assert v["kpis_tom"]["resultado_ano"] == "positivo"
    assert v["kpis_tom"]["sem_categoria"] == "negativo"
    assert "fora da DRE" in v["nota_sem_categoria"]


def test_visao_geral_janeiro_nao_repete_o_mes_no_rotulo(fontes):
    assert cp.montar_visao_geral(date(2026, 1, 20))["periodo_rotulo"] == "jan/2026"


def test_visao_geral_serie_tem_12_meses_ate_o_mes_de_hoje(fontes):
    s = cp.montar_visao_geral(HOJE)["serie"]
    assert len(s) == 12
    assert (s[0]["ano"], s[0]["mes"]) == (2025, 4)
    assert s[-1] == {"ano": 2026, "mes": 3, "rotulo": "mar/2026", "entradas": 0.0,
                     "saidas": 50.0, "resultado": 0.0}
    fev = next(x for x in s if (x["ano"], x["mes"]) == (2026, 2))
    assert (fev["entradas"], fev["saidas"], fev["resultado"]) == (2000.0, 400.0, 1600.0)


def test_conferencia_fecha_tom_positivo(fontes):
    c = cp.montar_visao_geral(HOJE)["conferencia"]
    assert c["tom"] == "positivo"
    assert c["texto"] == ("Conferência: o saldo do app fecha com o do banco em 28/02/2026 "
                          "(R$ 3.600,00).")
    assert (c["data"], c["saldo_banco"], c["saldo_app"], c["diferenca"]) == (
        "2026-02-28", 3600.0, 3600.0, 0.0)


def test_conferencia_que_nao_fecha_tom_alerta(monkeypatch):
    _troca(monkeypatch, saldos=SALDOS_QUE_NAO_FECHAM)
    c = cp.montar_visao_geral(HOJE)["conferencia"]
    assert c["tom"] == "alerta"
    assert c["texto"] == ("Conferência: em 28/02/2026 o banco tinha R$ 3.612,34 e o app calcula "
                          "R$ 3.600,00 — diferença de R$ 12,34. Falta ou sobra lançamento até "
                          "essa data.")
    assert c["diferenca"] == 12.34


def test_sem_saldo_inicial_saldo_e_conferencia_ficam_none_nao_zero(monkeypatch):
    _troca(monkeypatch, empresa={**EMPRESA, "saldo_inicial": None, "data_saldo_inicial": None})
    v = cp.montar_visao_geral(HOJE)
    assert v["kpis"]["saldo"] is None
    assert v["conferencia"] is None


def test_falha_do_saldo_de_extrato_vira_aviso_nomeado_e_a_tela_segue(monkeypatch):
    _troca(monkeypatch, saldos=RuntimeError("x"))
    v = cp.montar_visao_geral(HOJE)
    assert v["conferencia"] is None
    assert v["kpis"]["receita_bruta_ano"] == 3000.0
    assert any("saldos do extrato" in a and "RuntimeError" in a for a in v["avisos"])


def test_sem_categoria_zero_nao_tem_nota(monkeypatch):
    _troca(monkeypatch, lancs=[x for x in LANCS if x["id"] != "5"])
    v = cp.montar_visao_geral(HOJE)
    assert v["kpis"]["sem_categoria_n"] == 0
    assert v["nota_sem_categoria"] is None
    assert v["kpis_tom"]["sem_categoria"] is None


def test_margem_none_quando_nao_ha_receita(monkeypatch):
    _troca(monkeypatch, lancs=[_l("1", date(2026, 2, 1), -10.0, categoria="aluguel")])
    k = cp.montar_visao_geral(HOJE)["kpis"]
    assert k["margem"] is None and k["receita_bruta_ano"] == 0.0 and k["resultado_ano"] == -10.0


# ── /lancamentos ─────────────────────────────────────────────────────────────

def test_lancamentos_sem_periodo_traz_todos_do_mais_novo_ao_mais_antigo(fontes):
    r = cp.montar_lancamentos(None, None, None, "", HOJE)
    datas = [x["data"] for x in r["linhas"]]
    assert datas == sorted(datas, reverse=True)
    assert len(r["linhas"]) == 8
    assert r["resumo_filtro"] is None
    assert r["mensagem_vazio"] is None


def test_lancamentos_linha_tem_os_campos_do_contrato(fontes):
    r = cp.montar_lancamentos(2026, 2, None, "", HOJE)
    por_id = {x["id"]: x for x in r["linhas"]}
    assert set(por_id) == {"2", "3", "8"}
    assert por_id["3"] == {"id": "3", "data": "2026-02-20", "descricao": "Aluguel fevereiro",
                           "categoria_rotulo": "Aluguel e condomínio", "categoria": "aluguel",
                           "valor": -300.0, "situacao": "pago", "origem": "extrato"}
    assert por_id["2"]["origem"] == "manual"
    assert por_id["8"]["origem"] == "manual · conciliado"


def test_lancamentos_previsto_e_sem_categoria(fontes):
    r = cp.montar_lancamentos(2026, 3, None, "", HOJE)
    por_id = {x["id"]: x for x in r["linhas"]}
    assert por_id["6"]["situacao"] == "previsto"
    assert por_id["5"]["categoria"] is None
    assert por_id["5"]["categoria_rotulo"] == "Sem categoria"
    assert r["pendentes_n"] == 1
    assert [p["id"] for p in r["pendentes"]] == ["5"]
    assert set(r["pendentes"][0]) == {"id", "data", "descricao", "valor"}


def test_pendentes_vem_do_periodo_e_ignoram_os_filtros(fontes):
    """Como a view: a lista "Classificar" usa o período inteiro, não só as linhas filtradas."""
    r = cp.montar_lancamentos(2026, 3, ["aluguel"], "", HOJE)
    assert "5" not in {x["id"] for x in r["linhas"]}
    assert [p["id"] for p in r["pendentes"]] == ["5"]


def test_lancamentos_filtro_por_categoria_e_resumo(fontes):
    r = cp.montar_lancamentos(None, None, ["aluguel", "-"], "", HOJE)
    assert {x["id"] for x in r["linhas"]} == {"3", "5", "6"}
    assert r["resumo_filtro"] == {"mostrados": 3, "total": 8, "entradas": 0.0, "saidas": -1150.0}


def test_lancamentos_so_sem_categoria(fontes):
    r = cp.montar_lancamentos(None, None, ["-"], "", HOJE)
    assert [x["id"] for x in r["linhas"]] == ["5"]


def test_lancamentos_busca_ignora_acento_e_caixa(fontes):
    r = cp.montar_lancamentos(None, None, None, "ALUGUEL fevereiro", HOJE)
    assert [x["id"] for x in r["linhas"]] == ["3"]
    assert r["resumo_filtro"]["mostrados"] == 1


def test_lancamentos_filtro_sem_resultado_traz_mensagem(fontes):
    r = cp.montar_lancamentos(2026, 2, None, "zzz", HOJE)
    assert r["linhas"] == []
    assert r["mensagem_vazio"] == "Nenhum lançamento do período passa nos filtros."
    assert r["resumo_filtro"] == {"mostrados": 0, "total": 3, "entradas": 0.0, "saidas": 0.0}


def test_lancamentos_periodo_vazio_e_base_vazia(monkeypatch, fontes):
    r = cp.montar_lancamentos(2024, 5, None, "", HOJE)
    assert r["linhas"] == [] and r["mensagem_vazio"] == "Nenhum lançamento em mai/2024."
    _troca(monkeypatch, lancs=[])
    r = cp.montar_lancamentos(None, None, None, "", HOJE)
    assert r["mensagem_vazio"] == "Nenhum lançamento registrado ainda."


def test_lancamentos_opcoes_de_categoria_comecam_por_sem_categoria(monkeypatch):
    plano = PlanoDeContas((Categoria("u_comissoes", "Comissões", "despesas_operacionais"),))
    _troca(monkeypatch, plano=plano)
    o = cp.montar_lancamentos(None, None, None, "", HOJE)["categorias_opcoes"]
    assert o[0] == {"codigo": "-", "nome": "Sem categoria"}
    assert {"codigo": "u_comissoes", "nome": "Comissões"} in o
    assert len(o) == 1 + len(plano.todas)


def test_lancamentos_categoria_propria_aparece_com_o_nome(monkeypatch):
    plano = PlanoDeContas((Categoria("u_comissoes", "Comissões", "despesas_operacionais"),))
    _troca(monkeypatch, plano=plano, lancs=[_l("9", date(2026, 3, 2), -10.0, categoria="u_comissoes")])
    linha = cp.montar_lancamentos(None, None, None, "", HOJE)["linhas"][0]
    assert linha["categoria_rotulo"] == "Comissões"


def test_lancamentos_so_ano_ou_so_mes_e_erro(fontes):
    with pytest.raises(ValueError):
        cp.montar_lancamentos(2026, None, None, "", HOJE)
    with pytest.raises(ValueError):
        cp.montar_lancamentos(None, 3, None, "", HOJE)


# ── /previstos ───────────────────────────────────────────────────────────────

def test_previstos_kpis_e_linhas_com_projecao(fontes):
    p = cp.montar_previstos(HOJE)
    assert p["vazio"] is False and p["tem_projecao"] is True
    k = p["kpis"]
    assert (k["vencidos_n"], k["vencidos_total"]) == (1, -200.0)
    assert k["a_pagar_30d"] == 800.0 and k["a_receber_30d"] == 0.0
    assert k["saldo_hoje"] == 3550.0                    # 1000 + 1000 + 2000 - 300 - 100 - 50
    assert k["saldo_90d"] == 3550.0 - 200.0 - 800.0
    assert [x["id"] for x in p["linhas"]] == ["7", "6"]  # vencido entra como hoje, depois o 30/03
    v7, v6 = p["linhas"]
    assert v7 == {"id": "7", "vencimento": "2026-03-01", "descricao": "Assinatura",
                  "categoria_rotulo": "Software e assinaturas", "valor": -200.0,
                  "situacao": "vencido", "vencido": True, "saldo_apos": 3350.0}
    assert v6["descricao"] == "Aluguel (2/12)"
    assert v6["situacao"] == "em 15 dias" and v6["vencido"] is False
    assert v6["saldo_apos"] == 2550.0
    assert p["kpis_tom"] == {"vencidos": "negativo", "saldo_90d": "positivo"}


def test_previstos_sem_saldo_inicial_nao_projeta_e_nao_inventa_zero(monkeypatch):
    _troca(monkeypatch, empresa={**EMPRESA, "saldo_inicial": None, "data_saldo_inicial": None})
    p = cp.montar_previstos(HOJE)
    assert p["tem_projecao"] is False
    assert p["kpis"]["saldo_hoje"] is None and p["kpis"]["saldo_90d"] is None
    assert p["kpis_tom"]["saldo_90d"] is None
    assert [x["id"] for x in p["linhas"]] == ["7", "6"]      # ordem de vencimento
    assert all(x["saldo_apos"] is None for x in p["linhas"])


def test_previstos_vazio(monkeypatch):
    _troca(monkeypatch, lancs=[x for x in LANCS if x["status"] == "pago"])
    p = cp.montar_previstos(HOJE)
    assert p["vazio"] is True and p["linhas"] == []
    assert p["mensagem_vazio"] == "Nenhuma conta a pagar ou a receber em aberto."
    assert p["kpis"]["vencidos_n"] == 0


def test_previstos_sem_previsto_ate_90_dias_o_saldo_final_e_o_de_hoje(monkeypatch):
    longe = _l("9", date(2027, 1, 1), -10.0, status="previsto")
    _troca(monkeypatch, lancs=[*[x for x in LANCS if x["status"] == "pago"], longe])
    p = cp.montar_previstos(HOJE)
    assert p["tem_projecao"] is False
    assert p["kpis"]["saldo_90d"] == p["kpis"]["saldo_hoje"] == 3550.0



def test_previstos_dar_baixa_lista_todos_em_aberto_ate_alem_dos_90_dias(monkeypatch):
    """A tabela para nos 90 dias da projeção; a escolha de "Dar baixa" não pode perder o resto."""
    longe = _l("9", date(2027, 1, 1), -10.0, status="previsto")
    _troca(monkeypatch, lancs=[*LANCS, longe])
    p = cp.montar_previstos(HOJE)
    assert "9" not in [x["id"] for x in p["linhas"]]
    assert sorted(x["id"] for x in p["para_baixa"]) == ["6", "7", "9"]
    assert {"id": "9", "vencimento": "2027-01-01", "descricao": longe["descricao"], "valor": -10.0} in p["para_baixa"]
    assert p["data_padrao"] == HOJE.isoformat()


def test_previstos_vazio_nao_tem_o_que_baixar(monkeypatch):
    _troca(monkeypatch, lancs=[x for x in LANCS if x["status"] == "pago"])
    assert cp.montar_previstos(HOJE)["para_baixa"] == []

# ── /dre ─────────────────────────────────────────────────────────────────────

def _linhas(d):
    return {x["chave"]: x for x in d["linhas"]}


def test_dre_do_mes_tem_totais_e_categorias_na_ordem_da_view(fontes):
    d = cp.montar_dre(2026, 2, "mes", HOJE)
    chaves = [x["chave"] for x in d["linhas"]]
    assert chaves == ["receita_bruta", "receita_servicos", "deducoes", "receita_liquida", "custos",
                      "lucro_bruto", "despesas_operacionais", "aluguel", "software", "pessoal",
                      "resultado_operacional", "financeiro", "resultado"]
    por = _linhas(d)
    assert por["receita_bruta"] == {"chave": "receita_bruta", "rotulo": "Receita bruta",
                                    "valor": 2000.0, "tipo": "total"}
    assert por["deducoes"]["rotulo"] == "(−) Deduções da receita"
    assert por["receita_liquida"]["rotulo"] == "= Receita líquida"
    assert por["financeiro"]["rotulo"] == "(±) Resultado financeiro"
    assert por["resultado"]["rotulo"] == "= Resultado do período"
    assert por["aluguel"] == {"chave": "aluguel", "rotulo": "Aluguel e condomínio",
                              "valor": -300.0, "tipo": "categoria"}
    assert por["resultado"]["valor"] == 1600.0
    assert d["margem"] == pytest.approx(0.8)
    assert d["fora_do_resultado"] == []
    assert d["sem_categoria_n"] == 0 and d["sem_categoria_total"] == 0.0


def test_dre_periodos_mes_ano_e_12m(fontes):
    assert _linhas(cp.montar_dre(2026, 2, "ano", HOJE))["resultado"]["valor"] == 2600.0
    assert _linhas(cp.montar_dre(2026, 2, "12m", HOJE))["resultado"]["valor"] == 2600.0 + 500.0
    assert _linhas(cp.montar_dre(2026, 1, "12m", HOJE))["resultado"]["valor"] == 1000.0 + 500.0


def test_dre_ano_e_mes_padrao_sao_os_de_hoje(fontes):
    d = cp.montar_dre(None, None, "mes", HOJE)
    assert _linhas(d)["resultado"]["valor"] == 0.0          # março: só o sem categoria, fora da DRE
    assert d["sem_categoria_n"] == 1 and d["sem_categoria_total"] == -50.0
    assert "1 lançamento(s) sem categoria somando -R$ 50,00" in d["aviso_sem_categoria"]
    assert d["margem"] is None
    assert d["nota_regime"] is None


def test_dre_nota_de_margem_e_regime(fontes):
    d = cp.montar_dre(2026, 2, "mes", HOJE)
    assert d["nota_regime"] == ("Margem do período: 80,0% da receita bruta. Regime de caixa: cada "
                                "lançamento conta no mês em que o dinheiro passou pela conta.")


def test_dre_fora_do_resultado_vai_a_parte(monkeypatch):
    _troca(monkeypatch, lancs=[*LANCS, _l("9", date(2026, 2, 10), 5000.0, categoria="aporte_socio")])
    d = cp.montar_dre(2026, 2, "mes", HOJE)
    assert d["fora_do_resultado"] == [{"rotulo": "Aporte de sócio", "valor": 5000.0}]
    assert "aporte" in d["nota_fora_do_resultado"]
    assert "aporte_socio" not in _linhas(d)
    assert _linhas(d)["resultado"]["valor"] == 1600.0


def test_dre_categoria_propria_entra_na_linha_do_grupo(monkeypatch):
    plano = PlanoDeContas((Categoria("u_comissoes", "Comissões", "despesas_operacionais"),))
    _troca(monkeypatch, plano=plano, lancs=[_l("9", date(2026, 2, 10), -40.0, categoria="u_comissoes",
                                               grupo="despesas_operacionais")])
    por = _linhas(cp.montar_dre(2026, 2, "mes", HOJE))
    assert por["u_comissoes"]["rotulo"] == "Comissões" and por["u_comissoes"]["valor"] == -40.0


def test_dre_sem_lancamento_nao_lista_categoria_zerada(fontes):
    por = _linhas(cp.montar_dre(2026, 3, "mes", HOJE))
    assert "receita_servicos" not in por and "aluguel" not in por


# ── /balanco ─────────────────────────────────────────────────────────────────

def test_balanco_de_hoje(fontes):
    b = cp.montar_balanco(None, HOJE)
    assert b["data"] == "2026-03-15"
    assert [x["valor"] for x in b["datas"]][0] == "2026-03-15"
    assert b["datas"][0]["rotulo"] == "Hoje (15/03/2026)"
    assert b["datas"][1] == {"valor": "2026-02-28", "rotulo": "Fim de fev/2026"}
    bal = b["balanco"]
    assert set(bal) == {"total_ativo", "total_passivo", "total_pl", "total_passivo_mais_pl",
                        "ativo", "passivo", "patrimonio_liquido", "contas_em_aberto"}
    assert bal["contas_em_aberto"] is True
    assert bal["total_ativo"] == pytest.approx(bal["total_passivo"] + bal["total_pl"], abs=0.01)
    assert bal["total_passivo_mais_pl"] == pytest.approx(bal["total_ativo"], abs=0.01)
    nomes_ativo = [x["nome"] for x in bal["ativo"]]
    assert nomes_ativo == ["Caixa e bancos"]            # linhas zeradas ficam de fora, como na tela
    assert bal["ativo"][0]["valor"] == 3550.0
    assert b["balanco_tom"] == "positivo"
    assert any(n.startswith("Balanço gerencial") for n in b["notas"])
    assert not any("Em data passada" in n for n in b["notas"])


def test_balanco_em_data_passada_exclui_contas_em_aberto_e_diz_por_que(fontes):
    b = cp.montar_balanco(date(2026, 2, 28), HOJE)
    assert b["data"] == "2026-02-28"
    assert b["balanco"]["contas_em_aberto"] is False
    assert b["balanco"]["ativo"][0]["valor"] == 3600.0
    assert any("Em data passada" in n for n in b["notas"])


def test_balanco_sem_saldo_de_abertura_e_none_com_nota(monkeypatch):
    _troca(monkeypatch, empresa={**EMPRESA, "saldo_inicial": None, "data_saldo_inicial": None})
    b = cp.montar_balanco(None, HOJE)
    assert b["balanco"] is None
    assert b["balanco_tom"] is None
    assert b["notas"] == ["Sem saldo de abertura não há caixa, e sem caixa não há balanço. Importe "
                          "um extrato com saldo em Configurações › Atualização de dados › "
                          "🏢 CNPJ."]
    assert len(b["datas"]) >= 1


def test_balanco_sem_empresa_tambem_e_none(monkeypatch):
    _troca(monkeypatch, empresa=None)
    assert cp.montar_balanco(None, HOJE)["balanco"] is None


def test_balanco_notas_de_emprestimo_negativo_e_sem_categoria(monkeypatch):
    lancs = [*LANCS, _l("9", date(2026, 2, 10), -500.0, categoria="emprestimo")]
    _troca(monkeypatch, lancs=lancs)
    notas = cp.montar_balanco(None, HOJE)["notas"]
    assert any(n.startswith("Empréstimos negativos") for n in notas)
    assert any(n.startswith("Movimentos sem categoria") for n in notas)


# ── /impostos ────────────────────────────────────────────────────────────────

def test_impostos_kpis_do_mes(fontes):
    i = cp.montar_impostos(2026, 2, HOJE)
    k = i["kpis"]
    assert i["periodo_rotulo"] == "fev/2026"
    assert k["receita_mes"] == 2000.0
    assert k["rbt12"] > 0 and k["rbt12_proporcional"] is True    # menos de 12 meses de histórico
    assert k["rbt12_detalhe"] == "proporcional (menos de 12 meses)"
    assert k["anexo_aplicado"] == "III"
    assert k["faixa"] == 1
    assert 0 < k["aliquota_efetiva"] < 0.1
    assert k["das_estimado"] == pytest.approx(k["receita_mes"] * k["aliquota_efetiva"], abs=0.01)
    assert k["vencimento_rotulo"] == "mar/2026"
    assert i["empresa_anexo"] == "III"
    assert i["aviso_estimativa"] is None
    assert i["das_pago"] is None and i["das_diferenca"] is None and i["nota_das_pago"] is None
    assert i["nota_estimativa"].startswith("Estimativa. O valor oficial é o do PGDAS-D")


def test_impostos_dezembro_vence_em_janeiro(fontes):
    assert cp.montar_impostos(2025, 12, HOJE)["kpis"]["vencimento_rotulo"] == "jan/2026"


def test_impostos_das_pago_e_diferenca(monkeypatch):
    das = _l("9", date(2026, 3, 20), -100.0, categoria="das")
    _troca(monkeypatch, lancs=[*LANCS, das])
    i = cp.montar_impostos(2026, 2, HOJE)
    est = i["kpis"]["das_estimado"]
    assert i["das_pago"] == 100.0
    assert i["das_diferenca"] == round(100.0 - est, 2)
    assert i["nota_das_pago"].startswith("DAS pago em mar/2026: R$ 100,00 (estimado R$ ")


def test_impostos_fator_r_no_anexo_v_com_folha(monkeypatch):
    lancs = [_l("1", date(2026, 1, 5), 10000.0),
             _l("2", date(2026, 1, 6), -3000.0, categoria="pro_labore"),
             _l("3", date(2026, 2, 5), 10000.0)]
    _troca(monkeypatch, empresa={**EMPRESA, "anexo_simples": "V"}, lancs=lancs)
    i = cp.montar_impostos(2026, 2, HOJE)
    assert i["empresa_anexo"] == "V"
    assert i["fator_r"] == pytest.approx(0.3)
    assert i["nota_fator_r"].startswith("Fator R: 30,0% (folha de 12 meses ÷ RBT12).")
    assert i["kpis"]["anexo_aplicado"] == "III"     # fator R >= 28%


def test_impostos_fora_do_simples_nao_vira_zero(monkeypatch):
    lancs = [_l("1", date(2026, 1, 5), 6_000_000.0), _l("2", date(2026, 2, 5), 1000.0)]
    _troca(monkeypatch, lancs=lancs)
    i = cp.montar_impostos(2026, 2, HOJE)
    assert i["kpis"]["das_estimado"] is None
    assert i["kpis"]["aliquota_efetiva"] is None and i["kpis"]["faixa"] is None
    assert "fora do limite do Simples" in i["aviso_estimativa"]


def test_impostos_ano_e_mes_padrao_sao_os_de_hoje(fontes):
    assert cp.montar_impostos(None, None, HOJE)["periodo_rotulo"] == "mar/2026"


def test_impostos_rbt12_detalhe_com_12_meses_de_historico_e_o_texto_da_view(monkeypatch):
    lancs = [_l(str(i), date(2025 + (i // 12), i % 12 + 1, 10), 1000.0) for i in range(14)]
    _troca(monkeypatch, lancs=lancs)
    k = cp.montar_impostos(2026, 2, HOJE)["kpis"]
    assert k["rbt12_proporcional"] is False
    assert k["rbt12_detalhe"] == "12 meses anteriores"


def test_impostos_das_diferenca_e_none_quando_o_estimado_e_none(monkeypatch):
    """RBT12 acima do teto: sem DAS estimado. DAS pago existe, mas a diferença não é o valor pago."""
    lancs = [_l("1", date(2026, 1, 10), 5_000_000.0),
             _l("2", date(2026, 2, 10), 1000.0),
             _l("3", date(2026, 3, 20), -100.0, categoria="das")]
    _troca(monkeypatch, lancs=lancs)
    i = cp.montar_impostos(2026, 2, HOJE)
    assert i["kpis"]["das_estimado"] is None
    assert i["das_pago"] == 100.0
    assert i["das_diferenca"] is None
    assert i["nota_das_pago"] == ("DAS pago em mar/2026: R$ 100,00 "
                                  "(sem DAS estimado para comparar).")


# ── /lancamentos: código de categoria que não existe mais ───────────────────

def _ids(out):
    return {x["id"] for x in out["linhas"]}


def test_lancamentos_codigo_desconhecido_e_descartado_como_na_view(fontes):
    tudo = cp.montar_lancamentos(None, None, None, "", HOJE)
    so_desconhecido = cp.montar_lancamentos(None, None, ["categoria_que_sumiu"], "", HOJE)
    assert _ids(so_desconhecido) == _ids(tudo)               # só desconhecidos: sem filtro de categoria
    assert so_desconhecido["resumo_filtro"] is None
    misto = cp.montar_lancamentos(None, None, ["categoria_que_sumiu", "aluguel"], "", HOJE)
    assert _ids(misto) == _ids(cp.montar_lancamentos(None, None, ["aluguel"], "", HOJE))
    assert _ids(misto) == {x["id"] for x in LANCS if x["categoria"] == "aluguel"}
    sem = cp.montar_lancamentos(None, None, ["categoria_que_sumiu", "-"], "", HOJE)
    assert _ids(sem) == {x["id"] for x in LANCS if not x["categoria"]}
