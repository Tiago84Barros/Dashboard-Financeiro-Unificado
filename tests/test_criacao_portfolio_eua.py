"""Regra da Criação de Portfólio dos EUA fora do Streamlit.

``core.criacao_portfolio_eua`` é a fonte única da tela do Streamlit e da API
web. Os testes travam a especificação dos controles contra os widgets da view,
a validação dos valores, as duas passadas da execução e cada leitura que a
tela mostra. Dados sintéticos (USAA, USBB, USBC, USCC).
"""
from __future__ import annotations

import inspect
from datetime import datetime
from types import SimpleNamespace

import pandas as pd
import pytest

import core.criacao_portfolio_eua as cr
from core.us_portfolio_creation import USPortfolioCreationParams
from core.us_portfolio_presets import PERSONALIZADO, PRESETS, RECOMENDADO


def _view_src() -> str:
    import views.empresas_americanas as v
    return inspect.getsource(v)


# ------------------------------------------------------------ controles ---

def test_cada_controle_da_view_esta_na_especificacao():
    src = _view_src()
    for spec in cr.PARAMETROS:
        assert f'"{spec["chave"]}"' in src, spec["chave"]


def test_valores_iniciais_semeiam_o_perfil_recomendado():
    v = cr.valores_iniciais()
    assert set(v) == {p["chave"] for p in cr.PARAMETROS}
    for chave, valor in PRESETS[RECOMENDADO].valores.items():
        assert v[chave] == valor


def test_normalizar_aceita_valores_validos_e_converte_tipos():
    v = cr.normalizar_valores({"us_create_topn": "40", "us_create_treasury": "5.5",
                               "us_create_quality_floor": "não",
                               "us_create_benchmark": "Nasdaq-100 (QQQ)",
                               "us_create_edge": None})
    assert v["us_create_topn"] == 40 and isinstance(v["us_create_topn"], int)
    assert v["us_create_treasury"] == 5.5
    assert v["us_create_quality_floor"] is False
    assert v["us_create_benchmark"] == "Nasdaq-100 (QQQ)"
    assert v["us_create_edge"] == cr.valores_iniciais()["us_create_edge"]


@pytest.mark.parametrize("brutos,erro", [
    ({"xyz": 1}, "controle desconhecido: xyz"),
    ({"us_create_benchmark": "Ibovespa"}, "us_create_benchmark: opção inválida"),
    ({"us_create_topn": "abc"}, "us_create_topn: número inválido"),
    ({"us_create_topn": "nan"}, "us_create_topn: número inválido"),
    ({"us_create_topn": 5}, "us_create_topn: abaixo de 10"),
    ({"us_create_topn": 90}, "us_create_topn: acima de 80"),
    ({"us_create_topn": 12.5}, "us_create_topn: precisa ser inteiro"),
    ({"us_create_resilience": "talvez"}, "valor lógico inválido"),
])
def test_normalizar_recusa_o_que_a_tela_nao_permite(brutos, erro):
    with pytest.raises(ValueError, match=erro):
        cr.normalizar_valores(brutos)


def test_params_de_valores_converte_porcentagens_e_rotulos():
    v = cr.normalizar_valores({"us_create_treasury": 4.0, "us_create_max_weight": 10,
                               "us_create_max_industry": 20, "us_create_max_sector": 30,
                               "us_create_turnover": "Sem piso",
                               "us_create_market_cap": "≥ US$ 5 bi"})
    p = cr.params_de_valores(v)
    assert isinstance(p, USPortfolioCreationParams)
    assert p.risk_free_rate == pytest.approx(0.04)
    assert (p.max_weight, p.max_industry_weight, p.max_sector_weight) == pytest.approx(
        (0.10, 0.20, 0.30))
    assert p.min_daily_turnover_usd == 0.0
    assert p.min_market_cap == cr.MARKET_CAPS["≥ US$ 5 bi"]
    assert p.adaptive_caps is False


def test_assinatura_muda_com_o_modo_macro():
    p = cr.params_de_valores(cr.valores_iniciais())
    assert cr.assinatura(p, "off") != cr.assinatura(p, "moderate")
    assert cr.assinatura(p, "off")["macro_mode"] == "off"


# --------------------------------------------------------------- perfil ---

