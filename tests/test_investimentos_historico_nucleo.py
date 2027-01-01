"""Núcleo do Histórico de Investimentos (core.investimentos_historico).

Dados sintéticos. O teste de equivalência roda a tela do Streamlit com dublês e
confere que ela desenha o mesmo que o núcleo devolve.
"""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import core.investimentos_historico as h
import views.investimentos as inv
from core.proventos import media_por_periodo


def _snap(mes_str, label, vm=1000.0, vi=900.0, **extra):
    return {"mes_str": mes_str, "label": label, "valor_mercado": vm,
            "valor_investido": vi, **extra}


SNAPS = [_snap("2022-12", "dez/22"), _snap("2023-06", "jun/23"),
         _snap("2023-12", "dez/23"), _snap("2024-03", "mar/24")]


# ── Recorte e meses por ativo ────────────────────────────────────────────────

def test_recorte_anos_pega_a_ultima_foto_de_cada_ano():
    r = h.recorte_evolucao(SNAPS, "Anos")
    assert [p["label"] for p in r] == ["2022", "2023", "2024"]
    assert r[1]["mes_str"] == "2023-12"


def test_recorte_12m_e_tudo():
    assert [p["mes_str"] for p in h.recorte_evolucao(SNAPS, "12 M")] == [
        "2023-06", "2023-12", "2024-03"]
    assert h.recorte_evolucao(SNAPS, "Tudo") == SNAPS


def test_recorte_sem_mes_str_devolve_tudo():
    snaps = [{"label": "a"}, _snap("2024-01", "b")]
    assert h.recorte_evolucao(snaps, "Anos") == snaps


def test_meses_por_ativo():
    snaps = [{"label": "jun/23", "a_custo": ["TIPCA2029"]},
             {"label": "jul/23", "a_custo": ["TIPCA2029", "CCCC11"]},
             {"label": "ago/23", "a_custo": ["TIPCA2029"]}]
    assert h.meses_por_ativo(snaps, "a_custo") == (
        "CCCC11 (jul/23, 1 mês); TIPCA2029 (jun/23 a ago/23, 3 meses)")
    assert h.meses_por_ativo(snaps, "sem_preco") == ""


def test_view_mantem_os_apelidos():
    assert inv._PERIODOS_EVOLUCAO == h.PERIODOS_EVOLUCAO == ("Anos", "12 M", "Tudo")
    assert inv._PERF_PALETTE == h.PALETA
    assert inv._PERF_PALETTE[0] == "#4A9EFF" and len(inv._PERF_PALETTE) == 10
    assert inv._recorte_evolucao(SNAPS, "Anos") == h.recorte_evolucao(SNAPS, "Anos")
    assert inv._meses_por_ativo(SNAPS, "a_custo") == h.meses_por_ativo(SNAPS, "a_custo")
    assert inv._fmt_pct_aa(0.1234) == h.fmt_pct_aa(0.1234) == "+12,34% a.a."
    assert inv._fmt_pct_aa(None) == "—"
    assert inv._fmt_cobertura(None) == "—" and inv._fmt_cobertura(87.6) == "88%"
    assert inv._fmt_brl(1234.5) == "R$ 1.234,50"
    assert h.fmt_brl(1500.0, 0) == "R$ 1.500"


# ── Cartões ──────────────────────────────────────────────────────────────────

def _evo(**kw):
    return {"snapshots": SNAPS, "total_mercado": 1500.0, **kw}


def test_cartoes_com_crescimento_positivo_e_negativo(monkeypatch):
    monkeypatch.setattr(h, "crescimento_patrimonio",
                        lambda s: {"taxa": 0.1, "de": "2022", "ate": "2024", "anos": 2})
    monkeypatch.setattr(h, "crescimento_proventos",
                        lambda hist, prim: {"taxa": -0.05, "de": "2021", "ate": "2023",
                                            "valor_de": 100.0, "valor_ate": 90.0})
    c = h.cartoes_evolucao(_evo(), {"historico_anual": [], "eventos": []})
    assert [x["id"] for x in c] == ["mercado", "crescimento_patrimonio",
                                    "crescimento_proventos"]
    assert c[0] == {"id": "mercado", "titulo": "Valor de Mercado Atual", "valor": 1500.0,
                    "formato": "moeda", "detalhe": "Carteira consolidada atual",
                    "tom": "positivo"}
    assert c[1]["valor"] == 0.1 and c[1]["tom"] == "positivo"
    assert c[1]["detalhe"] == "Média de 2022 a 2024, aportes incluídos"
    assert c[1]["formato"] == "pct_aa"
    assert c[2]["tom"] == "negativo"
    assert c[2]["detalhe"] == "Média de 2021 (R$ 100,00) a 2023 (R$ 90,00)"


