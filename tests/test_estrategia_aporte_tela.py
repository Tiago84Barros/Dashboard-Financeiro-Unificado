"""Painel "aporte e tempo" no Streamlit, dentro da tela da estratégia.

Repositório em memória e carteira sintética. Nada de banco nem de rede.
"""
from __future__ import annotations

import pytest

from core.estrategia import aporte_tempo_fluxo as fluxo
from core.estrategia import politica as pol
from core.estrategia import repositorio as repo
from tests.test_configuracoes_estrategia import (  # noqa: F401
    _registro,
    _RepoFalso,
    _rodar,
    _sem_llm_real,
)
from tests.test_encaixe_fluxo import CARTEIRA, SEM_GLOBAL, _politica
from views import estrategia_aporte as painel
from views import estrategia_encaixe

RESPOSTAS = dict(makes_contributions=True, monthly_contribution=1000, time_horizon_years=20)
SOBRA = {"sobra_media": 800.0, "aporte_medio": 500.0, "meses": 12,
         "periodo": "12/2025 a 11/2026", "meses_deficit": 1}


@pytest.fixture(autouse=True)
def _fontes(monkeypatch, _sem_llm_real):  # noqa: F811
    monkeypatch.setattr(estrategia_encaixe, "_carteira", lambda: CARTEIRA)
    monkeypatch.setattr(estrategia_encaixe, "_alocacao_global", lambda: SEM_GLOBAL)
    monkeypatch.setattr(painel, "_sobra", lambda: SOBRA)


def _textos(app) -> str:
    return "\n".join(e.value for tipo in ("markdown", "caption", "info", "warning")
                     for e in app.get(tipo)).replace("\\$", "$")


def _campo(app, rotulo):
    return next(n for n in app.number_input if n.label == rotulo)


def _salvar(app):
    return [b for b in app.button if b.key == "aporte_salvar"]


def _rascunho(**valores):
    return repo.Estado(rascunho=_registro(politica=_politica(**valores)))


def test_sem_estrategia_nao_ha_painel(monkeypatch):
    _RepoFalso(monkeypatch, repo.Estado())
    assert painel.TITULO not in _textos(_rodar())


def test_sem_resposta_pergunta_e_nao_supoe(monkeypatch):
    _RepoFalso(monkeypatch, _rascunho())
    app = _rodar()
    assert not app.exception
    t = _textos(app)
    assert painel.TITULO in t and "falta dizer" in t
    assert _campo(app, painel.ROTULO_APORTE).value is None
    assert _campo(app, painel.ROTULO_ANOS).value is None
    assert all(a in t for a in fluxo.AVISOS_FIXOS) and fluxo.ORIGEM in t
    assert "de imposto sobre o ganho" not in t and not _salvar(app)


def test_com_respostas_mostra_a_conta_da_regra_comum(monkeypatch):
    politica = _politica(**RESPOSTAS)
    _RepoFalso(monkeypatch, repo.Estado(vigente=_registro(status=pol.COMPLETED, politica=politica)))
    app = _rodar()
    assert not app.exception
    t = _textos(app)
    inicial = _campo(app, painel.ROTULO_INICIAL).value
    assert inicial == fluxo.inicio(politica, CARTEIRA)["inicial"]
    d = fluxo.conta(politica, inicial, 1000.0, 20.0, SOBRA)
    assert d["resumo"] in t and d["queda"] in t and d["sobra"]["texto"] in t
    for a in d["alavancas"]:
        assert a["texto"] in t
    assert "O que depende de você" in t and "O que não depende de você" in t
    assert not _salvar(app)


def test_teste_sem_rascunho_nao_oferece_salvar(monkeypatch):
    _RepoFalso(monkeypatch, repo.Estado(
        vigente=_registro(status=pol.COMPLETED, politica=_politica(**RESPOSTAS))))
    app = _rodar()
    _campo(app, painel.ROTULO_APORTE).set_value(1500.0).run()
    assert not _salvar(app) and "só um teste" in _textos(app)


def test_salvar_grava_so_o_que_mudou_no_rascunho(monkeypatch):
    falso = _RepoFalso(monkeypatch, _rascunho(**RESPOSTAS))
    app = _rodar()
    _campo(app, painel.ROTULO_APORTE).set_value(1500.0).run()
    _salvar(app)[0].click().run()
    assert not app.exception
    politica = falso.estado.rascunho.politica
    assert pol.valor(politica, "monthly_contribution") == 1500
    assert pol.valor(politica, "time_horizon_years") == 20
    assert pol.valor(politica, "makes_contributions") is True


def test_leitura_da_sobra_que_falha_vira_aviso(monkeypatch):
    def quebra():
        raise RuntimeError("fora do ar")
    monkeypatch.undo()
    monkeypatch.setattr("core.estrategia.perfil_financeiro.carregar", quebra)
    assert painel._sobra_ou_nada() is None


def test_no_celular_as_tabelas_rolam_para_o_lado(monkeypatch):
    # Tabela em markdown puro passa da borda e a última coluna fica fora da tela.
    _RepoFalso(monkeypatch, _rascunho(**RESPOSTAS))
    app = _rodar()
    tabelas = [m for m in app.markdown if "| Muda no fim |" in m.value
               or "| Valor no fim |" in m.value]
    assert len(tabelas) == 3
    for m in tabelas:
        assert m.value.startswith('<div style="overflow-x:auto">\n\n|')
        assert m.value.endswith("|\n\n</div>") and m.allow_html