def test_estado_perfil_recomendado_e_personalizado():
    ok = cr.estado_perfil(cr.valores_iniciais())
    assert ok["ativo"] == RECOMENDADO and ok["personalizado"] is None
    assert ok["tom"] in ("positivo", "alerta")
    mexido = dict(cr.valores_iniciais())
    chave = cr.chaves_de_perfil()[0]
    spec = cr._POR_CHAVE[chave]
    if spec["tipo"] == "booleano":
        mexido[chave] = not mexido[chave]
    elif spec["tipo"] == "opcao":
        mexido[chave] = next(o["valor"] for o in spec["opcoes"] if o["valor"] != mexido[chave])
    else:
        mexido[chave] = spec["min"] if mexido[chave] != spec["min"] else spec["max"]
    est = cr.estado_perfil(mexido)
    if est["ativo"] == PERSONALIZADO:
        assert est["selo"] == "Personalizada"
        assert est["personalizado"] == cr.TEXTO_PERSONALIZADO


def test_perfis_listam_todos_os_presets():
    nomes = [p["nome"] for p in cr.perfis()]
    assert nomes == list(PRESETS)
    assert all(isinstance(p["evidencias"], list) for p in cr.perfis())


# ------------------------------------------------------------- execução ---

def _holdings():
    return pd.DataFrame({"symbol": ["USAA", "USBB"], "sector_group": ["Tecnologia", None],
                         "weight": [0.5, 0.3], "coverage": [80.0, 70.0],
                         "entry_score": [70.0, 60.0]})


def test_rodar_criacao_faz_duas_passadas_e_aplica_o_macro(monkeypatch):
    chamadas = []

    def falso_build(scored, params, panel, macro_impacts=None, macro_mode=None,
                    avaliador=None):
        chamadas.append({"impacts": macro_impacts, "mode": macro_mode})
        return {"holdings": _holdings()}

    monkeypatch.setattr(cr, "build_portfolio_creation", falso_build)
    snap = SimpleNamespace(impacts={"USAA": 5.0}, as_of=datetime(2026, 1, 2, 3, 4))
    pedido = {}

    def carregar(fonte, *, asset_class, assets):
        pedido.update(fonte=fonte, asset_class=asset_class, assets=assets)
        return snap

    out = cr.rodar_criacao(pd.DataFrame(), USPortfolioCreationParams(), None,
                           macro_mode="moderate", avaliador=None,
                           fonte_macro=lambda: "F", carregar_snapshot=carregar,
                           descrever_fonte=lambda f: f"fonte {f}")
    assert len(chamadas) == 2
    assert chamadas[0]["impacts"] is None
    assert chamadas[1] == {"impacts": {"USAA": 5.0}, "mode": "moderate"}
    assert pedido == {"fonte": "F", "asset_class": "us",
                      "assets": {"USAA": "Tecnologia", "USBB": "None"}}
    assert out["macro_snapshot"] is snap and out["macro_fonte"] == "fonte F"


def test_rodar_criacao_falha_do_snapshot_vira_none(monkeypatch):
    monkeypatch.setattr(cr, "build_portfolio_creation",
                        lambda *a, **k: {"holdings": _holdings()})

    def quebra(*a, **k):
        raise ValueError("x")

    out = cr.rodar_criacao(pd.DataFrame(), USPortfolioCreationParams(), None,
                           macro_mode="off", avaliador=None, fonte_macro=lambda: "F",
                           carregar_snapshot=quebra, descrever_fonte=lambda f: None)
    assert out["macro_snapshot"] is None


def test_rodar_criacao_sem_fonte_nao_consulta_snapshot(monkeypatch):
    monkeypatch.setattr(cr, "build_portfolio_creation",
                        lambda *a, **k: {"holdings": _holdings()})

    def nunca(*a, **k):
        raise AssertionError("não deveria ler")

    out = cr.rodar_criacao(pd.DataFrame(), USPortfolioCreationParams(), None,
                           macro_mode="off", avaliador=None, fonte_macro=lambda: None,
                           carregar_snapshot=nunca, descrever_fonte=lambda f: None)
    assert out["macro_snapshot"] is None


# --------------------------------------------------------------- leituras ---

def test_separar_avisos_manda_solver_para_detalhe():
    prefixo = cr.PREFIXOS_AVISO_SOLVER[0]
    avisos, detalhes = cr.separar_avisos(["Atenção comum", prefixo + " falhou"])
    assert avisos == ["Atenção comum"] and detalhes == [prefixo + " falhou"]


def test_motivo_sem_painel():
    painel = pd.DataFrame()
    painel.attrs["motivo"] = "sem safra"
    assert cr.motivo_sem_painel(painel) == "sem safra."
    assert cr.motivo_sem_painel(None).startswith("causa não registrada")


def test_texto_macro_fonte():
    snap = SimpleNamespace(as_of=datetime(2026, 1, 2, 3, 4))
    texto = cr.texto_macro_fonte({"macro_snapshot": snap, "macro_fonte": "Arquivo",
                                  "macro": {"coverage": 0.5, "turnover": 0.02}})
    assert texto == ("Arquivo · corte 02/01/2026 03:04 UTC · cobertura 50% · "
                     "turnover atribuído ao macro 2.0%.")
    assert cr.texto_macro_fonte({"macro_snapshot": None}) is None


