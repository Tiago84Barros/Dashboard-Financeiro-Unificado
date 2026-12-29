"""Payload da aba Análise: Visão Geral e Stress (API web, etapa 4e1).

Dado sintético (repositório público): as carteiras e os cenários são os das
Tasks 1 e 2, importados dos testes do núcleo. A equivalência view ↔ API é a do
mesmo núcleo: o HTML que a view monta a partir do que a API devolve é o HTML
capturado da view antes da mudança.
"""
from __future__ import annotations

import copy
import sys
from types import SimpleNamespace

import pytest

import api.investimentos_payload as ip
import core.investimentos_stress_tela as st_
import core.investimentos_visao_geral_tela as vg
import core.stress_tests as core_stress
import views.investimentos as inv
from core.investimentos_painel import AVISO_PROVENTOS
from tests.test_investimentos_stress_tela import (
    BANNER_A,
    KPIS_A,
    _miolo_banner,
    _pior_a,
    _pior_b,
    _resultados,
)
from tests.test_investimentos_visao_geral_tela import (
    _COLUNAS_4,
    PROVENTOS_COMPLETOS,
    RENDER_COMPLETA,
    _apos,
    carteira_completa,
    carteira_sem_cotacao,
    carteira_vazia,
)


def _devolve(v):
    def f(*_a, **_k):
        if isinstance(v, Exception):
            raise v
        return copy.deepcopy(v)
    return f


def _usa(monkeypatch, carteira, proventos=PROVENTOS_COMPLETOS):
    monkeypatch.setattr(ip, "get_carteira", _devolve(carteira))
    monkeypatch.setattr(ip, "get_proventos", _devolve(proventos))


def _stress(monkeypatch, pior, carteira=None):
    _usa(monkeypatch, carteira_completa() if carteira is None else carteira)
    monkeypatch.setattr(core_stress, "aplicar_todos_cenarios", lambda _p: _resultados())
    monkeypatch.setattr(core_stress, "cenario_pior_caso",
                        _devolve(pior) if isinstance(pior, Exception)
                        else (lambda _p: copy.deepcopy(pior)))
    return ip.montar_analise_stress()


# ── Visão Geral ─────────────────────────────────────────────────────────────

def test_visao_geral_formato_completo(monkeypatch):
    _usa(monkeypatch, carteira_completa())
    p = ip.montar_analise_visao_geral()
    c = carteira_completa()
    assert set(p) == {"kpis", "info_cotacoes", "classes", "tem_posicoes", "info_sem_posicoes",
                      "destaques", "titulos_destaques", "alertas_concentracao", "distribuicao",
                      "top15", "concentracao_classe", "concentracao_setor", "vazios",
                      "avisos", "detalhes"}
    assert p["kpis"] == vg.kpis_resumo(c, 1500.0)
    assert p["info_cotacoes"] is None
    assert len(p["classes"]) == 6
    assert p["classes"][0] == {"id": "classe-0", "titulo": "% Classe 1", "valor": "52.0%",
                               "detalhe": "3 ativos · R$ 52k", "cor": "#00C896",
                               "tom": "texto"}
    assert p["tem_posicoes"] is True and p["info_sem_posicoes"] is None
    assert p["destaques"] == vg.destaques(c["posicoes"])
    assert p["titulos_destaques"] == vg.TITULOS_DESTAQUES
    assert p["alertas_concentracao"] == vg.alertas_concentracao(c["posicoes"])
    assert p["distribuicao"] == [{"nome": k["nome"], "valor": k["valor_mercado"], "cor": k["cor"]}
                                 for k in c["por_classe"]]
    assert len(p["distribuicao"]) == 7
    assert p["top15"][0] == {"nome": "Tesouro IPCA+ 2029", "valor": 25000.0,
                             "texto": "R$ 25.0k", "cor": "#F6C90E", "tom": "texto",
                             "detalhes": ["Custo: R$ 25.000"]}
    assert p["top15"][-1]["detalhes"] == ["Custo: R$ 800"]
    assert [t["nome"] for t in p["top15"]] == [t["nome"] for t in vg.top15(c["posicoes"])]
    assert p["concentracao_classe"] == vg.concentracao_classe(c["por_classe"])
    assert p["concentracao_setor"] == vg.concentracao_setor(c["por_setor"])
    assert p["vazios"] == {"alocacao": "Sem dados de alocação.", "posicoes": "Sem posições.",
                           "setor": "Sem dados de setor."}
    # O editor de preço médio mora na web (api.editores_investimentos); a nota saiu.
    assert not hasattr(ip, "NOTA_PENDENTE_VG")
    # O chat da Visão Geral mora na web (rota /api/chat); a nota saiu.
    assert not hasattr(ip, "NOTA_CHAT")
    assert p["avisos"] == [] and p["detalhes"] == []


