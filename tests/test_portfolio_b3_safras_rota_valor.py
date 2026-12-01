"""A tabela e os gráficos das safras medem a rota de valor (carteira padrão).

Até 28/11/2026 o "Desempenho safra a safra" da rota de valor mostrava só a
líder de cada segmento e a nota + fatores: a carteira padrão não aparecia na
própria tabela nem nas barras. Estes testes travam a linha da rota, a guarda
que a tira quando os pesos iguais dela não batem com os da tabela e a ligação
da tela padrão com a tabela da rota.

Os dados são sintéticos (AGENTS.md: testes usam dados sintéticos), no mesmo
formato das medições gravadas em `data/`: `oos_carteira_b3.json`,
`oos_nota_fatores_b3.json` e `oos_comparacao_estrategias_b3.json`.
"""
from __future__ import annotations

import ast
import copy
from pathlib import Path

import pytest

import views.portfolio_b3_safras as saf

RAIZ = Path(__file__).resolve().parents[1]
PERFIL = saf._PERFIL_MEDIDO

# safra: (líder, pesos iguais, selic, ibovespa, nota + fatores, rota, fator de custo, ações)
_SAFRAS = {
    2019: (0.12, 0.08, 0.06, 0.10, 0.09, 0.15, 0.99, 8),
    2020: (-0.05, -0.10, 0.03, -0.12, -0.08, 0.02, 0.98, 10),
    2021: (0.20, 0.25, 0.05, 0.18, 0.27, 0.22, 0.99, 12),
    2022: (0.07, 0.04, 0.12, 0.05, 0.05, 0.10, 0.985, 9),
}


def _sinteticas():
    carteira = {"perfis": {PERFIL: {"variantes": {"sem_portao": {
        "safras": [{"safra": a, "liquido": lid, "ew": ew, "selic": sel, "ibov": ibov,
                    "bruto": lid + 0.01, "n_ativos": 5, "maiores": "AAAA3, BBBB4"}
                   for a, (lid, ew, sel, ibov, *_r) in _SAFRAS.items()],
        "safras_em_caixa": [],
    }}}}}
    notafat = {"perfil": PERFIL, "nota_fatores": {"safras": [
        {"safra": a, "liquido": nf, "equal_weight": ew}
        for a, (_l, ew, _s, _i, nf, *_r) in _SAFRAS.items()]}}
    difs = [rota - ew for (_l, ew, _s, _i, _n, rota, _f, _q) in _SAFRAS.values()]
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
            {"safra": a, "retorno": ew} for a, (_l, ew, *_r) in _SAFRAS.items()]}},
    }
    return carteira, notafat, comparacao


def _anos_rota(comparacao):
    return comparacao["estrategias"]["rota_valor"]["renda"]["anos"]


def test_comparacao_poe_a_rota_nas_series():
    carteira, notafat, comparacao = _sinteticas()
    m = saf.series_medidas(carteira, notafat, comparacao)
    assert saf.series_tem_rota(m)
    esperado = {a: v[5] for a, v in _SAFRAS.items()}
    assert m["series"]["rota_valor"] == pytest.approx(esperado)
    assert not any("rota de valor" in a for a in m["avisos"])


def test_sem_comparacao_a_tela_fica_como_era():
    carteira, notafat, _ = _sinteticas()
    m = saf.series_medidas(carteira, notafat)
    assert not saf.series_tem_rota(m)
    assert saf.tabela_medida(m, saf.ESTRATEGIA_ROTA_VALOR).empty
    assert "rota_valor" not in saf.vitorias_sobre_pesos_iguais(m)


def test_pesos_iguais_diferentes_tiram_a_rota_com_aviso():
    carteira, notafat, comparacao = _sinteticas()
    outra = copy.deepcopy(comparacao)
    for a in outra["pesos_iguais"]["renda"]["anos"]:
        a["retorno"] += 0.05
    m = saf.series_medidas(carteira, notafat, outra)
    assert not saf.series_tem_rota(m)
    assert any("pesos iguais diferentes" in a for a in m["avisos"])
    assert saf.tabela_medida(m, saf.ESTRATEGIA_ROTA_VALOR).empty
    assert not saf.tabela_medida(m).empty