def test_cartoes_sem_crescimento_e_primeiro_pagamento(monkeypatch):
    visto = {}
    monkeypatch.setattr(h, "crescimento_patrimonio", lambda s: None)

    def _cp(hist, prim):
        visto["args"] = (hist, prim)
        return None
    monkeypatch.setattr(h, "crescimento_proventos", _cp)
    eventos = [{"payment_date": date(2021, 5, 1)}, {"payment_date": None},
               {"payment_date": date(2020, 3, 1)}]
    c = h.cartoes_evolucao(_evo(), {"historico_anual": [{"ano": 2020}], "eventos": eventos})
    assert visto["args"] == ([{"ano": 2020}], date(2020, 3, 1))
    assert c[1] == {"id": "crescimento_patrimonio",
                    "titulo": "Crescimento anual do patrimônio", "valor": None,
                    "formato": "pct_aa", "detalhe": "Menos de 12 meses de histórico",
                    "tom": "neutro"}
    assert c[2]["detalhe"] == "Menos de dois anos completos de proventos"
    assert c[2]["tom"] == "neutro"
    h.cartoes_evolucao(_evo(), None)
    assert visto["args"] == ([], None)


# ── Parcelas ─────────────────────────────────────────────────────────────────

def _ganho(**rz):
    realizado = {"valor": 50.0, "cobertura_pct": 80.0, **rz}
    return {"nao_realizado": {"valor": -10.0, "cobertura_pct": 95.4},
            "realizado": realizado,
            "proventos": {"valor": 30.0, "cobertura_pct": 60.0}}


def test_parcelas_vazio():
    assert h.parcelas_ganho(None) is None
    assert h.parcelas_ganho({}) is None


def test_parcelas_com_realizado():
    d = h.parcelas_ganho(_ganho())
    assert [p["id"] for p in d["parcelas"]] == ["nao_realizado", "realizado", "proventos"]
    nr, rz, pv = d["parcelas"]
    assert nr["tom"] == "negativo" and nr["valor"] == -10.0
    assert nr["detalhe"] == "Cobertura 95% do valor, com custo confiável"
    assert rz["tom"] == "positivo"
    assert rz["detalhe"] == "Cobertura 80% do valor vendido"
    assert pv["tom"] == "info"
    assert pv["detalhe"] == "Classes com provento: 60% do patrimônio"
    assert d["legenda"].startswith("Três parcelas, sem soma:")
    assert d["metodologia"]["codigo"] == "investimentos.ganho_total.metodologia"


def test_parcelas_realizado_sem_valor_usa_a_nota():
    d = h.parcelas_ganho(_ganho(valor=None, nota="Sem extrato de vendas."))
    rz = d["parcelas"][1]
    assert rz["valor"] is None and rz["tom"] == "neutro"
    assert rz["detalhe"] == "Sem extrato de vendas."


def test_parcelas_sem_custo_e_amortizacao():
    g = _ganho(valor_sem_custo=1000.0)
    g["proventos"]["devolucao_capital"] = 25.0
    d = h.parcelas_ganho(g)
    assert d["parcelas"][1]["detalhe"].endswith(
        " · R$ 1.000,00 vendidos sem custo no extrato")
    assert d["parcelas"][2]["detalhe"].endswith(
        " · R$ 25,00 de amortização à parte (devolução de capital)")


# ── Avisos ───────────────────────────────────────────────────────────────────

def _evo_cheia(**kw):
    snaps = [
        _snap("2023-01", "jan/23", exterior_sem_preco=["ZZZZ34"], sem_preco=["AAAA3"],
              a_custo=["TIPCA2029"]),
        _snap("2023-02", "fev/23", vi=None, sem_preco=["AAAA3"]),
    ]
    return {"snapshots": snaps, "total_mercado": 1.0, "procedencia": "negociacoes",
            "exterior_historico_ok": False, "tesouro_historico_ok": False, **kw}


REAL = {"sem_custo_por_ticker": {"BBBB4": {"qtd": 10, "valor": 300.0,
                                           "primeira_venda": "2019-05-02"},
                                 "AAAA3": {"qtd": 5, "valor": 700.0,
                                           "primeira_venda": "2019-06-02"}}}


