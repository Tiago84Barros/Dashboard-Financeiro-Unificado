"""Payload da tela Investimentos (API web, etapa 4a). Dados sintéticos; nenhum banco."""
from __future__ import annotations

import json
from datetime import date, datetime
from types import SimpleNamespace

import pandas as pd
import pytest

import api.comum as comum
import api.dashboard_payload as dp
import api.investimentos_payload as ip
from api.comum import TelaIndisponivel
from core import investimentos_macro as macro
from core import investimentos_painel as painel


@pytest.fixture(autouse=True)
def _sem_cache_macro():
    ip._limpar_cache_macro()
    ip._limpar_cache_correlacao()
    yield
    ip._limpar_cache_macro()
    ip._limpar_cache_correlacao()


def _carteira(**extra) -> dict:
    c = {
        "data_source": "real", "data_referencia_max": date(2026, 12, 5),
        "total_mercado": 1000.0, "total_investido": 900.0,
        "rentabilidade_total_pct": 11.11, "rentabilidade_total_disponivel": True,
        "num_ativos": 3, "n_cotacoes_live": 2, "n_cotacoes_curva": 1, "n_cotacoes_stale": 0,
        "cotacoes_disponiveis": True,
        "posicoes": [
            {"ticker": "AAA", "pct_carteira": 50.0, "valor_mercado": 500.0, "classe": "Ações"},
            {"ticker": "BBB", "pct_carteira": 50.0, "valor_mercado": 500.0, "classe": "Ações"},
        ],
        "por_classe": [{"nome": "Ações", "pct_carteira": 100.0, "valor_mercado": 1000.0, "cor": "#111111"}],
    }
    c.update(extra)
    return c


def _snapshots() -> dict:
    return {"procedencia": "negociacoes", "snapshots": [
        {"label": "nov/26", "valor_mercado": 900.0, "valor_investido": 850.0, "valor_com_dividendos": 910.0},
        {"label": "dez/26", "valor_mercado": 1000.0, "valor_investido": 900.0, "valor_com_dividendos": 1020.0},
    ]}


def _usa(monkeypatch, carteira=None, proventos=None, evolucao=None, cashflow=None, portao_ok=True):
    carteira = _carteira() if carteira is None else carteira
    proventos = {"num_eventos": 12, "total_12m": 60.0} if proventos is None else proventos

    def devolve(v):
        def f():
            if isinstance(v, Exception):
                raise v
            return v
        return f
    monkeypatch.setattr(ip, "get_carteira", devolve(carteira))
    monkeypatch.setattr(ip, "get_proventos", devolve(proventos))
    monkeypatch.setattr(ip, "get_evolucao_patrimonial", devolve(_snapshots() if evolucao is None else evolucao))
    monkeypatch.setattr(ip, "get_cashflow_mensal_estrito", devolve([] if cashflow is None else cashflow))
    if isinstance(portao_ok, Exception):
        def verificar():
            raise portao_ok
    else:
        def verificar():
            return SimpleNamespace(disponivel=portao_ok)
    monkeypatch.setattr(ip, "portao", SimpleNamespace(verificar=verificar))


def test_ler_fonte_verificada_mesmo_comportamento_do_ler_antigo():
    assert dp._ler is comum.ler_fonte_verificada
    avisos: list[str] = []

    def quebra():
        raise RuntimeError("boom")
    assert comum.ler_fonte_verificada("x", quebra, "pad", avisos) == "pad"
    assert avisos == ["Fonte indisponível: x (RuntimeError)."]

    avisos = []
    r = comum.ler_fonte_verificada("x", lambda: {"data_source": "error", "error_message": "m"}, "pad", avisos)
    assert r == "pad" and avisos == ["Fonte indisponível: x (m)."]

    avisos = ["já"]
    ok = {"data_source": "real", "avisos_dados": ["já", "novo"]}
    assert comum.ler_fonte_verificada("x", lambda: ok, None, avisos) is ok
    assert avisos == ["já", "novo"]


@pytest.mark.parametrize("fonte", [{"data_source": "error"}, RuntimeError("x")])
def test_carteira_em_erro_vira_503_nas_duas_rotas(monkeypatch, fonte):
    _usa(monkeypatch, carteira=fonte)
    for montar in (ip.montar_base, ip.montar_dashboard, ip.montar_dependencias):
        with pytest.raises(TelaIndisponivel, match="carteira de investimentos"):
            montar()


