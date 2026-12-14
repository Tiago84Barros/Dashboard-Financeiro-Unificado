"""⚙️ Configurações → 🔁 Atualização de dados → 🏦 Extrato bancário, na web.

Dado sintético ("LOJA TESTE"); leitura do PDF e gravação simuladas -- nada
aqui lê PDF real nem grava no banco. Confere que as rotas chamam as MESMAS
funções de ``core`` do Streamlit, como o dono configurado; que o PDF é lido de
novo no servidor a cada pedido; que categoria e vínculo têm de estar entre os
oferecidos; que o saldo só fica guardado quando foi conferido; que toda rota
POST exige o token e recusa campo a mais; e que recusa do ambiente sai em
frase neutra.
"""
from __future__ import annotations

import base64
from datetime import date

import pytest
from fastapi.testclient import TestClient

import api.configuracoes_extrato as ext
import api.configuracoes_importacao as imp
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import bank_statement_import as extrato
from core import conciliacao_bancaria as conciliacao
from core.config import settings
from core.user_context import require_user

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "44444444-4444-4444-4444-444444444444"
CAT_MERCADO = "77777777-7777-7777-7777-777777777777"
CAT_SALARIO = "88888888-8888-8888-8888-888888888888"
LANC = "99999999-9999-9999-9999-999999999999"
BASE = "/api/configuracoes/importacao/extrato"
PDF = b"%PDF-1.4 sintetico"


def b64(dados: bytes) -> str:
    return base64.b64encode(dados).decode("ascii")


def _linhas() -> list[dict]:
    return [
        {"data_movimento": date(2026, 5, 4), "tipo_original_banco": "Pix",
         "descricao_original": "LOJA TESTE", "direcao": "saida", "valor": -37.8,
         "categoria_id": CAT_MERCADO, "hash_lancamento": "h0"},
        {"data_movimento": date(2026, 5, 6), "tipo_original_banco": "TED",
         "descricao_original": "PESSOA TESTE", "direcao": "entrada", "valor": 1000.0,
         "categoria_id": None, "hash_lancamento": "h1"},
    ]


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(settings, "MOCK_MODE", False)


@pytest.fixture
def banco(monkeypatch):
    b: dict = {
        "uids": [], "lidos": [], "importou": [], "conciliou": [],
        "parsed": {
            "ok": True, "bank": "C6 Bank", "rows": _linhas(), "errors": [],
            "summary": {"rows": 2, "entradas": 1, "saidas": 1, "total_entradas": 1000.0,
                        "total_saidas": -37.8, "classificados": 1, "pendentes": 1,
                        "periodo_inicio": date(2026, 5, 4), "periodo_fim": date(2026, 5, 6)},
            "saldos": {"inicial": None, "final": {"data": date(2026, 5, 6), "valor": 2500.0}},
            "diagnostics": {"scanned": False},
        },
        "ctx": {"ok": True, "conta": {"id": "c1", "nome": "Conta Teste"},
                "vinculos": {0: {"transaction_id": LANC, "data": date(2026, 5, 3),
                                 "descricao": "LOJA TESTE manual", "forca": "forte",
                                 "previsto": False}},
                "ja_importados": set(), "saldo_app": 1500.0},
        "resposta": {"ok": True, "message": "Extrato importado: 2 movimento(s)."},
        "conferencias": [],
    }

    def ler(dados, nome, banco="C6 Bank"):
        b["uids"].append(require_user())
        b["lidos"].append((dados, nome, banco))
        if isinstance(b["parsed"], Exception):
            raise b["parsed"]
        return {**b["parsed"], "rows": [dict(r) for r in b["parsed"]["rows"]]}

    def categorias():
        b["uids"].append(require_user())
        return [{"id": CAT_MERCADO, "nome": "Mercado", "tipo": "despesa"},
                {"id": CAT_SALARIO, "nome": "Salário", "tipo": "receita"}]

    def preparar(rows, data_saldo=None):
        b["uids"].append(require_user())
        b["conciliou"].append(([dict(r) for r in rows], data_saldo))
        return b["ctx"]

    def importar(rows, nome, banco="C6 Bank", saldo_extrato=None):
        b["uids"].append(require_user())
        b["importou"].append(([dict(r) for r in rows], nome, banco, saldo_extrato))
        if isinstance(b["resposta"], Exception):
            raise b["resposta"]
        return b["resposta"]

    def ultimas(limit=6, *, criar_tabelas=True):
        b["uids"].append(require_user())
        b["criar_tabelas"] = criar_tabelas
        return b["conferencias"]

    monkeypatch.setattr(extrato, "preview_bank_statement_pdf", ler)
    monkeypatch.setattr(extrato, "get_bank_statement_categories", categorias)
    monkeypatch.setattr(extrato, "import_bank_statement_rows", importar)
    monkeypatch.setattr(conciliacao, "preparar_conciliacao", preparar)
    monkeypatch.setattr(conciliacao, "ultimas_conferencias", ultimas)
    return b