def test_visao_geral_kpis_iguais_aos_literais_e_ao_html_da_view(monkeypatch):
    _usa(monkeypatch, carteira_completa())
    ks = ip.montar_analise_visao_geral()["kpis"]
    assert ks == [
        {"id": "investido", "titulo": "Valor Total Investido", "valor": "R$ 83.800,00",
         "detalhe": "7 ativos · N efetivo: 14.7", "tom": "texto"},
        {"id": "mercado", "titulo": "Valor de Mercado", "valor": "R$ 88.900,00",
         "detalhe": "4/7 cotações ao vivo · 1/7 pela curva do Tesouro · "
                    "1/7 pela curva do Tesouro desatualizada", "tom": "info"},
        {"id": "retorno", "titulo": "Retorno Mercado/Custo", "valor": "▲ 6.1%",
         "detalhe": "Mercado − Custo: +R$ 5.100,00 · sem proventos nem ajuste de aportes",
         "tom": "positivo"},
        {"id": "renda", "titulo": "Renda Total Recebida (12M)", "valor": "R$ 1.500,00",
         "detalhe": "Dividendos + JCP + Rendimentos", "tom": "alerta"},
    ]
    htmls = [inv._kpi(k["titulo"], k["valor"], k["detalhe"], inv._COR_TOM[k["tom"]])
             for k in ks]
    assert htmls == _apos(RENDER_COMPLETA, _COLUNAS_4, 4)


def test_visao_geral_textos_fixos():
    assert ip.NOTA_SUBABA == "Esta subaba não está disponível nesta versão."


def test_visao_geral_sem_cotacoes(monkeypatch):
    _usa(monkeypatch, carteira_sem_cotacao(), {"total_ano": 700.0})
    p = ip.montar_analise_visao_geral()
    assert p["info_cotacoes"] == vg.INFO_SEM_COTACOES
    assert p["avisos"] == [vg.AVISO_SEM_COTACOES]
    assert p["detalhes"] == [vg.DETALHE_COTACOES_SNAPSHOT]
    assert p["kpis"][3]["valor"] == "R$ 700,00"
    assert p["kpis"][2]["valor"] == "Indisponível em BRL"
    assert len(p["classes"]) == 3


def test_visao_geral_proventos_fora_do_ar(monkeypatch):
    _usa(monkeypatch, carteira_completa(), RuntimeError("falhou"))
    p = ip.montar_analise_visao_geral()
    assert p["kpis"][3]["valor"] == "—"  # desconhecida, não zero
    assert p["avisos"] == [AVISO_PROVENTOS]


def test_visao_geral_proventos_com_data_source_de_erro(monkeypatch):
    _usa(monkeypatch, carteira_completa(), {"data_source": "error", "total_12m": 999.0})
    p = ip.montar_analise_visao_geral()
    assert p["kpis"][3]["valor"] == "—"  # desconhecida, não zero
    assert AVISO_PROVENTOS in p["avisos"]


def test_visao_geral_sem_posicoes(monkeypatch):
    _usa(monkeypatch, carteira_vazia())
    p = ip.montar_analise_visao_geral()
    assert p["tem_posicoes"] is False
    assert p["destaques"] is None
    assert p["info_sem_posicoes"] == vg.INFO_SEM_POSICOES
    assert vg.DETALHE_SEM_POSICOES in p["detalhes"]
    assert p["classes"] == [] and p["top15"] == [] and p["distribuicao"] == []
    assert p["alertas_concentracao"] == []
    assert p["concentracao_classe"] == [] and p["concentracao_setor"] == []


def test_visao_geral_nao_repete_avisos_da_carteira(monkeypatch):
    _usa(monkeypatch, {**carteira_completa(), "avisos_dados": ["Câmbio velho."]})
    assert "Câmbio velho." not in ip.montar_analise_visao_geral()["avisos"]


def test_visao_geral_carteira_fora_do_ar_vira_503(monkeypatch):
    _usa(monkeypatch, RuntimeError("banco"))
    with pytest.raises(ip.TelaIndisponivel):
        ip.montar_analise_visao_geral()


# ── Stress ──────────────────────────────────────────────────────────────────

