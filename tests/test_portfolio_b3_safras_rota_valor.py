"""A tabela e os gráficos das safras medem a rota de valor (carteira padrão).

Até 28/11/2026 o "Desempenho safra a safra" da rota de valor mostrava só a
líder de cada segmento e a nota + fatores: a carteira padrão não aparecia na
própria tabela nem nas barras. Estes testes travam a linha da rota, a guarda
que a tira quando os pesos iguais dela não batem com os da tabela e a ligação
da tela padrão com a tabela da rota. Usam as medições gravadas em `data/` e
só mexem na comparação quando o caso pede.
"""
from __future__ import annotations

import ast
import copy
from pathlib import Path

import pytest

import views.portfolio_b3_safras as saf

RAIZ = Path(__file__).resolve().parents[1]


def _gravadas():
    import core.b3_oos_carteira as oos
    from views.portfolio_b3_nota_fatores import CAMINHO_MEDICAO as CAMINHO_NF
    from views.portfolio_b3_rota_valor import CAMINHO_MEDICAO as CAMINHO_ROTA
    carteira = oos.carregar(oos.CAMINHO_MEDICAO)
    notafat = oos.carregar(CAMINHO_NF)
    comparacao = oos.carregar(CAMINHO_ROTA)
    if not (carteira and notafat and comparacao):
        pytest.skip("medições gravadas ausentes")
    return carteira, notafat, comparacao


def _anos_rota(comparacao):
    return comparacao["estrategias"]["rota_valor"]["renda"]["anos"]


def test_comparacao_poe_a_rota_nas_series():
    carteira, notafat, comparacao = _gravadas()
    m = saf.series_medidas(carteira, notafat, comparacao)
    assert saf.series_tem_rota(m)
    esperado = {int(a["safra"]): a["retorno"] for a in _anos_rota(comparacao)
                if a.get("retorno") is not None}
    assert m["series"]["rota_valor"] == pytest.approx(esperado)
    assert not any("rota de valor" in a for a in m["avisos"])


def test_sem_comparacao_a_tela_fica_como_era():
    carteira, notafat, _ = _gravadas()
    m = saf.series_medidas(carteira, notafat)
    assert not saf.series_tem_rota(m)
    assert saf.tabela_medida(m, saf.ESTRATEGIA_ROTA_VALOR).empty
    assert "rota_valor" not in saf.vitorias_sobre_pesos_iguais(m)


def test_pesos_iguais_diferentes_tiram_a_rota_com_aviso():
    carteira, notafat, comparacao = _gravadas()
    outra = copy.deepcopy(comparacao)
    for a in outra["pesos_iguais"]["renda"]["anos"]:
        if a.get("retorno") is not None:
            a["retorno"] += 0.05
    m = saf.series_medidas(carteira, notafat, outra)
    assert not saf.series_tem_rota(m)
    assert any("pesos iguais diferentes" in a for a in m["avisos"])
    assert saf.tabela_medida(m, saf.ESTRATEGIA_ROTA_VALOR).empty
    assert not saf.tabela_medida(m).empty


def test_perfil_diferente_tira_a_rota_com_aviso():
    carteira, notafat, comparacao = _gravadas()
    outra = copy.deepcopy(comparacao)
    outra["perfil"] = "outro_perfil"
    m = saf.series_medidas(carteira, notafat, outra)
    assert not saf.series_tem_rota(m)
    assert any("perfil outro_perfil" in a for a in m["avisos"])


def test_tabela_da_rota_tem_as_colunas_e_os_valores():
    carteira, notafat, comparacao = _gravadas()
    m = saf.series_medidas(carteira, notafat, comparacao)
    t = saf.tabela_medida(m, saf.ESTRATEGIA_ROTA_VALOR)
    assert list(t.columns) == saf._COLUNAS_ROTA
    por_safra = t.set_index("Safra")
    for a in _anos_rota(comparacao):
        if a.get("retorno") is None:
            continue
        linha = por_safra.loc[int(a["safra"])]
        assert linha["Rota líquida (%)"] == pytest.approx(a["retorno"] * 100)
        bruto = (1 + a["retorno"]) / a["fator_custo"] - 1
        assert linha["Rota bruta (%)"] == pytest.approx(bruto * 100)
        assert linha["Rota − pesos iguais (pp)"] == pytest.approx(
            linha["Rota líquida (%)"] - linha["Pesos iguais (%)"])
        assert linha["Rota − Selic (pp)"] == pytest.approx(
            linha["Rota líquida (%)"] - linha["Selic (%)"])
    nomes = comparacao["estrategias"]["rota_valor"]["nomes_por_safra"]
    assert por_safra.loc[2017, "Ações"] == nomes["2017"]
    assert resumo_prefixo(t) == "Rota"


def resumo_prefixo(tabela):
    return "Rota" if "Rota − Selic (pp)" in tabela.columns else "Líder"


def test_media_da_tabela_e_a_da_comparacao():
    """A média da rota menos pesos iguais na tabela é a
    vs_equal_weight.media da comparação gravada: a mesma conta, nenhum
    caminho próprio."""
    carteira, notafat, comparacao = _gravadas()
    media = comparacao["estrategias"]["rota_valor"]["vs_equal_weight"]["media"]
    t = saf.tabela_medida(saf._carregar_medidas(), saf.ESTRATEGIA_ROTA_VALOR)
    assert not t.empty
    assert t["Rota − pesos iguais (pp)"].mean() == pytest.approx(media * 100, abs=1e-6)


def test_barras_e_acumulado_tem_a_rota_de_valor():
    carteira, notafat, comparacao = _gravadas()
    m = saf.series_medidas(carteira, notafat, comparacao)
    nomes = [tr.name for tr in saf._grafico_barras_medidas(m).data]
    assert nomes[0] == "Rota de valor"
    assert {"Líder de cada segmento", "Nota + fatores", "Pesos iguais"} <= set(nomes)
    acum = saf.acumulado_das_safras(m["series"])
    assert "rota_valor" in acum["series"]


def test_legenda_das_barras_conta_a_rota():
    carteira, notafat, comparacao = _gravadas()
    m = saf.series_medidas(carteira, notafat, comparacao)
    vit = saf.vitorias_sobre_pesos_iguais(m)
    txt = saf.legenda_barras_medidas(m)
    venc, total = vit["rota_valor"]
    assert f"Rendeu mais que os pesos iguais: A rota de valor em {venc} de {total}" in txt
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
