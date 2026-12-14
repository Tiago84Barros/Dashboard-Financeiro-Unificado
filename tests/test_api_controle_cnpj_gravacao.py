"""Gravações do Controle CNPJ na API web.

Dado sintético; banco simulado. Confere que as rotas chamam as MESMAS funções
de ``core.pj.repositorio`` do Streamlit, como o dono de settings, que recusam
o id que a tela não ofereceu, que excluir pede confirmação e que a mensagem do
core só chega à tela quando é uma recusa de negócio conhecida.
"""
from __future__ import annotations

import inspect
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

import api.controle_cnpj_gravacao as grav
import api.identidade as identidade
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core.config import settings
from core.pj import repositorio as repo
from core.pj.plano_contas import (
    EFEITO_DO_GRUPO,
    GRUPOS_DRE,
    SEM_CATEGORIA,
    Categoria,
    PlanoDeContas,
)
from core.user_context import require_user

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "44444444-4444-4444-4444-444444444444"
BASE = "/api/configuracoes/controle-cnpj"
CNPJ_TESTE = "0" * 12 + "91"  # 14 dígitos, claramente fictício


def _lanc(id_, *, categoria=None, status="pago", origem="extrato", chave="k", valor=-50.0,
          descricao="LOJA TESTE"):
    return {"id": id_, "data": date(2026, 12, 1), "descricao": descricao, "valor": valor,
            "categoria": categoria, "status": status, "origem": origem, "contraparte": "",
            "chave": chave, "parcela": None, "total_parcelas": None, "grupo_categoria": None}


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(identidade, "ESTADO", {})


@pytest.fixture
def banco(monkeypatch):
    b: dict = {
        "uids": [], "chamadas": [], "resposta": (True, ""),
        "lancs": [
            _lanc("ext-pendente"),
            _lanc("ext-classificado", categoria="aluguel"),
            _lanc("manual-solto", origem="manual", chave=None, categoria="software"),
            _lanc("manual-conciliado", origem="manual", chave="k2", categoria="software"),
            _lanc("prev-1", status="previsto", origem="manual", chave=None, valor=-100.0,
                  categoria="aluguel"),
        ],
        "proprias": [{"codigo": "p_comissoes", "nome": "Comissões Teste",
                      "grupo": "despesas_operacionais", "usos": 2}],
        "empresa": {"cnpj": CNPJ_TESTE, "razao_social": "EMPRESA TESTE", "anexo_simples": "III",
                    "saldo_inicial": 0.0, "data_saldo_inicial": None},
    }

    def uid():
        b["uids"].append(require_user())

    def ler(valor):
        def f(*a, **k):
            uid()
            return valor() if callable(valor) else valor
        return f

    def gravar(nome):
        def f(*a, **k):
            uid()
            b["chamadas"].append((nome, a, k))
            return b["resposta"]
        return f

    plano = PlanoDeContas(proprias=(Categoria("p_comissoes", "Comissões Teste",
                                              "despesas_operacionais"),))
    monkeypatch.setattr(repo, "obter_empresa", ler(lambda: b["empresa"]))
    monkeypatch.setattr(repo, "listar_lancamentos", ler(lambda: [dict(x) for x in b["lancs"]]))
    monkeypatch.setattr(repo, "listar_categorias", ler(lambda: [dict(x) for x in b["proprias"]]))
    monkeypatch.setattr(repo, "plano_de_contas", ler(plano))
    for nome in ("criar_lancamento", "classificar", "dar_baixa", "excluir", "salvar_empresa",
                 "criar_categoria", "renomear_categoria", "excluir_categoria"):
        monkeypatch.setattr(repo, nome, gravar(nome))
    return b


def _post(rota, corpo):
    return cliente.post(f"{BASE}/{rota}", json=corpo, headers=COM_TOKEN)


# -- texto único -------------------------------------------------------------------

