"""Painel "quanto de bolsa" no Streamlit, dentro da tela da estratégia.

Repositório em memória e carteira sintética. Nada de banco nem de rede.
"""
from __future__ import annotations

import pytest

from core.estrategia import apresentacao as apr
from core.estrategia import encaixe_fluxo as fluxo
from core.estrategia import encaixe_queda as eq
from core.estrategia import politica as pol
from core.estrategia import repositorio as repo
from tests.test_configuracoes_estrategia import (  # noqa: F401
    _registro,
    _RepoFalso,
    _rodar,
    _sem_llm_real,
)
from tests.test_encaixe_fluxo import CARTEIRA, SEM_GLOBAL, _politica
from views import estrategia_encaixe as painel

DIVISAO = {"renda_fixa": 40, "acoes_br": 20, "fiis": 30, "exterior": 10}
# O fixture troca o leitor; o teste da falha usa o real.
_CARTEIRA_REAL = painel._carteira


@pytest.fixture(autouse=True)
def _fontes(monkeypatch, _sem_llm_real):  # noqa: F811
    monkeypatch.setattr(painel, "_carteira", lambda: CARTEIRA)
    monkeypatch.setattr(painel, "_alocacao_global", lambda: SEM_GLOBAL)


def _textos(app) -> str:
    return "\n".join(e.value for tipo in ("markdown", "caption", "info", "warning")
                     for e in app.get(tipo)).replace("\\$", "$")


def _campo(app, trecho):
    return next(n for n in app.number_input if trecho in n.label)


def _queda(app):
    return next(n for n in app.number_input if n.label == painel.ROTULO_QUEDA)


def _botao_salvar(app):
    return [b for b in app.button if "Salvar esta resposta" in b.label]


def _vigente(**valores):
    return repo.Estado(vigente=_registro(status=pol.COMPLETED, politica=_politica(**valores)))


def _rascunho(**valores):
    return repo.Estado(rascunho=_registro(politica=_politica(**valores)))


def test_sem_estrategia_nao_ha_painel(monkeypatch):
    _RepoFalso(monkeypatch, repo.Estado())
    assert painel.TITULO not in _textos(_rodar())


def test_sem_resposta_pergunta_e_nao_supoe(monkeypatch):
    _RepoFalso(monkeypatch, _rascunho(asset_class_targets=DIVISAO))
    app = _rodar()
    assert not app.exception
    t = _textos(app)
    assert painel.TITULO in t and "até que valor você manteria o plano?" in t
    assert _queda(app).value is None
    assert "Você ainda não respondeu" in t
    assert "Seu plano" not in t and "seu limite" not in t
    assert all(a in t for a in eq.AVISOS_FIXOS)
    assert not _botao_salvar(app)


def test_com_resposta_mostra_a_mesma_conta_da_regra_comum(monkeypatch):
    politica = _politica(max_drawdown_tolerance_pct=30, asset_class_targets=DIVISAO)
    _RepoFalso(monkeypatch, repo.Estado(vigente=_registro(status=pol.COMPLETED, politica=politica)))
    app = _rodar()
    t = _textos(app)
    esperado = fluxo.conta(politica, CARTEIRA, 30.0, None)
    assert "R$ 1.000,00 virasse **R$ 700,00**" in t
    assert esperado["teto"] in t
    for r in (esperado["plano"], esperado["carteira"]):
        assert r["motivo"] in t and (r["passado"] or "") in t
        assert all(a in t for a in r["avisos"])
    assert "⚠️ Acima do limite" in t      # o plano, 60% em bolsa
    assert "✅ Dentro do limite" in t      # a carteira, 30%
    # sem dizer quanto da renda fixa oscila, o plano não tem fatia exata: sem marca
    assert "seu limite: 30%" in t and "seu plano:" not in t


def test_web_e_streamlit_partem_da_mesma_conta():
    import inspect

    from api import encaixe_queda as api
    assert "fluxo.conta(" in inspect.getsource(api)
    assert "fluxo.conta(" in inspect.getsource(painel)


def test_testar_outra_queda_nao_salva_fora_do_rascunho(monkeypatch):
    falso = _RepoFalso(monkeypatch, _vigente(max_drawdown_tolerance_pct=30,
                                             asset_class_targets=DIVISAO))
    app = _rodar()
    _queda(app).set_value(10).run(timeout=30)
    t = _textos(app)
    assert "só um teste" in t and "seu limite: 10%" in t
    assert not _botao_salvar(app) and falso.salvos == []


def test_salva_no_rascunho_so_a_queda(monkeypatch):
    falso = _RepoFalso(monkeypatch, _rascunho(max_drawdown_tolerance_pct=30,
                                              asset_class_targets=DIVISAO))
    app = _rodar()
    assert not _botao_salvar(app)
    _queda(app).set_value(20).run(timeout=30)
    assert falso.salvos == []
    _botao_salvar(app)[0].click().run(timeout=30)
    assert not app.exception
    (_, politica, _), = falso.salvos
    assert pol.valor(politica, fluxo.CHAVE_QUEDA) == 20
    assert pol.valor(politica, fluxo.CHAVE_DIVISAO) == DIVISAO
    assert app.success
    # Depois do st.rerun o AppTest ainda guarda o campo antigo; abre de novo.
    app = _rodar()
    assert _queda(app).value == 20 and not _botao_salvar(app)


def test_salvar_resposta_nao_apaga_o_que_outra_aba_gravou(monkeypatch):
    _RepoFalso(monkeypatch, _rascunho(max_drawdown_tolerance_pct=30))

    def mudou(*_a, **_k):
        raise repo.RascunhoMudou()
    monkeypatch.setattr(repo, "salvar_rascunho", mudou)
    app = _rodar()
    _queda(app).set_value(20).run(timeout=30)
    _botao_salvar(app)[0].click().run(timeout=30)
    assert any(apr.RASCUNHO_MUDOU in w.value for w in app.warning)


def test_renda_fixa_que_oscila_entra_no_plano_e_nao_e_salva(monkeypatch):
    falso = _RepoFalso(monkeypatch, _rascunho(max_drawdown_tolerance_pct=30,
                                              asset_class_targets=DIVISAO))
    app = _rodar()
    _campo(app, "IPCA+ ou prefixado").set_value(50).run(timeout=30)
    assert "seu plano: 80%" in _textos(app)
    assert falso.salvos == []


def test_carteira_que_falha_e_nomeada_e_o_plano_continua(monkeypatch):
    _RepoFalso(monkeypatch, _vigente(max_drawdown_tolerance_pct=30,
                                     asset_class_targets=DIVISAO))
    monkeypatch.setattr(painel, "_carteira", lambda: None)
    app = _rodar()
    t = _textos(app)
    assert not app.exception
    assert t.count(fluxo.SEM_CARTEIRA) == 1
    assert "é um exemplo" in t and "Seu plano" in t
    assert "Sua carteira de hoje" not in t


def test_leitor_da_carteira_engole_a_falha(monkeypatch):
    import core.investimentos as inv

    def quebra(*_a, **_k):
        raise RuntimeError("segredo")
    monkeypatch.setattr(inv, "get_carteira", quebra)
    assert _CARTEIRA_REAL() is None
