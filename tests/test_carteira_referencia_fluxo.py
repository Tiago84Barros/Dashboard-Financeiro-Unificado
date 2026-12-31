"""O que as telas e a IA mostram sobre a divisão de referência. Dados inventados."""
from __future__ import annotations

import pytest

from core.estrategia import aporte_tempo_fluxo as at_fluxo
from core.estrategia import carteira_referencia as cr
from core.estrategia import carteira_referencia_fluxo as fluxo
from core.estrategia import carteira_referencia_llm as llm
from core.estrategia import encaixe_fluxo, encaixe_llm


def _pos(ticker, label, valor, moeda="BRL"):
    return {"ticker": ticker, "classe": label, "valor_mercado": valor, "moeda": moeda}


def _carteira(**extra):
    return {"data_source": "real", "posicoes": [
        _pos("AAAA3", "Ações BR", 5000.0), _pos("FFFF11", "FII", 1000.0),
        _pos("Tesouro Selic 2029", "Tesouro Direto", 4000.0)], **extra}


def _politica(divisao=None, aporte=None):
    p = {}
    if divisao:
        p["asset_class_targets"] = {"value": divisao}
    if aporte is not None:
        p[at_fluxo.CHAVE_FAZ] = {"value": True}
        p[at_fluxo.CHAVE_APORTE] = {"value": aporte}
    return p


SALVA = {"renda_fixa": 40.0, "acoes_br": 40.0, "fiis": 10.0, "exterior": 10.0}


def test_sem_estrategia_o_painel_compara_com_o_estudo():
    d = fluxo.painel({}, _carteira())
    assert d["padrao"] == "estudo"
    assert [r["chave"] for r in d["referencias"]] == ["estudo"]


def test_com_estrategia_salva_ela_e_o_padrao_e_o_estudo_fica_como_opcao():
    d = fluxo.painel(_politica(SALVA), _carteira())
    assert d["padrao"] == "estrategia"
    assert [r["chave"] for r in d["referencias"]] == ["estrategia", "estudo"]
    acoes = next(x for x in d["referencias"][0]["linhas"] if x["classe"] == "acoes_br")
    assert (acoes["atual_pct"], acoes["alvo_pct"]) == pytest.approx((50.0, 40.0))


def test_estrategia_igual_ao_estudo_nao_aparece_duas_vezes_nem_se_oferece():
    d = fluxo.painel(_politica(dict(cr.DIVISAO)), _carteira())
    assert [r["chave"] for r in d["referencias"]] == ["estrategia"]
    assert d["adotar"] is None


def test_adotar_so_propoe_a_resposta_da_estrategia():
    assert fluxo.painel(_politica(SALVA), _carteira())["adotar"] == {
        "asset_class_targets": cr.DIVISAO}


def test_carteira_que_nao_abriu_e_dita_e_nao_vira_zero():
    d = fluxo.painel(_politica(SALVA), None)
    assert d["referencias"] == [] and d["avisos"]


def test_carteira_vazia_tem_frase_propria():
    d = fluxo.painel({}, {"data_source": "real", "posicoes": []})
    assert d["referencias"] == [] and d["vazio"]


def test_painel_diz_os_limites_e_os_precos_parados():
    d = fluxo.painel({}, _carteira())
    texto = " ".join(d["limites"])
    assert "não provada" in texto and "8 anos" in texto and "preços parados" in texto


def test_resumo_fala_de_aporte_e_meses():
    r = fluxo.painel(_politica(aporte=1000.0), _carteira())["referencias"][0]
    assert r["meses"] and str(r["meses"]) in " ".join(r["resumo"])
    r0 = fluxo.painel({}, _carteira())["referencias"][0]
    assert r0["meses"] is None and "aporte mensal" in " ".join(r0["resumo"])


@pytest.mark.parametrize("mercado,pct", [("b3", 30.0), ("fii", 20.0), ("us", 40.0)])
def test_nota_de_criacao_usa_o_estudo_sem_estrategia(mercado, pct):
    n = fluxo.nota_de_criacao(mercado, {})
    assert n["classe_pct"] == pct and n["origem"] == "estudo"
    assert bool(n["etfs"]) is (mercado == "us")