def test_stress_formato_completo(monkeypatch):
    p = _stress(monkeypatch, _pior_a())
    assert set(p) == {"disponivel", "banner", "kpis", "titulo_grafico", "titulo_eixo", "barras",
                      "notas_em_curso", "indexador", "classes", "titulo_cenarios", "cenarios",
                      "titulo_como", "como_calcula", "ajudas", "avisos", "detalhes"}
    assert p["disponivel"] is True
    assert p["banner"] == {"rotulo": "Cenário mais severo para esta carteira",
                           "partes": st_.partes_banner(_pior_a())}
    assert p["kpis"] == st_.kpis(_pior_a())
    assert p["titulo_grafico"] == "📉 Queda estimada por crise"
    assert p["titulo_eixo"] == "Queda do valor de mercado da carteira atual"
    assert [b["nome"] for b in p["barras"]] == ["Cenário A", "Cenário B", "Cenário C"]
    barra_a = p["barras"][0]
    assert set(barra_a) == {"nome", "valor", "tom", "texto", "detalhes"}
    assert barra_a["valor"] == pytest.approx(30.0)
    assert (barra_a["nome"], barra_a["tom"], barra_a["texto"]) == (
        "Cenário A", "negativo", "-30.0%")
    assert barra_a["detalhes"] == ["Choque sintético A.", "Período: 2020-03", "Queda: 30.0%",
                                   "Perda: R$ 30.000", "Recuperação: 18 meses"]
    assert [b["tom"] for b in p["barras"]] == ["negativo", "alerta", "info"]
    assert p["notas_em_curso"] == st_.notas_em_curso(st_.ordenar(_resultados()))
    assert p["indexador"]["titulo"] == "🏦 Renda fixa por indexador — Cenário A"
    assert p["indexador"]["linhas"] == [
        {"indexador": "Indexador P", "valor_hoje": 20000.0, "valor_pos": 18000.0,
         "queda": pytest.approx(10.0), "duration_anos": 4.5},
        {"indexador": "Indexador Q", "valor_hoje": 10000.0, "valor_pos": 10000.0,
         "queda": 0.0, "duration_anos": None},
    ]
    assert p["classes"]["titulo"] == "🎯 Onde a perda se concentra — Cenário A"
    assert p["classes"]["legenda"] == st_.LEGENDA_CLASSES
    assert p["classes"]["linhas"][0] == {
        "classe": "Classe X", "valor_hoje": 40000.0, "valor_pos": 24000.0,
        "queda": pytest.approx(40.0), "perda": 16000.0,
        "contribuicao": pytest.approx(16000.0 / 30000.0 * 100)}
    assert [c["classe"] for c in p["classes"]["linhas"]] == ["Classe X", "Classe Y"]
    assert p["titulo_cenarios"] == "📋 Todos os cenários em números"
    assert p["cenarios"][1] == {"cenario": "Cenário B", "periodo": "out/2026 & seguintes",
                                "valor_hoje": 100000.0, "valor_pos": 85000.0,
                                "queda": pytest.approx(15.0), "perda": 15000.0,
                                "recuperacao": None}
    assert [c["recuperacao"] for c in p["cenarios"]] == [18, None, 2]
    assert p["titulo_como"] == "ℹ️ Como estes números são calculados"
    assert p["como_calcula"] == list(st_.COMO_CALCULA)
    assert p["ajudas"] == {"queda_classe": st_.AJUDA_QUEDA_CLASSE,
                           "contribuicao": st_.AJUDA_CONTRIBUICAO,
                           "recuperacao": st_.AJUDA_RECUPERACAO}
    assert p["avisos"] == ["TIPCA2029: sem vencimento legível, choque sem escala."]
    assert p["detalhes"] == [st_.DETALHE_PREMISSAS_RF]


def test_stress_kpis_e_banner_iguais_ao_html_da_view(monkeypatch):
    p = _stress(monkeypatch, _pior_a())
    assert [inv._kpi(k["titulo"], k["valor"], k["detalhe"], inv._COR_TOM[k["tom"]])
            for k in p["kpis"]] == KPIS_A
    assert inv._partes_html(p["banner"]["partes"]) == _miolo_banner(BANNER_A)


def test_stress_pior_em_curso_sem_tabelas(monkeypatch):
    p = _stress(monkeypatch, _pior_b())
    assert p["disponivel"] is True
    assert p["indexador"] is None and p["classes"] is None
    assert p["avisos"] == [] and p["detalhes"] == []
    assert p["kpis"][2]["valor"] == "Em curso"


def test_stress_sem_posicoes(monkeypatch):
    p = _stress(monkeypatch, _pior_a(), carteira=carteira_vazia())
    assert p == {"disponivel": False, "texto": "Sem posições na carteira para simular cenários.",
                 "avisos": []}


def test_stress_calculo_quebrado(monkeypatch):
    p = _stress(monkeypatch, RuntimeError("falhou"))
    assert p == {"disponivel": False, "texto": "Esta análise não está disponível no momento.",
                 "avisos": ["Fonte indisponível: stress tests (RuntimeError)."]}


def test_stress_modulo_quebrado(monkeypatch):
    _usa(monkeypatch, carteira_completa())
    monkeypatch.setitem(sys.modules, "core.stress_tests", None)
    p = ip.montar_analise_stress()
    assert p["disponivel"] is False
    assert p["texto"] == st_.TEXTO_INDISPONIVEL
    assert len(p["avisos"]) == 1
    # sys.modules com None levanta ModuleNotFoundError, subclasse de ImportError; é o
    # mesmo nome que a view mostra no aviso_lacuna do módulo indisponível.
    assert p["avisos"][0] == "Fonte indisponível: stress tests (ModuleNotFoundError)."
    assert issubclass(ModuleNotFoundError, ImportError)


def test_stress_carteira_fora_do_ar_vira_503(monkeypatch):
    _usa(monkeypatch, {"data_source": "error"})
    with pytest.raises(ip.TelaIndisponivel):
        ip.montar_analise_stress()


