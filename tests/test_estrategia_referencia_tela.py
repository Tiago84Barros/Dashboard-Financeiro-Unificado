"""A carteira contra a divisão alvo no Streamlit: painel e nota da criação.

Repositório em memória e carteira sintética. Nada de banco nem de rede.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.estrategia import carteira_referencia as cr
from core.estrategia import carteira_referencia_fluxo as fluxo
from core.estrategia import encaixe_llm
from core.estrategia import repositorio as repo
from tests.test_configuracoes_estrategia import (  # noqa: F401
    _registro,
    _RepoFalso,
    _rodar,
    _sem_llm_real,
)
from tests.test_encaixe_fluxo import CARTEIRA, SEM_GLOBAL, _politica
from views import estrategia_aporte, estrategia_encaixe
from views import estrategia_referencia as painel

SALVA = {"renda_fixa": 20, "acoes_br": 40, "fiis": 20, "exterior": 20}
RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _fontes(monkeypatch, _sem_llm_real):  # noqa: F811
    monkeypatch.setattr(estrategia_encaixe, "_carteira", lambda: CARTEIRA)
    monkeypatch.setattr(estrategia_encaixe, "_alocacao_global", lambda: SEM_GLOBAL)
    monkeypatch.setattr(estrategia_aporte, "_sobra", lambda: None)


def _textos(app) -> str:
    return "\n".join(e.value for tipo in ("markdown", "caption", "info", "warning")
                     for e in app.get(tipo)).replace("\\$", "$")


def _adotar(app):
    return [b for b in app.button if b.key == "divisao_adotar"]


def _rascunho(**valores):
    return repo.Estado(rascunho=_registro(politica=_politica(**valores)))


def _vigente(monkeypatch, politica=None, motivo="sem estratégia"):
    monkeypatch.setattr(encaixe_llm, "estrategia_vigente", lambda: (politica, motivo))


def _investimentos():
    def pagina():
        from tests.test_encaixe_fluxo import CARTEIRA
        from views import estrategia_referencia
        estrategia_referencia.progresso(CARTEIRA)
    return AppTest.from_function(pagina, default_timeout=30).run()


def _nota(mercado):
    def pagina(mercado):
        from views import estrategia_referencia
        estrategia_referencia.nota(mercado)
    return AppTest.from_function(pagina, default_timeout=30, args=(mercado,)).run()


def test_rascunho_sem_divisao_oferece_a_dos_estudos(monkeypatch):
    falso = _RepoFalso(monkeypatch, _rascunho())
    app = _rodar()
    assert not app.exception and painel.TITULO in _textos(app)
    assert falso.salvos == []
    _adotar(app)[0].click().run()
    assert not app.exception
    assert falso.salvos[-1][1]["asset_class_targets"]["value"] == cr.DIVISAO


def test_com_divisao_propria_compara_com_ela_e_deixa_trocar(monkeypatch):
    _RepoFalso(monkeypatch, _rascunho(asset_class_targets=SALVA))
    app = _rodar()
    escolha = next(r for r in app.radio if r.key == "divisao_ref_estrategia")
    assert escolha.value == "estrategia"
    escolha.set_value("estudo").run()
    assert not app.exception and "Divisão dos estudos:" in _textos(app)


def test_falta_sem_valor_nao_vira_zero():
    linha = {"rotulo": "Outros", "atual_pct": 10.0, "alvo_pct": 0.0, "diferenca_pp": 10.0,
             "falta": None, "aportar": 0.0}
    assert painel._linhas([linha], None).splitlines()[-1].endswith("| N/D |")


def test_estrategia_concluida_nao_mostra_o_botao(monkeypatch):
    _RepoFalso(monkeypatch, repo.Estado(vigente=_registro(politica=_politica())))
    app = _rodar()
    assert not app.exception and painel.TITULO in _textos(app)
    assert not _adotar(app)


def test_investimentos_mostra_a_distancia_sem_oferecer_gravacao(monkeypatch):
    _vigente(monkeypatch)
    app = _investimentos()
    assert not app.exception
    t = _textos(app)
    assert "| Classe | Hoje | Alvo |" in t and fluxo.SEM_DIVISAO in t
    assert not app.button


@pytest.mark.parametrize("mercado,classe_pct", [("b3", 30), ("fii", 20), ("us", 40)])
def test_nota_da_criacao(monkeypatch, mercado, classe_pct):
    _vigente(monkeypatch)
    app = _nota(mercado)
    assert not app.exception
    t = _textos(app)
    assert painel.TITULO_NOTA in t and f"{classe_pct}%" in t
    assert ("IEFA" in t) is (mercado == "us")
    assert "Hoje: " in t
    assert "estudo" not in t.lower() and "provada" not in t


def test_nota_que_falha_nao_derruba_a_criacao(monkeypatch):
    def quebra():
        raise RuntimeError("fora do ar")
    monkeypatch.setattr(encaixe_llm, "estrategia_vigente", quebra)
    app = _nota("b3")
    assert not app.exception and "Não foi possível ler" in _textos(app)


@pytest.mark.parametrize("arquivo,chamada", [
    ("views/portfolio_b3.py", 'estrategia_referencia.nota("b3")'),
    ("views/fiis.py", 'estrategia_referencia.nota("fii")'),
    ("views/empresas_americanas.py", 'estrategia_referencia.nota("us")'),
    ("views/investimentos.py", "estrategia_referencia.progresso(carteira)"),
])
def test_telas_chamam_o_painel(arquivo, chamada):
    assert chamada in (RAIZ / arquivo).read_text(encoding="utf-8")