def test_avisos_ordem_completa():
    a = h.avisos_historico(_evo_cheia(), REAL, True)
    assert [x["codigo"] for x in a] == [
        "tela.investimentos.exterior_historico_nao_recomposto",
        "tela.investimentos.exterior_sem_cotacao_na_data",
        "tela.investimentos.tesouro_historico_nao_recomposto",
        "tela.investimentos.historico_sem_fechamento_b3",
        "tela.investimentos.historico_avaliado_pelo_custo",
        "tela.investimentos.vendas_sem_custo_pre_extrato",
        "tela.investimentos.valor_investido_sem_custo_em_fotos",
    ]
    por = {x["codigo"].rsplit(".", 1)[1]: x for x in a}
    assert por["exterior_historico_nao_recomposto"]["legenda"] == (
        "O exterior só está incluído no ponto de hoje.")
    assert por["exterior_sem_cotacao_na_data"]["texto"] == (
        "Exterior sem cotação na data, fora da soma: jan/23 (ZZZZ34).")
    assert por["exterior_sem_cotacao_na_data"]["legenda"] == (
        "Em algumas datas o exterior ficou fora da soma.")
    assert por["tesouro_historico_nao_recomposto"]["legenda"] == (
        "O Tesouro Direto só está incluído no ponto de hoje.")
    assert por["historico_sem_fechamento_b3"]["legenda"] is None
    assert por["historico_sem_fechamento_b3"]["texto"] == (
        "Sem fechamento da B3 no mês, avaliado pelo custo: AAAA3 (jan/23 a fev/23, 2 meses).")
    assert por["historico_avaliado_pelo_custo"]["legenda"] == (
        "Alguns meses têm ativos avaliados pelo custo.")
    assert por["vendas_sem_custo_pre_extrato"]["legenda"] == (
        "R$ 1.000,00 em vendas sem custo de compra conhecido ficaram fora do lucro "
        "de vendas. Informe abaixo.")
    assert por["valor_investido_sem_custo_em_fotos"]["legenda"] is None
    assert por["valor_investido_sem_custo_em_fotos"]["texto"].startswith(
        "Valor Investido sem linha em 1 foto(s) (fev/23 a fev/23): ")


def test_avisos_procedencia_relatorios_omite_os_tres():
    a = h.avisos_historico(_evo_cheia(procedencia="relatorios"), REAL, True)
    codigos = [x["codigo"].rsplit(".", 1)[1] for x in a]
    assert "tesouro_historico_nao_recomposto" not in codigos
    assert "historico_sem_fechamento_b3" not in codigos
    assert "historico_avaliado_pelo_custo" not in codigos
    assert "exterior_historico_nao_recomposto" in codigos


def test_avisos_legenda_vai_no_ultimo_dos_dois():
    snaps = [_snap("2023-01", "jan/23", sem_preco=["AAAA3"])]
    a = h.avisos_historico({"snapshots": snaps, "procedencia": "negociacoes"}, None, False)
    assert [x["codigo"] for x in a] == ["tela.investimentos.historico_sem_fechamento_b3"]
    assert a[0]["legenda"] == "Alguns meses têm ativos avaliados pelo custo."


def test_avisos_sem_usuario_omite_vendas_sem_custo():
    a = h.avisos_historico(_evo_cheia(), REAL, False)
    assert all("vendas_sem_custo" not in x["codigo"] for x in a)
    so_vendas = h.avisos_historico({"snapshots": SNAPS}, REAL, True)
    assert [x["codigo"] for x in so_vendas] == [
        "tela.investimentos.vendas_sem_custo_pre_extrato"]
    assert h.avisos_historico({"snapshots": SNAPS}, REAL, False) == []


def test_procedencia():
    p = h.procedencia({"procedencia": "negociacoes"})
    assert p == {"texto": h.PROCEDENCIA_NEGOCIACOES,
                 "codigo": "investimentos.historico.procedencia_negociacoes"}
    p = h.procedencia({"procedencia": "relatorios"})
    assert p == {"texto": h.PROCEDENCIA_RELATORIOS,
                 "codigo": "investimentos.historico.procedencia"}


# ── Equivalência com a view (regra dos gêmeos) ───────────────────────────────

def _st_dublê(visao="Mensal"):
    st = MagicMock()

    def _cols(spec, **k):
        n = spec if isinstance(spec, int) else len(spec)
        return [MagicMock() for _ in range(n)]

    st.columns.side_effect = _cols
    st.radio.side_effect = lambda label, opcoes, **k: list(opcoes)[0]

    def _sel(label, opcoes, **k):
        return visao if label == "Visualização" else list(opcoes)[0]

    st.selectbox.side_effect = _sel
    st.multiselect.side_effect = lambda label, opcoes, default=None, **k: list(default or [])
    st.button.return_value = False
    st.number_input.return_value = 0.0
    return st