def test_streamlit_le_o_efeito_do_grupo_do_core():
    import views.controle_cnpj as view
    assert not hasattr(view, "_EFEITO_DO_GRUPO")
    assert view.EFEITO_DO_GRUPO is EFEITO_DO_GRUPO
    assert set(EFEITO_DO_GRUPO) == {g for g, _ in GRUPOS_DRE}


# -- leitura -----------------------------------------------------------------------

def test_opcoes_le_como_o_dono(banco):
    r = cliente.get(f"{BASE}/opcoes")
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert "p_comissoes" in [c["codigo"] for c in corpo["categorias"]]
    assert [g["valor"] for g in corpo["grupos"]] == [g for g, _ in GRUPOS_DRE]
    assert all(g["efeito"] for g in corpo["grupos"])
    assert corpo["grupo_padrao"] == "despesas_operacionais"
    assert corpo["proprias"] == [{"codigo": "p_comissoes", "nome": "Comissões Teste",
                                  "grupo_rotulo": "Despesas operacionais", "usos": 2}]
    # Só o manual não conciliado pode sair; o previsto sai pela aba de previstos.
    assert [m["id"] for m in corpo["manuais"]] == ["manual-solto", "prev-1"]
    assert [a["valor"] for a in corpo["anexos"]] == ["I", "II", "III", "IV", "V"]
    assert corpo["empresa"] == {"cnpj": CNPJ_TESTE, "razao_social": "EMPRESA TESTE",
                                "anexo": "III"}
    assert set(banco["uids"]) == {DONO}


def test_opcoes_sem_empresa_usa_o_anexo_padrao(banco):
    banco["empresa"] = None
    corpo = cliente.get(f"{BASE}/opcoes").json()
    assert corpo["empresa"] == {"cnpj": "", "razao_social": "", "anexo": repo.ANEXO_PADRAO}


def test_sem_dono_responde_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    assert cliente.get(f"{BASE}/opcoes").status_code == 503
    r = _post("lancamento/criar", {"tipo": "saida", "data": "2026-12-01", "valor": 10})
    assert r.status_code == 503
    assert banco["chamadas"] == []


# -- lançamento --------------------------------------------------------------------

def test_criar_usa_o_nome_da_categoria_sem_descricao(banco):
    r = _post("lancamento/criar", {"tipo": "saida", "data": "2026-12-01", "valor": 10,
                                   "categoria": "p_comissoes"})
    assert r.json() == {"ok": True, "mensagem": "Lançamento salvo."}
    nome, a, k = banco["chamadas"][0]
    assert nome == "criar_lancamento"
    assert a == (date(2026, 12, 1), "Comissões Teste", 10.0)
    assert k == {"entrada": False, "categoria": "p_comissoes", "status": "pago",
                 "repeticoes": 1}
    assert set(banco["uids"]) == {DONO}


def test_criar_previsto_repetido(banco):
    r = _post("lancamento/criar", {"tipo": "entrada", "data": "2026-12-01", "valor": 10,
                                   "descricao": " Serviço teste ", "situacao": "previsto",
                                   "repeticoes": 3})
    assert r.json()["ok"] is True
    _, a, k = banco["chamadas"][0]
    assert a[1] == "Serviço teste"
    assert k["entrada"] is True and k["status"] == "previsto" and k["repeticoes"] == 3
    assert k["categoria"] is None


@pytest.mark.parametrize("extra,status,trecho", [
    ({"valor": 0}, 422, "maior que zero"),
    ({"valor": 2e9}, 422, "teto"),
    ({"categoria": "nao_existe"}, 422, "Categoria inválida"),
    ({"repeticoes": 61}, 422, None),
    ({"situacao": "quitado"}, 422, None),
    ({"usuario": DONO}, 422, None),
])
def test_criar_recusa_pedido_fora_da_tela(banco, extra, status, trecho):
    corpo = {"tipo": "saida", "data": "2026-12-01", "valor": 10, **extra}
    r = _post("lancamento/criar", corpo)
    assert r.status_code == status
    if trecho:
        assert trecho in r.json()["detail"]
    assert banco["chamadas"] == []