def _edicoes(**troca) -> list[dict]:
    base = [
        {"descricao": "LOJA TESTE", "direcao": "saida", "valor": -37.8, "categoria": "Mercado"},
        {"descricao": "PESSOA TESTE", "direcao": "entrada", "valor": 1000.0,
         "categoria": extrato.ROTULO_PENDENTE},
    ]
    base[0].update(troca)
    return base


def _corpo(**extra) -> dict:
    return {"banco": "C6 Bank", "nome": "extrato.pdf", "conteudo": b64(PDF),
            "edicoes": _edicoes(), "data_saldo": "2026-05-06", "valor_saldo": 2462.2,
            **extra}


def _imp(**extra) -> dict:
    """Corpo da importação com a assinatura da conciliação do ``banco`` padrão."""
    return _corpo(**{"assinatura": ext._assinatura({0: {"transaction_id": LANC}}), **extra})


# -- contrato com o Streamlit -----------------------------------------------------

def test_view_usa_as_mesmas_funcoes_do_core():
    import views.bank_statement_upload as view
    assert view.aplicar_edicoes is extrato.aplicar_edicoes
    assert view.conferencia_da_previa is conciliacao.conferencia_da_previa
    assert view.MENSAGENS_DO_USUARIO is extrato.MENSAGENS_DO_USUARIO
    assert view.ROTULO_FORCA is conciliacao.ROTULO_FORCA


def test_aplicar_edicoes_resolve_categoria_pelo_rotulo_e_nunca_pelo_nome():
    por_rotulo, _ = extrato.rotulos_de_categoria(
        [{"id": CAT_MERCADO, "nome": "Mercado", "tipo": "despesa"}])
    linhas = extrato.aplicar_edicoes(
        _linhas(),
        [{"descricao": "LOJA TESTE 2", "direcao": "saida", "valor": 40.123, "categoria": "Mercado"},
         {"descricao": "x", "direcao": "entrada", "valor": 5, "categoria": "mercado"}],
        por_rotulo)
    assert linhas[0]["categoria_id"] == CAT_MERCADO
    assert linhas[0]["status_classificacao"] == "confirmada"
    assert linhas[0]["descricao_original"] == "LOJA TESTE 2" and linhas[0]["valor"] == 40.12
    assert linhas[1]["categoria_id"] is None and linhas[1]["status_classificacao"] == "pendente"
    assert linhas[0]["hash_lancamento"] == "h0"


def test_conferencia_da_previa_soma_so_o_que_entra_no_saldo():
    rows = extrato.aplicar_edicoes(
        _linhas(), _edicoes(),
        extrato.rotulos_de_categoria(
            [{"id": CAT_MERCADO, "nome": "Mercado", "tipo": "despesa"}])[0])
    ctx = {"saldo_app": 1500.0, "ja_importados": set(),
           "vinculos": {0: {"transaction_id": LANC, "previsto": False}}}
    # Vinculada a lançamento manual pago: o valor já está no app.
    com = conciliacao.conferencia_da_previa(rows, ctx, {0: LANC}, date(2026, 5, 6), 1500.0)
    assert com["a_lancar"] == 0.0 and com["pendente"] == 1000.0
    sem = conciliacao.conferencia_da_previa(rows, ctx, {}, date(2026, 5, 6), 1462.2)
    assert sem["a_lancar"] == -37.8 and sem["fecha"]
    assert conciliacao.conferencia_da_previa(rows, ctx, {}, date(2026, 5, 6), None) is None
    assert conciliacao.conferencia_da_previa(
        rows, {**ctx, "saldo_app": None}, {}, date(2026, 5, 6), 10.0) is None