def _roda_tab(monkeypatch, evolucao, realizado, visao="Mensal", proventos=None,
              owner="u1"):
    st = _st_dublê(visao)
    avisos, tecnicos = [], []
    monkeypatch.setattr(inv, "st", st)
    monkeypatch.setattr(inv, "aviso_lacuna",
                        lambda texto, codigo=None, **k: avisos.append((texto, codigo)))
    monkeypatch.setattr(inv, "detalhe_tecnico",
                        lambda texto, codigo=None, **k: tecnicos.append((texto, codigo)))
    monkeypatch.setattr(inv, "get_resultado_realizado", lambda: realizado)
    monkeypatch.setattr(inv, "decompor_ganho", lambda e, r, c: None)
    monkeypatch.setattr(inv, "_fig_evolucao_patrimonial", lambda pontos: MagicMock())
    monkeypatch.setattr("core.config.settings", SimpleNamespace(OWNER_USER_ID=owner))
    monkeypatch.setattr("core.posicao_anterior.listar", lambda uid, conn=None: {})
    inv._tab_historico([], proventos or {"eventos": [], "historico_mensal": [],
                                         "historico_anual": []}, evolucao, None)
    return st, avisos, tecnicos


def test_tela_desenha_os_avisos_do_nucleo_na_ordem(monkeypatch):
    evo = _evo_cheia()
    _, avisos, tecnicos = _roda_tab(monkeypatch, evo, REAL)
    esperado = [(a["texto"], a["codigo"])
                for a in h.avisos_historico(evo, REAL, True)]
    assert avisos == esperado
    p = h.procedencia(evo)
    assert tecnicos == [(p["texto"], p["codigo"])]


def test_tela_sem_usuario_nao_desenha_o_aviso_de_vendas(monkeypatch):
    evo = _evo_cheia()
    _, avisos, _ = _roda_tab(monkeypatch, evo, REAL, owner="")
    assert avisos == [(a["texto"], a["codigo"])
                      for a in h.avisos_historico(evo, REAL, False)]


def test_tela_legendas_vao_pelo_caption(monkeypatch):
    evo = _evo_cheia()
    st, _, _ = _roda_tab(monkeypatch, evo, REAL)
    legendas = [c.args[0] for c in st.caption.call_args_list]
    pos = [legendas.index(a["legenda"]) for a in h.avisos_historico(evo, REAL, True)
           if a["legenda"]]
    assert pos == sorted(pos)


def _antiga_legenda_media(media, unidade):
    """Cópia do código antigo da view, para comparar texto e markdown."""
    if not media:
        return ""
    plural = "meses" if unidade == "mês" else "anos"
    partes = [f"Linha tracejada: média de **{inv._fmt_brl(media['media'])}/{unidade}** "
              f"em {media['n_periodos']} {plural} fechados"]
    if media["periodos_zerados"]:
        partes.append(f"{media['periodos_zerados']} sem provento contam como zero")
    if media["excluiu_corrente"]:
        partes.append(f"o {unidade} em curso fica fora")
    return "  \n" + " · ".join(partes) + "."


MENSAL = [{"ano": 2022, "mes": "Jan", "label": "Jan/22", "total": 100.0},
          {"ano": 2022, "mes": "Mar", "label": "Mar/22", "total": 50.5}]
ANUAL = [{"ano": 2020, "label": "2020", "total": 1000.0, "num_eventos": 3},
         {"ano": 2022, "label": "2022", "total": 1234.5, "num_eventos": 4}]


def test_caption_mensal_igual_ao_codigo_antigo(monkeypatch):
    prov = {"eventos": [], "historico_mensal": MENSAL, "historico_anual": ANUAL}
    st, _, _ = _roda_tab(monkeypatch, {"snapshots": []}, None, "Mensal", prov)
    total = sum(x["total"] for x in MENSAL)
    antigo = (f"Total no período: **R$ {total:,.2f}**".replace(",", "X").replace(".", ",")
              .replace("X", ".")
              + f" · {len(MENSAL)} meses (últimos 12 com dados) — "
              "escolha **Anual** para o histórico completo"
              + _antiga_legenda_media(media_por_periodo(MENSAL, "Mensal"), "mês"))
    legendas = [c.args[0] for c in st.caption.call_args_list]
    assert antigo in legendas


def test_caption_anual_igual_ao_codigo_antigo(monkeypatch):
    prov = {"eventos": [], "historico_mensal": MENSAL, "historico_anual": ANUAL}
    st, _, _ = _roda_tab(monkeypatch, {"snapshots": []}, None, "Anual", prov)
    antigo = (f"Histórico completo · {ANUAL[0]['label']}–{ANUAL[-1]['label']} "
              f"({len(ANUAL)} anos)."
              + _antiga_legenda_media(media_por_periodo(ANUAL, "Anual"), "ano"))
    legendas = [c.args[0] for c in st.caption.call_args_list]
    assert antigo in legendas


