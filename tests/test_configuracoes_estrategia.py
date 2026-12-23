"""Tela da estratégia (aba Inteligência dos Ativos): fluxo com repositório em memória."""
import ast
import dataclasses
from pathlib import Path

import pytest

from core import llm_estrategia as ent
from core.estrategia import apresentacao as apr
from core.estrategia import politica as pol
from core.estrategia import repositorio as repo
from views import configuracoes_estrategia as tela
from views import estrategia_encaixe as painel

RAIZ = Path(__file__).resolve().parents[1]

MINIMOS = {
    "objective": "renda_passiva", "time_horizon": "longo",
    "risk_profile": "moderado", "liquidity_need": "baixa",
    "predominant_strategy": "dividendos",
    "asset_class_targets": {"renda_fixa": 40, "acoes_br": 20, "fiis": 30,
                            "exterior": 10},
}


def _registro(status="IN_PROGRESS", politica=None, entrevista=None, versao=1):
    return repo.Registro(
        id=f"r{versao}", version=versao, status_gravado=status,
        schema_version=pol.SCHEMA_VERSION, politica=politica or {},
        entrevista=entrevista or [], completion_pct=0, completed_at=None,
        created_at=None, updated_at=None)


class _RepoFalso:
    def __init__(self, monkeypatch, estado):
        self.estado = estado
        self.salvos = []
        self.concluidos = []
        self.iniciados = 0
        monkeypatch.setattr(repo, "carregar", lambda **_k: self.estado)
        monkeypatch.setattr(repo, "salvar_rascunho", self._salvar)
        monkeypatch.setattr(repo, "concluir", self._concluir)
        monkeypatch.setattr(repo, "iniciar", self._iniciar)

    def _salvar(self, rid, politica, entrevista, **_k):
        self.salvos.append((rid, politica, entrevista))
        self.estado = repo.Estado(vigente=self.estado.vigente,
                                  rascunho=_registro(politica=politica,
                                                     entrevista=entrevista))
        return self.estado.rascunho

    def _concluir(self, rid, **_k):
        self.concluidos.append(rid)
        return True, []

    def _iniciar(self, **_k):
        self.iniciados += 1
        self.estado = repo.Estado(rascunho=_registro())
        return self.estado.rascunho


def _app():
    from views.configuracoes_estrategia import render
    render()


def _rodar():
    from streamlit.testing.v1 import AppTest
    return AppTest.from_function(_app).run(timeout=30)


# O fixture abaixo troca o _contexto; o teste do perfil usa o real.
_CONTEXTO_REAL = tela._contexto


@pytest.fixture(autouse=True)
def _sem_llm_real(monkeypatch):
    monkeypatch.setattr(ent, "llm_disponivel", lambda: True)
    monkeypatch.setattr(ent, "provedores_disponiveis", lambda: ["openai"])
    monkeypatch.setattr(tela, "_contexto", lambda: "")
    monkeypatch.setattr(tela, "_perfil_financeiro", lambda: "")
    # o bloco real lê macro e notícias do banco (25 s frio)
    monkeypatch.setattr(tela, "_contexto_mercado",
                        lambda: "CONTEXTO DE MERCADO: Selic 13,75% em 2026")
    # o painel "quanto de bolsa" lê carteira e Portfólio Global
    monkeypatch.setattr(painel, "_carteira", lambda: None)
    monkeypatch.setattr(painel, "_alocacao_global", lambda: {"targets": {}, "renda_fixa": None})


def test_nao_iniciada_mostra_zero_e_botao_de_iniciar(monkeypatch):
    falso = _RepoFalso(monkeypatch, repo.Estado())
    app = _rodar()
    assert not app.exception
    assert "Não iniciada" in app.markdown[0].value
    botao = next(b for b in app.button if "Iniciar" in b.label)
    botao.click().run(timeout=30)
    assert falso.iniciados == 1
    assert not app.exception


def test_tabela_ausente_nao_mostra_a_migration_e_registra(monkeypatch):
    _RepoFalso(monkeypatch, repo.Estado(tabela_ausente=True))
    lacunas = []
    monkeypatch.setattr(
        tela, "aviso_lacuna",
        lambda msg, *, codigo, **_k: lacunas.append((codigo, msg)))
    app = _rodar()
    assert not app.exception
    visiveis = [e.value for e in list(app.warning) + list(app.error)
                + list(app.info)]
    assert not any("migration" in v for v in visiveis)
    assert "não está disponível" in app.info[0].value
    assert lacunas[0][0] == "tela.estrategia.tabela_ausente"
    assert "migration 076" in lacunas[0][1]