# -- leitura ----------------------------------------------------------------------

def test_tela_le_conferencias_sem_criar_tabela(banco):
    banco["conferencias"] = [{"conta": "Conta Teste", "banco": "C6 Bank",
                              "data_saldo": date(2026, 4, 30), "origem_arquivo": "a.pdf",
                              **conciliacao.conferir_saldo(100.0, 90.0)}]
    r = cliente.get(BASE)
    assert r.status_code == 200
    d = r.json()
    assert d["bancos"] == list(extrato.SUPPORTED_BANKS) and d["mock"] is False
    assert d["conferencias"] == [{"conta": "Conta Teste", "data_saldo": "2026-04-30",
                                  "saldo_extrato": 100.0, "saldo_app": 90.0,
                                  "diferenca": 10.0, "fecha": False}]
    assert banco["criar_tabelas"] is False
    assert set(banco["uids"]) == {DONO}


def test_previa_le_o_pdf_sem_gravar(banco):
    r = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                     json={"banco": "C6 Bank", "nome": "extrato.pdf", "conteudo": b64(PDF)})
    assert r.status_code == 200
    d = r.json()
    assert banco["lidos"] == [(PDF, "extrato.pdf", "C6 Bank")]
    assert banco["importou"] == [] and banco["conciliou"] == []
    assert d["linhas"][0] == {"indice": 0, "data": "2026-05-04", "tipo_banco": "Pix",
                              "descricao": "LOJA TESTE", "direcao": "saida",
                              "categoria": "Mercado", "valor": -37.8}
    assert d["linhas"][1]["categoria"] == extrato.ROTULO_PENDENTE
    assert d["categorias"] == [extrato.ROTULO_PENDENTE, "Mercado", "Salário"]
    assert d["resumo"]["periodo_inicio"] == "2026-05-04" and d["resumo"]["pendentes"] == 1
    assert d["saldo_detectado"] == {"data": "2026-05-06", "valor": 2500.0}
    assert d["pode_importar"] is True and d["aviso"] is None


def test_sem_saldo_impresso_sugere_a_data_do_ultimo_movimento(banco):
    banco["parsed"]["saldos"] = {"inicial": None, "final": None}
    d = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                     json={"banco": "C6 Bank", "nome": "e.pdf", "conteudo": b64(PDF)}).json()
    assert d["saldo_detectado"] == {"data": "2026-05-06", "valor": None}


def test_pdf_sem_movimento_diz_por_que(banco):
    banco["parsed"] = {"ok": False, "rows": [], "errors": [], "summary": {},
                       "diagnostics": {"scanned": True}}
    corpo = {"banco": "C6 Bank", "nome": "e.pdf", "conteudo": b64(PDF)}
    d = cliente.post(f"{BASE}/previa", headers=COM_TOKEN, json=corpo).json()
    assert d["aviso"] == ext.ESCANEADO and d["pode_importar"] is False and d["linhas"] == []
    banco["parsed"]["diagnostics"] = {"scanned": False}
    d = cliente.post(f"{BASE}/previa", headers=COM_TOKEN, json=corpo).json()
    assert d["aviso"] == ext.SEM_MOVIMENTO
    banco["parsed"]["errors"] = [f"erro {i}" for i in range(8)]
    d = cliente.post(f"{BASE}/previa", headers=COM_TOKEN, json=corpo).json()
    assert d["aviso"] is None and d["erros"] == [f"erro {i}" for i in range(5)]