def test_tela_sem_proventos_e_sem_historico(monkeypatch):
    st, _, _ = _roda_tab(monkeypatch, {"snapshots": []}, None)
    legendas = [c.args[0] for c in st.caption.call_args_list]
    assert h.SEM_PROVENTOS in legendas
    assert st.info.call_args_list[0].args[0] == h.SEM_HISTORICO


# ── Proventos ────────────────────────────────────────────────────────────────

def test_anual_de_mensal():
    hist = [{"ano": 2022, "total": 10.123}, {"ano": 2021, "total": 5.0},
            {"ano": 2022, "total": 1.0}]
    assert h.anual_de_mensal(hist) == [
        {"ano": 2021, "label": "2021", "total": 5.0, "num_eventos": 0},
        {"ano": 2022, "label": "2022", "total": 11.12, "num_eventos": 0}]


def test_legenda_media():
    assert h.legenda_media(None, "mês") == ""
    m = {"media": 1234.5, "n_periodos": 12, "periodos_zerados": 0, "excluiu_corrente": False}
    assert h.legenda_media(m, "mês") == (
        "Linha tracejada: média de R$ 1.234,50/mês em 12 meses fechados.")
    m = {"media": 10.0, "n_periodos": 3, "periodos_zerados": 2, "excluiu_corrente": True}
    assert h.legenda_media(m, "ano") == (
        "Linha tracejada: média de R$ 10,00/ano em 3 anos fechados · "
        "2 sem provento contam como zero · o ano em curso fica fora.")


def test_resumo_proventos_vazio_e_anual_e_mensal():
    assert h.resumo_proventos([], "Anual") is None
    r = h.resumo_proventos(ANUAL, "Anual")
    media = media_por_periodo(ANUAL, "Anual")
    assert r["serie"] == [{"rotulo": "2020", "total": 1000.0},
                          {"rotulo": "2022", "total": 1234.5}]
    assert r["total"] == 2234.5
    assert r["resumo"] == "Histórico completo · 2020–2022 (2 anos)."
    assert r["media"] == media["media"]
    assert r["rotulo_media"] == f"Média {h.fmt_brl(media['media'], 0)}/ano"
    assert r["legenda_media"] == h.legenda_media(media, "ano")
    r = h.resumo_proventos(MENSAL, "Mensal")
    assert r["resumo"] == ("2 meses (últimos 12 com dados) — "
                           "escolha Anual para o histórico completo")
    assert r["rotulo_media"].endswith("/mês")


# ── Proventos por ativo ──────────────────────────────────────────────────────

def _ev(tk, ano, mes, valor, tipo="dividend"):
    return {"ticker": tk, "tipo": tipo, "total_amount": valor,
            "payment_date": date(ano, mes, 10)}


EVENTOS = [
    _ev("AAAA3", 2021, 3, 100.0), _ev("AAAA3", 2022, 3, 300.0),
    _ev("BBBB4", 2021, 5, 200.0), _ev("BBBB4", 2022, 5, 100.0),
    _ev("CCCC11", 2022, 7, 50.0),
    _ev("CCCC11", 2022, 8, 999.0, tipo="amortizacao"),
]
CART = {"posicoes": [{"ticker": "AAAA3", "quantidade": 10},
                     {"ticker": "CCCC11", "quantidade": 3}]}


def test_base_por_ativo_cores_e_opcoes():
    b = h.base_por_ativo(EVENTOS, CART)
    assert b["vazio"] is None
    assert b["ordem"] == ["AAAA3", "BBBB4", "CCCC11"]
    assert b["cores"] == {"AAAA3": h.PALETA[0], "BBBB4": h.PALETA[1],
                          "CCCC11": h.PALETA[2]}
    assert b["anos"] == [2022, 2021]
    assert b["situacoes"] == ["Todos", "Na carteira", "Saíram da carteira"]
    assert b["carteira_indisponivel"] is False
    assert b["opcoes"]["Na carteira"] == ["AAAA3", "CCCC11"]
    assert b["opcoes"]["Saíram da carteira"] == ["BBBB4"]
    assert b["opcoes"]["Todos"] == b["ordem"]


def test_base_por_ativo_sem_pagadores_e_sem_carteira():
    assert h.base_por_ativo([], CART)["vazio"] == "Sem proventos por ativo para comparar."
    b = h.base_por_ativo(EVENTOS, None)
    assert b["carteira_indisponivel"] is True
    assert b["opcoes"]["Na carteira"] == [] and b["opcoes"]["Saíram da carteira"] == []
    assert b["opcoes"]["Todos"] == b["ordem"]


