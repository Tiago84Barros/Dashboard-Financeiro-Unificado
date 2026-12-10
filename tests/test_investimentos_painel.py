"""Regras da aba Dashboard de Investimentos (core/investimentos_painel). Dados sintéticos."""
from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import investimentos_painel as p
from core.dashboard_geral_calc import split_br_ext


def _antigo_n_efetivo(posicoes):
    if not posicoes:
        return 0.0
    hhi = sum((x["pct_carteira"] / 100) ** 2 for x in posicoes)
    return round(1 / hhi, 1) if hhi > 0 else 0.0


def _antigo_ext(pos):
    pais = str(pos.get("pais") or pos.get("country") or "BR").upper()
    moeda = str(pos.get("moeda") or "BRL").upper()
    return pais not in ("", "BR") or moeda != "BRL"


def _antigo_split(posicoes):
    br = sum(x["valor_mercado"] for x in posicoes if not _antigo_ext(x))
    ext = sum(x["valor_mercado"] for x in posicoes if _antigo_ext(x))
    return round(br, 2), round(ext, 2)


def _cart(posicoes, **kw):
    base = {"posicoes": posicoes, "total_mercado": 1000.0, "total_investido": 800.0,
            "rentabilidade_total_pct": 25.0, "num_ativos": len(posicoes),
            "por_classe": [], "cotacoes_disponiveis": True}
    base.update(kw)
    return base


def test_n_efetivo_e_split_iguais_aos_da_view_antiga():
    carteiras = [
        [{"pct_carteira": 60, "valor_mercado": 600}, {"pct_carteira": 40, "valor_mercado": 400}],
        [{"pct_carteira": 50, "valor_mercado": 500},
         {"pct_carteira": 50, "valor_mercado": 500, "pais": "US"}],
        [{"pct_carteira": 70, "valor_mercado": 700},
         {"pct_carteira": 30, "valor_mercado": 300, "moeda": "USD"}],
    ]
    for pos in carteiras:
        k = p.kpis_dashboard(_cart(pos), {"total_12m": 0.0}, True)
        assert k["n_efetivo"] == _antigo_n_efetivo(pos)
        assert split_br_ext(pos) == _antigo_split(pos)
        assert (k["br"], k["ext"]) == _antigo_split(pos)


def test_kpis_dashboard_contas():
    pos = [{"pct_carteira": 60, "valor_mercado": 600},
           {"pct_carteira": 40, "valor_mercado": 400, "pais": "US"}]
    k = p.kpis_dashboard(_cart(pos), {"total_12m": 50.0}, True)
    assert k["resultado"] == 200.0 and k["dy"] == 5.0
    assert abs(k["pct_br"] + k["pct_ext"] - 100) < 0.01
    z = p.kpis_dashboard(_cart(pos, total_mercado=0.0), {"total_12m": 50.0}, True)
    assert z["pct_br"] == 0 and z["dy"] == 0
    a = p.kpis_dashboard(_cart(pos), {"total_ano": 80.0}, True)
    assert a["renda_12m"] == 80.0


def test_kpis_sem_proventos_viram_none():
    k = p.kpis_dashboard(_cart([]), {}, False)
    assert k["renda_12m"] is None and k["dy"] is None


def test_detalhe_e_tom_do_resultado():
    k = p.kpis_dashboard(_cart([], rentabilidade_total_pct=12.345), {}, False)
    assert p.detalhe_resultado(k) == "Mercado/custo: +12.35% · sem proventos"
    assert p.tom_resultado(k) == "positivo"
    k = p.kpis_dashboard(_cart([], rentabilidade_total_pct=-3, total_mercado=700.0), {}, False)
    assert p.detalhe_resultado(k) == "Mercado/custo: -3.00% · sem proventos"
    assert p.tom_resultado(k) == "negativo"
    k = p.kpis_dashboard(_cart([], rentabilidade_total_disponivel=False), {}, False)
    assert p.detalhe_resultado(k) == "Estimado; retorno em BRL indisponível"
    assert p.tom_resultado(k) == "neutro"