def test_pdf_ilegivel_leva_422_sem_texto_tecnico(banco):
    segredo = "postgresql://usuario:" + "senha_teste_123" + "@exemplo.test:5432/db"
    banco["parsed"] = RuntimeError(f"falhou em {segredo}")
    r = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                     json={"banco": "C6 Bank", "nome": "e.pdf", "conteudo": b64(PDF)})
    assert r.status_code == 422
    assert r.json()["detail"] == ext.FALHA_LEITURA
    assert "senha_teste_123" not in r.text


@pytest.mark.parametrize("corpo, recado", [
    ({"banco": "Banco Inventado", "conteudo": b64(PDF)}, ext.BANCO_DESCONHECIDO),
    ({"banco": "C6 Bank", "conteudo": "não é base64"}, ext.ARQUIVO_INVALIDO),
    ({"banco": "C6 Bank", "conteudo": ""}, None),
])
def test_pedido_invalido_leva_422_sem_ler(banco, corpo, recado):
    r = cliente.post(f"{BASE}/previa", headers=COM_TOKEN, json={"nome": "e.pdf", **corpo})
    assert r.status_code == 422
    if recado:
        assert r.json()["detail"] == recado
    assert banco["lidos"] == []


def test_arquivo_grande_demais_leva_422(banco, monkeypatch):
    monkeypatch.setattr(imp, "TAMANHO_MAXIMO", 5)
    r = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                     json={"banco": "C6 Bank", "nome": "e.pdf", "conteudo": b64(PDF)})
    assert r.status_code == 422
    assert r.json()["detail"] == ext.ARQUIVO_GRANDE


# -- conciliação ------------------------------------------------------------------

def test_conciliacao_aplica_as_edicoes_e_marca_os_pares(banco):
    r = cliente.post(f"{BASE}/conciliacao", headers=COM_TOKEN, json=_corpo())
    assert r.status_code == 200
    d = r.json()
    rows, data_saldo = banco["conciliou"][0]
    assert data_saldo == date(2026, 5, 6)
    assert rows[0]["categoria_id"] == CAT_MERCADO and rows[1]["status_classificacao"] == "pendente"
    assert d["conta"] == "Conta Teste" and d["janela_dias"] == conciliacao.JANELA_DIAS
    assert d["vinculos"] == [{"indice": 0, "data_movimento": "2026-05-04",
                              "descricao_movimento": "LOJA TESTE", "valor_movimento": -37.8,
                              "previsto": False, "data": "2026-05-03",
                              "descricao": "LOJA TESTE manual", "forca": "par forte",
                              "marcado": True}]
    # Vínculo marcado: a saída já está no app; o pendente fica fora do saldo.
    c = d["conferencia"]
    assert c["a_lancar"] == 0.0 and c["saldo_projetado"] == 1500.0
    assert c["diferenca"] == 962.2 and c["fecha"] is False
    assert banco["importou"] == []


def test_conciliacao_desmarcada_e_sem_saldo(banco):
    d = cliente.post(f"{BASE}/conciliacao", headers=COM_TOKEN,
                     json=_corpo(desmarcar=[0], valor_saldo=1462.2)).json()
    assert d["vinculos"][0]["marcado"] is False
    assert d["conferencia"]["a_lancar"] == -37.8 and d["conferencia"]["fecha"] is True
    d = cliente.post(f"{BASE}/conciliacao", headers=COM_TOKEN,
                     json=_corpo(valor_saldo=None)).json()
    assert d["conferencia"] is None
    # Como no Streamlit: sem saldo digitado, a data não vai para a conciliação.
    assert banco["conciliou"][-1][1] is None


def test_conciliacao_ignora_desmarcado_que_ficou_sem_par(banco):
    # A tela guarda o que a pessoa desmarcou; se a edição desfaz o par, o
    # índice velho não pode travar a prévia.
    d = cliente.post(f"{BASE}/conciliacao", headers=COM_TOKEN,
                     json=_corpo(desmarcar=[1, 7])).json()
    assert d["ok"] is True and d["vinculos"][0]["marcado"] is True
    # A assinatura não expõe o id do lançamento e é a que a importação confere.
    assert LANC not in str(d) and d["assinatura"] == _imp()["assinatura"]