def test_por_ativo_padrao_e_ranking():
    r = h.proventos_por_ativo(EVENTOS, CART, "Todos", "Todo o histórico", "Anual", None)
    assert r["vazio"] is None and r["aviso"] is None
    assert r["ativos"] == ["AAAA3", "BBBB4", "CCCC11"]
    assert r["periodos"] == ["2021", "2022"]
    assert r["series"][0] == {"ticker": "AAAA3", "cor": h.PALETA[0],
                              "valores": [100.0, 300.0]}
    assert r["rotulo_media"] == "Média por ano"
    total = 750.0
    assert r["ranking"][0] == {"ativo": "AAAA3", "total": 400.0,
                               "pct": 400.0 / total * 100, "media": 200.0,
                               "rentabilidade": None, "pagos": "2/2"}
    assert r["ranking"][2]["pagos"] == "1/2"
    assert r["ranking"][2]["media"] == 25.0
    assert r["legenda"] == (
        "Todo o histórico · 3 ativo(s) · total R$ 750,00. Conta só renda (dividendos, "
        "JCP e rendimentos de FII); amortização e venda de direitos ficam de fora. "
        "Períodos sem pagamento aparecem zerados. " + h.LEGENDA_RENTABILIDADE)


def _cart_custo(*posicoes):
    return {"posicoes": [{"quantidade": 10, **p} for p in posicoes]}


def _rentab(carteira, periodo="2022", eventos=EVENTOS, hoje=date(2022, 12, 31)):
    r = h.proventos_por_ativo(eventos, carteira, "Todos", periodo, "Anual", None, hoje=hoje)
    return r["rotulo_rentabilidade"], {x["ativo"]: x["rentabilidade"] for x in r["ranking"]}


def test_rentabilidade_do_ano_escolhido_e_quem_saiu_fica_sem():
    cart = _cart_custo({"ticker": "AAAA3", "total_investido": 4000.0},
                       {"ticker": "CCCC11", "total_investido": 1000.0})
    rotulo, v = _rentab(cart)
    assert rotulo == "Rentabilidade em 2022"
    # CCCC11 devolveu 999 de amortização: não é renda, não entra.
    assert v == {"AAAA3": pytest.approx(7.5), "CCCC11": pytest.approx(5.0), "BBBB4": None}


def test_rentabilidade_no_historico_todo_usa_so_12_meses():
    cart = _cart_custo({"ticker": "AAAA3", "total_investido": 4000.0},
                       {"ticker": "CCCC11", "total_investido": 1000.0})
    rotulo, v = _rentab(cart, "Todo o histórico", hoje=date(2023, 3, 10))
    assert rotulo == "Rentabilidade em 12 meses"
    # O pagamento de 10/03/2022 faz um ano exato e já saiu da janela.
    assert v == {"AAAA3": 0.0, "CCCC11": pytest.approx(5.0), "BBBB4": None}
    _, v = _rentab(cart, "Todo o histórico", hoje=date(2023, 3, 9))
    assert v["AAAA3"] == pytest.approx(7.5)
    _, v = _rentab(cart, "Todo o histórico", hoje=date(2024, 2, 29))
    assert v["CCCC11"] == 0.0


def test_rentabilidade_soma_posicoes_do_mesmo_papel():
    cart = _cart_custo({"ticker": "AAAA3", "total_investido": 2000.0, "moeda": "BRL"},
                       {"ticker": "AAAA3F", "total_investido": 1000.0},
                       {"ticker": "AAAA3", "total_investido": 9e9, "quantidade": 0})
    assert _rentab(cart)[1]["AAAA3"] == pytest.approx(10.0)


@pytest.mark.parametrize("ruim", [
    {"total_investido": 0}, {"total_investido": None},
    {"total_investido": 500.0, "sem_marcacao": True},
    {"total_investido": 500.0, "custo_estimado": True},
    {"total_investido": 500.0, "custo_fonte": "mercado_fallback"},
    {"total_investido": 500.0, "custo_fonte": "cambio_atual_estimado"},
    # Custo em reais, renda sem conversão declarada: não se divide um pelo outro.
    {"total_investido": 500.0, "moeda": "USD", "custo_fonte": "cambio_historico_compras"},
])
def test_rentabilidade_sem_custo_confiavel_fica_ausente(ruim):
    bom = {"ticker": "AAAA3", "total_investido": 2000.0}
    ruim = {"ticker": "AAAA3", **ruim}
    for cart in (_cart_custo(ruim), _cart_custo(bom, ruim), _cart_custo(ruim, bom)):
        assert _rentab(cart)[1]["AAAA3"] is None


def test_rentabilidade_sem_carteira_fica_ausente():
    assert set(_rentab(None)[1].values()) == {None}


