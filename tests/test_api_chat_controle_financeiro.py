"""Chats do Controle Financeiro na API web (etapa 8). Dado sintético; LLM e banco simulados.

Confere as travas da escrita (token, corpo), que a API refaz os mesmos insumos
da tela do Streamlit, a mesma chave de conversa (as duas telas veem a mesma
conversa), o histórico gravado só no sucesso e que fonte que falha fica de
fora do contexto sem derrubar o chat.
"""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api.chat_controle_financeiro as ccf
import api.chat_payload as cp
import api.controle_financeiro_payload as cfp
import core.cartao_credito as cc
import core.chat_controle_financeiro_fluxo as fluxo_cf
from api import seguranca_escrita
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import chat_carteira_fluxo as fluxo
from core import chat_repository, llm_b3
from tests.test_api_controle_financeiro_cartao_equivalencia import (
    ESCOLHA_VAZIA,
    ESCOLHAS,
    _fatura,
    _filtrado,
)

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "dono-sintetico"
ANO, MES = 2026, 5
DADOS_MES = {"data_source": "real", "receitas": 1000.0, "despesas": 400.0}
HISTORICO = [{"ano": 2026, "mes": 5, "receitas": 1000.0, "despesas": 400.0,
              "aportes": 150.0}]
HIST_ANUAL = {"anos": [2025, 2026], "por_ano": {}}
EVOLUCAO = {"fluxo_mensal": [{"ano": 2026, "mes": 5, "aporte": 150.0}]}
CHAVE_PESSOAL = fluxo_cf.chave_pessoal(ANO, MES, "real")
REF = {"ref_ano": 2026, "ref_mes": 12}


@pytest.fixture(autouse=True)
def _sem_pendentes(monkeypatch):
    monkeypatch.setattr(cp, "_pendentes", {})


@pytest.fixture
def banco(monkeypatch):
    salvo: dict = {"conversas": {}, "uids": []}

    def load(conversa, *, uid=None):
        salvo["uids"].append(uid)
        return list(salvo["conversas"].get(conversa, []))

    def save(conversa, mensagens, *, uid=None):
        salvo["uids"].append(uid)
        salvo["conversas"][conversa] = list(mensagens)

    def clear(conversa, *, uid=None):
        salvo["uids"].append(uid)
        salvo["conversas"].pop(conversa, None)

    monkeypatch.setattr(chat_repository, "load", load)
    monkeypatch.setattr(chat_repository, "save", save)
    monkeypatch.setattr(chat_repository, "clear", clear)
    return salvo


@pytest.fixture
def chat(monkeypatch, banco):
    """Fontes, provedor e fluxo simulados; devolve o que o fluxo recebeu."""
    visto: dict = {"fatura": _fatura()}
    monkeypatch.setattr(cp, "settings", SimpleNamespace(OWNER_USER_ID=DONO))
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)
    monkeypatch.setattr(cfp, "get_controle", lambda a, m: dict(DADOS_MES))
    monkeypatch.setattr(cfp, "get_cashflow_mensal_estrito", lambda: list(HISTORICO))
    monkeypatch.setattr(cfp, "get_historico_anual", lambda: dict(HIST_ANUAL))
    monkeypatch.setattr(cfp, "get_gastos_categoria_anual_estrito",
                        lambda a: [{"categoria": "Mercado", "ano": a, "total": 10.0}])
    monkeypatch.setattr(cfp, "get_gastos_cartao_mensal_estrito",
                        lambda a: [{"ano": a, "mes": 1, "total": float(a - 2000)}])
    monkeypatch.setattr(ccf, "get_evolucao_patrimonial", lambda: dict(EVOLUCAO))
    monkeypatch.setattr(cfp, "get_transacoes_cartao_credito_estrito", lambda: visto["fatura"])

    def contexto_pessoal(pergunta, **insumos):
        visto.update(pergunta=pergunta, insumos=insumos)
        return "CONTEXTO PESSOAL", {}

    def contexto_cartao(pergunta, df, df_all, rotulo):
        visto.update(pergunta=pergunta, df=df, df_all=df_all, rotulo=rotulo)
        return "CONTEXTO CARTAO", {}

    def responder(context, history, pergunta):
        visto.update(contexto=context, anterior=list(history),
                     interativo=llm_b3._sessao_interativa())
        return f"resposta a {pergunta}", [{"tipo": "grafico"}], "aviso sintético"

    monkeypatch.setattr(fluxo_cf, "contexto_pessoal", contexto_pessoal)
    monkeypatch.setattr(fluxo_cf, "contexto_cartao", contexto_cartao)
    monkeypatch.setattr(fluxo_cf, "responder_pessoal", responder)
    monkeypatch.setattr(fluxo_cf, "responder_cartao", responder)
    return visto


