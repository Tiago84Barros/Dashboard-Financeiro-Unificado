"""O cache da rodada da aba (`--cache-dir`) leva o selo do dado e da versão.

Antes o pickle tinha só o nome do perfil: a rodada de uma base velha seguia
sendo lida depois de os dados mudarem, e a medição "não se reproduzia" sem
aviso (§29, 07/12/2026).
"""
from scripts import medir_oos_carteira_b3 as M

HOJE = {"score_version": "2.33.0", "presets_version": "b3-presets-1.0.0",
        "dados": {"market.calculated_metric_vintages.recorded_at": "2026-12-06 07:50",
                  "market.calculated_metrics.updated_at": "2026-12-07 00:24",
                  "market.historical_prices.updated_at": None}}


def _com(**mudancas):
    novo = {**HOJE, "dados": dict(HOJE["dados"])}
    for k, v in mudancas.items():
        if k in novo:
            novo[k] = v
        else:
            novo["dados"][k.replace("__", ".")] = v
    return novo


def test_selo_igual_vale():
    assert M.selo_compativel(_com(), HOJE)[0]


def test_dado_que_mudou_nao_vale():
    ok, motivo = M.selo_compativel(
        _com(market__calculated_metric_vintages__recorded_at="2026-11-12 03:00"), HOJE)
    assert not ok and "recorded_at" in motivo


def test_versao_que_mudou_nao_vale():
    assert not M.selo_compativel(_com(score_version="2.32.0"), HOJE)[0]
    assert not M.selo_compativel(_com(presets_version="b3-presets-0.9"), HOJE)[0]


def test_carimbo_nao_lido_nao_compara():
    # tabela ausente num dos lados (None) não derruba o cache.
    assert M.selo_compativel(_com(market__historical_prices__updated_at="2026-01-01"), HOJE)[0]


def test_cache_antigo_sem_selo_vale_com_aviso():
    ok, motivo = M.selo_compativel(None, HOJE)
    assert ok and "sem selo" in motivo


def test_gravar_e_ler_devolve_a_rodada_e_o_selo_barra_a_velha(tmp_path):
    cache = tmp_path / "oos_abc.pkl"
    rodada = ({"x": 1}, "precos", {"p": 1}, {"d": 1})
    assert M.ler_rodada_em_cache(cache, HOJE) is None  # não existe
    M.gravar_rodada_em_cache(cache, rodada, HOJE)
    assert M.ler_rodada_em_cache(cache, HOJE) == rodada
    outro = _com(market__calculated_metrics__updated_at="2026-12-08 00:00")
    assert M.ler_rodada_em_cache(cache, outro) is None  # dado novo: refaz


def test_pickle_antigo_ao_lado_de_um_novo_nao_herda_o_selo(tmp_path):
    import pickle
    velho = tmp_path / "oos_velho.pkl"
    with velho.open("wb") as fh:
        pickle.dump(({}, 1, 2, 3), fh)
    M.gravar_rodada_em_cache(tmp_path / "oos_novo.pkl", ({}, 1, 2, 3), HOJE)
    # o velho segue sem selo (vale com aviso), não ganhou o do novo.
    assert not (tmp_path / "oos_velho.pkl.selo.json").exists()