@pytest.mark.parametrize("mercado", ["b3", "fii", "us"])
def test_nota_de_criacao_so_traz_o_util_e_manda_o_limite_aos_detalhes(mercado):
    n = fluxo.nota_de_criacao(mercado, {}, carteira=_carteira())
    assert "limite" not in n and "estudo" not in n
    visivel = " ".join([n["texto"], n["hoje"] or "", *(e["nome"] for e in n["etfs"])]).lower()
    for proibido in ("estudo", "provada", "estratégia desta tela", "lista do estudo"):
        assert proibido not in visivel
    assert fluxo.LIMITES[0] in n["detalhes"]


@pytest.mark.parametrize("mercado,hoje", [("b3", "50%"), ("fii", "10%"), ("us", "0%")])
def test_nota_de_criacao_diz_quanto_esta_hoje(mercado, hoje):
    n = fluxo.nota_de_criacao(mercado, {}, carteira=_carteira())
    assert n["hoje"].startswith(f"Hoje: {hoje} do patrimônio")


def test_nota_de_criacao_sem_carteira_nao_inventa_o_hoje():
    assert fluxo.nota_de_criacao("b3", {})["hoje"] is None
    vazia = {"data_source": "real", "posicoes": []}
    assert fluxo.nota_de_criacao("b3", {}, carteira=vazia)["hoje"] is None


def test_nota_de_criacao_nao_da_percentual_com_posicao_fora_da_conta():
    """Sem câmbio, o exterior sai das posições e os outros pesos incham."""
    aviso = "Posições em USD sem cotação USD/BRL válida foram mantidas fora."
    n = fluxo.nota_de_criacao("b3", {}, carteira=_carteira(
        posicoes_excluidas=["ZZZZ"], avisos_dados=[aviso]))
    assert n["hoje"] is None
    assert aviso in n["detalhes"]


@pytest.mark.parametrize("mercado", ["b3", "fii", "us"])
def test_nota_de_criacao_nao_trata_a_demonstracao_como_a_carteira_da_pessoa(mercado):
    n = fluxo.nota_de_criacao(mercado, {}, carteira=_carteira(data_source="mock"))
    assert n["hoje"] is None
    assert encaixe_fluxo.DEMONSTRACAO in n["detalhes"]


def test_nota_de_criacao_usa_a_estrategia_salva():
    n = fluxo.nota_de_criacao("us", _politica(SALVA))
    assert n["classe_pct"] == 10.0 and n["origem"] == "estrategia"
    assert [e["pct_total"] for e in n["etfs"]] == pytest.approx([6.0, 2.0, 2.0])


def test_nota_quando_a_estrategia_zera_a_classe():
    n = fluxo.nota_de_criacao("fii", _politica({"renda_fixa": 60, "acoes_br": 40, "fiis": 0,
                                                "exterior": 0}))
    assert n["classe_pct"] == 0 and "não reserva" in n["texto"]


def test_mercado_desconhecido_e_recusado():
    with pytest.raises(ValueError):
        fluxo.nota_de_criacao("cripto", {})


def test_peso_no_total():
    r = fluxo.pesos_no_total([("AAAA3", 60.0), ("BBBB3", 40.0)], 30.0)
    assert r == [("AAAA3", pytest.approx(18.0)), ("BBBB3", pytest.approx(12.0))]


def test_bloco_da_ia_traz_percentual_e_nenhum_real(monkeypatch):
    monkeypatch.setattr(encaixe_llm, "estrategia_vigente", lambda: (_politica(SALVA, 700.0), ""))
    b = llm.bloco(_carteira())
    assert llm.TITULO in b and "40%" in b and "R$" not in b and "não provada" in b


def test_bloco_da_ia_sem_estrategia_ainda_descreve_o_estudo(monkeypatch):
    monkeypatch.setattr(encaixe_llm, "estrategia_vigente", lambda: (None, "Sem estratégia salva."))
    b = llm.bloco(_carteira())
    assert "Sem estratégia salva." in b and "30%" in b


def test_bloco_da_ia_nunca_derruba_a_conversa(monkeypatch):
    monkeypatch.setattr(encaixe_llm, "estrategia_vigente", lambda: ({}, ""))
    monkeypatch.setattr(llm, "texto", lambda *a: 1 / 0)
    assert "não pôde ser feita" in llm.bloco(_carteira())


def test_regra_da_ia_so_informa():
    assert "não" in llm.REGRA_DIVISAO_ESTUDOS and "vender" in llm.REGRA_DIVISAO_ESTUDOS
