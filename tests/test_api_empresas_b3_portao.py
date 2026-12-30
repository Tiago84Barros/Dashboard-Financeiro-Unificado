"""Vetos do parecer qualitativo em ``core.b3_lider_selecao``.

A Criação B3 não mostra mais a estratégia de líder; o core continua, e estas
regras continuam valendo para ele. Dados sintéticos, sem IA.
"""
from __future__ import annotations

import core.b3_lider_selecao as lider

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
