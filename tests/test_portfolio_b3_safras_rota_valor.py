"""A tabela e os gráficos das safras medem a rota de valor (carteira da aba).

Desde 30/12/2026 a aba tem uma carteira só: a rota de valor com até 20
empresas. Estes testes travam a linha dela e a dos pesos iguais (da mesma
medição gravada), a guarda de perfil e a ligação da tela com a seção.

Os dados são sintéticos (AGENTS.md: testes usam dados sintéticos), no mesmo
formato das medições gravadas em `data/`: `oos_carteira_b3.json` (Selic e
Ibovespa) e `oos_rota_valor_20_b3.json` (rota de valor e pesos iguais).
"""
from __future__ import annotations

import ast
import copy
from pathlib import Path

import pytest

import core.b3_safras_tela as tela
import views.portfolio_b3_safras as saf

RAIZ = Path(__file__).resolve().parents[1]
PERFIL = tela._PERFIL_MEDIDO

# safra: (pesos iguais, selic, ibovespa, rota, fator de custo, ações)
_SAFRAS = {
    2019: (0.08, 0.06, 0.10, 0.15, 0.99, 8),
    2020: (-0.10, 0.03, -0.12, 0.02, 0.98, 10),
    2021: (0.25, 0.05, 0.18, 0.22, 0.99, 12),
    2022: (0.04, 0.12, 0.05, 0.10, 0.985, 9),
}


def _sinteticas():
    carteira = {"perfis": {PERFIL: {"variantes": {"sem_portao": {
        # O `ew` deste arquivo é de outro universo e não pode entrar.
        "safras": [{"safra": a, "liquido": 0.5, "ew": 0.9, "selic": sel, "ibov": ibov}
                   for a, (_ew, sel, ibov, *_r) in _SAFRAS.items()],
    }}}}}
    difs = [rota - ew for (ew, _s, _i, rota, _f, _q) in _SAFRAS.values()]
    comparacao = {
        "perfil": PERFIL,
        "versao_regua": "teste",
        "medido_em": "2026-11-01T00:00:00",
        "estrategias": {"rota_valor": {
            "renda": {"anos": [{"safra": a, "retorno": rota, "fator_custo": fator}
                               for a, (*_x, rota, fator, _q) in _SAFRAS.items()]},
            "nomes_por_safra": {str(a): q for a, (*_x, q) in _SAFRAS.items()},
            "vs_equal_weight": {"media": sum(difs) / len(difs)},
        }},
        "pesos_iguais": {"renda": {"anos": [
            {"safra": a, "retorno": ew} for a, (ew, *_r) in _SAFRAS.items()]}},
    }
    return carteira, comparacao


def test_comparacao_poe_a_rota_e_os_pesos_iguais_dela_nas_series():
    carteira, comparacao = _sinteticas()
    m = tela.series_medidas(carteira, comparacao)
    assert tela.series_tem_rota(m)
    assert m["series"]["rota_valor"] == pytest.approx(
        {a: v[3] for a, v in _SAFRAS.items()})
    # Os pesos iguais saem da mesma medição da rota, não do outro arquivo.
    assert m["series"]["equal_weight"] == pytest.approx(
        {a: v[0] for a, v in _SAFRAS.items()})
    assert not any("rota de valor" in a for a in m["avisos"])


def test_sem_comparacao_nao_ha_tabela_nem_outra_carteira_no_lugar():
    carteira, _ = _sinteticas()
    m = tela.series_medidas(carteira)
    assert not tela.series_tem_rota(m)
    assert tela.tabela_medida(m).empty
    assert tela.vitorias_sobre_pesos_iguais(m) is None
    assert set(m["series"]) == {"selic", "ibovespa"}


def test_perfil_diferente_tira_a_rota_com_aviso():
    carteira, comparacao = _sinteticas()
    outra = copy.deepcopy(comparacao)
    outra["perfil"] = "outro_perfil"
    m = tela.series_medidas(carteira, outra)
    assert not tela.series_tem_rota(m)
    assert any("perfil outro_perfil" in a for a in m["avisos"])
    assert tela.tabela_medida(m).empty


def test_tabela_da_rota_tem_as_colunas_e_os_valores():
    carteira, comparacao = _sinteticas()
    t = tela.tabela_medida(tela.series_medidas(carteira, comparacao))
    assert list(t.columns) == tela._COLUNAS_ROTA
    por_safra = t.set_index("Safra")
    for a, (ew, sel, ibov, rota, fator, q) in _SAFRAS.items():
        linha = por_safra.loc[a]
        assert linha["Rota líquida (%)"] == pytest.approx(rota * 100)
        assert linha["Rota bruta (%)"] == pytest.approx(((1 + rota) / fator - 1) * 100)
        assert linha["Rota − pesos iguais (pp)"] == pytest.approx((rota - ew) * 100)
        assert linha["Rota − Selic (pp)"] == pytest.approx((rota - sel) * 100)
        assert linha["Ibovespa (%)"] == pytest.approx(ibov * 100)
        assert linha["Ações"] == q


def test_media_da_tabela_e_a_da_comparacao():
    """A média da rota menos pesos iguais na tabela é a
    vs_equal_weight.media da comparação: a mesma conta, nenhum caminho
    próprio."""
    carteira, comparacao = _sinteticas()
    media = comparacao["estrategias"]["rota_valor"]["vs_equal_weight"]["media"]
    t = tela.tabela_medida(tela.series_medidas(carteira, comparacao))
    assert t["Rota − pesos iguais (pp)"].mean() == pytest.approx(media * 100, abs=1e-9)


