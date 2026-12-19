"""Parecer qualitativo (LLM) da Líder na API web. Sem dado real, sem IA paga.

A regra do portão mora em ``core.b3_lider_selecao.aplicar_gate_qualitativo``
e é conferida contra a tela em ``tests/test_llm_sobras_13b.py``. Aqui se
confere o caminho: só a rota POST com token liga o portão; ele roda um de
cada vez, recusa sem provedor, guarda o parecer só nesta rodada, nunca veta
quando a IA falha e mostra vetos, trocas e ressalvas com os textos da tela.
A IA é sempre simulada (``avaliar_para_selecao`` trocado no teste).
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_criacao as ebc
import core.b3_lider_selecao as lider
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from tests.test_api_empresas_b3_criacao import (  # noqa: F401
    RODAR,
    _isolado,
    geracao_falsa,
)
from tests.test_api_empresas_b3_lider import (  # noqa: F401
    PARAMS,
    _item,
    _rodar,
    cenario,
)

cliente = TestClient(app, base_url="http://127.0.0.1")
ROTA = "/api/chat/empresas-b3/criacao/rodar-com-portao"
COM_TOKEN = {CABECALHO: TOKEN}


def _parecer(classificacao: str, motivo: str = "", aviso: str = "") -> dict:
    return {"classificacao": classificacao, "motivo": motivo,
            "aviso_ancoragem": aviso, "parecer": {}, "dossie": {}}


@pytest.fixture
def ia_falsa(monkeypatch):
    """Pareceres sintéticos por ticker; registra quem a IA leu."""
    lidos: list[str] = []
    pareceres = {
        "AAAA3": _parecer("vetar", "fraude contábil documentada"),
        "CCCC3": _parecer("aprovar", aviso="número sem lastro no dossiê"),
        "BBBB4": _parecer("aprovar_com_ressalvas", "dívida alta"),
    }

    def _avaliar(tk):
        lidos.append(tk)
        if tk not in pareceres:
            raise TimeoutError("sem resposta")
        return pareceres[tk]
    monkeypatch.setattr("core.dossie_b3.avaliar_para_selecao", _avaliar)
    monkeypatch.setattr("core.dossie_b3.quali_gate_disponivel", lambda: True)
    return lidos


def _seleciona_pelo_portao(pedido):
    """O core de verdade chama o portão por segmento; aqui, um por líder."""
    def _selecionar(aprovados, **k):
        pedido["selecionar"] = k
        finais = []
        for tk, seg, prox in (("AAAA3", "Geração", [("CCCC3", 1.5)]),
                              ("BBBB4", "Bancos", []),
                              ("DDDD3", "Lojas", [])):
            finais += k["gate_quali"]([tk], prox, {tk: 1.0}, seg)
        itens = []
        for tk in finais:
            it = _item(tk, "Setor", "Seg", 1.0)
            it["quali"] = k["parecer_quali"](tk)
            itens.append(it)
        return itens
    return _selecionar


def test_portao_veta_troca_e_mostra_a_transparencia(cenario, ia_falsa, monkeypatch):  # noqa: F811
    monkeypatch.setattr(lider, "selecionar_por_segmento",
                        _seleciona_pelo_portao(cenario[0]))
    _p, secao, out = _rodar(cenario, portao=True)
    assert ia_falsa == ["AAAA3", "CCCC3", "BBBB4", "DDDD3"]
    q = secao["quali"]
    assert q["titulo"] == ebc.TITULO_GATE and q["legenda"] == ebc.LEGENDA_GATE
    assert q["vetados"] == [{"ticker": "AAAA3", "segmento": "Geração",
                             "motivo": "fraude contábil documentada"}]
    assert q["substituicoes"] == [{"sai": "AAAA3", "entra": "CCCC3",
                                   "segmento": "Geração"}]
    assert q["ressalvas"] == [{"ticker": "BBBB4", "motivo": "dívida alta"}]
    assert q["titulo_ressalvas"] == "⚠️ Aprovadas com ressalva (1)"
    # A IA falhou em DDDD3: fica, mas marcada como não avaliada.
    assert q["nao_avaliados"] == ["DDDD3"] and "DDDD3" in q["aviso_nao_avaliados"]
    assert q["sem_veto"] is None
    assert any(d.startswith("Não avaliado pelo portão") and "DDDD3" in d
               for d in out["detalhes"])
    assert "Parecer com número a conferir: CCCC3: número sem lastro no dossiê" \
        in out["detalhes"]
    assert ebc.AVISO_GATE_QUALI not in secao["avisos"]
    cartoes = {c["ticker"]: c["quali"] for c in secao["cartoes"]}
    assert cartoes["BBBB4"] == {"classificacao": "aprovar_com_ressalvas",
                                "motivo": "dívida alta"}
    assert cartoes["DDDD3"]["classificacao"] == lider.NAO_AVALIADO
    assert "AAAA3" not in cartoes


def test_falha_da_ia_nunca_traz_o_texto_da_excecao(cenario, monkeypatch):  # noqa: F811
    def _quebra(_tk):
        raise RuntimeError("segredo-do-provedor")
    monkeypatch.setattr("core.dossie_b3.avaliar_para_selecao", _quebra)
    monkeypatch.setattr(lider, "selecionar_por_segmento",
                        _seleciona_pelo_portao(cenario[0]))
    _p, secao, out = _rodar(cenario, portao=True)
    assert secao["quali"]["vetados"] == []
    assert secao["quali"]["nao_avaliados"] == ["AAAA3", "BBBB4", "DDDD3"]
    assert "segredo-do-provedor" not in repr(secao) + repr(out)


def test_parecer_e_lido_uma_vez_por_rodada(cenario, ia_falsa, monkeypatch):  # noqa: F811
    def _selecionar(aprovados, **k):
        k["gate_quali"](["BBBB4"], [], {}, "Bancos")
        k["gate_quali"](["BBBB4"], [], {}, "Bancos")
        return [_item("BBBB4", "Bancos", "Bancos", 1.0)]
    monkeypatch.setattr(lider, "selecionar_por_segmento", _selecionar)
    _rodar(cenario, portao=True)
    _rodar(cenario, portao=True)
    # Dentro da rodada, o parecer é guardado; a rodada seguinte lê de novo.
    assert ia_falsa == ["BBBB4", "BBBB4"]


def test_sem_veto_diz_que_todas_passaram(cenario, ia_falsa, monkeypatch):  # noqa: F811
    def _selecionar(aprovados, **k):
        k["gate_quali"](["CCCC3"], [], {}, "Geração")
        return [_item("CCCC3", "Energia", "Geração", 1.0)]
    monkeypatch.setattr(lider, "selecionar_por_segmento", _selecionar)
    _p, secao, _out = _rodar(cenario, portao=True)
    assert secao["quali"]["sem_veto"] == ebc.SEM_VETO_GATE


def test_portao_desligado_nao_chama_ia(cenario):  # noqa: F811
    pedido, secao, _out = _rodar(cenario)
    assert pedido["selecionar"]["gate_quali"] is None
    assert secao["quali"] is None
    assert ebc.AVISO_GATE_QUALI in secao["avisos"]
    assert all(c["quali"] is None for c in secao["cartoes"])


# ── Rota POST com token ──────────────────────────────────────────────────────

def test_rota_exige_o_token(geracao_falsa, ia_falsa):  # noqa: F811
    r = cliente.post(ROTA, json={"controles": {}})
    assert r.status_code == 403 and geracao_falsa["gerar"] == 0
    assert ia_falsa == []


def test_rota_recusa_corpo_fora_do_formato(geracao_falsa, ia_falsa):  # noqa: F811
    r = cliente.post(ROTA, json={"controles": {}, "extra": 1}, headers=COM_TOKEN)
    assert r.status_code == 422
    r = cliente.post(ROTA, json={"controles": {"pb3_filtro_nf": "talvez"}},
                     headers=COM_TOKEN)
    assert r.status_code == 422 and geracao_falsa["gerar"] == 0


def test_rota_gera_com_o_portao_e_nao_usa_o_cache(geracao_falsa, ia_falsa,  # noqa: F811
                                                 monkeypatch):
    pedido: list = []

    def _lider(*_a, **k):
        pedido.append(k["portao"])
        return {"titulo": "Líder"}
    monkeypatch.setattr(ebc, "_lider", _lider)
    cliente.get(RODAR)
    for _ in range(2):
        r = cliente.post(ROTA, json={"controles": {}}, headers=COM_TOKEN)
        assert r.status_code == 200, r.text
        assert r.json()["lider"] == {"titulo": "Líder"}
    cliente.get(RODAR)
    # A geração comum guarda; a com portão gera sempre e não mexe no cache.
    assert pedido == [False, True, True]
    assert geracao_falsa["gerar"] == 3


def test_rota_sem_provedor_recusa_antes_de_gerar(geracao_falsa, monkeypatch):  # noqa: F811
    r = cliente.post(ROTA, json={"controles": {}}, headers=COM_TOKEN)
    assert r.status_code == 503 and r.json()["detail"] == ebc.SEM_GATE_QUALI
    assert geracao_falsa["gerar"] == 0


def test_rota_ocupada_recusa_o_segundo_clique(geracao_falsa, ia_falsa):  # noqa: F811
    assert ebc._rodando_portao.acquire(blocking=False)
    try:
        r = cliente.post(ROTA, json={"controles": {}}, headers=COM_TOKEN)
    finally:
        ebc._rodando_portao.release()
    assert r.status_code == 503 and r.json()["detail"] == ebc.OCUPADA_PORTAO
    assert geracao_falsa["gerar"] == 0


def test_rota_solta_a_trava_quando_a_geracao_quebra(geracao_falsa, ia_falsa,  # noqa: F811
                                                    monkeypatch):
    import core.b3_geracao_runner as runner

    def _quebra(*_a, **_k):
        raise RuntimeError("x")
    monkeypatch.setattr(runner, "preparar_universo", _quebra)
    r = cliente.post(ROTA, json={"controles": {}}, headers=COM_TOKEN)
    assert r.status_code == 200 and r.json()["lider"] is None
    assert not ebc._rodando_portao.locked()


# ── O veto do parecer sobrevive às trocas posteriores ───────────────────────

def _carteira_correlacionada():
    """AAAA3 e BBBB3 andam juntos; CCCC3 e DDDD3 são independentes.

    BBBB3 é o mais fraco do par, e CCCC3 vem antes de DDDD3 no ranking do
    segmento dele: sem veto, a troca por correlação traz CCCC3."""
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(7)
    n = 60
    base = rng.normal(0, 0.05, n)
    rets = pd.DataFrame({
        "AAAA3": base + rng.normal(0, 0.005, n),
        "BBBB3": base + rng.normal(0, 0.005, n),
        "CCCC3": rng.normal(0, 0.05, n),
        "DDDD3": rng.normal(0, 0.05, n),
    })
    precos = (1 + rets).cumprod() * 10
    precos.index = pd.date_range("2020-01-31", periods=n, freq="ME")

    def item(tk, seg, score):
        return {"tk": tk, "setor": "SETOR TESTE", "subsetor": "SUB TESTE",
                "segmento": seg, "score": score, "peso": 0.5, "motivos": []}

    itens = [item("AAAA3", "SEG X", 2.0), item("BBBB3", "SEG Y", 1.0)]
    aprovados = [
        {"setor": "SETOR TESTE", "subsetor": "SUB TESTE", "segmento": "SEG X",
         "score_proximo": {"AAAA3": 2.0}},
        {"setor": "SETOR TESTE", "subsetor": "SUB TESTE", "segmento": "SEG Y",
         "score_proximo": {"BBBB3": 1.0, "CCCC3": 0.9, "DDDD3": 0.8}},
    ]
    return itens, aprovados, precos


def _correlacao(vetados):
    from core import b3_lider_selecao as lider

    itens, aprovados, precos = _carteira_correlacionada()
    novos, trocas, _diag = lider.aplicar_correlacao(
        itens, aprovados, precos, {}, ativo=True, threshold=0.8, alpha=0.5,
        cap=1.0, barra_nf=None, vetados_quali=vetados)
    return [it["tk"] for it in novos], trocas


def test_correlacao_sem_veto_traz_o_primeiro_do_ranking():
    tks, trocas = _correlacao(None)
    assert "CCCC3" in tks and "BBBB3" not in tks
    assert [t["entra"] for t in trocas] == ["CCCC3"]


def test_correlacao_nunca_traz_de_volta_quem_a_ia_vetou():
    tks, trocas = _correlacao(frozenset({"CCCC3"}))
    assert "CCCC3" not in tks
    assert [t["entra"] for t in trocas] == ["DDDD3"]


def test_vetados_do_gate_le_o_log_do_portao():
    from core import b3_lider_selecao as lider

    log = lider.novo_quali_log()
    log["vetados"] += [{"tk": "cccc3", "segmento": "SEG Y", "motivo": "m"},
                       {"tk": "", "segmento": "SEG Y", "motivo": "m"}]
    assert lider.vetados_do_gate(log) == frozenset({"CCCC3"})
    assert lider.vetados_do_gate(None) == frozenset()


def test_troca_de_classe_nunca_traz_quem_a_ia_vetou(monkeypatch):
    import pandas as pd

    import core.b3_holdings_health as hh
    import core.b3_liquidity as liq
    from core import b3_lider_selecao as lider

    vistos = {}

    def piso_falso(itens, irmas, giro, *, policy, veto):
        vistos["BBBB4"] = veto("BBBB4")
        vistos["AAAA4"] = veto("AAAA4")
        return itens, [], []

    class Saude:
        def __init__(self, tk):
            self.ticker, self.nivel, self.resumo = tk, "ok", ""

    monkeypatch.setattr(liq, "aplicar_piso_de_liquidez", piso_falso)
    monkeypatch.setattr(hh, "check_holdings",
                        lambda _df, tks, selic: [Saude(t) for t in tks])
    itens = [{"tk": "AAAA3"}, {"tk": "BBBB3"}]
    irmas = {"AAAA3": ("AAAA3", "AAAA4"), "BBBB3": ("BBBB3", "BBBB4")}
    lider.aplicar_liquidez(
        itens, {"AAAA3": 1.0}, irmas, df_mult_todos=pd.DataFrame(),
        df_set=pd.DataFrame(), taxa_selic_aa=0.1, barra_nf=None,
        vetados_quali=frozenset({"BBBB4"}))
    assert vistos == {"BBBB4": "vetada pelo parecer da IA", "AAAA4": None}


def test_web_e_tela_antiga_passam_os_vetos_as_trocas():
    """Gêmeos: os dois caminhos que montam a líder levam os vetos adiante."""
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1]
    for arquivo in ("api/empresas_b3_criacao.py", "views/portfolio_b3.py"):
        corpo = (raiz / arquivo).read_text(encoding="utf-8")
        assert corpo.count("vetados_quali=") == 2, arquivo
        assert "vetados_do_gate(" in corpo, arquivo


def test_quem_entra_pela_correlacao_fica_como_nao_avaliado():
    log = lider.novo_quali_log()
    log["nao_avaliados"]["EEEE3"] = "parecer indisponível"
    trocas = [{"sai": "AAAA3", "entra": "DDDD3"},
              {"sai": "BBBB3", "entra": "EEEE3"},
              {"sai": "CCCC3", "entra": "AAAA4"}]
    itens = [{"tk": "DDDD3"}, {"tk": "EEEE3"}]
    assert lider.marcar_entradas_sem_parecer(log, trocas, itens) == ["DDDD3"]
    assert log["nao_avaliados"] == {
        "EEEE3": "parecer indisponível",
        "DDDD3": lider.MOTIVO_ENTROU_POR_CORRELACAO}
    assert lider.marcar_entradas_sem_parecer(None, trocas, itens) == []


def test_troca_por_correlacao_tira_o_sem_veto(cenario, ia_falsa, monkeypatch):  # noqa: F811
    """Codex no #993: o substituto da correlação nunca passou pela IA, então a
    seção não pode dizer que todas passaram."""
    def _selecionar(aprovados, **k):
        k["gate_quali"](["CCCC3"], [], {}, "Geração")
        return [_item("CCCC3", "Energia", "Geração", 1.0)]

    def _correlacao(itens, *_a, **_k):
        novo = dict(itens[0], tk="EEEE3", quali=None)
        return [novo], [{"sai": "CCCC3", "entra": "EEEE3", "rho": 0.9,
                         "segmento": "Geração"}], {"aplicado": True}

    monkeypatch.setattr(lider, "selecionar_por_segmento", _selecionar)
    monkeypatch.setattr(lider, "aplicar_correlacao", _correlacao)
    _p, secao, out = _rodar(cenario, portao=True)
    q = secao["quali"]
    assert q["sem_veto"] is None
    assert q["nao_avaliados"] == ["EEEE3"] and "EEEE3" in q["aviso_nao_avaliados"]
    assert any("EEEE3" in d and lider.MOTIVO_ENTROU_POR_CORRELACAO in d
               for d in out["detalhes"])


def test_web_e_tela_antiga_marcam_quem_entra_sem_parecer():
    """Gêmeos: os dois caminhos marcam o substituto da correlação."""
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1]
    for arquivo in ("api/empresas_b3_criacao.py", "views/portfolio_b3.py"):
        corpo = (raiz / arquivo).read_text(encoding="utf-8")
        assert corpo.count("marcar_entradas_sem_parecer(") == 1, arquivo


def test_ranking_sem_vetados_tira_so_os_vetados():
    ranked = [("AAAA3", 3.0), ("bbbb3", 2.0), ("CCCC3", 1.0)]
    assert lider.ranking_sem_vetados(ranked, frozenset()) == ranked
    assert lider.ranking_sem_vetados(ranked, frozenset({"BBBB3"})) == [
        ("AAAA3", 3.0), ("CCCC3", 1.0)]


def test_troca_da_ia_nunca_traz_quem_a_inteligencia_barrou(monkeypatch):
    """Codex no #993: a Inteligência troca AAAA3 por BBBB3; se a IA vetar
    BBBB3, o ranking da troca da IA já não tem AAAA3."""
    import pandas as pd

    def _intel(selecionados, ranked, guarda, pesos, seg, log, **_k):
        log["vetados"].append({"tk": "AAAA3", "segmento": seg,
                               "limite": "Não aportar", "motivo": "teste"})
        log["substituicoes"].append({"entra": "BBBB3", "sai": "AAAA3",
                                     "segmento": seg})
        return ["BBBB3"]

    vistos: list = []

    def _gate(sel, rk, pp, lbl):
        vistos.append((list(sel), [t for t, _ in rk]))
        return []

    monkeypatch.setattr(lider, "aplicar_portao_inteligencia", _intel)
    aprovados = [{"score_proximo": {"AAAA3": 3.0, "BBBB3": 2.0, "CCCC3": 1.0},
                  "pesos_prox": {"AAAA3": 1.0}, "setor": "Energia",
                  "segmento": "Geração"}]
    itens = lider.selecionar_por_segmento(
        aprovados, entry_guard={}, df_mult_todos=pd.DataFrame(),
        df_set=pd.DataFrame(), taxa_selic_aa=0.1, ano_atual=2026,
        max_anos_lid=3, piso_ativo=False, piores_nf=None,
        avaliador_intel=lambda tk, setor: None, logs=lider.LogsLider(),
        gate_quali=_gate)
    assert itens == []
    assert vistos == [(["BBBB3"], ["BBBB3", "CCCC3"])]
