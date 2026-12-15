"""Chat do ativo (empresa americana, da B3 e FII) na API web (etapa 8). Dado sintético; LLM e banco simulados.

Confere as travas da escrita (token, corpo, símbolo), o contexto montado no
servidor com os mesmos insumos do Streamlit, o histórico gravado só no sucesso
e que a regra é a mesma da barra do Streamlit (``core.chat_ativo_fluxo``).
"""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.chat_ativo as cha
import api.chat_payload as cp
import core.chat_ativo_fluxo as fluxo
from api import seguranca_escrita
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import chat_repository, llm_b3

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "dono-sintetico"
CHAVE = fluxo.chave_conversa("us", "USAA")
LINHA = pd.Series({"symbol": "USAA", "name": "Alpha Corp"})
ANALISE = {"financials": pd.DataFrame({"fiscal_year": [2023], "revenue": [10.0]}),
           "preco_atual": 20.0}
ROTA = "/api/chat/ativo/us/USAA"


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
    """Empresa, relatório, contexto e fluxo simulados; devolve o que cada um recebeu."""
    import core.llm_context_ativo as lca
    from core.inteligencia_ativos import relatorio_analista as ra

    visto: dict = {}
    monkeypatch.setattr(cp, "settings", SimpleNamespace(OWNER_USER_ID=DONO))
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)
    monkeypatch.setattr(cha, "_empresa_us", lambda tk: (LINHA, ANALISE))
    monkeypatch.setattr(ra, "montar_relatorio",
                        lambda tk, nome, setor, *, mercado: ("REL", tk, nome, setor, mercado))
    monkeypatch.setattr(ra, "texto", lambda rel: f"RELATÓRIO {rel}")

    def base(symbol, *, user_question, row, financials, current_price, relatorio):
        visto.update(symbol=symbol, user_question=user_question, row=row,
                     financials=financials, current_price=current_price, relatorio=relatorio)
        return "BASE"

    def contexto(texto, *, mercado, tk, nome=""):
        visto.update(base=texto, mercado=mercado, tk=tk, nome=nome)
        return "CONTEXTO", {"USAA": {}}

    def responder(context, history, pergunta, avaliacoes, *, mercado, tk):
        visto.update(contexto=context, anterior=list(history), pergunta=pergunta,
                     avaliacoes=avaliacoes, interativo=llm_b3._sessao_interativa())
        return f"resposta a {pergunta}", "aviso sintético"

    monkeypatch.setattr(lca, "build_us_ativo_context", base)
    monkeypatch.setattr(fluxo, "contexto", contexto)
    monkeypatch.setattr(fluxo, "responder", responder)
    return visto


def _perguntar(texto="Como está a dívida?", rota=ROTA, **extra):
    return cliente.post(f"{rota}/mensagem", json={"pergunta": texto, **extra},
                        headers=COM_TOKEN)


def test_post_sem_token_leva_403(chat, banco):
    for cabecalhos in ({}, {CABECALHO: "errado"}):
        for rota in (f"{ROTA}/mensagem", f"{ROTA}/limpar"):
            r = cliente.post(rota, json={"pergunta": "oi"}, headers=cabecalhos)
            assert r.status_code == 403
            assert r.json() == {"detail": seguranca_escrita.RECUSADO}
    assert banco["conversas"] == {}
    assert "pergunta" not in chat