def test_perfil_diferente_tira_a_rota_com_aviso():
    carteira, notafat, comparacao = _sinteticas()
    outra = copy.deepcopy(comparacao)
    outra["perfil"] = "outro_perfil"
    m = saf.series_medidas(carteira, notafat, outra)
    assert not saf.series_tem_rota(m)
    assert any("perfil outro_perfil" in a for a in m["avisos"])


def test_tabela_da_rota_tem_as_colunas_e_os_valores():
    carteira, notafat, comparacao = _sinteticas()
    m = saf.series_medidas(carteira, notafat, comparacao)
    t = saf.tabela_medida(m, saf.ESTRATEGIA_ROTA_VALOR)
    assert list(t.columns) == saf._COLUNAS_ROTA
    por_safra = t.set_index("Safra")
    for a, (lid, ew, sel, _i, nf, rota, fator, q) in _SAFRAS.items():
        linha = por_safra.loc[a]
        assert linha["Rota líquida (%)"] == pytest.approx(rota * 100)
        assert linha["Rota bruta (%)"] == pytest.approx(((1 + rota) / fator - 1) * 100)
        assert linha["Rota − pesos iguais (pp)"] == pytest.approx((rota - ew) * 100)
        assert linha["Rota − Selic (pp)"] == pytest.approx((rota - sel) * 100)
        assert linha["Líder (%)"] == pytest.approx(lid * 100)
        assert linha["Nota + fatores (%)"] == pytest.approx(nf * 100)
        assert linha["Ações"] == q


def test_media_da_tabela_e_a_da_comparacao():
    """A média da rota menos pesos iguais na tabela é a
    vs_equal_weight.media da comparação: a mesma conta, nenhum caminho
    próprio."""
    carteira, notafat, comparacao = _sinteticas()
    media = comparacao["estrategias"]["rota_valor"]["vs_equal_weight"]["media"]
    m = saf.series_medidas(carteira, notafat, comparacao)
    t = saf.tabela_medida(m, saf.ESTRATEGIA_ROTA_VALOR)
    assert t["Rota − pesos iguais (pp)"].mean() == pytest.approx(media * 100, abs=1e-9)


def test_barras_e_acumulado_tem_a_rota_de_valor():
    carteira, notafat, comparacao = _sinteticas()
    m = saf.series_medidas(carteira, notafat, comparacao)
    nomes = [tr.name for tr in saf._grafico_barras_medidas(m).data]
    assert nomes[0] == "Rota de valor"
    assert {"Líder de cada segmento", "Nota + fatores", "Pesos iguais"} <= set(nomes)
    acum = saf.acumulado_das_safras(m["series"])
    assert "rota_valor" in acum["series"]


def test_legenda_das_barras_conta_a_rota():
    carteira, notafat, comparacao = _sinteticas()
    m = saf.series_medidas(carteira, notafat, comparacao)
    vit = saf.vitorias_sobre_pesos_iguais(m)
    # Nas safras sintéticas a rota bate os pesos iguais em 3 de 4 (2021 perde).
    assert vit["rota_valor"] == (3, 4)
    txt = saf.legenda_barras_medidas(m)
    assert "Rendeu mais que os pesos iguais: A rota de valor em 3 de 4" in txt
    assert "comparação de estratégias gravada" in txt


def test_tela_padrao_pede_a_tabela_da_rota():
    arvore = ast.parse((RAIZ / "views/portfolio_b3.py").read_text(encoding="utf-8"))
    rota = next(no for no in ast.walk(arvore)
                if isinstance(no, ast.FunctionDef) and no.name == "_rota_rota_valor")
    chamadas = [no for no in ast.walk(rota) if isinstance(no, ast.Call)
                and isinstance(no.func, ast.Name) and no.func.id == "render_safras"]
    assert chamadas
    assert any(k.arg == "estrategia" and isinstance(k.value, ast.Constant)
               and k.value.value == "rota_valor" for k in chamadas[0].keywords)
    # As outras rotas seguem na tabela da líder.
    outras = [no for no in ast.walk(arvore) if isinstance(no, ast.Call)
              and isinstance(no.func, ast.Name) and no.func.id == "render_safras"
              and no not in chamadas]
    assert outras
    assert all(not any(k.arg == "estrategia" for k in c.keywords) for c in outras)


def test_legenda_da_rota_diz_que_o_bloco3_mede_a_lider():
    txt = saf.legenda_colunas_medida(True, estrategia=saf.ESTRATEGIA_ROTA_VALOR)
    assert "líder" in txt.lower()