def test_base_real(monkeypatch):
    _usa(monkeypatch)
    b = ip.montar_base()
    assert b["meta"] == {"referencia": "2026-12-05", "cotacoes": "Fechamento gravado",
                         "fonte_rotulo": "Dados reais", "fonte_tom": "positivo"}
    assert [(s["rotulo"], s["tom"]) for s in b["selos"]] == [
        ("Dados reais", "positivo"), ("Cotações atuais 3/3", "positivo"), ("12 proventos", None)]
    assert [a["id"] for a in b["abas"]] == ["dashboard", "historico", "proventos_rico", "analise",
                                             "inteligencia", "imposto_renda", "imoveis_dividas"]
    assert b["abas"][4]["rotulo"] == "🧠 Inteligência dos Ativos"
    assert [a["id"] for a in b["abas"] if a["disponivel"]] == ["dashboard", "historico", "proventos_rico", "analise",
                                                               "inteligencia", "imposto_renda", "imoveis_dividas"]
    json.dumps(b)


def test_base_mock_e_portao_fechado(monkeypatch):
    _usa(monkeypatch, carteira=_carteira(data_source="mock", data_referencia_max=None),
         portao_ok=RuntimeError("x"))
    b = ip.montar_base()
    assert (b["meta"]["fonte_rotulo"], b["meta"]["fonte_tom"]) == ("Modo mock", "alerta")
    assert b["meta"]["referencia"] is None
    assert b["abas"][4]["rotulo"] == "🔒 Inteligência dos Ativos"
    for ref in (datetime(2026, 12, 5, 13, 0), pd.Timestamp("2026-12-05 13:00"), "2026-12-05T10:00:00"):
        _usa(monkeypatch, carteira=_carteira(data_referencia_max=ref))
        assert ip.montar_base()["meta"]["referencia"] == "2026-12-05"


def test_proventos_em_erro(monkeypatch):
    _usa(monkeypatch, proventos=RuntimeError("x"))
    b = ip.montar_base()
    assert b["avisos"].count(painel.AVISO_PROVENTOS) == 1
    assert not any("proventos" in a and a.startswith("Fonte") for a in b["avisos"])
    assert all("proventos" not in s["rotulo"] for s in b["selos"])
    d = ip.montar_dashboard()
    kp = {k["id"]: k for k in d["kpis"]}
    assert kp["renda"]["valor"] is None and kp["dy"]["valor"] is None
    assert not any(a["tag"] == "💵" for a in d["acoes"])
    assert painel.AVISO_PROVENTOS not in d["avisos"]  # aviso do cabeçalho: só no /base


def test_proventos_com_data_source_error_contam_como_falha(monkeypatch):
    _usa(monkeypatch, proventos={"data_source": "error", "num_eventos": 0, "total_12m": 0.0})
    b = ip.montar_base()
    assert b["avisos"].count(painel.AVISO_PROVENTOS) == 1
    assert all("proventos" not in s["rotulo"] for s in b["selos"])
    kp = {k["id"]: k for k in ip.montar_dashboard()["kpis"]}
    assert kp["renda"]["valor"] is None and kp["dy"]["valor"] is None


def test_dashboard_kpis_e_formatos(monkeypatch):
    _usa(monkeypatch)
    d = ip.montar_dashboard()
    got = [(k["id"], k["titulo"], k["formato"], k["tom"]) for k in d["kpis"]]
    assert got == [
        ("patrimonio", "Patrimônio Total", "moeda", "texto"),
        ("brasil", "BR Brasil", "moeda", "positivo"),
        ("exterior", "Exterior", "moeda", "info"),
        ("resultado", "Resultado de Mercado", "moeda_sinal", "positivo"),
        ("renda", "Renda Recebida (12M)", "moeda", "alerta"),
        ("dy", "Dividend Yield (12M)", "percentual", "invest"),
        ("ativos", "Nº de Ativos", "inteiro", "texto"),
    ]
    kp = {k["id"]: k for k in d["kpis"]}
    assert kp["patrimonio"]["valor"] == 1000.0 and kp["patrimonio"]["detalhe"] == "3 posições ativas"
    assert kp["resultado"]["valor"] == 100.0
    assert kp["renda"]["valor"] == 60.0 and kp["dy"]["valor"] == 6.0
    assert d["radar"]["legenda"] == painel.LEGENDA_RADAR and len(d["radar"]["eixos"]) == 5
    json.dumps(d)