def test_entrevista_grava_resposta_pergunta_e_valor(monkeypatch):
    falso = _RepoFalso(monkeypatch, repo.Estado(rascunho=_registro()))
    monkeypatch.setattr(ent, "proxima_etapa", lambda p, h, r, **_k: ent.Etapa(
        politica=pol.aplicar(p, {"objective": "renda_passiva"},
                             fonte="entrevista")[0],
        aplicados=("objective",), pergunta="Em quanto tempo?"))
    app = _rodar()
    assert not app.exception
    assert "uma de cada vez" in app.chat_message[0].markdown[0].value
    concluir = next(b for b in app.button if "Concluir" in b.label)
    assert concluir.disabled

    app.chat_input[0].set_value("Quero viver de renda").run(timeout=30)
    assert not app.exception
    _, politica, conversa = falso.salvos[-1]
    assert pol.valor(politica, "objective") == "renda_passiva"
    assert [m["role"] for m in conversa] == ["assistant", "user", "assistant"]
    assert conversa[-1]["content"] == "Em quanto tempo?"
    assert any("Registrado: Objetivo principal" in s.value for s in app.success)


def test_entrevista_sobre_rascunho_mudado_em_outra_aba_avisa_e_nao_grava(monkeypatch):
    falso = _RepoFalso(monkeypatch, repo.Estado(rascunho=_registro()))
    esperados = []

    def recusa(rid, politica, entrevista, **kw):
        esperados.append(kw.get("esperado_em", "ausente"))
        raise repo.RascunhoMudou("mudou")
    monkeypatch.setattr(repo, "salvar_rascunho", recusa)
    monkeypatch.setattr(ent, "proxima_etapa", lambda p, h, r, **_k: ent.Etapa(
        politica=p, aplicados=(), pergunta="Em quanto tempo?"))
    app = _rodar()
    app.chat_input[0].set_value("Quero viver de renda").run(timeout=30)
    assert not app.exception
    assert esperados == [falso.estado.rascunho.updated_at]
    assert any(apr.RASCUNHO_MUDOU in w.value for w in app.warning)
    assert not falso.salvos


def test_rascunho_completo_habilita_concluir(monkeypatch):
    completa, _ = pol.aplicar({}, MINIMOS, fonte="manual")
    falso = _RepoFalso(monkeypatch, repo.Estado(
        rascunho=_registro(politica=completa)))
    app = _rodar()
    assert "100% concluída" in app.get("progress")[0].proto.text
    concluir = next(b for b in app.button if "Concluir" in b.label)
    assert not concluir.disabled
    concluir.click().run(timeout=30)
    assert falso.concluidos == ["r1"]


def test_vigente_mostra_respostas_e_editar(monkeypatch):
    completa, _ = pol.aplicar({}, MINIMOS, fonte="entrevista")
    falso = _RepoFalso(monkeypatch, repo.Estado(
        vigente=_registro("COMPLETED", completa)))
    app = _rodar()
    assert "Concluída" in app.markdown[0].value
    assert len(app.dataframe) == 1
    next(b for b in app.button if "Editar" in b.label).click().run(timeout=30)
    assert falso.iniciados == 1


def test_diferencas_so_regrava_o_que_mudou():
    base, _ = pol.aplicar({}, {"objective": "renda_passiva",
                               "monthly_contribution": 1000},
                          fonte="entrevista")
    mudancas, remocoes = tela.diferencas(base, {
        "objective": "renda_passiva",       # igual: mantém a procedência
        "monthly_contribution": None,       # esvaziado: remove
        "risk_profile": "moderado",         # novo
        "time_horizon": None,               # vazio e já vazio: nada
    })
    assert mudancas == {"risk_profile": "moderado"}
    assert remocoes == ["monthly_contribution"]


def test_bloco_mora_na_inteligencia_dos_ativos_e_nao_em_configuracoes():
    geral = ast.parse((RAIZ / "views" / "configuracoes_geral.py")
                      .read_text(encoding="utf-8"))
    render = next(n for n in geral.body
                  if isinstance(n, ast.FunctionDef) and n.name == "render")
    chamadas = {ast.unparse(n.func) for n in ast.walk(render)
                if isinstance(n, ast.Call)}
    assert "_render_tema" in chamadas
    assert "render_cenario_bloco" not in chamadas
    for arq in ("configuracoes.py", "configuracoes_geral.py"):
        fonte = (RAIZ / "views" / arq).read_text(encoding="utf-8")
        assert "render_estrategia_bloco" not in fonte
    fonte = (RAIZ / "views" / "inteligencia_ativos.py").read_text(encoding="utf-8")
    assert "tela_estrategia.render()" in fonte


def test_formulario_renderiza_todos_os_tipos_e_salva_so_a_mudanca(monkeypatch):
    base, _ = pol.aplicar({}, {**MINIMOS, "monthly_contribution": 1500,
                               "makes_contributions": True,
                               "strategy_priorities": ["dividendos"],
                               "asset_class_limits": {"exterior": 20}},
                          fonte="entrevista")
    falso = _RepoFalso(monkeypatch, repo.Estado(rascunho=_registro(politica=base)))
    app = _rodar()
    app.radio[0].set_value(tela._MODO_FORM).run(timeout=30)
    assert not app.exception
    salvar = next(b for b in app.button if "Salvar" in b.label)
    salvar.click().run(timeout=30)
    assert not app.exception
    assert any("Nenhuma resposta mudou" in i.value for i in app.info)
    assert falso.salvos == []

    risco = next(s for s in app.selectbox if s.label.startswith("Perfil de risco"))
    risco.set_value("arrojado")
    next(b for b in app.button if "Salvar" in b.label).click().run(timeout=30)
    assert not app.exception
    _, politica, _ = falso.salvos[-1]
    assert politica["risk_profile"]["source"] == "manual"
    assert politica["objective"]["source"] == "entrevista"  # intocado