@pytest.mark.parametrize("corpo", [
    {"pergunta": ""},
    {"pergunta": "x" * 4001},
    {"pergunta": "oi", "user_id": "outro"},
    {"pergunta": "oi", "valores_reais": True},
    {"pergunta": "oi", "ticker": "USBB"},
    {},
])
def test_corpo_invalido_leva_422_sem_chamar_a_llm(chat, banco, corpo):
    r = cliente.post(f"{ROTA}/mensagem", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert "pergunta" not in chat
    assert banco["conversas"] == {}


@pytest.mark.parametrize("simbolo", ["US$A", "A" * 13, "US%20A"])
def test_simbolo_fora_do_formato_leva_422(chat, banco, simbolo):
    assert cliente.get(f"/api/chat/ativo/us/{simbolo}").status_code == 422
    assert _perguntar(rota=f"/api/chat/ativo/us/{simbolo}").status_code == 422
    r = cliente.post(f"/api/chat/ativo/us/{simbolo}/limpar", headers=COM_TOKEN)
    assert r.status_code == 422
    assert "pergunta" not in chat and banco["conversas"] == {}


def test_mercado_sem_chat_na_web_leva_422():
    assert cliente.get("/api/chat/ativo/cripto/USAA").status_code == 422
    r = cliente.post("/api/chat/ativo/cripto/USAA/mensagem", json={"pergunta": "oi"},
                     headers=COM_TOKEN)
    assert r.status_code == 422
    with pytest.raises(ValueError):
        cha.responder("cripto", "USAA", "oi")
    assert cha.montar_chat("cripto", "USAA")["tem_posicoes"] is False


def test_ticker_fii_fora_do_formato_nao_abre_chat(chat, banco):
    # FF.11 passa no formato da rota (é símbolo americano), mas não é ticker de FII.
    r = _perguntar(rota="/api/chat/ativo/fii/FF.11")
    assert r.status_code == 422
    r = cliente.post("/api/chat/ativo/fii/FF.11/limpar", headers=COM_TOKEN)
    assert r.status_code == 422
    assert "pergunta" not in chat and banco["conversas"] == {}
    with pytest.raises(ValueError):
        cha.responder("fii", "FF-11", "oi")
    assert cha.montar_chat("fii", "FF-11")["tem_posicoes"] is False


def test_ticker_b3_fora_do_formato_leva_422(chat, banco):
    # BRK.B passa no formato da rota (é símbolo americano), mas não é ticker da B3.
    assert _perguntar(rota="/api/chat/ativo/b3/AAAA.B").status_code == 422
    r = cliente.post("/api/chat/ativo/b3/AAAA.B/limpar", headers=COM_TOKEN)
    assert r.status_code == 422
    assert cha.montar_chat("b3", "AAAA.B")["tem_posicoes"] is False
    assert "pergunta" not in chat and banco["conversas"] == {}


def test_get_devolve_textos_do_fluxo_e_quantas_mensagens_lembra(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "ok"}]
    out = cliente.get("/api/chat/ativo/us/usaa").json()
    assert out["titulo"] == fluxo.titulo("USAA") == "💬 Converse sobre USAA"
    assert out["intro"] == fluxo.INTRO and "<" not in out["intro"]
    assert out["placeholder"] == fluxo.placeholder("us", "USAA")
    assert out["espera"] == fluxo.espera("USAA")
    assert out["sugestoes"] == list(fluxo.SUGESTOES_PADRAO["us"])
    assert out["tem_posicoes"] is True and out["disponivel"] is True
    assert out["mensagem_indisponivel"] == fluxo.SEM_PROVEDOR
    assert out["lembradas"] == 2 and out["aviso_memoria"] is None
    assert banco["uids"] == [DONO]


def test_pergunta_monta_o_contexto_do_streamlit_e_grava(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "ok"}]
    r = _perguntar("Como está a dívida?")
    assert r.status_code == 200
    assert r.json() == {"resposta": "resposta a Como está a dívida?",
                        "aviso_ancoragem": "aviso sintético",
                        "aviso_memoria": None, "lembradas": 4}
    # Os mesmos insumos de build_us_ativo_context que a aba 🔍 Empresa passa.
    assert chat["symbol"] == "USAA" and chat["user_question"] == "Como está a dívida?"
    assert chat["row"] is LINHA and chat["financials"] is ANALISE["financials"]
    assert chat["current_price"] == 20.0
    assert chat["relatorio"] == "RELATÓRIO ('REL', 'USAA', 'Alpha Corp', None, 'us')"
    assert (chat["base"], chat["mercado"], chat["tk"], chat["nome"]) == (
        "BASE", "us", "USAA", "Alpha Corp")
    assert chat["contexto"] == "CONTEXTO" and chat["avaliacoes"] == {"USAA": {}}
    assert chat["anterior"] == [{"role": "user", "content": "antes"},
                                {"role": "assistant", "content": "ok"}]
    assert chat["interativo"] is True
    assert banco["conversas"][CHAVE][-2:] == [
        {"role": "user", "content": "Como está a dívida?"},
        {"role": "assistant", "content": "resposta a Como está a dívida?"}]
    assert set(banco["uids"]) == {DONO}