def test_evolucao_snapshots_fluxo_vazio(monkeypatch):
    # snapshots: o leitor de fluxo não pode ser chamado
    _usa(monkeypatch, cashflow=RuntimeError("não devia ler"))
    d = ip.montar_dashboard()
    assert d["evolucao"]["tipo"] == "snapshots"
    assert "Negociação" in d["evolucao"]["nota"]
    assert [p["rotulo"] for p in d["evolucao"]["serie"]] == ["nov/26", "dez/26"]
    assert not any("fluxo" in a for a in d["avisos"])

    cf = [{"label": "nov/26", "saldo": 100.0}, {"label": "dez/26", "saldo": 50.0}]
    _usa(monkeypatch, evolucao={"data_source": "error", "error_message": "m"}, cashflow=cf)
    d = ip.montar_dashboard()
    assert "Fonte indisponível: evolução patrimonial (m)." in d["avisos"]
    assert d["evolucao"]["tipo"] == "fluxo" and len(d["evolucao"]["serie"]) == 2

    _usa(monkeypatch, evolucao={"snapshots": []}, cashflow=RuntimeError("x"))
    d = ip.montar_dashboard()
    assert "Fonte indisponível: fluxo de caixa mensal (RuntimeError)." in d["avisos"]
    assert d["evolucao"]["tipo"] == "vazio" and d["evolucao"]["serie"] == []


def test_estado_aviso_retorno_brl_no_json(monkeypatch):
    _usa(monkeypatch, carteira=_carteira(rentabilidade_total_disponivel=False))
    d = ip.montar_dashboard()
    _, esperado = painel.estado_carteira(_carteira(rentabilidade_total_disponivel=False), 2.0, 0)
    assert esperado and d["estado"]["aviso"] == esperado


def test_distribuicao_sem_nota_de_fim_de_aba(monkeypatch):
    _usa(monkeypatch)
    d = ip.montar_dashboard()
    assert d["distribuicao"] == [{"nome": "Ações", "valor": 1000.0, "cor": "#111111"}]
    assert "nota" not in d


# ── Etapa 4b: cenário macro ──────────────────────────────────────────────────
_MACRO_CHEIO = {"selic": 10.5, "ipca_12m": 4.25, "cdi": 10.4, "usdbrl": 5.12, "ibovespa": 130250.0, "sp500": 6002.0}


def test_macro_monta_os_seis_kpis_na_ordem(monkeypatch):
    monkeypatch.setattr(macro, "buscar_indicadores_macro", lambda: dict(_MACRO_CHEIO))
    p = ip.montar_macro()
    assert p["titulo"] == macro.TITULO_MACRO and p["subtitulo"] == macro.SUB_MACRO
    assert p["fontes"] == macro.FONTES_MACRO and p["avisos"] == []
    assert [k["id"] for k in p["kpis"]] == ["macro-selic", "macro-ipca_12m", "macro-cdi",
                                           "macro-usdbrl", "macro-ibovespa", "macro-sp500"]
    usd = p["kpis"][3]
    assert usd == {"id": "macro-usdbrl", "titulo": "USD / BRL", "valor": 5.12, "formato": "cambio",
                   "detalhe": "Câmbio atual", "tom": "info"}
    assert p["kpis"][4]["formato"] == "milhares" and p["kpis"][0]["formato"] == "percentual"
    json.dumps(p)


def test_macro_fonte_fora_vira_none_e_nunca_503(monkeypatch):
    monkeypatch.setattr(macro, "buscar_indicadores_macro", lambda: {**_MACRO_CHEIO, "selic": None})
    assert ip.montar_macro()["kpis"][0]["valor"] is None

    def quebra():
        raise RuntimeError("tudo fora")
    ip._limpar_cache_macro()
    monkeypatch.setattr(macro, "buscar_indicadores_macro", quebra)
    assert all(k["valor"] is None for k in ip.montar_macro()["kpis"])