def test_conciliacao_sem_banco_segue_sem_travar(banco):
    banco["ctx"] = {"ok": False}
    d = cliente.post(f"{BASE}/conciliacao", headers=COM_TOKEN, json=_corpo()).json()
    assert d == {"ok": False, "aviso": ext.SEM_CONCILIACAO,
                 "janela_dias": conciliacao.JANELA_DIAS}


@pytest.mark.parametrize("extra, recado", [
    ({"edicoes": _edicoes()[:1]}, ext.ARQUIVO_MUDOU),
    ({"edicoes": _edicoes(categoria="Categoria Inventada")}, ext.CATEGORIA_DESCONHECIDA),
])
def test_conciliacao_recusa_o_que_nao_foi_oferecido(banco, extra, recado):
    r = cliente.post(f"{BASE}/conciliacao", headers=COM_TOKEN, json=_corpo(**extra))
    assert r.status_code == 422
    assert r.json()["detail"] == recado


# -- gravação ---------------------------------------------------------------------

def test_importar_grava_com_vinculo_e_saldo_conferido_como_o_dono(banco):
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=_imp(vincular=[0]))
    assert r.status_code == 200
    assert r.json() == {"ok": True, "mensagem": "Extrato importado: 2 movimento(s)."}
    rows, nome, banco_nome, saldo = banco["importou"][0]
    assert (nome, banco_nome) == ("extrato.pdf", "C6 Bank")
    # O id do lançamento vem da conciliação do servidor, nunca do navegador.
    assert rows[0]["vincular_transaction_id"] == LANC
    assert "vincular_transaction_id" not in rows[1]
    assert rows[0]["categoria_id"] == CAT_MERCADO
    assert saldo == {"data": date(2026, 5, 6), "valor": 2462.2}
    assert set(banco["uids"]) == {DONO}


def test_importar_sem_saldo_conferido_nao_guarda_saldo(banco):
    cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                 json=_imp(vincular=[], valor_saldo=None))
    banco["ctx"] = {"ok": False}
    cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                 json=_imp(vincular=[], assinatura=None))
    (rows1, *_, saldo1), (rows2, *_, saldo2) = banco["importou"]
    assert saldo1 is None and saldo2 is None
    assert all("vincular_transaction_id" not in r for r in rows1 + rows2)


def test_conciliacao_que_falha_na_hora_de_gravar_nao_descarta_os_pares_marcados(banco):
    # Sem refazer a conciliação, importar sem os pares duplicaria os lançamentos
    # manuais que a pessoa marcou: nada é gravado.
    banco["ctx"] = {"ok": False}
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=_imp(vincular=[0]))
    assert r.status_code == 503 and r.json()["detail"] == ext.SEM_REVALIDAR
    assert banco["importou"] == []


@pytest.mark.parametrize("ctx_novo, assinatura", [
    # Outro lançamento tomou o lugar do par que a pessoa conferiu.
    ({0: {"transaction_id": "00000000-0000-4000-8000-0000000000aa", "previsto": True}}, None),
    # Apareceu um par novo que a tela não mostrou.
    ({0: {"transaction_id": LANC}, 1: {"transaction_id": "00000000-0000-4000-8000-0000000000bb"}},
     None),
    # A conciliação não veio na prévia, mas agora propõe pares.
    ({0: {"transaction_id": LANC}}, "sem"),
])
def test_importar_recusa_quando_os_pares_mudaram_desde_a_conferencia(banco, ctx_novo, assinatura):
    banco["ctx"] = {**banco["ctx"], "vinculos": ctx_novo}
    corpo = _imp(vincular=[0]) if assinatura is None else _imp(vincular=[], assinatura=None)
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=corpo)
    assert r.status_code == 422 and r.json()["detail"] == ext.CONCILIACAO_MUDOU
    assert banco["importou"] == []