def test_formulario_de_aba_velha_avisa_nao_apaga_e_volta_ao_gravado(monkeypatch):
    import datetime as dt
    t0 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    vazio = dataclasses.replace(_registro(), updated_at=t0)
    falso = _RepoFalso(monkeypatch, repo.Estado(rascunho=vazio))
    app = _rodar()
    app.radio[0].set_value(tela._MODO_FORM).run(timeout=30)
    assert not app.exception

    # Outra aba grava o objetivo depois que este formulário nasceu.
    com_objetivo, _ = pol.aplicar({}, {"objective": "aposentadoria"}, fonte="manual")
    falso.estado = repo.Estado(rascunho=dataclasses.replace(
        _registro(politica=com_objetivo), updated_at=t0 + dt.timedelta(seconds=5)))

    risco = next(s for s in app.selectbox if s.label.startswith("Perfil de risco"))
    risco.set_value("arrojado")
    next(b for b in app.button if "Salvar" in b.label).click().run(timeout=30)
    assert not app.exception
    assert falso.salvos == []
    assert any(apr.RASCUNHO_MUDOU in w.value for w in app.warning)
    objetivo = next(s for s in app.selectbox if s.label.startswith("Objetivo principal"))
    assert objetivo.value == "aposentadoria"

    # Recarregado, o formulário grava sobre o que a outra aba salvou.
    risco = next(s for s in app.selectbox if s.label.startswith("Perfil de risco"))
    risco.set_value("arrojado")
    next(b for b in app.button if "Salvar" in b.label).click().run(timeout=30)
    assert not app.exception
    _, politica, _ = falso.salvos[-1]
    assert pol.valor(politica, "objective") == "aposentadoria"
    assert pol.valor(politica, "risk_profile") == "arrojado"


def test_entrevista_mostra_o_que_a_ia_ve_e_manda_o_perfil(monkeypatch):
    _RepoFalso(monkeypatch, repo.Estado(rascunho=_registro()))
    perfil = "- Renda média mensal: R$ 10.250,00 (estável)."
    monkeypatch.setattr(tela, "_contexto", _CONTEXTO_REAL)
    monkeypatch.setattr(tela, "_perfil_financeiro", lambda: perfil)
    monkeypatch.setattr("core.investimentos.get_carteira", lambda: {})
    monkeypatch.setattr("core.metas.get_metas", lambda: {})
    capturado = {}

    def _etapa(p, h, r, **k):
        capturado.update(k)
        return ent.Etapa(politica=p, pergunta="Quanto quer aportar?")
    monkeypatch.setattr(ent, "proxima_etapa", _etapa)
    app = _rodar()
    assert not app.exception
    painel = next(e for e in app.expander
                  if e.label == "📊 O que a IA vê das suas finanças")
    assert any(r"R\$ 10.250,00" in md.value for md in painel.markdown)

    app.chat_input[0].set_value("quero aportar").run(timeout=30)
    assert not app.exception
    assert capturado["contexto"].startswith("PERFIL FINANCEIRO do usuário")
    assert perfil in capturado["contexto"]


def test_sem_perfil_o_painel_avisa_e_o_contexto_nao_leva_bloco(monkeypatch):
    _RepoFalso(monkeypatch, repo.Estado(rascunho=_registro()))
    app = _rodar()
    assert not app.exception
    painel = next(e for e in app.expander
                  if e.label == "📊 O que a IA vê das suas finanças")
    assert "Sem lançamentos reais" in painel.caption[0].value


def test_contexto_leva_o_bloco_de_mercado_por_ultimo(monkeypatch):
    monkeypatch.setattr(tela, "_perfil_financeiro", lambda: "- Renda: R$ 1,00.")
    monkeypatch.setattr("core.investimentos.get_carteira", lambda: {})
    monkeypatch.setattr("core.metas.get_metas", lambda: {})
    ctx = _CONTEXTO_REAL()
    assert ctx.startswith("PERFIL FINANCEIRO do usuário")
    assert ctx.endswith("CONTEXTO DE MERCADO: Selic 13,75% em 2026")


def test_contexto_de_mercado_que_falha_e_nomeado(monkeypatch):
    def quebra():
        raise RuntimeError("banco fora")
    monkeypatch.setattr(tela, "_contexto_mercado", quebra)
    monkeypatch.setattr("core.investimentos.get_carteira", lambda: {})
    monkeypatch.setattr("core.metas.get_metas", lambda: {})
    assert "CONTEXTO DE MERCADO: falha ao montar (banco fora)." in _CONTEXTO_REAL()
