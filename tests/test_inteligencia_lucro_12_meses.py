"""Variação de 12 meses da receita e do lucro das ações B3 (dados sintéticos)."""
import pandas as pd
import pytest

from core import market_read
from core.b3_atualidade_trimestral import doze_meses
from core.inteligencia_ativos import fontes_fundamentos as ff


def _demo(por_ano, mes_dia="12-31"):
    return pd.DataFrame([
        {"Data": pd.Timestamp(f"{ano}-{mes_dia}"), "Receita_Liquida": v * 10.0,
         "Lucro_Liquido": float(v)} for ano, v in por_ano.items()])


def _tri(valores, fim=(2026, 3)):
    """Do mais velho para o mais novo, terminando em ``fim``."""
    linhas, (ano, tri) = [], fim
    for v in reversed(valores):
        linhas.append({"year": ano, "quarter": tri, "net_income": v,
                       "revenue": None if v is None else v * 10.0})
        ano, tri = (ano, tri - 1) if tri > 1 else (ano - 1, 4)
    return pd.DataFrame(linhas)


# 4T23 .. 3T26: 2024 soma 400, 2025 soma 500.
NORMAL = [90, 100, 100, 100, 100, 100, 100, 100, 200, 40, 40, 40]
ANUAIS = {2024: 400, 2025: 500}


def _lucro(demo, tri):
    return ff.dados_acao_b3(demo, None, trimestres=tri).get("crescimento_lucro")


def test_usa_os_12_meses_e_diz_o_periodo():
    dados = ff.dados_acao_b3(_demo(ANUAIS), None, trimestres=_tri(NORMAL))
    for chave in ("crescimento_lucro", "crescimento_receita"):
        d = dados[chave]  # (200+40+40+40) contra (100+100+100+100)
        assert d.valor == pytest.approx(-20.0)
        assert d.referencia == "12 meses até 3T26 vs até 3T25"
        assert d.fonte == ff.FONTE_B3_TRI


def _troca(i, v):
    return [*NORMAL[:i], v, *NORMAL[i + 1:]]


@pytest.mark.parametrize("tri", [
    None,
    pd.DataFrame(),
    _tri(NORMAL).drop(index=4),            # trimestre ausente
    _tri(_troca(7, None)),                 # trimestre sem valor
    _tri(NORMAL[-7:]),                     # menos de oito
    _tri(_troca(4, 400)),                  # 4T24 gravado com o ano inteiro
    _tri(NORMAL[:8], fim=(2025, 3)),       # mais velho que o exercício
], ids=["nenhum", "vazio", "buraco", "nulo", "curto", "acumulado", "velho"])
def test_sem_base_confiavel_volta_ao_ano_fechado_e_avisa(tri):
    d = _lucro(_demo(ANUAIS), tri)
    assert d.valor == pytest.approx(25.0)
    assert d.referencia == "2025 vs 2024"
    assert d.fonte == ff.FONTE_B3_DEMO


def test_base_negativa_fica_sem_valor_sem_recorrer_ao_ano():
    tri = [90, 100, 100, 100, 100, -300, 100, 50, 650, 40, 40, 40]
    assert _lucro(_demo(ANUAIS), _tri(tri)) is None


def test_exercicio_deslocado_nao_e_punido_pela_soma():
    """Exercício de março cobre outra janela: a soma do ano civil não precisa
    conferir com ele."""
    d = _lucro(_demo({2025: 999, 2026: 1500}, "03-31"), _tri(NORMAL))
    assert d.valor == pytest.approx(-20.0)


def test_doze_meses_puro():
    serie = {(2024 + i // 4, i % 4 + 1): float(i) for i in range(8)}
    assert doze_meses(serie) == (22.0, 6.0, (2025, 4))
    assert doze_meses({}) is None
    assert doze_meses(serie, {2025: 23.0}) is not None   # dentro de 10%
    assert doze_meses(serie, {2025: 30.0}) is None


def test_leitor_da_tela_passa_os_trimestres(monkeypatch):
    monkeypatch.setattr(market_read, "load_demonstracoes",
                        lambda t: _demo(ANUAIS))
    monkeypatch.setattr(market_read, "load_multiplos", lambda t: None)
    monkeypatch.setattr(market_read, "load_resultado_trimestral",
                        lambda t: _tri(NORMAL))
    assert ff.ler_acao_b3("XPTO3")["crescimento_lucro"].valor == pytest.approx(-20)

    def quebra(_):
        raise RuntimeError("fora do ar")
    monkeypatch.setattr(market_read, "load_resultado_trimestral", quebra)
    assert ff.ler_acao_b3("XPTO3")["crescimento_lucro"].referencia == "2025 vs 2024"


def test_eua_diz_que_sao_tres_anos():
    saida = ff.dados_acao_eua(
        {"_revenue": 1.0, "revenue_cagr_3y": 0.1, "eps_growth_3y": 0.2},
        pd.DataFrame({"fiscal_year": [2024, 2025],
                      "operating_cash_flow": [1.0, 2.0],
                      "total_debt": [1.0, 1.0]}))
    for chave in ("crescimento_receita", "crescimento_lucro"):
        assert saida[chave].referencia == "3 anos até o exercício 2025"
    assert saida["receita"].referencia == "exercício 2025"