def test_classificar_so_pendentes_e_grava_todos(banco):
    banco["lancs"].append(_lanc("ext-pendente-2"))
    r = _post("lancamento/classificar", {"escolhas": [
        {"id": "ext-pendente", "categoria": "aluguel"},
        {"id": "ext-pendente-2", "categoria": "p_comissoes"}]})
    assert r.json() == {"ok": True, "mensagem": "Categorias salvas."}
    assert [(n, a) for n, a, _ in banco["chamadas"]] == [
        ("classificar", ("ext-pendente", "aluguel")),
        ("classificar", ("ext-pendente-2", "p_comissoes"))]


def test_classificar_recusa_lancamento_ja_classificado(banco):
    r = _post("lancamento/classificar",
              {"escolhas": [{"id": "ext-classificado", "categoria": "aluguel"}]})
    assert r.status_code == 422
    assert banco["chamadas"] == []


def test_classificar_mostra_a_primeira_recusa(banco):
    banco["resposta"] = (False, "Lançamento não encontrado.")
    r = _post("lancamento/classificar",
              {"escolhas": [{"id": "ext-pendente", "categoria": "aluguel"}]})
    assert r.json() == {"ok": False, "mensagem": "Erro: Lançamento não encontrado."}


def test_classificar_parcial_avisa_que_gravou(banco, monkeypatch):
    # A 1ª grava e a 2ª é recusada: a tela tem de recarregar (a 1ª já saiu de "sem categoria").
    banco["lancs"].append(_lanc("ext-pendente-2"))
    respostas = iter([(True, ""), (False, "Lançamento não encontrado.")])
    monkeypatch.setattr(repo, "classificar", lambda *a, **k: next(respostas))
    r = _post("lancamento/classificar", {"escolhas": [
        {"id": "ext-pendente", "categoria": "aluguel"},
        {"id": "ext-pendente-2", "categoria": "aluguel"}]})
    assert r.json() == {"ok": False, "mensagem": "Erro: Lançamento não encontrado.", "gravou": True}


def _classificar_que_falha_na(n_chamada, monkeypatch):
    chamadas = []

    def classificar(*a, **k):
        chamadas.append(a)
        if len(chamadas) == n_chamada:
            raise RuntimeError("banco caiu")
        return True, ""
    monkeypatch.setattr(repo, "classificar", classificar)
    return chamadas


def test_classificar_banco_cai_no_meio_avisa_que_gravou_e_para(banco, monkeypatch):
    # A 1ª fechou a sua transação; a 2ª derruba o banco. A tela tem de reler a lista.
    banco["lancs"] += [_lanc("ext-pendente-2"), _lanc("ext-pendente-3")]
    chamadas = _classificar_que_falha_na(2, monkeypatch)
    r = _post("lancamento/classificar", {"escolhas": [
        {"id": "ext-pendente", "categoria": "aluguel"},
        {"id": "ext-pendente-2", "categoria": "aluguel"},
        {"id": "ext-pendente-3", "categoria": "aluguel"}]})
    assert r.status_code == 200
    assert r.json() == {"ok": False, "mensagem": grav.MSG_FALHA, "gravou": True}
    assert len(chamadas) == 2  # parou na falha
    assert "banco caiu" not in r.text


def test_classificar_banco_cai_na_primeira_continua_erro(banco, monkeypatch):
    # Nada gravado: segue o tratador geral da API (erro 500, sem o texto da exceção).
    _classificar_que_falha_na(1, monkeypatch)
    r = _post("lancamento/classificar",
              {"escolhas": [{"id": "ext-pendente", "categoria": "aluguel"}]})
    assert r.status_code == 500
    assert "banco caiu" not in r.text