def test_relatorio_que_falha_vai_nomeado_ao_contexto(chat, banco, monkeypatch, caplog):
    from core.inteligencia_ativos import relatorio_analista as ra

    def quebra(*a, **k):
        raise RuntimeError("detalhe-privado")

    monkeypatch.setattr(ra, "montar_relatorio", quebra)
    caplog.set_level("WARNING", logger="api")
    assert _perguntar().status_code == 200
    assert chat["relatorio"] == (
        "[Relatório de analista (regras) — USAA]: falha ao montar (RuntimeError).")
    for reg in caplog.records:
        assert reg.exc_info is None and "detalhe-privado" not in reg.getMessage()


def test_empresa_indisponivel_nao_chama_a_llm(chat, banco, monkeypatch):
    from api.comum import TelaIndisponivel

    def fora(tk):
        raise TelaIndisponivel("Empresa fora da vitrine.")

    monkeypatch.setattr(cha, "_empresa_us", fora)
    r = _perguntar()
    assert r.status_code == 503 and r.json()["detail"] == "Empresa fora da vitrine."
    assert "pergunta" not in chat and banco["conversas"] == {}


def test_falha_do_provedor_nao_grava_e_nao_vaza_detalhe(chat, banco, monkeypatch, caplog):
    def quebra(*a, **k):
        raise RuntimeError("segredo-do-provedor")

    monkeypatch.setattr(fluxo, "responder", quebra)
    caplog.set_level("WARNING", logger="api")
    r = _perguntar()
    assert r.status_code == 503
    assert r.json()["detail"] == fluxo.FALHA_RESPOSTA
    assert "segredo" not in r.text
    assert banco["conversas"] == {}
    for reg in caplog.records:
        assert reg.exc_info is None and "segredo" not in reg.getMessage()


def test_sem_provedor_nao_chama_a_llm(chat, banco, monkeypatch):
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    assert cliente.get(ROTA).json()["disponivel"] is False
    r = _perguntar()
    assert r.status_code == 503 and r.json()["detail"] == fluxo.SEM_PROVEDOR
    assert "pergunta" not in chat