def test_importar_sem_pares_vistos_nem_propostos_segue(banco):
    banco["ctx"] = {**banco["ctx"], "vinculos": {}}
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                     json=_imp(vincular=[], assinatura=None))
    assert r.status_code == 200 and len(banco["importou"]) == 1


@pytest.mark.parametrize("assinatura", ["x" * 32, "ABC", 7])
def test_assinatura_fora_do_formato_e_recusada(banco, assinatura):
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                     json=_imp(vincular=[0], assinatura=assinatura))
    assert r.status_code == 422 and banco["importou"] == []


def test_importar_exige_a_lista_de_vinculos_e_recusa_vinculo_inventado(banco):
    sem_vinculos = {k: v for k, v in _imp().items() if k != "vincular"}
    assert cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                        json=sem_vinculos).status_code == 422
    sem_assinatura = {k: v for k, v in _imp(vincular=[0]).items() if k != "assinatura"}
    assert cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                        json=sem_assinatura).status_code == 422
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=_imp(vincular=[1]))
    assert r.status_code == 422 and r.json()["detail"] == ext.VINCULO_DESCONHECIDO
    assert banco["importou"] == []


def test_recusa_do_arquivo_aparece_como_veio(banco):
    banco["resposta"] = {"ok": False, "message": "Nada para importar."}
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=_imp(vincular=[]))
    assert r.json() == {"ok": False, "mensagem": "Nada para importar."}


def test_recusa_do_ambiente_vira_frase_neutra(banco):
    banco["resposta"] = {"ok": False, "message": "Banco nao configurado."}
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=_imp(vincular=[]))
    assert r.json() == {"ok": False, "mensagem": ext.FALHA_IMPORTACAO}


def test_erro_do_banco_leva_503_sem_texto_tecnico(banco):
    segredo = "postgresql://usuario:" + "senha_teste_123" + "@exemplo.test:5432/db"
    banco["resposta"] = RuntimeError(f"falhou em {segredo}")
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=_imp(vincular=[]))
    assert r.status_code == 503
    assert r.json()["detail"] == ext.FALHA_BANCO
    assert "senha_teste_123" not in r.text


@pytest.mark.parametrize("valor", ["NaN", "Infinity", 1e13])
def test_valor_absurdo_e_recusado_antes_do_banco(banco, valor):
    corpo = _imp(vincular=[])
    corpo["edicoes"][0]["valor"] = valor
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=corpo)
    assert r.status_code == 422
    assert banco["importou"] == [] and banco["lidos"] == []


@pytest.mark.parametrize("caminho, corpo", [
    ("previa", {"banco": "C6 Bank", "nome": "e.pdf", "conteudo": "YQ=="}),
    ("conciliacao", _corpo()),
    ("importar", _imp(vincular=[])),
])
def test_toda_rota_exige_token_e_recusa_campo_a_mais(banco, caminho, corpo):
    assert cliente.post(f"{BASE}/{caminho}", json=corpo).status_code == 403
    r = cliente.post(f"{BASE}/{caminho}", headers=COM_TOKEN, json={**corpo, "usuario": DONO})
    assert r.status_code == 422
    r = cliente.post(f"{BASE}/{caminho}", headers=COM_TOKEN,
                     json={**corpo, "edicoes": [{**_edicoes()[0], "categoria_id": "x"}]})
    assert r.status_code == 422
    assert banco["lidos"] == [] and banco["importou"] == []


def test_modo_mock_mostra_a_previa_e_nao_deixa_importar(banco, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", True)
    assert cliente.get(BASE).json()["aviso_mock"] == ext.MODO_MOCK
    d = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                     json={"banco": "C6 Bank", "nome": "e.pdf", "conteudo": b64(PDF)}).json()
    assert d["pode_importar"] is False and len(d["linhas"]) == 2


def test_sem_dono_configurado_leva_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    assert cliente.get(BASE).status_code == 503
    r = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                     json={"banco": "C6 Bank", "nome": "e.pdf", "conteudo": b64(PDF)})
    assert r.status_code == 503
    assert "OWNER_USER_ID" in r.json()["detail"]