def test_estado_limites_de_n_efetivo():
    it, _ = p.estado_carteira(_cart([]), 10, 0)
    assert (it[0]["tipo"], it[0]["texto"]) == (
        "positivo", "Boa diversificação — N efetivo = 10 ativos equivalentes.")
    it, _ = p.estado_carteira(_cart([]), 5, 0)
    assert it[0]["tipo"] == "info" and it[0]["texto"].startswith("Diversificação moderada")
    it, _ = p.estado_carteira(_cart([]), 4.9, 0)
    assert it[0]["titulo"] == "ATENÇÃO"
    assert it[0]["texto"] == "Baixa diversificação — N efetivo = 4.9. Considere ampliar para ≥ 10."


def test_estado_classe_40_e_fii():
    it, _ = p.estado_carteira(_cart([], por_classe=[{"nome": "Ações", "pct_carteira": 40.0}]), 10, 0)
    assert it[1]["texto"] == "Maior classe: Ações com 40.0% — dentro do limite de 40%."
    it, _ = p.estado_carteira(_cart([], por_classe=[{"nome": "Ações", "pct_carteira": 40.1}]), 10, 0)
    assert it[1]["texto"] == "Concentração alta: Ações com 40.1% (limite recomendado: 40%)."
    it, _ = p.estado_carteira(_cart([], por_classe=[{"nome": "Fundos fii", "pct_carteira": 12.5}]), 10, 0)
    assert "FIIs com 12.50% de peso — participação no portfólio." in [i["texto"] for i in it]


def test_estado_aviso_retorno_brl():
    c = _cart([], rentabilidade_total_disponivel=False, posicoes_sem_cambio_historico=["AAA", "BBB"])
    it, aviso = p.estado_carteira(c, 10, 0)
    assert len(it) == 1
    assert aviso == ("Retorno consolidado em BRL indisponível: falta o câmbio histórico "
                     "de aquisição de AAA, BBB.")
    c["posicoes_sem_cambio_historico"] = []
    assert p.estado_carteira(c, 10, 0)[1].endswith("de aquisição de ao menos uma posição internacional.")
    assert p.estado_carteira(_cart([]), 10, 0)[1] is None


def test_estado_rentab_zero_positiva_negativa():
    assert p.estado_carteira(_cart([], rentabilidade_total_pct=2.5), 10, 0)[0][-1]["texto"] == \
        "Portfólio com resultado positivo de +2.50% sobre o custo."
    assert p.estado_carteira(_cart([], rentabilidade_total_pct=-2.5), 10, 0)[0][-1]["texto"] == \
        "Portfólio em queda de -2.50% sobre o custo histórico."
    assert p.estado_carteira(_cart([], rentabilidade_total_pct=0), 10, 0)[0][-1]["texto"] == \
        "Rentabilidade em 0% — importe cotações em Configurações > Atualização de Dados."


def test_acoes_regras():
    r = p.acoes_sugeridas(_cart([]), 12, 5)
    assert len(r) == 1 and r[0]["tom"] == "positivo" and r[0]["titulo"] == "Portfólio bem estruturado"
    r = p.acoes_sugeridas(_cart([{"pct_carteira": 100}], cotacoes_disponiveis=False), 3, 1)
    assert [i["tag"] for i in r] == ["📋", "⚡", "📊", "💵"]
    assert [i["tom"] for i in r] == ["info", "alerta", "alerta", "neutro"]
    assert "💵" not in [i["tag"] for i in p.acoes_sugeridas(_cart([]), 3, 3)]
    assert "💵" not in [i["tag"] for i in p.acoes_sugeridas(_cart([]), 3, None)]