def test_por_ativo_todos_os_pagadores_por_padrao():
    eventos = [_ev(f"AAA{i}", 2022, 1, 100.0 + i) for i in range(1, 8)]
    r = h.proventos_por_ativo(eventos, CART, "Todos", "Todo o histórico", "Anual", None)
    assert len(r["ativos"]) == 7
    assert r["ativos"] == h.base_por_ativo(eventos, CART)["ordem"]
    assert len(r["series"]) == 7


def test_por_ativo_padrao_inclui_fii_e_ativo_que_saiu():
    # Rendimento de FII (reit_income) entra como renda; quem saiu da carteira
    # também aparece no padrão de "Todos".
    eventos = [_ev("AAAA3", 2022, 1, 900.0), _ev("CCCC11", 2022, 2, 5.0),
               _ev("DDDD11", 2022, 3, 3.0, tipo="reit_income")]
    r = h.proventos_por_ativo(eventos, CART, "Todos", "Todo o histórico", "Anual", None)
    assert set(r["ativos"]) == {"AAAA3", "CCCC11", "DDDD11"}
    assert {s["ticker"] for s in r["series"]} == {"AAAA3", "CCCC11", "DDDD11"}


def test_por_ativo_parametros_invalidos_caem_no_padrao():
    r = h.proventos_por_ativo(EVENTOS, CART, "xx", "1999", "Semanal", ["ZZZZ9", "BBBB4"])
    assert r["situacao"] == "Todos"
    assert r["periodo"] == "Todo o histórico"
    assert r["agrup"] == "Anual"
    assert r["ativos"] == ["BBBB4"]


def test_por_ativo_ano_forca_mensal():
    r = h.proventos_por_ativo(EVENTOS, CART, "Todos", "2021", "Anual", ["AAAA3"])
    assert r["periodo"] == "2021" and r["agrup"] == "Mensal"
    assert r["rotulo_media"] == "Média por mês"
    assert len(r["periodos"]) == 12
    assert r["ranking"][0]["pagos"] == "1/12"
    assert r["ranking"][0]["media"] == pytest.approx(100.0 / 12)


def test_por_ativo_sem_carteira_com_situacao_avisa_e_vira_todos():
    r = h.proventos_por_ativo(EVENTOS, None, "Na carteira", "Todo o histórico",
                              "Anual", None)
    assert r["situacao"] == "Todos"
    assert r["aviso"] == {
        "codigo": "tela.investimentos.proventos_sem_carteira_atual",
        "texto": "Carteira atual indisponível: não dá para separar quem está e quem saiu.",
        "legenda": "Mostrando todos os ativos."}
    assert r["vazio"] is None and r["ativos"]


def test_por_ativo_textos_de_vazio():
    r = h.proventos_por_ativo([], CART, "Todos", "Todo o histórico", "Anual", None)
    assert r["vazio"] == "Sem proventos por ativo para comparar."
    eventos = [_ev("BBBB4", 2022, 5, 100.0)]
    r = h.proventos_por_ativo(eventos, CART, "Na carteira", "Todo o histórico",
                              "Anual", None)
    assert r["vazio"] == "Nenhum ativo que pagou proventos está na carteira hoje."
    eventos = [_ev("AAAA3", 2022, 5, 100.0)]
    r = h.proventos_por_ativo(eventos, CART, "Saíram da carteira", "Todo o histórico",
                              "Anual", None)
    assert r["vazio"] == "Nenhum ativo que pagou proventos saiu da carteira."
    r = h.proventos_por_ativo(EVENTOS, CART, "Todos", "Todo o histórico", "Anual", [])
    assert r["vazio"] == "Escolha ao menos um ativo para comparar."
    r = h.proventos_por_ativo(EVENTOS, CART, "Todos", "2021", "Mensal", ["CCCC11"])
    assert r["vazio"] == "Nenhum dos ativos escolhidos pagou proventos em 2021."


# ── Posição anterior ─────────────────────────────────────────────────────────

def test_posicao_anterior_sem_nada():
    assert h.posicao_anterior(None, {}) is None
    assert h.posicao_anterior({"sem_custo_por_ticker": {}}, {}) is None


def test_posicao_anterior_com_pendentes_ordena_por_valor():
    p = h.posicao_anterior(REAL, {})
    assert p["titulo"] == "🗂️ Posição anterior ao extrato da B3 · 2 ativos sem custo"
    assert [x["ativo"] for x in p["pendentes"]] == ["AAAA3", "BBBB4"]
    assert p["pendentes"][0] == {"ativo": "AAAA3", "quantidade": 5, "valor": 700.0,
                                 "primeira_venda": "2019-06-02"}
    assert p["declarados"] == []
    assert "Bens e Direitos" in p["explicacao"] and "*" not in p["explicacao"]
    assert p["nota_pendentes"].startswith("A quantidade vendida está nas unidades")