def test_corrigir_aceita_sem_categoria_e_lembrar(banco):
    r = _post("lancamento/corrigir", {"id": "ext-classificado", "categoria": None,
                                      "lembrar": False})
    assert r.json() == {"ok": True, "mensagem": "Categoria corrigida."}
    assert banco["chamadas"] == [("classificar", ("ext-classificado", None), {"lembrar": False})]


def test_corrigir_recusa_id_desconhecido(banco):
    r = _post("lancamento/corrigir", {"id": "de-outro", "categoria": "aluguel"})
    assert r.status_code == 422
    assert banco["chamadas"] == []


def test_excluir_pede_confirmacao(banco):
    r = _post("lancamento/excluir", {"id": "manual-solto"})
    assert r.status_code == 422
    r = _post("lancamento/excluir", {"id": "manual-solto", "confirmar": False})
    assert r.status_code == 422
    assert banco["chamadas"] == []


def test_excluir_so_manual_nao_conciliado(banco):
    r = _post("lancamento/excluir", {"id": "manual-solto", "confirmar": True})
    assert r.json() == {"ok": True, "mensagem": "Lançamento excluído."}
    assert banco["chamadas"] == [("excluir", ("manual-solto",), {})]
    for id_ in ("manual-conciliado", "ext-pendente"):
        r = _post("lancamento/excluir", {"id": id_, "confirmar": True})
        assert r.status_code == 422
        assert "Só lançamento manual" in r.json()["detail"]
    assert len(banco["chamadas"]) == 1


# -- previstos ---------------------------------------------------------------------

def test_baixa_com_o_mesmo_valor_nao_reescreve_o_valor(banco):
    r = _post("previsto/baixa", {"id": "prev-1", "data_pagamento": "2026-12-05",
                                 "valor_pago": 100.004})
    assert r.json() == {"ok": True, "mensagem": "Baixa feita."}
    assert banco["chamadas"] == [("dar_baixa", ("prev-1", date(2026, 12, 5), None), {})]


def test_baixa_com_valor_diferente_grava_o_pago(banco):
    _post("previsto/baixa", {"id": "prev-1", "data_pagamento": "2026-12-05",
                             "valor_pago": 98.5})
    assert banco["chamadas"][0][1] == ("prev-1", date(2026, 12, 5), 98.5)


def test_baixa_recusa_o_que_nao_e_previsto(banco):
    r = _post("previsto/baixa", {"id": "manual-solto", "data_pagamento": "2026-12-05",
                                 "valor_pago": 10})
    assert r.status_code == 422
    assert "Previsto não encontrado" in r.json()["detail"]
    assert banco["chamadas"] == []


def test_excluir_previsto(banco):
    assert _post("previsto/excluir", {"id": "prev-1"}).status_code == 422
    r = _post("previsto/excluir", {"id": "prev-1", "confirmar": True})
    assert r.json() == {"ok": True, "mensagem": "Previsto excluído."}
    assert _post("previsto/excluir", {"id": "ext-pendente", "confirmar": True}).status_code == 422
    assert banco["chamadas"] == [("excluir", ("prev-1",), {})]


# -- categorias e empresa ----------------------------------------------------------

def test_criar_categoria_normaliza_o_nome_na_mensagem(banco):
    r = _post("categoria/criar", {"nome": "  Frete   teste ", "grupo": "custos"})
    assert r.json() == {"ok": True, "mensagem": "Categoria \"Frete teste\" criada."}
    assert banco["chamadas"] == [("criar_categoria", ("  Frete   teste ", "custos"), {})]


def test_renomear_e_excluir_categoria(banco):
    r = _post("categoria/renomear", {"codigo": "p_comissoes", "novo_nome": "Outra teste"})
    assert r.json()["mensagem"] == "Categoria renomeada."
    assert _post("categoria/excluir", {"codigo": "p_comissoes"}).status_code == 422
    r = _post("categoria/excluir", {"codigo": "p_comissoes", "confirmar": True})
    assert r.json()["mensagem"] == "Categoria excluída."