def test_linha_stress_chave_estranha_levanta():
    assert ip._linha_stress({"Cenário": "A", "Duration (anos)": 1.0}) == {
        "cenario": "A", "duration_anos": 1.0}
    with pytest.raises(KeyError):
        ip._linha_stress({"Coluna nova": 1})


# ── base: a aba Análise abre com as sete subabas ────────────────────────────

def test_montar_base_abre_analise_com_sete_subabas(monkeypatch):
    _usa(monkeypatch, {**carteira_completa(), "data_source": "real"})
    monkeypatch.setattr(ip.portao, "verificar", lambda: SimpleNamespace(disponivel=False))
    abas = {a["id"]: a for a in ip.montar_base()["abas"]}
    analise = abas["analise"]
    assert analise == {"id": "analise", "rotulo": "🔍 Análise", "disponivel": True,
                       "subabas": ip.SUBABAS_ANALISE, "nota_subaba": ip.NOTA_SUBABA}
    # Mesmos rótulos e ordem do st.tabs da view.
    assert [s["rotulo"] for s in analise["subabas"]] == [
        "📋 Visão Geral", "📈 Ações", "🏢 FIIs", "🏦 Tesouro", "🌎 Exterior", "🔔 Alertas",
        "🌪️ Stress"]
    assert [s["id"] for s in analise["subabas"]] == [
        "visao_geral", "acoes", "fiis", "tesouro", "exterior", "alertas", "stress"]
    assert [s["disponivel"] for s in analise["subabas"]] == [
        True, True, True, True, True, True, True]
    for outra in ("dashboard", "historico", "proventos_rico", "inteligencia", "imposto_renda",
                  "imoveis_dividas"):
        assert "subabas" not in abas[outra] and "nota_subaba" not in abas[outra]


def test_subabas_iguais_ao_st_tabs_da_view():
    import inspect
    fonte = inspect.getsource(inv)
    trecho = fonte[fonte.index("ta, tb, tc, tt, te, td, ts = st.tabs(["):]
    trecho = trecho[:trecho.index("])")]
    for s in ip.SUBABAS_ANALISE:
        assert f'"{s["rotulo"]}"' in trecho, s["rotulo"]


# ── Desempenho por Categoria (etapa 4e2a) ────────────────────────────────────

def _desempenho_falsos(monkeypatch, chamadas=None, mercado=None):
    import json
    from datetime import date

    import core.desempenho_categorias as dc
    from tests import test_investimentos_desempenho_tela as td

    chamadas = chamadas if chamadas is not None else []
    monkeypatch.setattr(dc, "inicio_do_periodo", lambda dias, hoje=None: date(2026, 1, 1))
    _usa(monkeypatch, {"posicoes": copy.deepcopy(td._POSICOES), "por_classe": []})
    monkeypatch.setattr(ip, "get_extras_tabela", lambda: {"primeiro_aporte": td._APORTES})
    monkeypatch.setattr(ip, "get_engine", lambda: object())

    def _mercado(mapa, periodo):
        chamadas.append(periodo)
        if mercado is not None:
            return mercado
        return td._MERCADO[[c for c, _ in mapa if c in td._MERCADO]]
    monkeypatch.setattr(ip.dt, "carregar_historico", _mercado)
    monkeypatch.setattr(ip.dt, "precos_tesouro_categoria", lambda t, d, engine: td._TESOURO)
    monkeypatch.setattr(ip.dt, "precos_renda_fixa_categoria",
                        lambda t, d, engine, owner: td.pd.DataFrame())
    monkeypatch.setattr(ip.dt, "eventos_do_periodo",
                        lambda periodo, carregar: td._entradas()[2])

    def _proibido(*_a, **_k):
        raise AssertionError("a API não grava lacuna")
    monkeypatch.setattr("design.lacunas.aviso_lacuna", _proibido)
    monkeypatch.setattr("design.lacunas.registrar_lacuna", _proibido)
    monkeypatch.setattr("core.lacunas.registrar_lacuna", _proibido)
    monkeypatch.setattr("core.lacunas.registro.registrar_lacuna", _proibido)
    return json


@pytest.fixture(autouse=True)
def _limpa_cache_desempenho():
    ip._limpar_cache_desempenho()
    yield
    ip._limpar_cache_desempenho()