def test_kpis_composicao_e_ajuda_da_liquidez():
    audit = pd.DataFrame({"status": ["Aprovada", "Aprovada", "Observação", "Excluída"]})
    k = cr.kpis_composicao({"industry_audit": audit, "eligible_count": 1200,
                            "liquidity_unverified": ["USCC"], "liquidity_floor_usd": 1e6})
    assert [c["valor"] for c in k] == ["1.200", "2", "1", "1", "1"]
    assert k[4]["alerta"] is True and k[4]["ajuda"] == cr.LIQUIDEZ_AJUDA_COM_PISO
    k0 = cr.kpis_composicao({"liquidity_floor_usd": 0})
    assert k0[4]["ajuda"] == cr.LIQUIDEZ_AJUDA_SEM_PISO and k0[4]["alerta"] is False


def test_resumo_filtros():
    exc = pd.DataFrame({"label": ["Sem score", "Pequena"], "count": [10, 5]})
    r = cr.resumo_filtros({"exclusions": exc, "universe_count": 100, "eligible_count": 85})
    assert r["legenda"] == ("Universo inicial: 100 · removidas sequencialmente: 15 · "
                            "elegíveis: 85")
    assert r["linhas"] == [{"criterio": "Sem score", "removidas": 10},
                           {"criterio": "Pequena", "removidas": 5}]
    assert cr.resumo_filtros({}) is None


def test_tabela_auditoria_arredonda_como_a_tela():
    audit = pd.DataFrame([{"industry_group": "Software", "sector_group": "Tecnologia",
                           "status": "Aprovada", "company_count": 8, "leaders": 2,
                           "avg_entry_score": 71.26, "score_edge": 3.04,
                           "avg_coverage": 88.6, "resilience_spread_pp": float("nan"),
                           "rank_ic": 0.12345, "reason": "ok"}])
    [linha] = cr.tabela_auditoria(audit, lambda x: f"T:{x}")
    assert linha["industria"] == "T:Software"
    assert (linha["score_lideres"], linha["vantagem"], linha["cobertura"]) == (71.3, 3.0, 89.0)
    assert linha["spread"] is None and linha["rank_ic"] == 0.123


@pytest.mark.parametrize("giro,texto", [(None, "—"), (float("inf"), "—"),
                                        (2_500_000, "US$ 2.5 mi"), (40_000, "US$ 40 mil")])
def test_giro_texto(giro, texto):
    assert cr.giro_texto(giro) == texto


def test_card_empresa_setor_vazio_vira_nao_classificado():
    card = cr.card_empresa({"symbol": "USAA", "sector_group": float("nan"),
                            "industry_group": "Software", "weight": 0.05,
                            "entry_score": 70, "allocation_usd": 500,
                            "macro_impact": None, "giro_diario_usd": 2e6}, str)
    assert card == {"symbol": "USAA", "nome": "USAA", "setor": "Não classificado",
                    "industria": "Software", "peso": "5.0%", "score": "70.0",
                    "capital": "US$ 500", "impacto_macro": "sem cobertura",
                    "giro": "US$ 2.0 mi"}


def test_log_do_piso():
    assert cr.log_do_piso({}) is None
    log = cr.log_do_piso({
        "reprovados": [{"symbol": "USAA", "grupo": "Software", "motivo": "m"}],
        "substituicoes": [{"entra": "USBB", "sai": "USAA", "grupo": "Software"}],
        "sem_substituto": [{"symbol": "USCC", "grupo": "Bancos"}],
        "carteira_preservada": True})
    assert log["reprovados"] == [{"ticker": "USAA", "industria": "Software", "motivo": "m"}]
    assert log["substituicoes"] == [{"entrou": "USBB", "saiu": "USAA",
                                     "industria": "Software"}]
    assert log["sem_substituto"] == "Sem substituto aprovado na indústria: USCC (Bancos)."
    assert log["afrouxado"] is None and log["preservada"] == cr.PISO_PRESERVADA


def test_kpis_resumo_e_texto_info():
    m = {"assets": 20, "effective_assets": 15.25, "entry_score": 66.66, "max_weight": 0.08,
         "capital_usd": 10000, "sectors": 7, "industries": 12, "coverage": 85.04,
         "benchmark": "S&P 500 (SPY)", "monthly_contribution_usd": 500,
         "risk_free_rate": 0.0425}
    assert [c["valor"] for c in cr.kpis_resumo(m)] == [
        "20", "66.7/100", "8.0%", "US$ 10,000.00", "7", "12", "85.0%", "S&P 500 (SPY)"]
    assert cr.kpis_resumo(m)[0]["detalhe"] == "15.2 efetivos"
    assert cr.texto_info(20, m) == ("20 ativos · aporte mensal simulado de US$ 500.00 · "
                                    "Treasury de referência 4.25%.")