def test_macro_usa_cache_de_quinze_minutos(monkeypatch):
    chamadas = []

    def busca():
        chamadas.append(1)
        return dict(_MACRO_CHEIO)
    relogio = [1000.0]
    monkeypatch.setattr(macro, "buscar_indicadores_macro", busca)
    monkeypatch.setattr(ip.time, "monotonic", lambda: relogio[0])
    ip.montar_macro()
    relogio[0] += 899
    ip.montar_macro()
    assert len(chamadas) == 1
    relogio[0] += 2
    ip.montar_macro()
    assert len(chamadas) == 2


def test_macro_falha_nao_fica_em_cache(monkeypatch):
    estado = {"falha": True}

    def busca():
        if estado["falha"]:
            raise RuntimeError("fora")
        return dict(_MACRO_CHEIO)
    monkeypatch.setattr(macro, "buscar_indicadores_macro", busca)
    assert ip.montar_macro()["kpis"][0]["valor"] is None
    estado["falha"] = False
    assert ip.montar_macro()["kpis"][0]["valor"] == 10.5


def test_macro_tudo_none_nao_fica_em_cache(monkeypatch):
    estado = {"fora": True}

    def busca():
        if estado["fora"]:
            return {chave: None for chave, *_ in macro.INDICADORES_MACRO}
        return dict(_MACRO_CHEIO)
    monkeypatch.setattr(macro, "buscar_indicadores_macro", busca)
    assert ip.montar_macro()["kpis"][0]["valor"] is None
    estado["fora"] = False
    assert ip.montar_macro()["kpis"][0]["valor"] == 10.5


# ── Etapa 4b: dependências macro ─────────────────────────────────────────────
def _carteira_macro():
    return _carteira(
        posicoes=[
            {"ticker": "AAAA3", "nome": "A", "classe": "Ações BR", "pct_carteira": 60.0, "valor_mercado": 600.0},
            {"ticker": "TSELIC2029", "nome": "T", "classe": "Tesouro Direto",
             "pct_carteira": 40.0, "valor_mercado": 400.0},
            {"ticker": "ZERO3", "nome": "Z", "classe": "Ações BR", "pct_carteira": 0.0, "valor_mercado": 0.0},
        ],
        por_classe=[
            {"nome": "Ações BR", "pct_carteira": 60.0, "valor_mercado": 600.0, "cor": None},
            {"nome": "Tesouro Direto", "pct_carteira": 40.0, "valor_mercado": 400.0, "cor": None},
        ],
    )


def test_dependencias_monta_fatores_faixas_e_textos(monkeypatch):
    _usa(monkeypatch, carteira=_carteira_macro())
    p = ip.montar_dependencias()
    deps = macro.dependencias_macro(_carteira_macro()["por_classe"])
    assert [f["fator"] for f in p["fatores"]] == macro.FATORES
    for f, d in zip(p["fatores"], deps):
        rot, tom = macro.faixa_sensibilidade(d["exposicao"])
        assert f == {"fator": d["fator"], "exposicao": d["exposicao"], "faixa": rot, "tom": tom,
                     "texto": macro.texto_leitura(d["exposicao"], rot)}
    assert p["soma"] == round(sum(d["exposicao"] for d in deps), 1)
    assert p["explicacao"] == macro.explicacao_dependencias(deps)
    assert p["alerta"] == macro.alerta_concentracao(deps)
    assert [f["exposicao"] for f in p["leitura"]] == sorted((d["exposicao"] for d in deps), reverse=True)
    assert p["legenda_faixas"] == [{"rotulo": r, "tom": t} for r, t in macro.LEGENDA_FAIXAS]
    assert p["como_calcula"] == macro.COMO_CALCULA_DEPENDENCIAS and p["vazio"] is None
    assert p["dica_grafico"] == macro.DICA_GRAFICO_DEPENDENCIAS
    assert p["titulo"] == macro.TITULO_DEPENDENCIAS and p["subtitulo"] == macro.SUB_DEPENDENCIAS
    assert p["avisos"] == []
    json.dumps(p)