def test_desempenho_formato_e_json(monkeypatch):
    json = _desempenho_falsos(monkeypatch)
    p = ip.montar_analise_desempenho("6M")
    assert set(p) == {"periodos", "periodo", "titulo", "subtitulo", "tem_series", "vazio",
                      "cartoes", "series", "pontos", "eventos", "eventos_titulo",
                      "eventos_nota", "rodape", "metodologia", "avisos"}
    assert [x["chave"] for x in p["periodos"]] == list(ip.dt.PERIODOS_CATEGORIAS)
    assert p["periodos"][-1] == {"chave": "YTD", "rotulo": "No ano"}
    assert p["periodo"] == "6M" and p["tem_series"] is True
    assert p["titulo"] == f"{ip.dt.ICONE} {ip.dt.TITULO}"
    assert p["cartoes"] and p["series"] and p["pontos"]
    assert p["metodologia"]["colunas"] == list(ip.dt.COLUNAS_METODOLOGIA)
    assert p["metodologia"]["linhas"]
    for e in p["eventos"]:
        assert set(e) == {"data", "rotulo", "descricao", "tom"}
        assert len(e["data"]) == 10 and e["data"][4] == "-"
    json.dumps(p)  # nada de numpy nem Timestamp


def test_desempenho_periodo_invalido_vira_12m(monkeypatch):
    chamadas = []
    _desempenho_falsos(monkeypatch, chamadas)
    assert ip.montar_analise_desempenho("99X")["periodo"] == "12M"
    assert ip.montar_analise_desempenho(None)["periodo"] == "12M"
    assert chamadas == ["12M"]  # a segunda veio do cache


def test_desempenho_lacuna_vira_aviso_sem_gravar(monkeypatch):
    _desempenho_falsos(monkeypatch)
    p = ip.montar_analise_desempenho("12M")  # o carregador falso quebra se gravar lacuna
    assert any("sem data de primeiro aporte" in a for a in p["avisos"])
    assert any("sem série de preço" in a for a in p["avisos"])
    assert len(p["avisos"]) == len(set(p["avisos"]))


def test_desempenho_cache_evita_recarregar(monkeypatch):
    chamadas = []
    _desempenho_falsos(monkeypatch, chamadas)
    a = ip.montar_analise_desempenho("12M")
    a["cartoes"].clear()  # mexer no devolvido não suja o guardado
    b = ip.montar_analise_desempenho("12M")
    assert len(chamadas) == 1 and b["cartoes"]
    ip.montar_analise_desempenho("24M")
    assert len(chamadas) == 2


def test_desempenho_sem_series_nao_vai_para_o_cache(monkeypatch):
    chamadas = []
    vazio = ip.pd.DataFrame()
    _desempenho_falsos(monkeypatch, chamadas, mercado=vazio)
    monkeypatch.setattr(ip.dt, "precos_tesouro_categoria", lambda t, d, engine: ip.pd.DataFrame())
    p = ip.montar_analise_desempenho("12M")
    assert p["tem_series"] is False
    assert p["cartoes"] == [] and p["series"] == [] and p["eventos"] == []
    ip.montar_analise_desempenho("12M")
    assert len(chamadas) == 2


def test_desempenho_fonte_quebrada_vira_aviso(monkeypatch):
    _desempenho_falsos(monkeypatch)

    def quebra(*_a, **_k):
        raise RuntimeError("yahoo")
    monkeypatch.setattr(ip.dt, "carregar_historico", quebra)
    p = ip.montar_analise_desempenho("12M")
    assert p["tem_series"] is False
    assert any("Fonte indisponível: desempenho por categoria" in a for a in p["avisos"])


def test_desempenho_carteira_quebrada_e_tela_indisponivel(monkeypatch):
    monkeypatch.setattr(ip, "get_carteira", _devolve(RuntimeError("banco")))
    with pytest.raises(ip.TelaIndisponivel):
        ip.montar_analise_desempenho("12M")


def test_guardar_no_cache_poda_vencidos_e_respeita_o_teto(monkeypatch):
    # Achado do Codex no #860: a chave muda a cada cotação, e o vencido
    # nunca saía. O mesmo ajudante serve à correlação e ao desempenho.
    cache: dict = {}
    ip._guardar_no_cache(cache, ("velho",), 0.0, 10.0, {"v": 1})
    ip._guardar_no_cache(cache, ("novo",), 10.0, 10.0, {"v": 2})
    assert list(cache) == [("novo",)]

    monkeypatch.setattr(ip, "_CACHE_TETO", 3)
    for i in range(5):
        ip._guardar_no_cache(cache, (i,), 11.0 + i, 100.0, {"v": i})
    assert len(cache) == 3
    assert set(cache) == {(2,), (3,), (4,)}


def test_desempenho_cache_nao_acumula_assinaturas_vencidas(monkeypatch):
    _desempenho_falsos(monkeypatch)
    relogio = iter(float(i) * (ip._DESEMP_TTL_S + 1) for i in range(10))
    monkeypatch.setattr(ip.time, "monotonic", lambda: next(relogio))
    valores = iter(range(100, 110))
    base = ip._carteira

    def _carteira_que_muda():
        c = copy.deepcopy(base())
        for p in c.get("posicoes", []):
            p["valor_mercado"] = float(next(valores))
            break
        return c
    monkeypatch.setattr(ip, "_carteira", _carteira_que_muda)
    for _ in range(4):
        ip.montar_analise_desempenho("6M")
    assert len(ip._desemp_cache) == 1


# ── Posições e cards por classe (etapa 4e2b) ─────────────────────────────────

