"""A geração da carteira B3 mora em core/ e roda sem o Streamlit.

A web (FastAPI) não importa ``views/``. Para que ela gere a carteira B3, o
score do universo, a reconstrução PIT e o processamento por segmento saíram de
``views/empresas_b3.py`` e ``views/portfolio_b3.py`` sem mudar regra nenhuma.
Estes testes travam as duas pontas: a tela usa os MESMOS objetos de core/ (não
uma cópia que possa divergir) e core/ carrega sem Streamlit nem ``views/``.
"""
from __future__ import annotations

import subprocess
import sys

import pytest

import core.b3_geracao_carga as carga
import core.b3_geracao_runner as executor
import core.b3_geracao_segmento as geracao
import core.b3_precos_mensais as precos
import core.b3_score_entrada as entrada
import core.b3_score_universo as score

NOMES_SCORE = (
    "PITCoverage",
    "_aplicar_cheapness",
    "_apply_cap_soft",
    "_apply_decay_penalty",
    "_classificar_disponibilidade_pit",
    "_degradacoes",
    "_div_mes_sanitizado",
    "_get_pesos_setor",
    "_mapa_sem_resiliencia",
    "_marcar_degradacao",
    "_score_historico_ano_com_cobertura",
    "_score_universo",
    "_select_n_heuristica",
    "_weights_from_scores",
)
NOMES_GERACAO = ("_processar_segmento", "_simular_seg_backtest", "_ticker_key")
NOMES_CARGA = (
    "LiquidezDataError",
    "MarketCapDataError",
    "_MIN_ADTV_COVERAGE",
    "_MIN_MARKET_CAP_COVERAGE",
    "_PREGOES_MES",
    "_build_entry_guard",
    "_market_cap_coverage",
    "_overlay_current_reconciled_row",
    "_prepare_entry_guard",
)
NOMES_PRECOS = ("_batch_yf_precos_mensais", "_period_to_years")
NOMES_ENTRADA = (
    "_CAP_DEF",
    "_GAMMA_DEF",
    "_SOFT_DEF",
    "_cash_quality_engine",
    "_compute_score_entrada",
    "_consistency_engine",
    "_explicar_score_entrada",
    "_quality_engine",
    "_risk_engine",
)


@pytest.mark.parametrize("nome", NOMES_SCORE)
def test_tela_de_empresas_usa_o_objeto_de_core(nome):
    import views.empresas_b3 as tela

    assert getattr(tela, nome) is getattr(score, nome)


@pytest.mark.parametrize("nome", NOMES_GERACAO)
def test_tela_do_portfolio_usa_o_objeto_de_core(nome):
    import views.portfolio_b3 as tela

    assert getattr(tela, nome) is getattr(geracao, nome)


@pytest.mark.parametrize("nome", NOMES_CARGA)
def test_tela_do_portfolio_usa_a_carga_de_core(nome):
    import views.portfolio_b3 as tela

    assert getattr(tela, nome) is getattr(carga, nome)


@pytest.mark.parametrize("nome", NOMES_PRECOS)
def test_tela_de_empresas_usa_os_precos_de_core(nome):
    import views.empresas_b3 as tela

    assert getattr(tela, nome) is getattr(precos, nome)


@pytest.mark.parametrize("nome", NOMES_ENTRADA)
def test_tela_de_empresas_usa_o_score_de_entrada_de_core(nome):
    import views.empresas_b3 as tela

    assert getattr(tela, nome) is getattr(entrada, nome)


@pytest.mark.parametrize(
    "nome", ("_load_market_caps", "_load_adtv", "_load_volume_mensal_historico"))
def test_tela_so_poe_cache_sobre_a_carga_de_core(nome):
    """A tela guarda 1 h de cache; a conta por baixo é a de core/."""
    import views.portfolio_b3 as tela

    assert getattr(tela, nome).__wrapped__ is getattr(carga, nome)


def test_geracao_usa_o_score_de_core():
    """O segmento chama a reconstrução de core/, a mesma que a tela exibe."""
    assert geracao._score_historico_ano_com_cobertura is score._score_historico_ano_com_cobertura
    assert geracao._weights_from_scores is score._weights_from_scores


def test_core_carrega_sem_streamlit_nem_views():
    codigo = (
        "import sys\n"
        "import core.b3_geracao_segmento, core.b3_score_universo\n"
        "proibidos = [m for m in sys.modules\n"
        "             if m == 'streamlit' or m.startswith(('streamlit.', 'views', 'design'))]\n"
        "print(','.join(sorted(proibidos)))\n"
    )
    saida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert saida == ""


def test_carga_e_precos_carregam_sem_views_nem_design():
    """As cargas leem o banco por ``core.market_read``, que já serve a API e
    traz o Streamlit só como biblioteca de cache. Tela (``views``/``design``)
    nenhuma pode vir junto."""
    codigo = (
        "import sys\n"
        "import core.b3_geracao_carga, core.b3_precos_mensais, core.b3_score_entrada\n"
        "import core.b3_geracao_runner\n"
        "proibidos = [m for m in sys.modules if m.startswith(('views', 'design'))]\n"
        "print(','.join(sorted(proibidos)))\n"
    )
    saida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert saida == ""


@pytest.mark.parametrize("modulo", (carga, precos, entrada, executor))
def test_modulo_novo_nao_chama_o_streamlit(modulo):
    import inspect
    import re

    fonte = inspect.getsource(modulo)
    assert "streamlit" not in fonte
    assert not re.search(r"\bst\.", fonte)


def test_executor_chama_o_segmento_e_o_desconto_pelos_nomes_de_core():
    """A tela e as medições trocam nomes nos módulos de core/; o executor tem
    de chamar o laço pelo nome global dele, não por uma cópia local."""
    assert executor._processar_segmento is geracao._processar_segmento
    assert executor.gerar.__globals__ is vars(executor)