def test_dependencias_ativos_por_fator(monkeypatch):
    _usa(monkeypatch, carteira=_carteira_macro())
    a = ip.montar_dependencias()["ativos"]
    deps = macro.dependencias_macro(_carteira_macro()["por_classe"])
    assert a["fatores"] == macro.FATORES
    assert a["fator_padrao"] == max(deps, key=lambda d: d["exposicao"])["fator"]
    assert set(a["por_fator"]) == set(macro.FATORES)
    bolsa = a["por_fator"]["Bolsa Brasil"]
    assert [x["ticker"] for x in bolsa["linhas"]] == ["AAAA3", "TSELIC2029"]  # ZERO3 fica de fora
    primeira = bolsa["linhas"][0]
    assert primeira == {"ticker": "AAAA3", "ativo": "AAAA3", "rotulo": "AAAA3", "classe": "Ações BR",
                        "peso": 60.0, "sensibilidade": 85.0, "contribuicao": 51.0, "tom": "negativo"}
    assert bolsa["linhas"][1]["ativo"] == "Tesouro Selic 2029"
    for fator in macro.FATORES:
        d = next(x["exposicao"] for x in deps if x["fator"] == fator)
        assert abs(a["por_fator"][fator]["total"] - d) < 0.05
        assert a["por_fator"][fator]["explicacao"] == macro.explicacao_ativos(
            sum(x[fator] for x in macro.dependencias_macro_ativos(_carteira_macro()["posicoes"])), fator)
    assert a["nota"] == macro.NOTA_ATIVOS
    assert a["ajuda"] == {"peso": macro.AJUDA_PESO, "sensibilidade": macro.AJUDA_SENSIBILIDADE,
                          "contribuicao": macro.AJUDA_CONTRIBUICAO}
    assert a["titulo"] == macro.TITULO_ATIVOS and a["subtitulo"] == macro.SUB_ATIVOS


def test_dependencias_ranking_limita_a_doze_mas_total_soma_todos(monkeypatch):
    posicoes = [{"ticker": f"T{i:02d}3", "nome": "", "classe": "Ações BR", "pct_carteira": 5.0,
                 "valor_mercado": 50.0} for i in range(20)]
    _usa(monkeypatch, carteira=_carteira(posicoes=posicoes,
                                          por_classe=[{"nome": "Ações BR", "pct_carteira": 100.0,
                                                       "valor_mercado": 1000.0, "cor": None}]))
    bolsa = ip.montar_dependencias()["ativos"]["por_fator"]["Bolsa Brasil"]
    assert len(bolsa["linhas"]) == 12
    assert bolsa["total"] == 85.0


def test_dependencias_sem_alocacao(monkeypatch):
    _usa(monkeypatch, carteira=_carteira(por_classe=[], posicoes=[]))
    p = ip.montar_dependencias()
    assert p["fatores"] == [] and p["leitura"] == [] and p["soma"] == 0
    assert p["explicacao"] is None and p["alerta"] is None and p["como_calcula"] is None
    assert p["vazio"] == macro.SEM_ALOCACAO
    assert p["ativos"] is None


def test_dependencias_sem_por_classe_mas_com_posicoes_usa_o_primeiro_fator(monkeypatch):
    _usa(monkeypatch, carteira=_carteira(por_classe=[]))
    p = ip.montar_dependencias()
    assert p["fatores"] == [] and p["ativos"]["fator_padrao"] == macro.FATORES[0]


# ── Etapa 4c: correlação entre ativos ────────────────────────────────────────
import numpy as np  # noqa: E402

from core import investimentos_correlacao as corr_mod  # noqa: E402
from core.glossario import INTERVALO_95_CORRELACAO  # noqa: E402


def _dados_corr(com_nan=False):
    nomes = ["AAAA3", "BBBB4", "CCCC3"]
    m = pd.DataFrame([[1.0, 0.5, -0.25], [0.5, 1.0, 0.0], [-0.25, 0.0, 1.0]], index=nomes, columns=nomes)
    if com_nan:
        m.iloc[0, 2] = np.nan
    ov = pd.DataFrame(36, index=nomes, columns=nomes)
    return {"corr": m, "overlap": ov, "converted": [], "missing_fx": []}


def _usa_corr(monkeypatch, dados=None, chamadas=None):
    _usa(monkeypatch)
    dados = _dados_corr() if dados is None else dados

    def carregar(symbol_map, period="5y", tesouro=()):
        if chamadas is not None:
            chamadas.append(1)
        return {**dados}
    monkeypatch.setattr(corr_mod, "carregar_precos", carregar)