def test_limpar_apaga_so_a_conversa_do_ativo(chat, banco):
    outra = fluxo.chave_conversa("us", "USBB")
    banco["conversas"][CHAVE] = [{"role": "user", "content": "x"}]
    banco["conversas"][outra] = [{"role": "user", "content": "y"}]
    r = cliente.post(f"{ROTA}/limpar", headers=COM_TOKEN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert CHAVE not in banco["conversas"] and outra in banco["conversas"]


# -- empresa da B3 ----------------------------------------------------------------------

CHAVE_B3 = fluxo.chave_conversa("b3", "AAAA3")
MULT = pd.Series({"P/L": 10.0})
FIN = pd.DataFrame({"ano": [2023], "receita": [10.0]})
EMPRESA_B3 = {"nome": "Empresa Teste", "setor": "Setor Teste", "subsetor": "Subsetor Teste",
              "preco": 12.5, "preco_status": "ok", "mult": MULT, "df_fin": FIN,
              "fontes": {"P/L": "snapshot"}}


@pytest.fixture
def chat_b3(chat, monkeypatch):
    import core.llm_context_ativo as lca

    monkeypatch.setattr(cha, "_empresa_b3", lambda tk: EMPRESA_B3)

    def base(ticker, *, user_question, nome, setor, subsetor, preco, preco_status, mult,
             df_fin, fontes, relatorio):
        chat.update(b3=dict(ticker=ticker, user_question=user_question, nome=nome,
                            setor=setor, subsetor=subsetor, preco=preco,
                            preco_status=preco_status, mult=mult, df_fin=df_fin,
                            fontes=fontes, relatorio=relatorio))
        return "BASE B3"

    monkeypatch.setattr(lca, "build_b3_ativo_context", base)
    return chat


def test_b3_get_usa_os_textos_e_a_chave_do_mercado(chat_b3, banco):
    banco["conversas"][CHAVE_B3] = [{"role": "user", "content": "antes"}]
    out = cliente.get("/api/chat/ativo/b3/aaaa3").json()
    assert out["titulo"] == fluxo.titulo("AAAA3")
    assert out["placeholder"] == fluxo.placeholder("b3", "AAAA3")
    assert out["sugestoes"] == list(fluxo.SUGESTOES_PADRAO["b3"])
    assert out["lembradas"] == 1 and out["tem_posicoes"] is True


def test_b3_pergunta_monta_o_contexto_do_streamlit_e_grava(chat_b3, banco):
    r = _perguntar("E a margem?", rota="/api/chat/ativo/b3/AAAA3")
    assert r.status_code == 200
    assert r.json()["resposta"] == "resposta a E a margem?"
    # Os mesmos insumos de build_b3_ativo_context que a aba 🔍 Análise de Empresa passa;
    # o relatório da B3 leva o setor.
    assert chat_b3["b3"] == {
        "ticker": "AAAA3", "user_question": "E a margem?", "nome": "Empresa Teste",
        "setor": "Setor Teste", "subsetor": "Subsetor Teste", "preco": 12.5,
        "preco_status": "ok", "mult": MULT, "df_fin": FIN, "fontes": {"P/L": "snapshot"},
        "relatorio": "RELATÓRIO ('REL', 'AAAA3', 'Empresa Teste', 'Setor Teste', 'b3')"}
    assert (chat_b3["base"], chat_b3["mercado"], chat_b3["tk"], chat_b3["nome"]) == (
        "BASE B3", "b3", "AAAA3", "Empresa Teste")
    assert "symbol" not in chat_b3  # o contexto americano não entra
    assert banco["conversas"][CHAVE_B3][-1] == {"role": "assistant",
                                                "content": "resposta a E a margem?"}


def test_b3_limpar_apaga_so_a_conversa_do_ativo(chat_b3, banco):
    banco["conversas"][CHAVE_B3] = [{"role": "user", "content": "x"}]
    banco["conversas"][CHAVE] = [{"role": "user", "content": "y"}]
    r = cliente.post("/api/chat/ativo/b3/AAAA3/limpar", headers=COM_TOKEN)
    assert r.status_code == 200
    assert CHAVE_B3 not in banco["conversas"] and CHAVE in banco["conversas"]


def _empresa_b3(monkeypatch, *, universo=("AAAA3", "BBBB4"), quebra=None):
    import core.analise_empresa_b3 as ae
    import core.b3_data as db
    import core.b3_yfinance as b3yf
    import core.varredura_armazem as va
    from api import empresas_b3_payload as b3

    lidos: list[str] = []
    monkeypatch.setattr(b3, "conferir_volta_do_armazem", lambda: lidos.append("volta"))
    monkeypatch.setattr(b3, "_universo", lambda: universo)
    monkeypatch.setattr(b3, "_setores", lambda: pd.DataFrame({
        "ticker": ["AAAA3"], "nome_empresa": ["Empresa Teste"], "SETOR": ["Setor Teste"],
        "SUBSETOR": ["Subsetor Teste"]}))
    monkeypatch.setattr(va, "resumo_para_tela", lambda mercado, tk: "varredura sintética")
    monkeypatch.setattr(b3yf, "preco_atual_com_status", lambda tk: (12.5, "ok"))
    monkeypatch.setattr(db, "load_demonstracoes", quebra or (lambda tk: FIN))
    monkeypatch.setattr(db, "load_multiplos", lambda tk: MULT)
    monkeypatch.setattr(ae, "fontes_do_snapshot", lambda m: {"P/L": "snapshot"})
    return lidos


def test_empresa_b3_le_o_que_a_tela_le(monkeypatch):
    lidos = _empresa_b3(monkeypatch)
    assert cha._empresa_b3("AAAA3") == EMPRESA_B3
    assert lidos == ["volta"]


def test_empresa_b3_fora_do_universo_ou_com_falha_vira_mensagem_da_tela(monkeypatch):
    from api import empresas_b3_payload as b3
    from api.comum import TelaIndisponivel

    _empresa_b3(monkeypatch)
    with pytest.raises(TelaIndisponivel) as erro:
        cha._empresa_b3("CCCC3")
    assert "CCCC3 não está entre os 2 papéis" in str(erro.value)
    assert "**" not in str(erro.value)

    def quebra(*a, **k):
        raise RuntimeError("detalhe-privado")

    _empresa_b3(monkeypatch, quebra=quebra)
    with pytest.raises(TelaIndisponivel, match=b3.AVISO_FALHA_EMPRESA):
        cha._empresa_b3("AAAA3")

    def universo_quebrado():
        raise RuntimeError("detalhe-privado")

    _empresa_b3(monkeypatch)
    monkeypatch.setattr(b3, "_universo", universo_quebrado)
    with pytest.raises(TelaIndisponivel, match=b3.AVISO_FALHA_EMPRESA):
        cha._empresa_b3("AAAA3")


# -- leitura da empresa ----------------------------------------------------------------

def _empresa(monkeypatch, *, offline=False, universo=None, analise=None):
    import core.analise_empresa_eua as aee
    import core.market_companies as mc
    import core.us_data as us
    from api import empresas_americanas_payload as eua

    monkeypatch.setattr(eua, "_offline", lambda: offline)
    monkeypatch.setattr(eua, "_universo", universo or (
        lambda: pd.DataFrame({"symbol": ["USAA", "USBB"], "name": ["Alpha Corp", "Beta"]})))
    monkeypatch.setattr(mc, "localize_us_company_frame", lambda df: df)
    monkeypatch.setattr(us, "company_financials", lambda s: "FIN")
    monkeypatch.setattr(us, "company_market_data", lambda s: "MKT")
    monkeypatch.setattr(aee, "montar_analise", analise or (
        lambda s, row, fin, mkt: {"symbol": s, "nome": row["name"], "fin": fin, "mkt": mkt}))


def test_empresa_le_a_mesma_linha_e_analise_da_tela(monkeypatch):
    _empresa(monkeypatch)
    row, analise = cha._empresa_us("USAA")
    assert row["name"] == "Alpha Corp"
    assert analise == {"symbol": "USAA", "nome": "Alpha Corp", "fin": "FIN", "mkt": "MKT"}


def test_empresa_fora_da_vitrine_ou_offline_vira_mensagem_da_tela(monkeypatch):
    from api import empresas_americanas_payload as eua
    from api.comum import TelaIndisponivel
    from core.analise_empresa_eua import MSG_FORA_DA_VITRINE

    _empresa(monkeypatch)
    with pytest.raises(TelaIndisponivel, match=MSG_FORA_DA_VITRINE):
        cha._empresa_us("USCC")
    _empresa(monkeypatch, offline=True)
    with pytest.raises(TelaIndisponivel, match=eua.VAZIO_OFFLINE_EMPRESA):
        cha._empresa_us("USAA")

    def quebra(*a, **k):
        raise RuntimeError("x")

    _empresa(monkeypatch, analise=quebra)
    with pytest.raises(TelaIndisponivel, match=eua.AVISO_FALHA_EMPRESA):
        cha._empresa_us("USAA")


# -- regra única com o Streamlit -------------------------------------------------------

def test_streamlit_usa_o_mesmo_fluxo():
    import design.chat_ativo as barra
    fonte = inspect.getsource(barra.render_chat_ativo)
    for trecho in ("fluxo.chave_conversa(mercado, tk)", "fluxo.contexto(",
                   "fluxo.responder(", "fluxo.sugestoes(mercado)",
                   "fluxo.placeholder(mercado, tk)", "fluxo.titulo(tk)"):
        assert trecho in fonte


def test_chave_igual_a_do_streamlit_antes_da_mudanca():
    from core.chat_memory import conversation_key
    assert CHAVE == conversation_key("chat_ativo", "us:USAA")


def test_contexto_soma_conjuntura_e_veredito(monkeypatch):
    import core.contexto_mercado as cm
    from core.inteligencia_ativos import veredito

    pedidos: list = []
    monkeypatch.setattr(cm, "bloco_contexto_mercado",
                        lambda *, tickers_movimento: pedidos.append(tuple(tickers_movimento)) or "MERCADO")
    monkeypatch.setattr(veredito, "anexar",
                        lambda texto, itens, *, mercado: (texto + "|VEREDITO", {"USAA": itens}))
    texto, aval = fluxo.contexto("ATIVO", mercado="us", tk="USAA", nome="Alpha Corp")
    assert texto == "ATIVO\n\nMERCADO|VEREDITO"
    assert aval == {"USAA": [{"ticker": "USAA", "nome": "Alpha Corp"}]}
    # Pregões diários só para B3/FII (COTAHIST); o americano não pede.
    fluxo.contexto("ATIVO", mercado="b3", tk="AAAA3")
    assert pedidos == [(), ("AAAA3",)]


def test_responder_confere_contra_o_veredito_e_ancora(monkeypatch):
    from core.inteligencia_ativos import veredito

    chamadas: list = []
    monkeypatch.setattr(fluxo, "chat_com_ativo",
                        lambda ctx, h, msg, **k: chamadas.append((ctx, list(h), msg, k)) or "RESPOSTA")
    monkeypatch.setattr(veredito, "responder_coerente",
                        lambda gerar, hist, pergunta, aval: gerar(hist, pergunta))
    monkeypatch.setattr(fluxo, "aviso_ancoragem", lambda r, c, p: f"ancora {r} {c} {p}")
    resposta, aviso = fluxo.responder("CTX", [{"role": "user", "content": "a"}], "Pergunta?",
                                      {}, mercado="us", tk="USAA")
    assert resposta == "RESPOSTA" and aviso == "ancora RESPOSTA CTX Pergunta?"
    assert chamadas == [("CTX", [{"role": "user", "content": "a"}], "Pergunta?",
                         {"mercado": "us", "ticker": "USAA"})]


def test_empresa_americana_nao_diz_mais_que_o_chat_fica_no_streamlit():
    from api import empresas_americanas_payload as eua
    # O relatório do analista também veio para a web: não resta nota de "fica no Streamlit".
    assert not hasattr(eua, "NOTA_STREAMLIT")
    assert "Streamlit" not in eua.NOTA
    assert "o relatório do analista e o chat do ativo" in eua.NOTA


def test_empresa_b3_nao_diz_mais_que_o_chat_fica_no_streamlit():
    from api import empresas_b3_payload as b3
    assert not hasattr(b3, "NOTA_STREAMLIT")
    legado = b3.NOTA.split("Ficam no modo legado (Streamlit)")[1]
    assert "chat" not in legado
    assert "relatório" not in legado


# -- FII (aba 🔎 Busca de ativo da Seleção de FIIs) -------------------------------------

CHAVE_FII = fluxo.chave_conversa("fii", "FFFF11")
VITRINE_FII = pd.DataFrame({"Ticker": ["FFFF11", "GGGG11", "CCCC11"],
                            "Nome": ["Fundo Teste", "Fundo Dois", "Fundo Papel"],
                            "Tipo": ["", "", "Papel"], "Score": [0.9, 0.8, 0.7],
                            "P/VP": [0.95, 1.01, 0.9]})
IMOVEIS = pd.DataFrame({"Imóvel": ["Galpão Teste"], "Região": ["Sudeste"], "Área_m2": [1000.0]})


@pytest.fixture
def chat_fii(chat, monkeypatch):
    import core.llm_context_ativo as lca

    dados = pd.Series({"Ticker": "FFFF11", "Nome": "Fundo Teste"})
    monkeypatch.setattr(cha, "_fii", lambda tk: {"nome": "Fundo Teste", "dados": dados,
                                                 "universo": VITRINE_FII, "imoveis": IMOVEIS})

    def base(ticker, *, user_question, dados, universo, imoveis, relatorio):
        chat.update(fii=dict(ticker=ticker, user_question=user_question, dados=dados,
                             universo=universo, imoveis=imoveis, relatorio=relatorio))
        return "BASE FII"

    monkeypatch.setattr(lca, "build_fii_ativo_context", base)
    chat["dados_fii"] = dados
    return chat


def test_fii_get_usa_os_textos_e_a_chave_do_mercado(chat_fii, banco):
    banco["conversas"][CHAVE_FII] = [{"role": "user", "content": "antes"}]
    out = cliente.get("/api/chat/ativo/fii/ffff11").json()
    assert out["titulo"] == fluxo.titulo("FFFF11")
    assert out["placeholder"] == fluxo.placeholder("fii", "FFFF11")
    assert out["sugestoes"] == list(fluxo.SUGESTOES_PADRAO["fii"])
    assert out["lembradas"] == 1 and out["tem_posicoes"] is True


def test_fii_pergunta_monta_o_contexto_do_streamlit_e_grava(chat_fii, banco):
    r = _perguntar("E a vacância?", rota="/api/chat/ativo/fii/FFFF11")
    assert r.status_code == 200
    assert r.json()["resposta"] == "resposta a E a vacância?"
    visto = chat_fii["fii"]
    # Os mesmos insumos de build_fii_ativo_context que a aba 🔎 Busca de ativo passa;
    # o relatório do FII vai sem setor, como no Streamlit.
    assert (visto["ticker"], visto["user_question"]) == ("FFFF11", "E a vacância?")
    assert visto["dados"] is chat_fii["dados_fii"]
    assert visto["universo"] is VITRINE_FII and visto["imoveis"] is IMOVEIS
    assert visto["relatorio"] == "RELATÓRIO ('REL', 'FFFF11', 'Fundo Teste', None, 'fii')"
    assert (chat_fii["base"], chat_fii["mercado"], chat_fii["tk"], chat_fii["nome"]) == (
        "BASE FII", "fii", "FFFF11", "Fundo Teste")
    assert "symbol" not in chat_fii and "b3" not in chat_fii
    assert banco["conversas"][CHAVE_FII][-1] == {"role": "assistant",
                                                 "content": "resposta a E a vacância?"}


def test_fii_limpar_apaga_so_a_conversa_do_ativo(chat_fii, banco):
    banco["conversas"][CHAVE_FII] = [{"role": "user", "content": "x"}]
    banco["conversas"][CHAVE] = [{"role": "user", "content": "y"}]
    r = cliente.post("/api/chat/ativo/fii/FFFF11/limpar", headers=COM_TOKEN)
    assert r.status_code == 200
    assert CHAVE_FII not in banco["conversas"] and CHAVE in banco["conversas"]


def _fii(monkeypatch, *, universo=VITRINE_FII, detalhe=None, imoveis=None):
    import core.market_read as mr
    from api import fiis_payload as fp

    lidos: list[str] = []
    monkeypatch.setattr(fp, "_ler_universo", lambda out: (
        None if universo is None else SimpleNamespace(df=universo)))

    def one(tk):
        lidos.append(f"detalhe {tk}")
        if detalhe is not None:
            return detalhe(tk)
        tipo = VITRINE_FII.set_index("Ticker").loc[tk, "Tipo"]
        return pd.Series({"Ticker": tk, "Nome": "Nome do cadastro", "Tipo": tipo,
                          "P/VP": 2.0})

    def imo(tk):
        lidos.append(f"imoveis {tk}")
        return imoveis(tk) if imoveis is not None else IMOVEIS

    monkeypatch.setattr(mr, "load_fii_one", one)
    monkeypatch.setattr(mr, "load_fii_imoveis", imo)
    return lidos


def test_fii_le_o_que_a_tela_le(monkeypatch):
    lidos = _fii(monkeypatch)
    out = cha._fii("FFFF11")
    assert lidos == ["detalhe FFFF11", "imoveis FFFF11"]
    assert out["universo"] is VITRINE_FII and out["imoveis"] is IMOVEIS
    # Os KPIs vêm da linha da vitrine, como em kpis_da_vitrine da tela.
    assert out["dados"]["P/VP"] == 0.95
    assert out["nome"] == out["dados"]["Nome"]

    # FII de papel não lê imóveis, como a tela.
    lidos = _fii(monkeypatch)
    out = cha._fii("CCCC11")
    assert lidos == ["detalhe CCCC11"] and out["imoveis"].empty


def test_fii_fora_da_vitrine_ou_com_falha_vira_mensagem_da_tela(monkeypatch):
    from api import fiis_payload as fp
    from api.comum import TelaIndisponivel
    from core import fii_tela

    def quebra(*a, **k):
        raise RuntimeError("detalhe-privado")

    _fii(monkeypatch)
    with pytest.raises(TelaIndisponivel) as erro:
        cha._fii("ZZZZ11")
    assert str(erro.value) == cha.AVISO_FII_FORA.format(tk="ZZZZ11")

    _fii(monkeypatch, universo=None)
    with pytest.raises(TelaIndisponivel, match=fp.AVISO_FALHA_LEITURA):
        cha._fii("FFFF11")

    _fii(monkeypatch, detalhe=quebra)
    with pytest.raises(TelaIndisponivel) as erro:
        cha._fii("FFFF11")
    assert str(erro.value) == fii_tela.AVISO_FALHA_DETALHE.format(tk="FFFF11")
    assert "detalhe-privado" not in str(erro.value)

    _fii(monkeypatch, detalhe=lambda tk: pd.Series(dtype=object))
    with pytest.raises(TelaIndisponivel) as erro:
        cha._fii("FFFF11")
    assert str(erro.value) == fii_tela.lacuna_sem_dados("FFFF11")["texto"]

    # Falha dos imóveis não vira "não cadastrada" no contexto: o chat para.
    _fii(monkeypatch, imoveis=quebra)
    with pytest.raises(TelaIndisponivel, match=fp.AVISO_FALHA_IMOVEIS):
        cha._fii("FFFF11")


def _vazio_com_falha(tipo=pd.DataFrame):
    """O que ``market_read._q`` devolve com o banco fora: vazio e marcado."""
    vazio = tipo(dtype=object) if tipo is pd.Series else tipo()
    vazio.attrs["load_error"] = "query_failed"
    return vazio


def test_fii_leitura_vazia_com_marca_de_falha_para_o_chat(monkeypatch):
    """O banco fora não levanta: volta vazio com ``load_error``. Isso é falha,
    não "fundo sem dados" nem "carteira não cadastrada"."""
    from api import fiis_payload as fp
    from api.comum import TelaIndisponivel
    from core import fii_tela

    _fii(monkeypatch, imoveis=lambda tk: _vazio_com_falha())
    with pytest.raises(TelaIndisponivel) as erro:
        cha._fii("FFFF11")
    assert str(erro.value) == fp.AVISO_FALHA_IMOVEIS

    _fii(monkeypatch, detalhe=lambda tk: _vazio_com_falha(pd.Series))
    with pytest.raises(TelaIndisponivel) as erro:
        cha._fii("FFFF11")
    assert str(erro.value) == fii_tela.AVISO_FALHA_DETALHE.format(tk="FFFF11")
    assert str(erro.value) != fii_tela.lacuna_sem_dados("FFFF11")["texto"]


def test_fii_falha_marcada_nao_chama_a_llm(chat, banco, monkeypatch):
    _fii(monkeypatch, imoveis=lambda tk: _vazio_com_falha())
    r = _perguntar("E os imóveis?", rota="/api/chat/ativo/fii/FFFF11")
    assert r.status_code == 503
    assert "pergunta" not in chat


def test_fii_nao_diz_mais_que_o_chat_do_fundo_fica_no_streamlit():
    from api import fiis_payload as fp
    assert not hasattr(fp, "NOTA_RELATORIO")
    assert "o chat do FII conversa aqui" in fp.NOTA
    assert "O relatório do analista também está aqui" in fp.NOTA