def test_dados_alocacao_inclui_nao_alocado():
    d = cr.dados_alocacao(_holdings())
    assert [a["nome"] for a in d["ativos"]] == ["USAA", "USBB", "Não alocado"]
    assert d["ativos"][2]["valor"] == pytest.approx(0.2)
    setores = {s["nome"]: s["valor"] for s in d["setores"]}
    assert setores == pytest.approx({"Tecnologia": 0.5, "Não classificado": 0.3,
                                     "Não alocado": 0.2})
    assert cr.dados_alocacao(pd.DataFrame()) is None


def test_pontos_dispersao():
    pts = cr.pontos_dispersao(_holdings())
    assert pts == [{"x": 80.0, "y": 70.0, "nome": "USAA", "setor": "Tecnologia", "peso": 0.5},
                   {"x": 70.0, "y": 60.0, "nome": "USBB", "setor": "Não classificado",
                    "peso": 0.3}]
    assert cr.pontos_dispersao(None) == []


# ----------------------------------------------- textos em sincronia ---

@pytest.mark.parametrize("nome", [
    "SEM_DADOS", "SEM_SCORE", "VALIDACAO_INDISPONIVEL", "VALIDACAO_SEM_PIT",
    "PARAMETROS_ALTERADOS", "MACRO_CONTEXTO", "ANALISE_INDISPONIVEL",
])
def test_texto_do_core_e_o_mesmo_da_view(nome):
    """A view mantém literais em ``aviso_lacuna``/``detalhe_tecnico`` (a
    guarda de lacunas não deixa trocá-los); o texto tem de ser o mesmo."""
    src = " ".join(_view_src().split()).replace('" "', "")
    alvo = " ".join(getattr(cr, nome).split())
    assert alvo in src or alvo.replace(" ", "") in src.replace(" ", ""), nome


def test_titulos_das_secoes_estao_na_view():
    src = _view_src()
    for titulo in cr.TITULOS.values():
        sem_icone = titulo.split(" ", 1)[1] if not titulo[0].isalnum() else titulo
        assert sem_icone in src, titulo


# ------------------------------------------------- salvar carteira padrão ---

def _formula_antiga_da_view(result: dict, hoje: pd.Timestamp) -> dict:
    """O que ``views.empresas_americanas`` gravava antes de a regra subir ao core."""
    from core.inteligencia_ativos import veredito
    holdings = result.get("holdings", pd.DataFrame())
    metrics = result.get("metrics", {})
    macro_info = result.get("macro") or {}
    snapshot = result.get("macro_snapshot")
    return {
        "items": holdings.to_dict("records"),
        "params": {
            **(result.get("params") or {}),
            "macro_mode": macro_info.get("mode"),
            "macro_snapshot": snapshot.to_payload() if snapshot else None,
            "macro_as_of": snapshot.as_of.isoformat() if snapshot else None,
            "macro_coverage": macro_info.get("coverage"),
            **veredito.log_para_payload(result.get("inteligencia_log")),
        },
        "metrics": {**metrics, "macro_turnover": macro_info.get("turnover")},
        "name": f"Portfolio EUA Modelo {hoje.year}",
    }


@pytest.mark.parametrize("com_macro", [True, False])
def test_payload_da_carteira_padrao_igual_ao_da_view(com_macro):
    hoje = pd.Timestamp("2026-12-14")
    snap = SimpleNamespace(as_of=datetime(2026, 12, 1, 10, 0),
                           to_payload=lambda: {"impacts": {"USAA": 0.1}})
    result = {
        "holdings": pd.DataFrame([{"symbol": "USAA", "weight": 0.6},
                                  {"symbol": "USBB", "weight": 0.4}]),
        "params": {"amount_usd": 10000.0, "max_assets": 2},
        "metrics": {"assets": 2},
        "macro": {"mode": "fundamental", "coverage": 0.8, "turnover": 0.05} if com_macro else None,
        "macro_snapshot": snap if com_macro else None,
        "inteligencia_log": {"vetados": ["USCC"]} if com_macro else None,
    }
    assert cr.payload_carteira_padrao(result, hoje=hoje) == _formula_antiga_da_view(result, hoje)


def test_view_e_api_gravam_pela_mesma_regra():
    import api.carteira_padrao as cp
    import views.empresas_americanas as view
    assert "payload_carteira_padrao" in inspect.getsource(view._salvar_carteira_padrao_us)
    assert "payload_carteira_padrao" in inspect.getsource(cp.salvar_us)