def test_posicao_anterior_so_declarados():
    decl = {"CCCC11": {"quantidade": 7.0, "custo_total": 70.0, "nota": "IR 2019"},
            "AAAA3": {"quantidade": 1.0, "custo_total": 10.0, "nota": ""}}
    p = h.posicao_anterior(None, decl)
    assert p["titulo"] == "🗂️ Posição anterior ao extrato da B3 · 2 declarados"
    assert p["pendentes"] == []
    assert p["declarados"] == [
        {"ativo": "AAAA3", "quantidade": 1.0, "custo_total": 10.0, "nota": None},
        {"ativo": "CCCC11", "quantidade": 7.0, "custo_total": 70.0, "nota": "IR 2019"}]
    um = h.posicao_anterior({"sem_custo_por_ticker": {"AAAA3": {
        "qtd": 1, "valor": 1.0, "primeira_venda": None}}}, {})
    assert um["titulo"].endswith("· 1 ativo sem custo")
    assert um["pendentes"][0]["primeira_venda"] is None


# ── Rodada de correção 1 ─────────────────────────────────────────────────────

EXPLICACAO_ANTIGA = (
    "Informe a quantidade e o **custo total** que você tinha de cada ativo "
    "antes de nov/2019. É a linha dele em *Bens e Direitos* da declaração "
    "de IR de 2019 (situação em 31/12/2018). O app usa esse valor como "
    "ponto de partida do preço médio. O lucro dessas vendas entra no Ganho "
    "total e na conta do IR. A carteira atual não muda."
)


def test_caption_do_editor_igual_ao_literal_antigo(monkeypatch):
    assert "custo total" in h.EXPLICACAO_POSICAO_ANTERIOR
    assert "Bens e Direitos" in h.EXPLICACAO_POSICAO_ANTERIOR
    st = _st_dublê()
    monkeypatch.setattr(inv, "st", st)
    monkeypatch.setattr(inv, "aviso_lacuna", lambda *a, **k: None)
    monkeypatch.setattr("core.config.settings", SimpleNamespace(OWNER_USER_ID="u1"))
    monkeypatch.setattr("core.posicao_anterior.listar", lambda uid, conn=None: {})
    inv._editor_posicao_anterior(REAL)
    legendas = [c.args[0] for c in st.caption.call_args_list]
    assert EXPLICACAO_ANTIGA in legendas


def test_aviso_sem_carteira_da_view_igual_ao_do_nucleo(monkeypatch):
    st = _st_dublê()
    st.radio.side_effect = lambda label, opcoes, **k: "Na carteira"
    emitidos = []
    monkeypatch.setattr(inv, "st", st)
    monkeypatch.setattr(inv, "aviso_lacuna",
                        lambda texto, codigo=None, **k: emitidos.append((texto, codigo)))
    monkeypatch.setattr(inv, "_fig_evolucao_patrimonial", lambda p: MagicMock())
    inv._proventos_por_ativo({"eventos": EVENTOS}, None)
    r = h.proventos_por_ativo(EVENTOS, None, "Na carteira", "Todo o histórico",
                              "Anual", None)
    aviso = r["aviso"]
    assert emitidos == [(aviso["texto"], aviso["codigo"])]
    legendas = [c.args[0] for c in st.caption.call_args_list]
    assert aviso["legenda"] in legendas


def test_por_ativo_aceita_base_pronta():
    base = h.base_por_ativo(EVENTOS, CART)
    a = h.proventos_por_ativo(EVENTOS, CART, "Todos", "2022", "Mensal", None, base=base)
    b = h.proventos_por_ativo(EVENTOS, CART, "Todos", "2022", "Mensal", None)
    assert a == b


def test_codigo_das_fotos_exportado():
    a = h.avisos_historico(_evo_cheia(), None, False)
    assert a[-1]["codigo"] == h.CODIGO_SEM_CUSTO_EM_FOTOS


def test_cartoes_aceitam_data_em_texto_com_ano_anterior_completo():
    """Com um ano já fechado, a conta lê o mês do primeiro pagamento: data em
    texto (vinda do cache) quebrava aqui só depois da virada do ano."""
    prov = {"historico_anual": [{"ano": 2020, "total": 50.0}, {"ano": 2021, "total": 100.0},
                                {"ano": 2022, "total": 121.0}]}
    texto = h.cartoes_evolucao(_evo(), {**prov, "eventos": [{"payment_date": "2020-11-10"}]})
    data = h.cartoes_evolucao(_evo(), {**prov, "eventos": [{"payment_date": date(2020, 11, 10)}]})
    assert texto == data