def test_excluir_categoria_em_uso_mostra_a_contagem(banco):
    banco["resposta"] = (False, "2 lançamento(s) usam esta categoria. Troque a categoria "
                                "deles em 'Corrigir categoria' antes de excluí-la.")
    r = _post("categoria/excluir", {"codigo": "p_comissoes", "confirmar": True})
    assert r.json()["ok"] is False
    assert r.json()["mensagem"].startswith("Erro: 2 lançamento(s) usam esta categoria")


def test_salvar_empresa(banco):
    r = _post("empresa/salvar", {"cnpj": CNPJ_TESTE, "razao_social": "EMPRESA TESTE",
                                 "anexo": "V"})
    assert r.json() == {"ok": True, "mensagem": "Dados da empresa salvos."}
    assert banco["chamadas"] == [("salvar_empresa", (CNPJ_TESTE, "EMPRESA TESTE", "V"), {})]


# -- segurança ---------------------------------------------------------------------

ROTAS = [
    ("lancamento/criar", {"tipo": "saida", "data": "2026-12-01", "valor": 10}),
    ("lancamento/classificar", {"escolhas": [{"id": "ext-pendente", "categoria": "aluguel"}]}),
    ("lancamento/corrigir", {"id": "ext-pendente", "categoria": "aluguel"}),
    ("lancamento/excluir", {"id": "manual-solto", "confirmar": True}),
    ("previsto/baixa", {"id": "prev-1", "data_pagamento": "2026-12-05", "valor_pago": 100}),
    ("previsto/excluir", {"id": "prev-1", "confirmar": True}),
    ("categoria/criar", {"nome": "Teste", "grupo": "custos"}),
    ("categoria/renomear", {"codigo": "p_comissoes", "novo_nome": "Teste"}),
    ("categoria/excluir", {"codigo": "p_comissoes", "confirmar": True}),
    ("empresa/salvar", {"cnpj": "", "razao_social": "", "anexo": "III"}),
]


@pytest.mark.parametrize("rota,corpo", ROTAS)
def test_toda_gravacao_exige_o_token(banco, rota, corpo):
    r = cliente.post(f"{BASE}/{rota}", json=corpo)
    assert r.status_code in (401, 403)
    assert banco["chamadas"] == []


@pytest.mark.parametrize("rota,corpo", ROTAS)
def test_falha_devolvida_pelo_core_nao_vaza_o_detalhe(banco, rota, corpo):
    banco["resposta"] = (False, "connection to server at 10.0.0.1 failed: senha errada")
    r = _post(rota, corpo)
    assert r.json() == {"ok": False, "mensagem": grav.MSG_FALHA}


@pytest.mark.parametrize("rota,corpo", ROTAS)
def test_corpo_com_campo_a_mais_e_recusado(banco, rota, corpo):
    assert _post(rota, {**corpo, "user_id": DONO}).status_code == 422
    assert banco["chamadas"] == []


def test_toda_recusa_do_core_esta_na_lista():
    fonte = "".join(inspect.getsource(f) for f in (
        repo.criar_lancamento, repo.classificar, repo.dar_baixa, repo.excluir,
        repo.salvar_empresa, repo.criar_categoria, repo.renomear_categoria,
        repo.excluir_categoria))
    recusas = re.findall(r'return False, \(?f?"((?:[^"\\]|\\.)+)"', fonte)
    assert len(recusas) >= 15
    for m in recusas:
        texto = m.replace('\\"', '"').replace("{SEM_CATEGORIA}", SEM_CATEGORIA)
        assert (texto.startswith(grav.RECUSAS_CONHECIDAS)
                or texto.startswith("{usos} lançamento(s) usam esta categoria")), texto
