"""Leitura e gravação de "Imóveis e dívidas" num PostgreSQL descartável.

Pula sem ``APP4_USERS_TEST_DATABASE_URL`` (só localhost). No CI não há banco: lá
ficam os testes do quadro, das contas e da API.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal as D
from uuid import uuid4

import pytest
from sqlalchemy import text

from core import imoveis_dividas_banco as bd
from core.imoveis_dividas_quadro import com_pagamentos_novos, montar_quadro
from tests.lote_exemplo import (
    DIVIDA,
    HOJE,
    IPCA,
    MES,
    MES_ANTERIOR,
    banco_descartavel,
    lancar,
    linha_saldo,
    semear,
)


@pytest.fixture(scope="module")
def engine():
    url = os.environ.get("APP4_USERS_TEST_DATABASE_URL")
    if not url:
        pytest.skip("PostgreSQL descartável não configurado")
    with banco_descartavel(url) as e:
        yield e


@pytest.fixture
def ids(engine):
    return semear(engine)


def quadro(engine, ids, hoje=HOJE):
    (reg,), _ = com_pagamentos_novos(*bd.ler_registros(engine, ids["u"], hoje), IPCA)
    return montar_quadro(reg, hoje)


def contados(engine, ids, hoje=HOJE):
    (reg,), _ = com_pagamentos_novos(*bd.ler_registros(engine, ids["u"], hoje), IPCA)
    return [str(v["transaction_id"]) for v in reg.vinculos if v.get("automatico")]


def estado(engine, ids):
    """Tudo o que a gravação pode mexer, e os lançamentos, que ela não pode."""
    with engine.connect() as conn:
        def ler(sql):
            return [tuple(r) for r in conn.execute(text(sql), ids)]
        return {
            "saldos": ler("SELECT reference_date, installment_full, installments_left, balance_full, "
                          "method, confidence, source_note FROM debt_balance_snapshots "
                          "WHERE user_id = :u ORDER BY created_at"),
            "vinculos": ler("SELECT transaction_id::text, role FROM transaction_asset_links "
                            "WHERE user_id = :u ORDER BY role"),
            "divida": ler("SELECT outstanding_balance FROM debts WHERE user_id = :u")[0][0],
            "avaliacoes": ler("SELECT value_low FROM real_asset_valuations WHERE user_id = :u "
                              "ORDER BY created_at"),
            "lancamentos": ler("SELECT * FROM transactions WHERE user_id = :u ORDER BY id")}


def parcela(engine, ids, t, **k):
    return bd.confirmar_parcela(engine, ids["u"], ids["a"], t, ipca=IPCA, **k)


def test_fluxo_do_lote_exemplo(engine, ids):
    p, c = lancar(engine, ids, -950, MES), lancar(engine, ids, -300, MES, "Condomínio")
    antes = estado(engine, ids)
    assert contados(engine, ids) == [p]
    assert (quadro(engine, ids).saldo.valor, estado(engine, ids)) == (50_000, antes)
    assert parcela(engine, ids, p).gravou
    assert bd.confirmar_gasto(engine, ids["u"], ids["a"], c, "condominio").gravou
    q = quadro(engine, ids)
    assert (q.saldo.valor, q.saldo_com_desconto.valor) == (50_000, 47_500)
    assert (q.taxa.baixo.valor, q.taxa.alto.valor) == (3_000, 3_500)
    assert (q.liquido.baixo.valor, q.liquido.alto.valor) == (7_000, 16_500)
    assert (q.custo.valor, q.patrimonio.valor, q.foi_custo.valor) == (1_250, 490, 760)
    assert contados(engine, ids) == []
    depois = estado(engine, ids)
    assert depois["divida"] == 50_000
    assert depois["vinculos"] == [(c, "condominio"), (p, "parcela")]
    assert depois["saldos"][0] == antes["saldos"][0] and len(depois["saldos"]) == 2
    assert depois["lancamentos"] == antes["lancamentos"]


def test_taxa_sobre_a_compra_com_as_colunas_do_banco(engine, ids):
    with engine.begin() as conn:
        conn.execute(text("UPDATE real_assets SET purchase_price = 40000 WHERE id = :a"), ids)
        conn.execute(text("UPDATE debts SET original_amount = 80000, total_installments = 100 "
                          "WHERE id = :d"), ids)
    q = quadro(engine, ids)  # 40.000 x 990/800 x 5%
    assert (q.taxa.baixo.valor, q.taxa.alto.valor) == (2_475, 2_475)


def test_confirmar_duas_vezes_baixa_uma_parcela(engine, ids):
    p = lancar(engine, ids, -950, MES)
    assert parcela(engine, ids, p).gravou
    uma = estado(engine, ids)
    r = parcela(engine, ids, p)
    assert (r.gravou, "já estava" in r.mensagem) == (False, True)
    assert estado(engine, ids) == uma


def test_dois_cliques_ao_mesmo_tempo_baixam_uma_parcela(engine, ids):
    p = lancar(engine, ids, -950, MES)
    with ThreadPoolExecutor(4) as ex:
        rs = list(ex.map(lambda _: parcela(engine, ids, p).gravou, range(4)))
    assert sorted(rs) == [False, False, False, True]
    assert len(estado(engine, ids)["saldos"]) == 2


def test_dois_pagamentos_do_mesmo_mes_nao_baixam_duas_parcelas(engine, ids):
    p, q = lancar(engine, ids, -950, MES), lancar(engine, ids, -950, MES)
    parcela(engine, ids, p)
    with pytest.raises(bd.Recusa):
        parcela(engine, ids, q)
    assert len(estado(engine, ids)["saldos"]) == 2


def test_diferenca_acima_de_um_real_nao_grava_sozinha(engine, ids):
    p = lancar(engine, ids, -960, MES)
    antes = estado(engine, ids)
    r = parcela(engine, ids, p)
    assert (r.gravou, r.pode_aceitar) == (False, True)
    assert r.mensagem.startswith("Conferir parcela")
    assert estado(engine, ids) == antes
    assert parcela(engine, ids, p, aceitar_diferenca=True).gravou
    novo = estado(engine, ids)["saldos"][-1]
    assert novo[1] == D("1010.53") and "aceito sem bater" in novo[6]


def test_atraso_multa_vai_para_custo_e_nao_muda_a_parcela(engine, ids):
    p = lancar(engine, ids, -1050, date(2030, 5, 3))
    lancar_c = lancar(engine, ids, -300, MES)
    bd.confirmar_gasto(engine, ids["u"], ids["a"], lancar_c, "condominio")
    assert parcela(engine, ids, p, vencimento=MES, atrasado=True, multa=D(50)).gravou
    novo = estado(engine, ids)["saldos"][-1]
    assert novo[:4] == (MES, 1000, 50, 50_000) and "multa" in novo[6]
    q = quadro(engine, ids, date(2030, 5, 5))
    assert (q.custo.valor, q.patrimonio.valor, q.foi_custo.valor) == (1_350, 490, 860)


def test_ultima_parcela_zera_a_divida(engine, ids):
    bd.informar_saldo(engine, ids["u"], ids["a"], em=MES_ANTERIOR, saldo=D(990), parcela=D(990),
                      restantes=1, da_construtora=False, nota=None, hoje=HOJE)
    assert parcela(engine, ids, lancar(engine, ids, -950, MES)).gravou
    assert estado(engine, ids)["divida"] == 0
    assert quadro(engine, ids).saldo.valor == 0


def test_construtora_vira_fato_e_nada_e_apagado(engine, ids):
    k = {"em": MES, "saldo": D(49_200), "parcela": None, "restantes": None, "da_construtora": True,
         "nota": "boleto", "hoje": HOJE}
    antes = estado(engine, ids)
    assert bd.informar_saldo(engine, ids["u"], ids["a"], **k).gravou
    assert not bd.informar_saldo(engine, ids["u"], ids["a"], **k).gravou
    depois = estado(engine, ids)
    assert depois["saldos"][:-1] == antes["saldos"] and depois["divida"] == 49_200
    q = quadro(engine, ids)
    assert (q.saldo.valor, q.saldo.confianca) == (49_200, "fato")


def test_saldo_a_mao_liga_a_parcela_que_nao_bateu(engine, ids):
    p = lancar(engine, ids, -1200, MES)
    k = {"em": MES, "saldo": D(50_000), "parcela": D(1000), "restantes": 50, "da_construtora": False,
         "nota": None, "hoje": HOJE, "lancamento_id": p}
    assert bd.informar_saldo(engine, ids["u"], ids["a"], **k).gravou
    with pytest.raises(bd.Recusa):
        bd.informar_saldo(engine, ids["u"], ids["a"], **k)
    assert estado(engine, ids)["vinculos"] == [(p, "parcela")]


def test_valor_de_mercado_entra_como_linha_nova(engine, ids):
    k = {"em": HOJE, "baixo": D(62_000), "alto": D(71_000), "fonte": "corretor", "nota": None,
         "hoje": HOJE}
    assert bd.informar_valor(engine, ids["u"], ids["a"], **k).gravou
    assert not bd.informar_valor(engine, ids["u"], ids["a"], **k).gravou
    assert estado(engine, ids)["avaliacoes"] == [(60_000,), (62_000,)]
    assert quadro(engine, ids).valor.baixo.valor == 62_000
    for ruim in ({"alto": D(1)}, {"em": date(2031, 1, 1)}, {"fonte": "vizinho"}):
        with pytest.raises(bd.Recusa):
            bd.informar_valor(engine, ids["u"], ids["a"], **{**k, **ruim})


def test_um_usuario_nao_le_nem_grava_dado_de_outro(engine, ids):
    outro = semear(engine)
    meu, dele = lancar(engine, ids, -950, MES), lancar(engine, outro, -950, MES)
    parcela(engine, outro, dele)
    antes = estado(engine, outro), estado(engine, ids)
    assert contados(engine, ids) == [meu]
    u, a = ids["u"], ids["a"]
    tentativas = [
        lambda: bd.confirmar_parcela(engine, u, outro["a"], meu, ipca=IPCA),
        lambda: bd.confirmar_parcela(engine, u, a, dele, ipca=IPCA),
        lambda: bd.confirmar_gasto(engine, u, a, dele, "condominio"),
        lambda: bd.confirmar_gasto(engine, u, outro["a"], meu, "condominio"),
        lambda: bd.informar_valor(engine, u, outro["a"], em=HOJE, baixo=D(1), alto=D(2),
                                  fonte="dono", nota=None, hoje=HOJE),
        lambda: bd.informar_saldo(engine, u, outro["a"], em=HOJE, saldo=D(1), parcela=None,
                                  restantes=None, da_construtora=True, nota=None, hoje=HOJE),
        lambda: bd.informar_saldo(engine, u, a, em=HOJE, saldo=D(1), parcela=None, restantes=None,
                                  da_construtora=True, nota=None, hoje=HOJE, lancamento_id=dele)]
    for tentar in tentativas:
        with pytest.raises(bd.Recusa):
            tentar()
    assert (estado(engine, outro), estado(engine, ids)) == antes


def test_sem_imovel_devolve_vazio(engine):
    assert bd.ler_registros(engine, str(uuid4()), HOJE) == ([], [])


def test_receita_pendente_e_cancelado_nao_servem_de_pagamento(engine, ids):
    ts = [lancar(engine, ids, 950, MES, tipo="income"), lancar(engine, ids, -950, MES, status="pending"),
          lancar(engine, ids, -950, MES, status="cancelled")]
    assert contados(engine, ids) == []
    for t in ts:
        with pytest.raises(bd.Recusa):
            parcela(engine, ids, t)


def test_falha_no_meio_desfaz_tudo(engine, ids, monkeypatch):
    p = lancar(engine, ids, -950, MES)
    antes = estado(engine, ids)

    def quebra(*a, **k):
        raise RuntimeError("caiu")
    monkeypatch.setattr(bd, "_gravar_saldo", quebra)
    with pytest.raises(RuntimeError):
        parcela(engine, ids, p)
    assert estado(engine, ids) == antes


def anunciar(engine, ids, chave, preco, visto, **troca):
    p = {"u": ids["u"], "a": ids["a"], "k": chave, "p": preco, "v": visto, "ativo": True, **troca}
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO real_asset_research (user_id, asset_id, kind, item_key, title, source_name, "
            "seen_on, confidence, active, asking_price, area_m2) VALUES (:u, :a, 'oferta', :k, "
            "'Condomínio Modelo', 'site de exemplo', :v, 'fato', :ativo, :p, 300)"), p)


def test_anuncio_vale_o_visto_por_ultimo_e_so_o_do_dono(engine, ids):
    outro = semear(engine)
    anunciar(engine, outro, "similar:x:9", 1_000, HOJE)
    anunciar(engine, ids, "similar:x:1", 90_000, HOJE)
    anunciar(engine, ids, "similar:x:1", 60_000, MES)  # gravado depois, visto antes
    anunciar(engine, ids, "proprio:2", 75_000, MES)
    anunciar(engine, ids, "proprio:2", 72_000, MES)  # mesmo dia: vale o último gravado
    anunciar(engine, ids, "similar:x:3", 50_000, MES)
    anunciar(engine, ids, "similar:x:3", 50_000, HOJE, ativo=False)
    assert [(a.chave, a.preco) for a in quadro(engine, ids).anuncios] == [
        ("proprio:2", 72_000), ("similar:x:1", 90_000)]


def test_sem_a_tabela_de_pesquisa_a_aba_continua(engine, ids):
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE real_asset_research RENAME TO guardada"))
    try:
        q = quadro(engine, ids)
    finally:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE guardada RENAME TO real_asset_research"))
    assert q.anuncios == () and q.saldo.valor == 50_490


def test_a_janela_de_leitura_alcanca_o_ultimo_saldo(engine):
    """Meses sem abrir a aba não podem esconder as parcelas do meio."""
    velho = semear(engine, anterior=date(2029, 8, 10), avaliado_em=date(2029, 8, 1))
    p = lancar(engine, velho, -950, date(2029, 9, 10))
    _, soltos = bd.ler_registros(engine, velho["u"], HOJE)
    assert p in [str(t["id"]) for t in soltos]


def test_a_janela_segue_o_saldo_corrigido_no_mesmo_dia():
    """Um zero gravado por engano e corrigido não encurta a janela; o contrário, sim."""
    em, limite = date(2029, 8, 10), HOJE - timedelta(days=bd.JANELA_LANCAMENTOS_DIAS)
    zero, aberto = linha_saldo(em, 950, 0), linha_saldo(em, 950, 57)
    assert bd._desde({"im"}, [DIVIDA], [zero, aberto], [], HOJE) == em
    assert bd._desde({"im"}, [DIVIDA], [aberto, zero], [], HOJE) == limite


def test_a_janela_alcanca_o_mes_pulado_do_condominio_por_um_ano():
    """O pagamento atrasado não pode sumir da tela quando passa dos 120 dias."""
    def desde(*meses, imovel="im"):
        return bd._desde({"im"}, [], [], [
            {"asset_id": imovel, "role": "condominio", "due_date": m} for m in meses], HOJE)

    limite = HOJE - timedelta(days=bd.JANELA_LANCAMENTOS_DIAS)
    assert desde(date(2029, 6, 10), date(2029, 8, 10), MES) == date(2029, 7, 1)
    assert desde(date(2028, 1, 10), date(2028, 3, 10), MES) == date(2029, 4, 1)
    assert desde(date(2029, 6, 10), date(2029, 8, 10), MES, imovel="outro") == limite


def test_le_a_data_da_compra_e_a_descricao_do_pagamento(engine, ids):
    with engine.begin() as conn:
        conn.execute(text("UPDATE real_assets SET acquired_on = '2023-05-20' WHERE id = :a"), ids)
    assert parcela(engine, ids, lancar(engine, ids, -950, MES, "Lote Exemplo")).gravou
    (reg,), _ = bd.ler_registros(engine, ids["u"], HOJE)
    assert reg.imovel["acquired_on"] == date(2023, 5, 20)
    assert [v["description"] for v in reg.vinculos] == ["Lote Exemplo"]