def _pessoal(texto="Onde gastei mais?", **extra):
    return cliente.post("/api/chat/controle-financeiro/mensagem",
                        json={"pergunta": texto, "ano": ANO, "mes": MES, **extra},
                        headers=COM_TOKEN)


def _cartao(pergunta="Quanto gastei?", **filtros):
    return cliente.post("/api/chat/cartao-credito/mensagem",
                        json={"pergunta": pergunta, **REF, **filtros}, headers=COM_TOKEN)


ROTAS_POST = [
    ("/api/chat/controle-financeiro/mensagem", {"pergunta": "oi", "ano": ANO, "mes": MES}),
    ("/api/chat/controle-financeiro/limpar", {"ano": ANO, "mes": MES}),
    ("/api/chat/cartao-credito/mensagem", {"pergunta": "oi", **REF}),
    ("/api/chat/cartao-credito/limpar", dict(REF)),
]


@pytest.mark.parametrize("rota,corpo", ROTAS_POST)
def test_post_sem_token_leva_403(chat, banco, rota, corpo):
    for cabecalhos in ({}, {CABECALHO: "errado"}):
        r = cliente.post(rota, json=corpo, headers=cabecalhos)
        assert r.status_code == 403
        assert r.json() == {"detail": seguranca_escrita.RECUSADO}
    assert banco["conversas"] == {} and banco["uids"] == []
    assert "pergunta" not in chat