def test_barras_e_acumulado_tem_a_rota_de_valor():
    carteira, comparacao = _sinteticas()
    m = tela.series_medidas(carteira, comparacao)
    nomes = [tr.name for tr in saf._grafico_barras_medidas(m).data]
    assert nomes == ["Rota de valor", "Pesos iguais", "Selic", "Ibovespa"]
    assert "rota_valor" in tela.acumulado_medido(m)["series"]


def test_legenda_das_barras_conta_a_rota():
    carteira, comparacao = _sinteticas()
    m = tela.series_medidas(carteira, comparacao)
    # Nas safras sintéticas a rota bate os pesos iguais em 3 de 4 (2021 perde).
    assert tela.vitorias_sobre_pesos_iguais(m) == (3, 4)
    assert ("A rota de valor rendeu mais que os pesos iguais em 3 de 4 safras"
            in tela.legenda_barras_medidas(m))


def test_tela_da_rota_desenha_as_safras():
    arvore = ast.parse((RAIZ / "views/portfolio_b3.py").read_text(encoding="utf-8"))
    rota = next(no for no in ast.walk(arvore)
                if isinstance(no, ast.FunctionDef) and no.name == "_rota_rota_valor")
    chamadas = [no for no in ast.walk(rota) if isinstance(no, ast.Call)
                and isinstance(no.func, ast.Name) and no.func.id == "render_safras"]
    assert len(chamadas) == 1


# ── Regras da seção que valem para qualquer carteira medida ──

def _medidas_com_selic_pela_meta():
    carteira, comparacao = _sinteticas()
    linhas = carteira["perfis"][PERFIL]["variantes"]["sem_portao"]["safras"]
    linhas[-1]["selic_meses_pela_meta"] = ["2023-03", "2023-02"]
    return tela.series_medidas(carteira, comparacao)


def test_selic_pela_meta_e_nomeada_so_nas_safras_mostradas():
    m = _medidas_com_selic_pela_meta()
    assert m["selic_pela_meta"] == {2022: ["2023-02", "2023-03"]}
    assert tela.series_medidas(None, None)["selic_pela_meta"] == {}
    frase = tela.frase_selic_pela_meta(m, [2021, 2022])
    assert "meta do ano" in frase and "safra 2022, 2023-02 e 2023-03" in frase
    assert tela.frase_selic_pela_meta(m, [2021]) == ""
    assert frase in tela.legenda_barras_medidas(m)


def test_acumulado_termina_no_cartao_e_nomeia_a_selic_pela_meta():
    m = _medidas_com_selic_pela_meta()
    acum = tela.acumulado_medido(m)
    pontos = tela.dados_da_curva_acumulada(acum)
    rota = pontos[pontos["Série"] == "Rota de valor"]
    assert list(rota["Data"])[:2] == ["abr/2019", "mar/2020"]
    assert rota["Valor de R$ 1"].iloc[-1] == pytest.approx(
        1.15 * 1.02 * 1.22 * 1.10)
    assert rota["Valor de R$ 1"].iloc[-1] == pytest.approx(
        acum["series"]["rota_valor"]["valor_final"])
    assert "safra 2022, 2023-02 e 2023-03" in tela.legenda_medidas(acum, m)
    selic = [c for c in tela.cartoes_acumulado(acum, m) if "meta do ano" in c["ajuda"]]
    assert selic and "safra 2022, 2023-02 e 2023-03" in selic[0]["ajuda"]


def test_vitorias_contam_so_safras_comuns_e_vazio_nao_inventa_nada():
    m = {"series": {"rota_valor": {2019: -0.073, 2020: 0.2, 2021: 0.01, 2022: None},
                    "equal_weight": {2019: -0.074, 2020: 0.1, 2021: 0.02, 2022: 0.0}}}
    assert tela.vitorias_sobre_pesos_iguais(m) == (2, 3)
    assert tela.vitorias_sobre_pesos_iguais({"series": {}}) is None
    assert tela.dados_das_barras_medidas({"series": {}}).empty
    pontos = tela.dados_da_curva_acumulada(tela.acumulado_medido({"series": {}}))
    assert pontos.empty and list(pontos.columns) == ["Data", "Série", "Valor de R$ 1"]


def test_legenda_da_tabela_nomeia_caixa_vigente_e_premissas():
    carteira, comparacao = _sinteticas()
    comparacao["estrategias"]["rota_valor"]["nomes_por_safra"]["2021"] = 0
    m = tela.series_medidas(carteira, comparacao)
    m["em_caixa_rota"] = [2021]
    txt = tela.legenda_tabela_medida(m, tela.resumo_medido(tela.tabela_medida(m)))
    assert txt.startswith("4 safra(s), de 2019 a 2022.")
    assert "escolhidas em abril daquele ano" in txt
    assert "Em 2021, a rota de valor não achou oportunidade" in txt
    assert "safra vigente ainda não fechou" in txt
    premissas = tela.premissas_medidas(m)
    assert "sem IR" in premissas and "teste" in premissas


def test_medicoes_gravadas_dao_barras_e_acumulado_da_rota():
    m = tela._carregar_medidas()
    barras = tela.dados_das_barras_medidas(m)
    por_serie = barras.groupby("Série")["Safra"].apply(set)
    for serie in ("Rota de valor", "Pesos iguais", "Selic", "Ibovespa"):
        assert por_serie[serie] >= set(range(2017, 2026))
    acum = tela.acumulado_medido(m)
    assert acum["n"] >= 9 and "rota_valor" in acum["series"]
    assert m["selic_pela_meta"].get(2025) == ["2026-02", "2026-03"]