def _pos(**kw):
    p = {"ticker": "AAAA3", "nome": "Empresa A", "classe": "Ações", "setor": "Bancos",
         "moeda": "BRL", "cor": "#4C9BE8", "quantidade": 100, "preco_medio": 10.0,
         "preco_atual": 12.0, "total_investido": 1000.0, "valor_mercado": 1200.0,
         "rentab_pct": 20.0, "rentab_moeda": "BRL", "pct_carteira": 40.0,
         "custo_fonte": "snapshot", "cotacao_fonte": "live"}
    p.update(kw)
    return p


def _posicoes_falsas(monkeypatch, extras=None):
    posicoes = [_pos(), _pos(ticker="CCCC11", nome="Fundo C", classe="FII", setor="Logística",
                             valor_mercado=2000.0, total_investido=1800.0)]
    por_classe = [{"nome": "Ações", "cor": "#4C9BE8", "num_ativos": 1, "valor_mercado": 1200.0,
                   "total_investido": 1000.0, "pct_carteira": 40.0},
                  {"nome": "FII", "cor": "#E84C9B", "num_ativos": 1, "valor_mercado": 2000.0,
                   "total_investido": 1800.0, "pct_carteira": 60.0}]
    monkeypatch.setattr(ip, "_carteira", lambda: {"posicoes": posicoes, "por_classe": por_classe,
                                                  "data_source": "real"})
    monkeypatch.setattr(ip, "_proventos",
                        lambda avisos: {"por_ativo_12m": [{"ticker": "AAAA3", "total": 50.0}]})
    monkeypatch.setattr(ip, "get_extras_tabela",
                        extras or (lambda: {"primeiro_aporte": {}, "corretoras": {},
                                            "fontes_ausentes": ["corretoras"]}))


def _sem_escrita_de_lacuna(monkeypatch):
    def _proibido(*_a, **_k):
        raise AssertionError("a API não grava lacuna")
    monkeypatch.setattr("design.lacunas.aviso_lacuna", _proibido)
    monkeypatch.setattr("design.lacunas.registrar_lacuna", _proibido)
    monkeypatch.setattr("core.lacunas.registrar_lacuna", _proibido)
    monkeypatch.setattr("core.lacunas.registro.registrar_lacuna", _proibido)


def test_posicoes_monta_tabela_e_cards(monkeypatch):
    import json
    _posicoes_falsas(monkeypatch)
    out = ip.montar_analise_posicoes()
    assert out["tem_posicoes"] is True
    assert out["tabela"]["n_ativos"] == 2 and out["tabela"]["aviso_ausentes"] == "corretoras"
    assert out["classes"][0]["cards"][0]["ticker"] in {"AAAA3", "CCCC11"}
    json.dumps(out)  # serializável


def test_posicoes_sem_posicoes(monkeypatch):
    monkeypatch.setattr(ip, "_carteira", lambda: {"posicoes": [], "por_classe": [], "data_source": "real"})
    monkeypatch.setattr(ip, "_proventos", lambda avisos: None)
    out = ip.montar_analise_posicoes()
    assert out == {"tem_posicoes": False, "tabela": None, "classes": [], "avisos": [], "detalhes": []}


def test_posicoes_extras_falha_vira_aviso(monkeypatch):
    def quebra():
        raise RuntimeError("banco")
    _posicoes_falsas(monkeypatch, extras=quebra)
    out = ip.montar_analise_posicoes()
    assert any("Fonte indisponível: extras da tabela" in a for a in out["avisos"])
    assert out["tabela"] is not None


def test_posicoes_nao_escreve_lacuna(monkeypatch):
    def quebra():
        raise RuntimeError("banco")
    _posicoes_falsas(monkeypatch, extras=quebra)
    monkeypatch.setattr(ip, "_proventos", lambda avisos: None)
    _sem_escrita_de_lacuna(monkeypatch)
    assert ip.montar_analise_posicoes()["tem_posicoes"] is True


def test_posicoes_carteira_fora_do_ar_vira_503(monkeypatch):
    monkeypatch.setattr(ip, "get_carteira", _devolve(RuntimeError("banco")))
    with pytest.raises(ip.TelaIndisponivel):
        ip.montar_analise_posicoes()


def test_json_seguro_nao_finitos_viram_none():
    import numpy as np
    out = ip._json_seguro({"a": float("nan"), "b": np.float64("inf"), "c": [np.float64("nan"), 1.5],
                           "d": {"e": float("-inf"), "f": np.int64(3)}})
    assert out == {"a": None, "b": None, "c": [None, 1.5], "d": {"e": None, "f": 3}}


def test_posicoes_com_nan_serializa_sem_nan(monkeypatch):
    import json
    _posicoes_falsas(monkeypatch)
    carteira = ip._carteira()
    carteira["posicoes"][0]["rentab_pct"] = float("nan")
    carteira["posicoes"][0]["preco_atual"] = float("inf")
    out = ip.montar_analise_posicoes()
    json.dumps(out, allow_nan=False)