def test_radar_notas_e_fii_maiusculo():
    c = _cart([{"pct_carteira": 20}], por_classe=[{"nome": "Ações", "pct_carteira": 100}])
    r = {i["rotulo"]: i["nota"] for i in p.radar_risco(c, 40, 15)}
    assert r["Concentração Ativo Individual"] == 5.0
    assert r["Concentração Setorial"] == 10
    assert r["Exposição Cambial"] == 5.0
    assert r["Diversificação"] == 10
    c = _cart([], por_classe=[{"nome": "FII Papel", "pct_carteira": 15}])
    assert p.radar_risco(c, 0, 0)[3]["nota"] == 5.0
    c = _cart([], por_classe=[{"nome": "fundos fii", "pct_carteira": 15}])
    assert p.radar_risco(c, 0, 0)[3]["nota"] == 0


def test_evolucao_por_fluxo_igual_a_conta_da_view():
    cf = [{"label": "jan/26", "saldo": 100}, {"label": "fev/26", "saldo": 50},
          {"label": "mar/26", "saldo": 30}]
    assert p.evolucao_por_fluxo(cf, 1000) == [
        {"rotulo": "jan/26", "valor": 920}, {"rotulo": "fev/26", "valor": 970},
        {"rotulo": "mar/26", "valor": 1000}]


def test_serie_snapshots_proventos():
    r = p.serie_snapshots([
        {"label": "jan", "valor_mercado": 100, "valor_investido": 90, "valor_com_dividendos": 105},
        {"label": "fev", "valor_mercado": 110}])
    assert r[0]["proventos"] == 5 and r[1]["proventos"] is None and r[1]["investido"] is None


def test_nota_evolucao_tres_tipos():
    snap = [{"label": "jan"}]
    assert p.nota_evolucao({"snapshots": snap, "procedencia": "negociacoes"}, True) == (
        "snapshots", "Evolução remontada mês a mês pelos extratos de Negociação "
                     "e Movimentação, a preço de fechamento da B3.")
    assert p.nota_evolucao({"snapshots": snap}, False) == (
        "snapshots", "Evolução baseada nos snapshots de posição importados (XP).")
    assert p.nota_evolucao({"snapshots": []}, True) == (
        "fluxo", "Evolução estimada com base no fluxo de caixa mensal acumulado.")
    assert p.nota_evolucao(None, True)[0] == "fluxo"
    assert p.nota_evolucao(None, False) == ("vazio", "Sem dados de fluxo de caixa.")


def test_rotulo_cotacao_viva_com_agora():
    agora = datetime(2026, 3, 10, 13, 10, tzinfo=timezone.utc)
    assert p.rotulo_cotacao_viva(None, agora) == "Fechamento gravado"
    assert p.rotulo_cotacao_viva({"n_ao_vivo": 0, "atualizado_em": agora}, agora) == "Fechamento gravado"
    velho = agora - timedelta(hours=2)
    assert p.rotulo_cotacao_viva({"n_ao_vivo": 2, "atualizado_em": velho}, agora) == "Fechamento de 10/03"
    recente = agora - timedelta(minutes=10)
    assert p.rotulo_cotacao_viva({"n_ao_vivo": 2, "atualizado_em": recente}, agora) == \
        "Ao vivo às 10:00 (atraso ~15 min)"


def test_selo_cotacoes():
    c = {"n_cotacoes_live": 2, "n_cotacoes_curva": 1, "num_ativos": 3}
    assert p.selo_cotacoes(c) == ("Cotações atuais 3/3", True)
    c = {"n_cotacoes_live": 2, "n_cotacoes_stale": 1, "num_ativos": 3}
    assert p.selo_cotacoes(c) == ("Atuais 2 · antigas 1", False)
    assert p.selo_cotacoes({}) == ("Cotações atuais 0/0", False)


def test_rotulo_aba_inteligencia():
    assert p.rotulo_aba_inteligencia(True) == "🧠  Inteligência dos Ativos"
    assert p.rotulo_aba_inteligencia(False, " ") == "🔒 Inteligência dos Ativos"


def test_core_nao_importa_streamlit():
    arvore = ast.parse(Path(p.__file__).read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(arvore):
        if isinstance(n, ast.Import):
            mods |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module.split(".")[0])
    assert not mods & {"streamlit", "plotly"}