@pytest.mark.parametrize("corpo", [
    {"pergunta": "", "ano": ANO, "mes": MES},
    {"pergunta": "x" * 4001, "ano": ANO, "mes": MES},
    {"pergunta": "oi", "ano": ANO, "mes": MES, "user_id": "outro"},
    {"pergunta": "oi", "ano": ANO, "mes": 13},
    {"pergunta": "oi", "ano": 1999, "mes": MES},
    {"pergunta": "oi", "mes": MES},
    {"pergunta": "oi", "ano": "dois mil", "mes": MES},
])
def test_corpo_invalido_do_pessoal_leva_422(chat, banco, corpo):
    r = cliente.post("/api/chat/controle-financeiro/mensagem", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert "pergunta" not in chat and banco["conversas"] == {}


@pytest.mark.parametrize("extra", [
    {"user_id": "outro"},
    {"ano": "sempre"},
    {"mes": 0},
    {"valor_minimo": -1},
    {"final": "x" * 201},
    {"ref_mes": 13},
])
def test_corpo_invalido_do_cartao_leva_422(chat, banco, extra):
    r = _cartao(**extra)
    assert r.status_code == 422
    assert "pergunta" not in chat and banco["conversas"] == {}


@pytest.mark.parametrize("query", ["ano=2026&mes=13", "ano=1999&mes=5", "mes=5"])
def test_get_do_pessoal_valida_o_mes(chat, query):
    assert cliente.get(f"/api/chat/controle-financeiro?{query}").status_code == 422


@pytest.mark.parametrize("query", ["ref_ano=2026&ref_mes=12&ano=sempre",
                                   "ref_ano=2026&ref_mes=12&mes=13",
                                   "ref_ano=2026&ref_mes=12&valor_minimo=-1",
                                   "ref_ano=2026"])
def test_get_do_cartao_valida_os_filtros(chat, query):
    assert cliente.get(f"/api/chat/cartao-credito?{query}").status_code == 422


# ── Analista Financeiro Pessoal ──────────────────────────────────────────────

def test_get_do_pessoal_devolve_textos_do_fluxo_e_a_memoria(chat, banco):
    banco["conversas"][CHAVE_PESSOAL] = [{"role": "user", "content": "antes"},
                                         {"role": "assistant", "content": "ok"}]
    out = cliente.get(f"/api/chat/controle-financeiro?ano={ANO}&mes={MES}").json()
    assert out["titulo"] == fluxo_cf.TITULO_PESSOAL
    assert out["intro"] == fluxo_cf.INTRO_PESSOAL and "<" not in out["intro"]
    assert out["sugestoes"] == fluxo_cf.SUGESTOES_PESSOAL
    assert out["placeholder"] == fluxo_cf.PLACEHOLDER_PESSOAL
    assert out["espera"] == fluxo_cf.ESPERA_PESSOAL
    assert out["tem_posicoes"] is True and out["disponivel"] is True
    assert out["lembradas"] == 2 and out["aviso_memoria"] is None
    assert banco["uids"] == [DONO]


def test_pessoal_sem_provedor_mostra_o_aviso(chat, monkeypatch):
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    out = cliente.get(f"/api/chat/controle-financeiro?ano={ANO}&mes={MES}").json()
    assert out["disponivel"] is False
    assert out["mensagem_indisponivel"] == fluxo.SEM_PROVEDOR
    r = _pessoal()
    assert r.status_code == 503 and r.json()["detail"] == fluxo.SEM_PROVEDOR
    assert "pergunta" not in chat


def test_pessoal_recebe_os_mesmos_insumos_da_tela_e_grava(chat, banco):
    banco["conversas"][CHAVE_PESSOAL] = [{"role": "user", "content": "antes"},
                                         {"role": "assistant", "content": "ok"}]
    r = _pessoal("Onde gastei mais?")
    assert r.status_code == 200
    assert r.json() == {"resposta": "resposta a Onde gastei mais?",
                        "aviso_ancoragem": "aviso sintético",
                        "aviso_memoria": None, "lembradas": 4}
    ins = chat["insumos"]
    assert ins["dados_mes"] == DADOS_MES
    assert ins["historico"] == HISTORICO and ins["hist_anual"] == HIST_ANUAL
    assert ins["evolucao"] == EVOLUCAO
    assert ins["ano_ref"] == ANO and ins["mes_ref"] == MES
    assert ins["gastos_categoria_anual"] == [{"categoria": "Mercado", "ano": ANO, "total": 10.0}]
    # Cartão por ano: um item por ano do histórico anual e "todos" com a soma das listas.
    assert set(ins["gastos_cartao"]) == {"todos", "2025", "2026"}
    assert ins["gastos_cartao"]["todos"] == ins["gastos_cartao"]["2025"] + ins["gastos_cartao"]["2026"]
    from core.controle_financeiro_painel import aporte_do_mes
    assert ins["investido_mes"] == aporte_do_mes(HISTORICO, ANO, MES)
    assert chat["contexto"] == "CONTEXTO PESSOAL"
    assert chat["anterior"] == [{"role": "user", "content": "antes"},
                                {"role": "assistant", "content": "ok"}]
    assert chat["interativo"] is True
    assert banco["conversas"][CHAVE_PESSOAL][-2:] == [
        {"role": "user", "content": "Onde gastei mais?"},
        {"role": "assistant", "content": "resposta a Onde gastei mais?"}]
    assert set(banco["uids"]) == {DONO}


def test_fonte_secundaria_que_falha_nao_derruba_o_pessoal(chat, monkeypatch, caplog):
    def quebra(*a, **k):
        raise RuntimeError("fonte-privada")

    for nome in ("get_cashflow_mensal_estrito", "get_historico_anual",
                 "get_gastos_categoria_anual_estrito", "get_gastos_cartao_mensal_estrito"):
        monkeypatch.setattr(cfp, nome, quebra)
    monkeypatch.setattr(ccf, "get_evolucao_patrimonial", quebra)
    caplog.set_level("WARNING", logger="api")
    assert _pessoal().status_code == 200
    ins = chat["insumos"]
    # Fluxo de caixa que falhou fica None, não []: o contexto diz que não leu
    # (achado do Codex no PR #905), em vez de aporte R$ 0,00.
    assert ins["historico"] is None
    assert ins["hist_anual"] is None and ins["evolucao"] is None
    assert ins["gastos_categoria_anual"] is None
    assert ins["gastos_cartao"] == {"todos": [], str(ANO): None}
    assert ins["investido_mes"] is None
    for reg in caplog.records:
        assert reg.exc_info is None
        assert "fonte-privada" not in reg.getMessage()


def test_fluxo_que_falha_chega_ao_contexto_como_nao_lido(chat, monkeypatch):
    """Com o contexto real: fonte que falha é nomeada, nunca vira zero ou "sem dado"."""
    def quebra(*a, **k):
        raise RuntimeError("fonte-privada")

    for nome in ("get_cashflow_mensal_estrito", "get_historico_anual",
                 "get_gastos_categoria_anual_estrito", "get_gastos_cartao_mensal_estrito"):
        monkeypatch.setattr(cfp, nome, quebra)
    monkeypatch.setattr(ccf, "get_evolucao_patrimonial", quebra)

    def contexto(pergunta, **insumos):
        # Os insumos que a API montou, no construtor real do contexto.
        from core.llm_context_financeiro import build_financas_chat_context
        texto, meta = build_financas_chat_context(user_question=pergunta, **insumos)
        chat["contexto_real"] = texto
        return texto, meta

    monkeypatch.setattr(fluxo_cf, "contexto_pessoal", contexto)
    assert _pessoal().status_code == 200
    texto = chat["contexto_real"]
    assert "Investimentos/aportes no mês: R$ 0,00" not in texto
    assert "Investimentos/aportes no mês: não informado" in texto
    assert "Taxa de poupança: não calculada" in texto
    for falha in ("Despesas anuais por categoria indisponíveis",
                  "Comparativo ano a ano indisponível",
                  f"Pagamentos de cartão de {ANO} indisponíveis",
                  "Patrimônio investido indisponível"):
        assert falha in texto
    assert "Sem despesas anuais por categoria." not in texto


def test_fonte_base_que_falha_leva_503(chat, banco, monkeypatch):
    def quebra(*a, **k):
        raise RuntimeError("base-privada")

    monkeypatch.setattr(cfp, "get_controle", quebra)
    r = _pessoal()
    assert r.status_code == 503 and r.json()["detail"] == cfp.FONTE_BASE_INDISPONIVEL
    assert "base-privada" not in r.text
    assert "pergunta" not in chat and banco["conversas"] == {}
    g = cliente.get(f"/api/chat/controle-financeiro?ano={ANO}&mes={MES}")
    assert g.status_code == 503


def test_falha_do_provedor_nao_grava_e_nao_vaza_detalhe(chat, banco, monkeypatch, caplog):
    def quebra(*a, **k):
        raise RuntimeError("segredo-do-provedor")

    monkeypatch.setattr(fluxo_cf, "responder_pessoal", quebra)
    caplog.set_level("WARNING", logger="api")
    r = _pessoal()
    assert r.status_code == 503
    assert r.json()["detail"] == fluxo.FALHA_RESPOSTA
    assert "segredo" not in r.text
    assert banco["conversas"] == {}
    for reg in caplog.records:
        assert reg.exc_info is None
        assert "segredo" not in reg.getMessage()


def test_limpar_pessoal_apaga_so_a_conversa_do_mes(chat, banco):
    outra = fluxo_cf.chave_pessoal(ANO, MES - 1, "real")
    banco["conversas"][CHAVE_PESSOAL] = [{"role": "user", "content": "x"}]
    banco["conversas"][outra] = [{"role": "user", "content": "y"}]
    r = cliente.post("/api/chat/controle-financeiro/limpar", json={"ano": ANO, "mes": MES},
                     headers=COM_TOKEN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert CHAVE_PESSOAL not in banco["conversas"] and outra in banco["conversas"]


# ── Analista Financeiro do Cartão ────────────────────────────────────────────

def _corpo(escolha) -> dict:
    ano, mes, final, categoria, tipo, texto, parceladas, valor_minimo = escolha
    corpo = {"final": final, "categoria": categoria, "tipo": tipo, "texto": texto,
             "parceladas": parceladas, "valor_minimo": valor_minimo}
    if ano is not None:
        corpo["ano"] = ano
    if mes is not None:
        corpo["mes"] = mes
    return corpo


def _query(escolha) -> str:
    from urllib.parse import urlencode
    corpo = {**REF, **_corpo(escolha)}
    corpo["parceladas"] = str(corpo["parceladas"]).lower()
    return urlencode(corpo)


def _chave_da_view(escolha) -> tuple[str, str]:
    """A chave e o rótulo como a aba do Streamlit os calcula para os mesmos filtros."""
    ano, mes, final, categoria, tipo, texto, parceladas, valor_minimo = escolha
    _, df = _filtrado(_fatura(), *escolha, ref=(REF["ref_ano"], REF["ref_mes"]))
    filters = {"card": final}  # ``_render_card_filters`` devolve "Todos" sem filtro
    rotulo = fluxo_cf.rotulo_filtro_cartao(df, filters)
    return fluxo_cf.chave_cartao(df, rotulo), rotulo


@pytest.mark.parametrize("escolha", ESCOLHAS)
def test_cartao_usa_a_mesma_chave_e_rotulo_do_streamlit(chat, banco, escolha):
    chave, rotulo = _chave_da_view(escolha)
    banco["conversas"][chave] = [{"role": "user", "content": "antes"}]
    out = cliente.get(f"/api/chat/cartao-credito?{_query(escolha)}").json()
    assert out["tem_posicoes"] is True and out["lembradas"] == 1
    r = _cartao("Quanto gastei?", **_corpo(escolha))
    assert r.status_code == 200, r.text
    assert chat["rotulo"] == rotulo
    _, df = _filtrado(_fatura(), *escolha, ref=(REF["ref_ano"], REF["ref_mes"]))
    assert list(chat["df"]["valor_fatura"]) == list(df["valor_fatura"])
    assert len(chat["df_all"]) == len(cc.card_rows_dataframe(_fatura()))
    assert banco["conversas"][chave][-2:] == [
        {"role": "user", "content": "Quanto gastei?"},
        {"role": "assistant", "content": "resposta a Quanto gastei?"}]


def test_get_do_cartao_devolve_textos_do_fluxo(chat, banco):
    out = cliente.get(f"/api/chat/cartao-credito?{_query(ESCOLHAS[0])}").json()
    assert out["titulo"] == fluxo_cf.TITULO_CARTAO
    assert out["intro"] == fluxo_cf.INTRO_CARTAO and "<" not in out["intro"]
    assert out["sugestoes"] == fluxo_cf.SUGESTOES_CARTAO
    assert out["placeholder"] == fluxo_cf.PLACEHOLDER_CARTAO
    assert out["espera"] == fluxo_cf.ESPERA_CARTAO
    assert out["disponivel"] is True and out["aviso_memoria"] is None


def test_cartao_sem_lancamento_nos_filtros_nao_conversa(chat, banco):
    out = cliente.get(f"/api/chat/cartao-credito?{_query(ESCOLHA_VAZIA)}").json()
    assert out["tem_posicoes"] is False and out["disponivel"] is False
    r = _cartao(**_corpo(ESCOLHA_VAZIA))
    assert r.status_code == 503 and r.json()["detail"] == ccf.SEM_LANCAMENTOS_CARTAO
    assert "pergunta" not in chat and banco["conversas"] == {}


def test_cartao_sem_fatura_nao_conversa(chat, banco):
    chat["fatura"] = []
    out = cliente.get(f"/api/chat/cartao-credito?{_query(ESCOLHAS[0])}").json()
    assert out["tem_posicoes"] is False
    assert _cartao().status_code == 503


def test_cartao_com_leitura_que_falha_leva_503_sem_detalhe(chat, monkeypatch, caplog):
    def quebra():
        raise RuntimeError("fatura-privada")

    monkeypatch.setattr(cfp, "get_transacoes_cartao_credito_estrito", quebra)
    caplog.set_level("WARNING", logger="api")
    r = _cartao()
    assert r.status_code == 503 and r.json()["detail"] == cfp.CARTAO_INDISPONIVEL
    assert "fatura-privada" not in r.text
    for reg in caplog.records:
        assert reg.exc_info is None and "fatura-privada" not in reg.getMessage()


def test_limpar_cartao_apaga_so_a_conversa_dos_filtros(chat, banco):
    chave, _ = _chave_da_view(ESCOLHAS[2])
    outra, _ = _chave_da_view(ESCOLHAS[3])
    assert chave != outra
    banco["conversas"][chave] = [{"role": "user", "content": "x"}]
    banco["conversas"][outra] = [{"role": "user", "content": "y"}]
    r = cliente.post("/api/chat/cartao-credito/limpar", json={**REF, **_corpo(ESCOLHAS[2])},
                     headers=COM_TOKEN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert chave not in banco["conversas"] and outra in banco["conversas"]


# ── A tela do Streamlit usa a mesma regra ────────────────────────────────────

def test_view_usa_as_mesmas_chaves_e_respostas_do_fluxo():
    import views.controle_financeiro as view

    pessoal = inspect.getsource(view._render_chat_financeiro)
    assert "fluxo_cf.chave_pessoal(" in pessoal
    assert "fluxo_cf.contexto_pessoal(" in pessoal and "fluxo_cf.responder_pessoal(" in pessoal
    cartao = inspect.getsource(view._render_chat_cartao)
    assert "fluxo_cf.chave_cartao(" in cartao and "fluxo_cf.rotulo_filtro_cartao(" in cartao
    assert "fluxo_cf.contexto_cartao(" in cartao and "fluxo_cf.responder_cartao(" in cartao


def test_view_monta_os_filtros_no_formato_que_a_api_reproduz():
    """``filtros_da_tela`` tem as mesmas chaves do dict de ``_render_card_filters``."""
    import views.controle_financeiro as view

    fonte = inspect.getsource(view._render_card_filters)
    for chave in cfp.filtros_da_tela({"ano": None, "mes": None, "final": "Todos",
                                      "categoria": "Todas", "tipo": "Todos", "texto": "",
                                      "parceladas": False, "valor_minimo": 0.0}):
        assert f'"{chave}"' in fonte


def test_os_dois_chats_levam_o_aviso_da_ia_gratuita(chat, monkeypatch):
    from core import llm_b3
    monkeypatch.setattr(llm_b3, "aviso_ia_gratuita", lambda: "AVISO")
    for rota in (f"/api/chat/controle-financeiro?ano={ANO}&mes={MES}",
                 f"/api/chat/cartao-credito?{_query(ESCOLHAS[0])}"):
        out = cliente.get(rota).json()
        assert out["disponivel"] is True and out["aviso_ia"] == "AVISO"