def test_posicoes_card_quebrado_nao_derruba_a_secao(monkeypatch):
    from fastapi.testclient import TestClient

    import api.main as main
    _posicoes_falsas(monkeypatch)

    def quebra(*_a, **_k):
        raise ValueError("card")
    monkeypatch.setattr(ip.ct, "classes_com_cards", quebra)
    r = TestClient(main.app, base_url="http://127.0.0.1").get("/api/investimentos/analise/posicoes")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["tabela"] is not None and corpo["tabela"]["n_ativos"] == 2
    assert corpo["classes"] == []
    assert not any("cards por classe" in a for a in corpo["avisos"])


def test_desempenho_com_nan_serializa_sem_nan(monkeypatch):
    import json

    from fastapi.testclient import TestClient

    import api.main as main
    _desempenho_falsos(monkeypatch)
    orig = ip.dt.series_grafico

    def com_nan(series, freq):
        saida = orig(series, freq)
        saida[0]["final"] = float("nan")
        return saida
    monkeypatch.setattr(ip.dt, "series_grafico", com_nan)
    out = ip.montar_analise_desempenho("6M")
    json.dumps(out, allow_nan=False)
    assert out["series"][0]["final"] is None
    ip._limpar_cache_desempenho()
    r = TestClient(main.app, base_url="http://127.0.0.1").get(
        "/api/investimentos/analise/desempenho", params={"periodo": "6M"})
    assert r.status_code == 200 and r.json()["series"][0]["final"] is None


def test_posicoes_igual_aos_nucleos_chamados_direto(monkeypatch):
    import datetime as dt

    import core.investimentos_cards_tela as ct_
    import core.investimentos_posicoes_tela as pt_
    from core.carteira_tabela import montar_tabela as mt
    _posicoes_falsas(monkeypatch)
    carteira = ip._carteira()
    renda = {"AAAA3": 50.0}
    extras = {"primeiro_aporte": {}, "corretoras": {}, "fontes_ausentes": ["corretoras"]}
    hoje = dt.date(2026, 12, 10)

    class _Data(dt.date):
        @classmethod
        def today(cls):
            return hoje
    monkeypatch.setattr(pt_, "date", _Data, raising=False)
    out = ip.montar_analise_posicoes()
    esperado_tab = ip._json_seguro(pt_.montar_tela_tabela(
        mt(carteira["posicoes"], renda, extras), extras.get("fontes_ausentes"), hoje=hoje))
    assert out["tabela"] == esperado_tab
    assert out["classes"] == ip._json_seguro(
        ct_.classes_com_cards(carteira["posicoes"], carteira["por_classe"], renda))
    assert [c["cabecalho"]["nome"] for c in out["classes"]] == ["Ações", "FII"]


# ── Exterior ────────────────────────────────────────────────────────────────

def _exterior_falso(monkeypatch, db=None):
    import core.portfolio_db_analysis as pdba
    pos = [_pos(ticker="USAA", nome="US A", classe="Ações Exterior", pais="US", moeda="USD"),
           _pos(ticker="USBB", nome="US B", classe="Ações Exterior", pais="US", moeda="USD",
                valor_mercado=800.0, total_investido=700.0),
           _pos()]
    monkeypatch.setattr(ip, "_carteira", lambda: {"posicoes": pos, "por_classe": [], "data_source": "real",
                                                  "total_mercado": 4000.0})
    monkeypatch.setattr(ip, "_proventos",
                        lambda avisos: {"por_ativo_12m": [{"ticker": "USAA", "total": 30.0}]})
    chamadas = []

    def falso(simbolos):
        chamadas.append(tuple(simbolos))
        if isinstance(db, Exception):
            raise db
        return db
    monkeypatch.setattr(pdba, "analise_exterior_db", falso)
    return pos[:2], chamadas


_DB_SINTETICO = {"fundamentos": {"USAA": {"roe": 0.12, "margem_liquida": 0.1}},
                 "linhas": [{"ticker": "USAA", "nome": "US A", "score": 71.0, "badge": "bom"}],
                 "ausentes": ["USBB"]}


def test_exterior_sem_posicoes(monkeypatch):
    monkeypatch.setattr(ip, "_carteira", lambda: {"posicoes": [_pos()], "data_source": "real"})
    assert ip.montar_analise_exterior() == {
        "tem_posicoes": False, "mensagem": ip.ie.TEXTO_SEM_POSICOES, "avisos": [],
        "detalhes": [ip.ie.DETALHE_SEM_POSICOES]}


def test_exterior_carteira_com_erro_vira_503(monkeypatch):
    monkeypatch.setattr(ip, "get_carteira", lambda: {"data_source": "error"})
    with pytest.raises(ip.TelaIndisponivel):
        ip.montar_analise_exterior()


