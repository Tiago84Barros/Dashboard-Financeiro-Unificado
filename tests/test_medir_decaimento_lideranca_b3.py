"""Teste do desconto de liderança da B3 ligado e desligado (sem armazém)."""
from __future__ import annotations

import types
from pathlib import Path

import scripts.medir_decaimento_lideranca_b3 as md
import scripts.medir_nota_fatores_b3 as nfs
import scripts.medir_oos_carteira_b3 as oos_b3


def _falso_M(rodar):
    """O `M` da rodada da aba: o `_rodar_perfil` dado e o cache selado de verdade."""
    return types.SimpleNamespace(
        _rodar_perfil=rodar,
        selo_da_rodada=lambda engine: {"score_version": "v", "presets_version": "v", "dados": {}},
        ler_rodada_em_cache=oos_b3.ler_rodada_em_cache,
        gravar_rodada_em_cache=oos_b3.gravar_rodada_em_cache,
    )


def _sem_banco(monkeypatch):
    # O selo é falso aqui; só a engine não pode tentar abrir conexão.
    import core.database as db
    monkeypatch.setattr(db, "get_engine", lambda: object())


def test_sem_desconto_e_identidade_e_nao_muta():
    scores = {"A3": 1.0, "B3": 0.5}
    out = nfs._sem_desconto(scores, {"A3": 4})
    assert out == scores and out is not scores


def test_desconto_ligado_de_fato_rebaixa_o_lider_antigo():
    # O controle: a função que a aba usa rebaixa quem lidera há anos.
    from views.empresas_b3 import _apply_decay_penalty
    out = _apply_decay_penalty({"A3": 1.0, "B3": 1.0}, {"A3": 3})
    assert out["A3"] < out["B3"]


def test_cache_sem_desconto_e_separado():
    base = nfs.caminho_do_cache(Path("c"), "Equilibrado")
    sem = nfs.caminho_do_cache(Path("c"), "Equilibrado", sem_decaimento=True)
    assert base != sem and sem.name.endswith("_sem_decaimento.pkl")
    assert nfs.caminho_do_cache(None, "Equilibrado") is None


def test_rodada_sem_desconto_troca_so_durante_a_rodada(tmp_path, monkeypatch):
    _sem_banco(monkeypatch)

    def original(s, a, **k):
        return {t: v * 0.5 for t, v in s.items()}

    view = types.SimpleNamespace(_apply_decay_penalty=original)
    vista = []

    def rodar(nome, valores):
        vista.append(view._apply_decay_penalty({"A3": 1.0}, {"A3": 5}))
        return ("r", "p", "par", "d")

    M = _falso_M(rodar)
    rodada = nfs.rodada_da_aba(M, view, "Equilibrado", {}, tmp_path, sem_decaimento=True)
    assert rodada == ("r", "p", "par", "d")
    assert vista == [{"A3": 1.0}]                  # desligado durante a rodada
    assert view._apply_decay_penalty is original   # restaurado depois
    # Segunda chamada lê o pickle próprio, sem rodar a aba de novo.
    nfs.rodada_da_aba(M, view, "Equilibrado", {}, tmp_path, sem_decaimento=True)
    assert len(vista) == 1
    # O controle não lê o pickle sem desconto.
    nfs.rodada_da_aba(M, view, "Equilibrado", {}, tmp_path)
    assert vista[-1] == {"A3": 0.5}


def test_rodada_restaura_o_desconto_mesmo_com_erro(tmp_path, monkeypatch):
    _sem_banco(monkeypatch)
    original = object()
    view = types.SimpleNamespace(_apply_decay_penalty=original)

    def quebra(nome, valores):
        raise RuntimeError("aba caiu")

    M = _falso_M(quebra)
    try:
        nfs.rodada_da_aba(M, view, "Equilibrado", {}, None, sem_decaimento=True)
    except RuntimeError:
        pass
    assert view._apply_decay_penalty is original


def test_decidir_exige_media_e_ic_acima_de_zero():
    assert md.decidir({"media": 0.02, "ic95": [0.001, 0.04]})
    assert not md.decidir({"media": 0.02, "ic95": [-0.01, 0.04]})
    assert not md.decidir({"media": -0.01, "ic95": [0.001, 0.04]})
    assert not md.decidir({"media": None, "ic95": [None, None]})


def test_lado_a_lado_junta_as_safras_das_duas():
    out = md.lado_a_lado([{"safra": 2018, "giro": 0.6, "liquido": 0.1}],
                         [{"safra": 2018, "giro": 0.2}, {"safra": 2019, "giro": 0.1}])
    assert out["2018"]["com_desconto"]["giro"] == 0.6
    assert out["2018"]["sem_desconto"]["giro"] == 0.2
    assert out["2019"]["com_desconto"]["giro"] is None


def test_a_aba_chama_o_desconto_pelo_nome_que_a_medicao_troca():
    # Se a aba passar a chamar o desconto por outro caminho (ex.:
    # `_pps.apply_decay_penalty`), a rodada "sem desconto" sairia igual ao
    # controle sem aviso. As duas chamadas (laço anual e carteira atual) têm de
    # ler o nome global do módulo.
    import inspect

    import core.b3_geracao_segmento as geracao
    import scripts.medir_nota_fatores_b3 as medir
    fonte = inspect.getsource(geracao._processar_segmento)
    assert fonte.count("_apply_decay_penalty(") == 2
    assert "apply_decay_penalty(" not in fonte.replace("_apply_decay_penalty(", "")
    # A medição troca o nome no módulo onde o laço mora (o da tela não
    # alcança a chamada desde que a geração saiu para core/).
    assert geracao._processar_segmento.__globals__ is vars(geracao)
    assert "laco._apply_decay_penalty = _sem_desconto" in inspect.getsource(medir)
    fonte_prep = inspect.getsource(medir.preparar)
    assert "import core.b3_geracao_segmento as laco" in fonte_prep
    assert "rodada_da_aba(\n        M, laco," in fonte_prep


def test_medicao_embrulha_o_modulo_que_chama_o_laco():
    # A medição PIT embrulha `_processar_segmento` no módulo que o chama.
    # Desde que a geração saiu da tela, quem chama é o executor do núcleo.
    import inspect

    import core.b3_geracao_runner as executor
    import scripts.medir_nota_fatores_b3 as medir

    assert "_processar_segmento(" in inspect.getsource(executor.gerar)
    assert "_instrumentar_view(_executor)" in inspect.getsource(oos_b3)
    assert "_instrumentar_view(executor)" in inspect.getsource(medir)
