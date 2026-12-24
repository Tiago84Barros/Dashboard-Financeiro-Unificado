"""🎯 Estratégia de Investimentos, na web.

Banco SQLite em memória com a tabela da migration 076 e um dono sintético; a
IA é simulada (nada chama provedor pago) e o contexto de mercado e o resumo
do Controle Financeiro são trocados por texto fixo. Confere que as rotas usam
as MESMAS funções de ``core.estrategia`` do Streamlit, como o dono
configurado; que a leitura traz o que a tela antiga mostra; que toda escrita
confere o rascunho aberto (aba velha não grava por cima); que o formulário
converte os valores como os widgets do Streamlit; que toda rota POST exige o
token e recusa campo a mais; e que falha do banco sai em frase neutra.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

import api.configuracoes_estrategia as est
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import llm_estrategia as entrevista
from core.config import settings
from core.estrategia import politica as pol
from core.estrategia import repositorio as repo

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "88888888-8888-8888-8888-888888888888"
BASE = "/api/configuracoes/estrategia"

MINIMOS = {
    "objective": "crescimento_patrimonial",
    "time_horizon": "muito_longo",
    "risk_profile": "arrojado",
    "liquidity_need": "baixa",
    "predominant_strategy": "crescimento",
    "asset_class_targets": {"renda_fixa": 10, "acoes_br": 50, "fiis": 10,
                            "exterior": 30},
}


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)


@pytest.fixture
def banco(monkeypatch):
    # A rota roda em outra thread: uma conexão só, compartilhada.
    eng = create_engine("sqlite:///:memory:", poolclass=StaticPool,
                        connect_args={"check_same_thread": False})
    with eng.begin() as conn:
        conn.execute(text("""
            CREATE TABLE investment_policies (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                version INTEGER NOT NULL, schema_version TEXT NOT NULL,
                status TEXT NOT NULL,
                policy_json TEXT NOT NULL DEFAULT '{}',
                interview_json TEXT NOT NULL DEFAULT '[]',
                completion_pct REAL NOT NULL DEFAULT 0,
                completed_at TEXT, created_at TEXT, updated_at TEXT,
                UNIQUE (user_id, version))
        """))
    real = repo._resolve_engine
    monkeypatch.setattr(repo, "_resolve_engine",
                        lambda engine=None: real(engine) if engine else eng)
    return eng


@pytest.fixture
def ia(monkeypatch):
    """IA simulada: registra o que recebeu e devolve uma etapa fixa."""
    chamadas: list[dict] = []
    monkeypatch.setattr(entrevista, "llm_disponivel", lambda: True)
    monkeypatch.setattr(entrevista, "provedores_disponiveis", lambda: ["provedor_teste"])

    def proxima(politica, historico, resposta, *, contexto="", chat=None):
        chamadas.append({"resposta": resposta, "contexto": contexto,
                         "historico": list(historico)})
        nova, _erros = pol.aplicar(politica, {"risk_profile": "arrojado"}, fonte="entrevista")
        return entrevista.Etapa(politica=nova, aplicados=("risk_profile",),
                                pergunta="Qual o seu horizonte?")
    monkeypatch.setattr(entrevista, "proxima_etapa", proxima)
    monkeypatch.setattr(est, "_perfil_financeiro", lambda: "")
    monkeypatch.setattr(est, "_contexto_mercado", lambda: "MERCADO TESTE")
    return chamadas


def _estado(banco):
    return repo.carregar(engine=banco, owner_id=DONO)


def _iniciar() -> str:
    r = cliente.post(f"{BASE}/iniciar", json={}, headers=COM_TOKEN)
    assert r.status_code == 200, r.text
    return r.json()["rascunho_id"]


def _rev() -> str | None:
    """A revisão do rascunho que a tela está mostrando agora."""
    return cliente.get(BASE).json()["rascunho"]["revisao"]


# -- leitura -----------------------------------------------------------------------

def test_sem_estrategia_mostra_nao_iniciada(banco, ia):
    r = cliente.get(BASE)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["tabela_ausente"] is False
    assert corpo["situacao"]["status"] == pol.NOT_STARTED
    assert corpo["situacao"]["rotulo_progresso"] == "Configuração da estratégia: 0% concluída"
    assert corpo["rascunho"] is None and corpo["vigente"] is None
    assert corpo["texto_ia"] is None


def test_tabela_ausente_vira_aviso_e_nao_erro(monkeypatch):
    monkeypatch.setattr(repo, "carregar", lambda **_k: repo.Estado(tabela_ausente=True))
    corpo = cliente.get(BASE).json()
    assert corpo["tabela_ausente"] is True
    assert corpo["info"] == est.TABELA_AUSENTE
    assert "migration 076" in corpo["avisos"][0]


def test_falha_do_banco_sai_em_frase_neutra(monkeypatch):
    def quebra(**_k):
        raise RuntimeError("senha=segredo host interno")
    monkeypatch.setattr(repo, "carregar", quebra)
    r = cliente.get(BASE)
    assert r.status_code == 503
    assert r.json()["detail"] == est.FALHA_LEITURA


def test_sem_dono_configurado_e_503(monkeypatch, banco):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    assert cliente.get(BASE).status_code == 503
    assert cliente.post(f"{BASE}/iniciar", json={}, headers=COM_TOKEN).status_code == 503


# -- ciclo de vida -----------------------------------------------------------------

def test_iniciar_e_idempotente_e_grava_para_o_dono(banco, ia):
    rid = _iniciar()
    assert _iniciar() == rid
    estado = _estado(banco)
    assert estado.rascunho.id == rid
    corpo = cliente.get(BASE).json()
    ras = corpo["rascunho"]
    assert ras["id"] == rid
    assert ras["minimos_completos"] is False
    assert ras["rotulo_descartar"] == "Descartar rascunho"
    assert [c["chave"] for c in ras["campos"]] == [c.chave for c in pol.CAMPOS]
    assert ras["classes"] == [{"chave": k, "nome": n} for k, n in pol.CLASSES]
    # Sem conversa ainda: a abertura do roteiro, como no Streamlit.
    msgs = ras["entrevista"]["mensagens"]
    assert msgs == [{"papel": "assistant", "texto": entrevista.abertura({})}]
    assert corpo["detalhes"] == ["Provedores de IA da entrevista: provedor_teste"]
    assert corpo["texto_ia"]["rascunho"] is True


def test_mensagem_grava_resposta_e_pergunta_com_o_contexto(banco, ia):
    rid = _iniciar()
    r = cliente.post(f"{BASE}/mensagem", json={"rascunho_id": rid, "texto": " sou arrojado "},
                     headers=COM_TOKEN)
    assert r.status_code == 200, r.text
    assert r.json()["recado"]["tipo"] == "success"
    assert ia[0]["resposta"] == "sou arrojado"
    assert "MERCADO TESTE" in ia[0]["contexto"]
    rascunho = _estado(banco).rascunho
    assert pol.valor(rascunho.politica, "risk_profile") == "arrojado"
    papeis = [m["role"] for m in rascunho.entrevista]
    assert papeis == ["assistant", "user", "assistant"]
    assert rascunho.entrevista[-1]["content"].endswith("Qual o seu horizonte?")


def test_mensagem_sem_ia_e_recusada(banco, ia, monkeypatch):
    rid = _iniciar()
    monkeypatch.setattr(entrevista, "llm_disponivel", lambda: False)
    r = cliente.post(f"{BASE}/mensagem", json={"rascunho_id": rid, "texto": "oi"},
                     headers=COM_TOKEN)
    assert r.status_code == 422
    assert r.json()["detail"] == est.SEM_IA
    corpo = cliente.get(BASE).json()
    assert corpo["avisos"] == ["Nenhum provedor de IA configurado para a entrevista "
                               "da estratégia."]
    assert corpo["detalhes"] == []
    assert not ia


def test_mensagem_no_limite_de_turnos_e_recusada(banco, ia, monkeypatch):
    rid = _iniciar()
    monkeypatch.setattr(entrevista, "MAX_TURNOS", 1)
    ok = cliente.post(f"{BASE}/mensagem", json={"rascunho_id": rid, "texto": "um"},
                      headers=COM_TOKEN)
    assert ok.status_code == 200
    r = cliente.post(f"{BASE}/mensagem", json={"rascunho_id": rid, "texto": "dois"},
                     headers=COM_TOKEN)
    assert r.status_code == 422
    assert "limite de 1 respostas" in r.json()["detail"]
    assert cliente.get(BASE).json()["rascunho"]["entrevista"]["limite_atingido"] is True


def test_respostas_convertem_como_os_widgets_e_concluem(banco, ia):
    rid = _iniciar()
    r = cliente.post(f"{BASE}/respostas", json={"rascunho_id": rid, "revisao": _rev(), "valores": MINIMOS},
                     headers=COM_TOKEN)
    assert r.status_code == 200, r.text
    assert r.json()["recado"] == {"tipo": "success", "texto": "6 resposta(s) atualizada(s)."}
    # O mesmo envio de novo não muda nada.
    r = cliente.post(f"{BASE}/respostas", json={"rascunho_id": rid, "revisao": _rev(), "valores": MINIMOS},
                     headers=COM_TOKEN)
    assert r.json()["recado"] == {"tipo": "info", "texto": "Nenhuma resposta mudou."}
    rascunho = _estado(banco).rascunho
    assert pol.preenchido(rascunho.politica, "asset_class_targets")
    assert rascunho.politica["objective"]["source"] == "manual"

    r = cliente.post(f"{BASE}/concluir", json={"rascunho_id": rid}, headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json()["recado"]["texto"].startswith("Estratégia concluída (versão 1).")
    estado = _estado(banco)
    assert estado.rascunho is None and estado.vigente.status == pol.COMPLETED
    vig = cliente.get(BASE).json()["vigente"]
    assert vig["versao"] == 1 and vig["precisa_revisao"] is False
    assert vig["respostas"]


def test_vazio_remove_e_lista_vazia_so_conta_se_ja_era_nenhum(banco, ia):
    rid = _iniciar()
    cliente.post(f"{BASE}/respostas", headers=COM_TOKEN, json={
        "rascunho_id": rid, "revisao": _rev(),
        "valores": {"objective": "crescimento_patrimonial", "secondary_objectives": []}})
    politica = _estado(banco).rascunho.politica
    assert pol.valor(politica, "objective") == "crescimento_patrimonial"
    assert pol.valor(politica, "secondary_objectives") is None
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN, json={
        "rascunho_id": rid, "revisao": _rev(), "valores": {"objective": None}})
    assert r.json()["recado"]["texto"] == "1 resposta(s) atualizada(s)."
    assert pol.valor(_estado(banco).rascunho.politica, "objective") is None


def test_alocacao_que_nao_soma_100_nao_grava(banco, ia):
    rid = _iniciar()
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN, json={
        "rascunho_id": rid, "revisao": _rev(),
        "valores": {"asset_class_targets": {"renda_fixa": 10, "acoes_br": None}}})
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert "precisam somar 100%" in r.json()["erros"][0]
    assert pol.valor(_estado(banco).rascunho.politica, "asset_class_targets") is None


@pytest.mark.parametrize("campo,valor", [
    ("objective", 3), ("income_needed_now", "sim"), ("time_horizon_years", True),
    ("secondary_objectives", "renda"), ("asset_class_targets", [10]),
])
def test_tipo_errado_e_422(banco, ia, campo, valor):
    rid = _iniciar()
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN,
                     json={"rascunho_id": rid, "revisao": _rev(), "valores": {campo: valor}})
    assert r.status_code == 422


def test_campo_desconhecido_e_422(banco, ia):
    rid = _iniciar()
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN,
                     json={"rascunho_id": rid, "revisao": _rev(), "valores": {"campo_teste": "x"}})
    assert r.status_code == 422
    assert r.json()["detail"] == est.CAMPO_DESCONHECIDO


def test_concluir_incompleto_devolve_o_que_falta(banco, ia):
    rid = _iniciar()
    r = cliente.post(f"{BASE}/concluir", json={"rascunho_id": rid}, headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json()["ok"] is False and r.json()["erros"]
    assert _estado(banco).rascunho is not None


def test_aba_velha_nao_grava_conclui_nem_descarta(banco, ia):
    rid = _iniciar()
    velho = "00000000-0000-0000-0000-000000000000"
    for rota, corpo in [("mensagem", {"texto": "oi"}), ("respostas", {"revisao": None, "valores": {}}),
                        ("concluir", {}), ("descartar", {"confirmar": True})]:
        r = cliente.post(f"{BASE}/{rota}", json={"rascunho_id": velho, **corpo},
                         headers=COM_TOKEN)
        assert r.status_code == 422, rota
        assert r.json()["detail"] == est.RASCUNHO_VELHO
    assert _estado(banco).rascunho.id == rid
    assert not ia


def test_entrevista_nao_apaga_o_que_outra_aba_salvou_enquanto_a_ia_pensava(banco, ia, monkeypatch):
    rid = _iniciar()
    lenta = entrevista.proxima_etapa

    def outra_aba_salva_no_meio(politica, historico, resposta, *, contexto="", chat=None):
        r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN,
                         json={"rascunho_id": rid, "revisao": _rev(), "valores": {"objective": "aposentadoria"}})
        assert r.status_code == 200, r.text
        return lenta(politica, historico, resposta, contexto=contexto, chat=chat)
    monkeypatch.setattr(entrevista, "proxima_etapa", outra_aba_salva_no_meio)

    r = cliente.post(f"{BASE}/mensagem", json={"rascunho_id": rid, "texto": "sou arrojado"},
                     headers=COM_TOKEN)
    assert r.status_code == 422
    assert r.json()["detail"] == est.RASCUNHO_MUDOU
    rascunho = _estado(banco).rascunho
    assert pol.valor(rascunho.politica, "objective") == "aposentadoria"
    assert pol.valor(rascunho.politica, "risk_profile") is None


def test_formulario_sobre_leitura_velha_nao_grava(banco, ia, monkeypatch):
    rid = _iniciar()
    ler = repo.carregar
    velho = ler()
    cliente.post(f"{BASE}/respostas", headers=COM_TOKEN,
                 json={"rascunho_id": rid, "revisao": _rev(), "valores": {"objective": "aposentadoria"}})
    monkeypatch.setattr(repo, "carregar", lambda **_kw: velho)
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN,
                     json={"rascunho_id": rid, "revisao": _rev(), "valores": {"risk_profile": "arrojado"}})
    assert r.status_code == 422
    assert r.json()["detail"] == est.RASCUNHO_MUDOU
    monkeypatch.setattr(repo, "carregar", ler)
    rascunho = _estado(banco).rascunho
    assert pol.valor(rascunho.politica, "objective") == "aposentadoria"
    assert pol.valor(rascunho.politica, "risk_profile") is None


def test_formulario_de_aba_velha_nao_apaga_o_que_outra_aba_salvou(banco, ia):
    rid = _iniciar()
    revisao_da_aba_a = _rev()
    # A aba B salva o objetivo.
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN, json={
        "rascunho_id": rid, "revisao": _rev(), "valores": {"objective": "aposentadoria"}})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert _rev() != revisao_da_aba_a
    # A aba A, que ainda mostra o objetivo vazio, muda só o perfil e salva tudo.
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN, json={
        "rascunho_id": rid, "revisao": revisao_da_aba_a,
        "valores": {"objective": None, "risk_profile": "arrojado"}})
    assert r.status_code == 422
    assert r.json()["detail"] == est.RASCUNHO_MUDOU
    politica = _estado(banco).rascunho.politica
    assert pol.valor(politica, "objective") == "aposentadoria"
    assert pol.valor(politica, "risk_profile") is None
    # Recarregada, a aba A grava sobre a revisão atual.
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN, json={
        "rascunho_id": rid, "revisao": _rev(),
        "valores": {"objective": "aposentadoria", "risk_profile": "arrojado"}})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert pol.valor(_estado(banco).rascunho.politica, "risk_profile") == "arrojado"


def test_respostas_sem_revisao_e_422(banco, ia):
    rid = _iniciar()
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN,
                     json={"rascunho_id": rid, "valores": {"objective": "aposentadoria"}})
    assert r.status_code == 422
    assert pol.valor(_estado(banco).rascunho.politica, "objective") is None


def test_descartar_exige_confirmacao_e_preserva_a_vigente(banco, ia):
    rid = _iniciar()
    cliente.post(f"{BASE}/respostas", json={"rascunho_id": rid, "revisao": _rev(), "valores": MINIMOS},
                 headers=COM_TOKEN)
    cliente.post(f"{BASE}/concluir", json={"rascunho_id": rid}, headers=COM_TOKEN)
    edicao = _iniciar()
    assert edicao != rid
    corpo = cliente.get(BASE).json()
    assert corpo["rascunho"]["rotulo_descartar"] == "Descartar esta edição"
    assert corpo["situacao"]["editando_versao"] == 2
    # A edição nasce como cópia da vigente.
    assert pol.valor(_estado(banco).rascunho.politica, "objective") == "crescimento_patrimonial"

    sem = cliente.post(f"{BASE}/descartar", json={"rascunho_id": edicao}, headers=COM_TOKEN)
    assert sem.status_code == 422
    r = cliente.post(f"{BASE}/descartar", json={"rascunho_id": edicao, "confirmar": True},
                     headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json()["recado"]["texto"] == ("Rascunho descartado. A versão concluída "
                                           "continua valendo.")
    estado = _estado(banco)
    assert estado.rascunho is None and estado.vigente.version == 1


# -- segurança ---------------------------------------------------------------------

@pytest.mark.parametrize("rota,corpo", [
    ("iniciar", {}), ("mensagem", {"rascunho_id": "abc", "texto": "oi"}),
    ("respostas", {"rascunho_id": "abc", "valores": {}}),
    ("concluir", {"rascunho_id": "abc"}),
    ("descartar", {"rascunho_id": "abc", "confirmar": True}),
])
def test_post_sem_token_e_recusado(banco, ia, rota, corpo):
    r = cliente.post(f"{BASE}/{rota}", json=corpo)
    assert r.status_code == 403
    assert _estado(banco).rascunho is None


@pytest.mark.parametrize("rota,corpo", [
    ("iniciar", {"extra": 1}),
    ("mensagem", {"rascunho_id": "abc", "texto": "oi", "user_id": DONO}),
    ("concluir", {"rascunho_id": "abc", "owner_id": DONO}),
    ("concluir", {"rascunho_id": "../x"}),
    ("mensagem", {"rascunho_id": "abc", "texto": ""}),
    ("respostas", {"rascunho_id": "abc", "valores": {"Objective": "x"}}),
])
def test_corpo_fora_do_formato_e_422(banco, ia, rota, corpo):
    r = cliente.post(f"{BASE}/{rota}", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422


def test_entrevista_leva_o_aviso_da_ia_gratuita(banco, ia, monkeypatch):
    from core import llm_b3
    monkeypatch.setattr(llm_b3, "aviso_ia_gratuita", lambda: "AVISO")
    _iniciar()
    assert cliente.get(BASE).json()["rascunho"]["entrevista"]["aviso_ia"] == "AVISO"
    monkeypatch.setattr(entrevista, "llm_disponivel", lambda: False)
    assert cliente.get(BASE).json()["rascunho"]["entrevista"]["aviso_ia"] is None