def test_exterior_monta_kpis_cards_medias_e_confronto(monkeypatch):
    import json
    _sem_escrita_de_lacuna(monkeypatch)
    ext, chamadas = _exterior_falso(monkeypatch, _DB_SINTETICO)
    out = ip.montar_analise_exterior()
    assert chamadas == [("USAA", "USBB")]
    fund = ip.ie.fundamentos_exterior(_DB_SINTETICO["fundamentos"])
    assert out["kpis"] == ip._json_seguro(ip.ie.montar_kpis_exterior(ext, 4000.0, {"USAA": 30.0})["kpis"])
    assert [c["ticker"] for c in out["cards"]] == ["USAA", "USBB"]
    assert all(c["logo"] == "" for c in out["cards"])
    val = ip.ic.montar_valuations_classe("exterior", ext, fund)
    assert out["valuations"] == ip._json_seguro(
        {c: v for c, v in val.items() if c not in ("lacunas", "resultado", "pelo_custo")})
    conf = ip.ic.montar_confronto_universo("exterior", _DB_SINTETICO)
    assert out["confronto"] == ip._json_seguro({c: v for c, v in conf.items() if c != "lacunas"})
    assert out["detalhes"][0] == ip.ie.DETALHE_FONTE
    assert len(set(out["detalhes"])) == len(out["detalhes"])
    assert len(set(out["avisos"])) == len(out["avisos"])
    assert "nota_chat" not in out  # o chat da classe agora mora na web
    json.dumps(out, allow_nan=False)


def test_exterior_proventos_fora_do_ar_renda_indisponivel(monkeypatch):
    """Codex P2 (#862): proventos falhou -> renda desconhecida, não R$ 0,00 / 0.00%."""
    ext, _ = _exterior_falso(monkeypatch, _DB_SINTETICO)
    monkeypatch.setattr(ip, "_proventos", lambda avisos: None)
    out = ip.montar_analise_exterior()
    k = {x["id"]: x for x in out["kpis"]}
    assert k["renda_12m"]["valor"] == "Indisponível" and k["yield_custo"]["valor"] == "Indisponível"
    renda = [m for c in out["cards"] for m in c["metricas"] if m["rotulo"] == "Renda recebida (12M)"]
    assert renda and all(m["valor"] == "Indisponível" for m in renda)


def test_posicoes_proventos_fora_do_ar_renda_indisponivel(monkeypatch):
    _posicoes_falsas(monkeypatch)
    monkeypatch.setattr(ip, "_proventos", lambda avisos: None)
    out = ip.montar_analise_posicoes()
    assert all(b["cabecalho"]["retorno_texto"] == "indisponível" for b in out["classes"])
    renda = [m for b in out["classes"] for c in b["cards"] for m in c["metricas"]
             if m["rotulo"] == "Renda recebida (12M)"]
    assert renda and all(m["valor"] == "Indisponível" for m in renda)


def test_exterior_fonte_que_levanta_vira_aviso(monkeypatch):
    _exterior_falso(monkeypatch, RuntimeError("banco"))
    out = ip.montar_analise_exterior()
    assert any("universo de ações dos EUA" in a for a in out["avisos"])
    assert out["confronto"] is None and out["kpis"] and out["cards"]


def test_exterior_erro_da_fonte_vira_confronto_em_erro(monkeypatch):
    _exterior_falso(monkeypatch, {"erro": "Banco dos EUA fora do ar."})
    out = ip.montar_analise_exterior()
    assert out["confronto"]["estado"] == "erro"
    assert any("Banco dos EUA fora do ar." in a for a in out["avisos"])


def test_subaba_exterior_disponivel():
    assert next(s for s in ip.SUBABAS_ANALISE if s["id"] == "exterior")["disponivel"] is True


# ── Oscilação por subaba de classe (anotação do usuário, 15/12/2026) ─────────

def test_desempenho_por_subaba_recorta_o_mesmo_calculo(monkeypatch):
    chamadas = []
    _desempenho_falsos(monkeypatch, chamadas)
    cheio = ip.montar_analise_desempenho("12M")
    nomes_cheio = {s["nome"] for s in cheio["series"]}
    for subaba, nomes in ip.dt.CATEGORIAS_DA_SUBABA.items():
        p = ip.montar_analise_desempenho("12M", subaba)
        assert set(p) == set(cheio)
        assert {s["nome"] for s in p["series"]} == nomes_cheio & set(nomes)
        # mesma conta: o número de cada categoria é o do payload cheio
        for s in p["series"]:
            original = next(x for x in cheio["series"] if x["nome"] == s["nome"])
            assert s["final_texto"] == original["final_texto"] and s["visivel"] is True
    assert len(chamadas) == 1  # as subabas saem do cache do payload cheio
    assert ip.montar_analise_desempenho("12M", "inexistente") == cheio


def test_desempenho_por_subaba_nao_suja_o_cache(monkeypatch):
    _desempenho_falsos(monkeypatch)
    antes = ip.montar_analise_desempenho("12M")
    ip.montar_analise_desempenho("12M", "acoes")
    assert ip.montar_analise_desempenho("12M") == antes
