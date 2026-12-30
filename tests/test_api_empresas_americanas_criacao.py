"""Aba 🚀 Criação de Portfólio de Empresas Americanas na API web (etapa 5c).

A regra é a de ``core.criacao_portfolio_eua``, conferida contra a view em
``tests/test_criacao_portfolio_eua.py``. Aqui se confere o caminho: estados
vazios, controles inválidos, cada ramo do resultado na ordem da tela, os
caches (falha nunca é guardada) e o que a API não pode fazer (gravar lacuna).
Dado sintético (USAA, USBB, USBC, USCC).
"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.empresas_americanas_criacao as eac
import api.empresas_americanas_payload as eap
import core.criacao_portfolio_eua as cr
import core.revisao_carteira as revisao
import core.trajetoria_macro as tm
from api.main import app
from core.market_companies import us_logo_url
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")


def _scored() -> pd.DataFrame:
    return pd.DataFrame([{"symbol": s, "entry_score": 70.0} for s in
                         ("USAA", "USBB", "USBC", "USCC")])


def _painel() -> pd.DataFrame:
    return pd.DataFrame([{"symbol": "USAA", "score": 1.0}])


def _holdings(setor_nan: bool = False) -> pd.DataFrame:
    return pd.DataFrame([
        {"symbol": "USAA", "name": "Alpha Corp", "sector_group": "Tecnologia",
         "industry_group": "Software", "weight": 0.5, "coverage": 90.0,
         "entry_score": 80.0, "allocation_usd": 5000.0},
        {"symbol": "USBB", "name": "Bravo Inc",
         "sector_group": float("nan") if setor_nan else "Saúde",
         "industry_group": "Biotech", "weight": 0.4, "coverage": 70.0,
         "entry_score": 60.0, "allocation_usd": 4000.0},
    ])


def _resultado(**extra) -> dict:
    base = {
        "warnings": [], "review_portfolio": None, "blocking_error": None,
        "history_required_unavailable": False, "macro_snapshot": None,
        "industry_audit": pd.DataFrame(), "exclusions": pd.DataFrame(),
        "holdings": _holdings(), "quality_floor_log": {}, "inteligencia_log": {},
        "metrics": {"assets": 2, "benchmark": "S&P 500 (SPY)"},
        "publication_blocking_error": None, "eligible_count": 10,
    }
    base.update(extra)
    return base


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    eac._limpar_cache_criacao()
    monkeypatch.setattr(eap, "carimbo_do_modulo", lambda _m: None)
    monkeypatch.setattr(eap, "data_do_preco", lambda _m: None)
    monkeypatch.setattr(eac.us, "data_status", lambda: {"offline": False})
    monkeypatch.setattr(eac.us, "scored_universe", _scored)
    monkeypatch.setattr(eac.us, "score_panel", _painel)
    monkeypatch.setattr(eac.us, "tem_historico_de_scores", lambda: False)
    monkeypatch.setattr(eac.us, "portfolio_candidates_with_renda_sustentavel",
                        lambda scored, params: scored)
    monkeypatch.setattr(eac, "_carteira_salva", lambda holdings: None)
    yield
    eac._limpar_cache_criacao()


def _com_resultado(monkeypatch, result: dict, chamadas: list | None = None):
    def _rodar(candidatos, params, painel, **kw):
        if chamadas is not None:
            chamadas.append({"candidatos": candidatos, "params": params,
                             "painel": painel, **kw})
        return result
    monkeypatch.setattr(eac.cr, "rodar_criacao", _rodar)


# ---------------------------------------------------------------- spec ---

def test_spec_traz_controles_perfis_e_textos():
    out = eac.montar_spec()
    json.dumps(out)
    assert out["titulo"] == "🚀 Criação de Portfólio" and out["vazio"] is None
    assert out["metadados"][0] == {"rotulo": "Mercado", "valor": eap.MERCADO}
    assert out["metadados"][1]["rotulo"] == "Vitrine"
    assert out["detalhes"][0] == cr.DUAS_ETAPAS
    assert [p["chave"] for p in out["parametros"]] == [p["chave"] for p in cr.PARAMETROS]
    assert out["valores"] == cr.valores_iniciais()
    assert out["historico_disponivel"] is True and out["avisos"] == []
    assert out["textos"]["metodologia"] == cr.METODOLOGIA
    assert out["perfil"] == json.loads(json.dumps(cr.estado_perfil(cr.valores_iniciais())))


def test_spec_offline(monkeypatch):
    monkeypatch.setattr(eac.us, "data_status", lambda: {"offline": True})
    assert eac.montar_spec()["vazio"] == cr.SEM_DADOS


def test_spec_estado_ilegivel_conta_como_offline(monkeypatch):
    def _quebra():
        raise RuntimeError("x")
    monkeypatch.setattr(eac.us, "data_status", _quebra)
    assert eac.montar_spec()["vazio"] == cr.SEM_DADOS


def test_spec_falha_ao_ler_universo_e_nao_guarda(monkeypatch):
    def _quebra():
        raise RuntimeError("x")
    monkeypatch.setattr(eac.us, "scored_universe", _quebra)
    out = eac.montar_spec()
    assert out["vazio"] == eac.AVISO_FALHA_LEITURA
    assert "Universo pontuado: RuntimeError." in out["detalhes"]
    assert eac._universo_cache == {}


def test_spec_universo_vazio(monkeypatch):
    monkeypatch.setattr(eac.us, "scored_universe", lambda: pd.DataFrame())
    assert eac.montar_spec()["vazio"] == cr.SEM_SCORE


def test_spec_sem_painel_avisa_com_o_motivo(monkeypatch):
    vazio = pd.DataFrame()
    vazio.attrs["motivo"] = "sem safra publicada"
    monkeypatch.setattr(eac.us, "score_panel", lambda: vazio)
    out = eac.montar_spec()
    assert out["historico_disponivel"] is False
    assert out["avisos"] == [eac.AVISO_SEM_PAINEL.format(motivo="sem safra publicada.")]


def test_spec_painel_quebrado_vira_detalhe(monkeypatch):
    def _quebra():
        raise RuntimeError("x")
    monkeypatch.setattr(eac.us, "score_panel", _quebra)
    out = eac.montar_spec()
    assert out["historico_disponivel"] is False
    assert "Painel PIT: RuntimeError." in out["detalhes"]


def test_spec_nao_espera_o_painel_e_o_adianta_em_segundo_plano(monkeypatch):
    liberar, lido = threading.Event(), threading.Event()
    leituras = []

    def _lento():
        leituras.append(1)
        assert liberar.wait(10)
        lido.set()
        return _painel()
    monkeypatch.setattr(eac.us, "score_panel", _lento)
    monkeypatch.setattr(eac.us, "tem_historico_de_scores", lambda: True)
    try:
        # Volta com o painel ainda preso; abrir a tela de novo não o lê outra vez.
        assert eac.montar_spec()["historico_disponivel"] is True
        assert eac.montar_spec()["avisos"] == []
        assert not lido.is_set()
    finally:
        liberar.set()
    # Quem gera durante a leitura espera por ela e recebe o mesmo painel.
    assert not eac._painel().empty
    assert leituras == [1]


def test_falha_ao_adiantar_o_painel_nao_derruba_a_tela(monkeypatch):
    chamou = threading.Event()

    def _quebra():
        chamou.set()
        raise RuntimeError("falha sintética")
    monkeypatch.setattr(eac.us, "score_panel", _quebra)
    monkeypatch.setattr(eac.us, "tem_historico_de_scores", lambda: True)
    assert eac.montar_spec()["historico_disponivel"] is True
    assert chamou.wait(10)


def test_rota_spec():
    r = cliente.get("/api/empresas-americanas/criacao")
    assert r.status_code == 200 and r.json()["titulo"] == "🚀 Criação de Portfólio"


# -------------------------------------------------------------- perfil ---

def test_rota_perfil_devolve_o_estado():
    r = cliente.get("/api/empresas-americanas/criacao/perfil",
                    params={"us_create_topn": "40"})
    assert r.status_code == 200
    esperado = cr.estado_perfil(cr.normalizar_valores({"us_create_topn": "40"}))
    assert r.json() == json.loads(json.dumps(esperado))


@pytest.mark.parametrize("caminho", ["perfil", "rodar"])
@pytest.mark.parametrize("query,erro", [
    ("us_create_topn=abc", "us_create_topn: número inválido"),
    ("xyz=1", "controle desconhecido: xyz"),
    ("us_create_topn=20&us_create_topn=30", "controle repetido: us_create_topn"),
    ("us_create_benchmark=" + "x" * 41, "us_create_benchmark: valor longo demais"),
])
def test_controle_invalido_responde_422_com_texto(caminho, query, erro):
    r = cliente.get(f"/api/empresas-americanas/criacao/{caminho}?{query}")
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str) and erro in r.json()["detail"]


# --------------------------------------------------------------- rodar ---

def test_rodar_offline(monkeypatch):
    monkeypatch.setattr(eac.us, "data_status", lambda: {"offline": True})
    out = eac.rodar({})
    assert out["vazio"] == cr.SEM_DADOS and out["selecionadas"] is None


def test_rodar_universo_vazio(monkeypatch):
    monkeypatch.setattr(eac.us, "scored_universe", lambda: None)
    assert eac.rodar({})["vazio"] == cr.SEM_SCORE


def test_rodar_passa_os_mesmos_argumentos_da_view(monkeypatch):
    chamadas: list = []
    _com_resultado(monkeypatch, _resultado(), chamadas)
    out = eac.rodar({"us_create_macro_mode": "fundamental"})
    assert out["erro"] is None
    c = chamadas[0]
    assert list(c["candidatos"]["symbol"]) == ["USAA", "USBB", "USBC", "USCC"]
    assert c["macro_mode"] == "fundamental" and c["avaliador"] is eac._avaliar
    assert c["params"] == cr.params_de_valores(
        cr.normalizar_valores({"us_create_macro_mode": "fundamental"}))
    assert out["assinatura"] == json.loads(json.dumps(
        cr.assinatura(c["params"], "fundamental")))


def test_rodar_devolve_o_id_da_execucao_guardada(monkeypatch):
    """O id volta no pedido de gravação; a trajetória lê o mesmo resultado."""
    _com_resultado(monkeypatch, _resultado())
    out = eac.rodar({"us_create_macro_mode": "fundamental"})
    assert len(out["execucao"]) == 32
    params = cr.params_de_valores(cr.normalizar_valores({"us_create_macro_mode": "fundamental"}))
    guardado = eac._do_cache(eac._resultado_cache, eac.chave_resultado(params, "fundamental"),
                             eac._CANDIDATOS_TTL_S)
    assert guardado[2] == out["execucao"]
    assert len(eac.resultado(params, "fundamental")) == 2
    assert eac.rodar({"us_create_macro_mode": "fundamental"})["execucao"] != out["execucao"]


def test_resultado_completo_na_ordem_da_tela(monkeypatch):
    _com_resultado(monkeypatch, _resultado(warnings=["Restrições incompatíveis: x",
                                                     "Concentração alta"]))
    out = eac.rodar({})
    json.dumps(out)
    assert out["avisos"][0] == "Concentração alta"
    assert out["avisos"][1] == cr.MACRO_INDISPONIVEL
    assert "Restrições incompatíveis: x" in out["detalhes"]
    assert [c["symbol"] for c in out["selecionadas"]["cards"]] == ["USAA", "USBB"]
    assert out["selecionadas"]["legenda"] == cr.LEGENDA_SELECIONADAS
    assert out["composicao"][0]["valor"] == "10"
    assert out["resumo"]["kpis"] == cr.kpis_resumo({"assets": 2,
                                                   "benchmark": "S&P 500 (SPY)"})
    assert [c["logo"] for c in out["selecionadas"]["cards"]] == [
        us_logo_url("USAA"), us_logo_url("USBB")]
    # Blocos que o usuário tirou do site em 23/12/2026.
    assert not {"filtros", "auditoria", "travessia"} & set(out)
    assert set(out["resumo"]) == {"kpis", "bloqueio_publicacao"}
    assert out["alocacao"]["ativos"][-1]["nome"] == "Não alocado"
    assert [p["nome"] for p in out["dispersao"]] == ["USAA", "USBB"]
    assert out["piso"] is None and out["portao"] is None and out["macro"] is None
    assert out["validacao"] == {"disponivel": True, "texto": None, "aviso": None}
    assert cr.PAINEL_DISPONIVEL in out["detalhes"]


def test_setor_vazio_vira_nao_classificado(monkeypatch):
    _com_resultado(monkeypatch, _resultado(holdings=_holdings(setor_nan=True)))
    out = eac.rodar({})
    assert out["selecionadas"]["cards"][1]["setor"] == "Não classificado"
    assert out["dispersao"][1]["setor"] == "Não classificado"


def test_macro_com_corte_vira_contexto_e_detalhe(monkeypatch):
    snap = SimpleNamespace(as_of=datetime(2026, 1, 2, 3, 4))
    _com_resultado(monkeypatch, _resultado(macro_snapshot=snap, macro_fonte="Docker",
                                           macro={"coverage": 0.5, "turnover": 0.01}))
    out = eac.rodar({})
    assert out["macro"] == {"contexto": cr.MACRO_CONTEXTO, "trajetoria": {
        "titulo": tm.TITULO, "legenda": tm.LEGENDA, "botao": tm.BOTAO}}
    assert cr.MACRO_INDISPONIVEL not in out["avisos"]
    assert cr.texto_macro_fonte(_resultado(
        macro_snapshot=snap, macro_fonte="Docker",
        macro={"coverage": 0.5, "turnover": 0.01})) in out["detalhes"]


def test_bloqueio_de_publicacao(monkeypatch):
    _com_resultado(monkeypatch, _resultado(publication_blocking_error="Sem liquidez."))
    out = eac.rodar({})
    assert out["resumo"]["bloqueio_publicacao"] == "Sem liquidez."


def test_piso_e_portao(monkeypatch):
    piso = {"reprovados": [{"symbol": "USCC", "grupo": "Software", "motivo": "ROE"}]}
    intel = {"indisponiveis": [{"tk": "USBC", "segmento": "Software", "erro": "timeout"}]}
    _com_resultado(monkeypatch, _resultado(quality_floor_log=piso, inteligencia_log=intel))
    out = eac.rodar({})
    assert out["piso"]["reprovados"] == [{"ticker": "USCC", "industria": "Software",
                                          "motivo": "ROE"}]
    assert out["portao"]["aberto"] is False
    assert out["portao"]["linhas"][0]["tipo"] == "indisponivel"
    assert "Avaliação indisponível: timeout" in out["detalhes"]


def test_sem_carteira(monkeypatch):
    _com_resultado(monkeypatch, _resultado(holdings=pd.DataFrame()))
    out = eac.rodar({})
    assert out["sem_carteira"] == cr.SEM_CARTEIRA
    assert out["selecionadas"] is None and out["resumo"] is None
    assert out["composicao"] is not None


def test_bloqueio_para_antes_do_resto(monkeypatch):
    _com_resultado(monkeypatch, _resultado(blocking_error="Tetos impossíveis."))
    out = eac.rodar({})
    assert out["erro"] == "Tetos impossíveis." and out["composicao"] is None


def test_historico_exigido_indisponivel(monkeypatch):
    _com_resultado(monkeypatch, _resultado(history_required_unavailable=True))
    out = eac.rodar({})
    assert out["erro"] == cr.VALIDACAO_INDISPONIVEL
    assert cr.VALIDACAO_SEM_PIT in out["avisos"]


def test_carteira_de_revisao(monkeypatch):
    review = {"items": [
        {"ticker": "USBB", "weight": 0.2, "entry_score": 40.0, "tipo": "Ação",
         "situacao_grupo": "Indústria em observação", "industry_group": "Biotech"},
        {"ticker": "USAA", "weight": 0.3, "entry_score": 65.0, "tipo": "Ação",
         "situacao_grupo": "Indústria aprovada", "industry_group": "Software"}],
        "allocated_weight": 0.5, "unallocated_weight": 0.5,
        "category_targets": {"Ação": {"minimum": 0.0, "maximum": 1.0, "actual": 0.5}},
        "reasons": ["Tetos não fecham."]}
    _com_resultado(monkeypatch, _resultado(review_portfolio=review))
    out = eac.rodar({})
    json.dumps(out)
    rv = out["revisao"]
    assert [c["ticker"] for c in rv["cards"]] == ["USAA", "USBB"]
    assert [c["tom"] for c in rv["cards"]] == ["positivo", "alerta"]
    assert rv["cards"][0]["peso"] == "30.00%" and rv["cards"][0]["grupo"] == "Software"
    assert rv["kpis"] == revisao.kpis(review)
    assert rv["metas"] == revisao.linhas_metas(review["category_targets"])
    assert rv["sem_ativo"] is None and rv["livre"] == 0.5
    # O botão de baixar da web recebe o mesmo arquivo que o Streamlit baixa.
    assert rv["exportacao"] == revisao.exportacao(review, chave="us_review")
    assert rv["exportacao"]["conteudo"]["can_publish"] is False
    assert "Tetos não fecham." in out["detalhes"]
    assert out["composicao"] is None and out["selecionadas"] is None


def test_validacao_sem_painel(monkeypatch):
    vazio = pd.DataFrame()
    vazio.attrs["motivo"] = "sem safra"
    monkeypatch.setattr(eac.us, "score_panel", lambda: vazio)
    _com_resultado(monkeypatch, _resultado())
    out = eac.rodar({})
    assert out["validacao"] == {"disponivel": False, "texto": cr.ANALISE_INDISPONIVEL,
                                "aviso": cr.SEM_SIMULACAO + "sem safra."}
    assert cr.PAINEL_DISPONIVEL not in out["detalhes"]


def test_excecao_vira_aviso_nomeado(monkeypatch):
    def _quebra(*a, **k):
        raise KeyError("x")
    monkeypatch.setattr(eac.cr, "rodar_criacao", _quebra)
    out = eac.rodar({})
    assert out["erro"] == eac.AVISO_FALHA
    assert "Criação de portfólio: KeyError." in out["detalhes"]


def test_rota_rodar():
    import core.criacao_portfolio_eua as core_cr
    original = core_cr.rodar_criacao
    try:
        core_cr.rodar_criacao = lambda *a, **k: _resultado()
        r = cliente.get("/api/empresas-americanas/criacao/rodar",
                        params={"us_create_topn": "20"})
    finally:
        core_cr.rodar_criacao = original
    assert r.status_code == 200
    assert r.json()["valores"]["us_create_topn"] == 20
    assert [c["symbol"] for c in r.json()["selecionadas"]["cards"]] == ["USAA", "USBB"]


# -------------------------------------------------------------- caches ---

def test_candidatos_em_cache_pela_chave_json(monkeypatch):
    # params_to_dict traz entry_weights como dict: a chave não pode ser tupla
    # de itens, tem de ser texto JSON.
    from core.us_portfolio_creation import params_to_dict
    assert isinstance(params_to_dict(cr.params_de_valores(cr.valores_iniciais()))
                      ["entry_weights"], dict)
    leituras: list = []

    def _cand(scored, params):
        leituras.append(params)
        return scored
    monkeypatch.setattr(eac.us, "portfolio_candidates_with_renda_sustentavel", _cand)
    _com_resultado(monkeypatch, _resultado())
    eac.rodar({})
    eac.rodar({})
    assert len(leituras) == 1
    eac.rodar({"us_create_topn": "20"})
    assert len(leituras) == 2


def test_falha_dos_candidatos_nao_fica_guardada(monkeypatch):
    estado = {"falhar": True}

    def _cand(scored, params):
        if estado["falhar"]:
            raise RuntimeError("x")
        return scored
    monkeypatch.setattr(eac.us, "portfolio_candidates_with_renda_sustentavel", _cand)
    _com_resultado(monkeypatch, _resultado())
    assert eac.rodar({})["erro"] == eac.AVISO_FALHA
    assert eac._candidatos_cache == {}
    estado["falhar"] = False
    assert eac.rodar({})["erro"] is None


def test_avaliacao_guarda_sucesso_e_nao_guarda_falha(monkeypatch):
    from core.inteligencia_ativos import veredito
    chamadas: list = []

    def _avaliar(tk, mercado):
        chamadas.append((tk, mercado))
        if tk == "USCC":
            raise RuntimeError("x")
        return {"veredito": "ok"}
    monkeypatch.setattr(veredito, "avaliar_ativo", _avaliar)
    assert eac._avaliar("usaa") == {"veredito": "ok"}
    assert eac._avaliar("USAA") == {"veredito": "ok"}
    assert chamadas == [("USAA", "us")]
    for _ in range(2):
        with pytest.raises(RuntimeError):
            eac._avaliar("USCC")
    assert chamadas.count(("USCC", "us")) == 2


def test_universo_vazio_nao_fica_guardado(monkeypatch):
    monkeypatch.setattr(eac.us, "scored_universe", lambda: None)
    eac.rodar({})
    assert eac._universo_cache == {}


# --------------------------------------------------------- tom do score ---

@pytest.mark.parametrize("valor,tom", [(None, "neutro"), (60.0, "positivo"),
                                       (59.9, "info"), (45.0, "info"), (44.9, "alerta")])
def test_tom_score(valor, tom):
    assert revisao.tom_score(valor) == tom


@pytest.mark.parametrize("valor", [None, 0.0, 44.9, 45.0, 59.9, 60.0, 100.0])
def test_cor_do_streamlit_segue_o_tom(valor):
    import design.portfolio_review as pr
    cores = {"positivo": pr._POSITIVO, "info": pr._INFO, "alerta": pr._ALERTA,
             "neutro": pr._NEUTRO}
    assert pr._cor_score(valor) == cores[revisao.tom_score(valor)]


def test_avaliacao_guarda_uma_travessia_inteira(monkeypatch):
    """Uma execução avalia os líderes de todas as indústrias aprovadas, e a
    criação percorre essa lista mais de uma vez (base e macro). O cache da
    avaliação tem de caber a travessia inteira: com o teto genérico de 32,
    a segunda passada refazia todas as avaliações."""
    import core.inteligencia_ativos.veredito as veredito

    chamadas: list[str] = []
    monkeypatch.setattr(veredito, "avaliar_ativo",
                        lambda tk, mercado: chamadas.append(tk) or {"tk": tk})
    tickers = [f"US{i:02d}" for i in range(200)]
    for _ in range(2):
        for tk in tickers:
            assert eac._avaliar(tk) == {"tk": tk}
    assert len(chamadas) == len(tickers)


def test_spec_leva_a_carteira_do_estudo_mesmo_sem_dado(monkeypatch):
    from core import us_lista_estudo as le
    monkeypatch.setattr(eac, "_offline", lambda: True)
    assert eac.montar_spec()["estudo"] == le.secao()


def test_spec_registra_o_limite_em_detalhes_e_nao_no_bloco(monkeypatch):
    from core import us_lista_estudo as le
    from core.us_portfolio_presets import PRESETS

    monkeypatch.setattr(eac, "_offline", lambda: True)
    spec = eac.montar_spec()
    assert "limites" not in spec["estudo"]
    detalhes = " ".join(spec["detalhes"])
    assert all(t in detalhes for t in le.DETALHES_TECNICOS)
    assert all(p.ressalva in detalhes for p in PRESETS.values() if p.ressalva)
    assert all("evidencias" not in p and "ressalva" not in p for p in spec["perfis"])