def test_correlacao_chaves_e_matriz(monkeypatch):
    _usa_corr(monkeypatch, _dados_corr(com_nan=True))
    d = ip.montar_correlacao()
    assert set(d) == {"icone", "titulo", "subtitulo", "matriz", "escala", "kpis", "detalhe_ic",
                      "relacoes", "grupos", "ajuda_intervalo", "legenda_intervalo",
                      "legenda_janela", "metodologia", "avisos", "vazio", "indisponivel"}
    assert d["titulo"] == corr_mod.TITULO and d["relacoes"] == corr_mod.RELACOES
    assert d["matriz"]["ativos"] == ["AAAA3", "BBBB4", "CCCC3"]
    assert d["matriz"]["valores"][0] == [1.0, 0.5, None]
    assert set(d["escala"]) == {"claro", "escuro"}
    assert d["ajuda_intervalo"] == INTERVALO_95_CORRELACAO.split(": ", 1)[1]
    assert d["legenda_intervalo"] == INTERVALO_95_CORRELACAO
    assert d["vazio"] is None and d["indisponivel"] is None
    json.dumps(d)


def test_correlacao_igual_a_secao_com_virgula(monkeypatch):
    _usa_corr(monkeypatch)
    d = ip.montar_correlacao()
    dados = corr_mod.montar_dados(_carteira()["posicoes"], carregar=lambda sm, tesouro=(): _dados_corr())
    s = corr_mod.secao(dados, decimal=",")
    for k in ("kpis", "detalhe_ic", "grupos", "legenda_janela", "metodologia"):
        assert d[k] == s[k]
    assert d["avisos"] == [a for a in (s["aviso_fora"], s["aviso_sem_cambio"]) if a]


def test_correlacao_sem_matriz(monkeypatch):
    _usa_corr(monkeypatch, {"corr": pd.DataFrame(), "overlap": pd.DataFrame()})
    d = ip.montar_correlacao()
    assert d["matriz"] is None and d["kpis"] == [] and d["grupos"] == []
    assert d["vazio"] == corr_mod.SEM_SERIES and d["indisponivel"] == corr_mod.INDISPONIVEL


def test_correlacao_cache_de_uma_hora(monkeypatch):
    chamadas: list[int] = []
    _usa_corr(monkeypatch, chamadas=chamadas)
    ip.montar_correlacao()
    ip.montar_correlacao()
    assert len(chamadas) == 1
    ip._limpar_cache_correlacao()
    ip.montar_correlacao()
    assert len(chamadas) == 2
    agora = ip.time.monotonic()
    monkeypatch.setattr(ip.time, "monotonic", lambda: agora + 3601)
    ip.montar_correlacao()
    assert len(chamadas) == 3


def test_correlacao_carteira_fora_e_montar_dados_que_falha(monkeypatch):
    _usa(monkeypatch, carteira={"data_source": "error"})
    with pytest.raises(TelaIndisponivel):
        ip.montar_correlacao()
    _usa_corr(monkeypatch)

    def quebra(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(corr_mod, "montar_dados", quebra)
    with pytest.raises(TelaIndisponivel) as e:
        ip.montar_correlacao()
    assert str(e.value) == "Não foi possível montar a correlação entre ativos."


def test_correlacao_resultado_vazio_nao_fica_em_cache(monkeypatch):
    chamadas: list[int] = []
    _usa_corr(monkeypatch, {"corr": pd.DataFrame(), "overlap": pd.DataFrame()}, chamadas)
    ip.montar_correlacao()
    ip.montar_correlacao()
    assert len(chamadas) == 2


def test_correlacao_excecao_nao_fica_em_cache(monkeypatch):
    _usa_corr(monkeypatch)
    chamadas: list[int] = []

    def quebra(symbol_map, period="5y", tesouro=()):
        chamadas.append(1)
        raise RuntimeError("provedor fora")
    monkeypatch.setattr(corr_mod, "carregar_precos", quebra)
    for _ in range(2):
        with pytest.raises(TelaIndisponivel):
            ip.montar_correlacao()
    assert len(chamadas) == 2


def test_correlacao_alterar_o_devolvido_nao_altera_o_cache(monkeypatch):
    _usa_corr(monkeypatch)
    a = ip._precos_correlacao((("AAAA3", "AAAA3.SA", "BRL"),))
    a["skipped"] = ["lixo"]
    a["weights"] = {"x": 1.0}
    b = ip._precos_correlacao((("AAAA3", "AAAA3.SA", "BRL"),))
    assert "skipped" not in b and "weights" not in b
