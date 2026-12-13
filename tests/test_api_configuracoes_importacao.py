"""⚙️ Configurações → 🔁 Atualização de dados → 💳 Fatura do cartão, na web.

Dado sintético ("LOJA TESTE"); gravação simulada -- nada aqui grava no banco.
Confere que as rotas chamam as MESMAS funções de ``core.controle`` do
Streamlit, como o dono configurado; que toda rota POST exige o token e recusa
campo a mais; que a conta tem de estar entre as oferecidas; que limpar exige
confirmação e vencimento; e que recusa do ambiente sai em frase neutra.
"""
from __future__ import annotations

import base64
from datetime import date

import pytest
from fastapi.testclient import TestClient

import api.configuracoes_importacao as imp
import core.controle as controle
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import fatura_cartao_previa as previa
from core.config import settings
from core.user_context import require_user

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "44444444-4444-4444-4444-444444444444"
CONTA = "55555555-5555-5555-5555-555555555555"
BASE = "/api/configuracoes/importacao/fatura"

CABECALHO_CSV = ("Data de Compra;Nome no Cartão;Final do Cartão;Categoria;Descrição;"
                 "Parcela;Valor (em US$);Cotação (em R$);Valor (em R$)\n")
CSV = (CABECALHO_CSV
       + "05/02/2026;PESSOA TESTE;1111;Mercado;LOJA TESTE;3/12;0;0;37.80\n"
       + "06/04/2026;PESSOA TESTE;2222;-;Pag Fatura Boleto;Única;0;0;-145.86\n"
       + "28/04/2026;PESSOA TESTE;1111;-;Anuidade Diferenciada;12/12;0;0;98.00\n"
       + "28/04/2026;PESSOA TESTE;1111;-;Estorno LOJA TESTE;Única;0;0;-10.00\n")


def b64(texto: str) -> str:
    return base64.b64encode(texto.encode("utf-8")).decode("ascii")


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(settings, "MOCK_MODE", False)


@pytest.fixture
def banco(monkeypatch):
    b: dict = {"uids": [], "contas": [{"id": CONTA, "nome": "Cartão Teste"}],
               "importou": [], "corrigiu": [], "limpou": [],
               "resposta": {"ok": True, "summary": {"inserted": 3, "skipped": 1}}}

    def contas():
        b["uids"].append(require_user())
        return list(b["contas"])

    def importar(dados, vencimento, conta):
        b["uids"].append(require_user())
        b["importou"].append((dados, vencimento, conta))
        if isinstance(b["resposta"], Exception):
            raise b["resposta"]
        return b["resposta"]

    def corrigir(conta):
        b["corrigiu"].append(conta)
        return b.get("corrigidos", 2)

    def limpar(conta, vencimento=None):
        b["limpou"].append((conta, vencimento))
        return b.get("apagados", 4)

    monkeypatch.setattr(controle, "get_contas_cartao_credito", contas)
    monkeypatch.setattr(controle, "importar_fatura_cartao_csv", importar)
    monkeypatch.setattr(controle, "corrigir_classificacao_pagamentos_fatura", corrigir)
    monkeypatch.setattr(controle, "limpar_transacoes_cartao", limpar)
    return b


# -- core: as contas da prévia ----------------------------------------------------

def test_vencimento_sai_do_nome_do_arquivo_ou_de_hoje_com_dia_ate_28():
    assert previa.inferir_vencimento("Fatura_2026-07-10.csv") == date(2026, 7, 10)
    assert previa.inferir_vencimento("fatura-2026_02_31.csv", date(2026, 3, 30)) == date(2026, 3, 28)
    assert previa.inferir_vencimento(None, date(2026, 5, 12)) == date(2026, 5, 12)


def test_resumo_separa_compras_tarifas_pagamentos_e_estornos():
    rows = controle.parse_fatura_cartao_csv(CSV.encode("utf-8"), date(2026, 5, 10))["rows"]
    r = previa.resumo_previa(rows)
    assert r["compras_reais"] == 37.80
    assert r["tarifas"] == 98.00
    assert r["pagamentos"] == 145.86
    assert r["estornos"] == 10.00
    assert r["net_total"] == round(37.80 + 98.00 - 10.00 - 145.86, 2)
    assert r["total_bruto"] == round(37.80 + 145.86 + 98.00 + 10.00, 2)


def test_view_usa_as_mesmas_funcoes_do_core():
    from views import credit_card_invoice_upload as view
    assert view._infer_due_date_from_filename is previa.inferir_vencimento
    assert view._invoice_upload_summary is previa.resumo_previa


def test_falha_de_ambiente_reconhece_mock_e_banco():
    assert previa.falha_de_ambiente("Modo mock ativo — importação não executada.")
    assert previa.falha_de_ambiente("Banco não configurado.")
    assert previa.falha_de_ambiente("OWNER_USER_ID não configurado.")
    assert not previa.falha_de_ambiente("Fatura sem linhas válidas.")


# -- leitura ----------------------------------------------------------------------

def test_tela_lista_os_cartoes_como_o_dono(banco):
    r = cliente.get(BASE)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["contas"] == [{"id": CONTA, "nome": "Cartão Teste"}]
    assert corpo["aviso_sem_conta"] is None
    assert corpo["linhas_previa"] == previa.LINHAS_PREVIA
    assert banco["uids"] == [DONO]


def test_sem_cartao_cadastrado_a_tela_diz_o_que_fazer(banco):
    banco["contas"] = []
    corpo = cliente.get(BASE).json()
    assert corpo["contas"] == []
    assert corpo["aviso_sem_conta"] == imp.SEM_CONTA


def test_previa_le_o_csv_sem_gravar(banco):
    r = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                     json={"nome": "Fatura_2026-05-10.csv", "conteudo": b64(CSV)})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["vencimento"] == "2026-05-10"
    assert corpo["total_linhas"] == 4
    assert corpo["linhas"][0] == {
        "linha": 2, "compra": "2026-02-05", "vencimento": "2026-05-10", "final": "1111",
        "categoria": corpo["linhas"][0]["categoria"], "descricao": "LOJA TESTE",
        "parcela": "3/12", "tipo": "despesa", "valor": 37.8}
    assert corpo["linhas"][1]["tipo"] == "crédito"
    assert corpo["parceladas"] == 2
    assert corpo["cartoes"] == ["1111", "2222"]
    assert corpo["erros"] == [] and corpo["pode_importar"] is True
    assert corpo["resumo"]["tarifas"] == 98.0
    # A prévia não leva o nome impresso no cartão.
    assert "PESSOA TESTE" not in r.text
    assert banco["importou"] == []


def test_previa_com_vencimento_escolhido_vence_o_do_nome(banco):
    r = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                     json={"nome": "Fatura_2026-05-10.csv", "conteudo": b64(CSV),
                           "vencimento": "2026-06-15"})
    corpo = r.json()
    assert corpo["vencimento"] == "2026-06-15"
    assert corpo["vencimento_do_nome"] == "2026-05-10"
    assert corpo["linhas"][0]["vencimento"] == "2026-06-15"


def test_previa_mostra_cinco_erros_e_conta_o_resto(banco, monkeypatch):
    def parse(dados, venc):
        return {"ok": False, "errors": [f"Linha {i}: data inválida" for i in range(8)],
                "rows": [], "summary": {}}
    monkeypatch.setattr(controle, "parse_fatura_cartao_csv", parse)
    corpo = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                         json={"nome": "f.csv", "conteudo": b64(CSV)}).json()
    assert len(corpo["erros"]) == 5 and corpo["erros_extra"] == 3
    assert corpo["pode_importar"] is False


def test_previa_sem_colunas_obrigatorias_nao_deixa_importar(banco):
    corpo = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                         json={"nome": "f.csv", "conteudo": b64("a;b\n1;2\n")}).json()
    assert corpo["total_linhas"] == 0
    assert corpo["erros"][0].startswith("Colunas obrigatórias ausentes")
    assert corpo["pode_importar"] is False


@pytest.mark.parametrize("conteudo, recado", [
    ("não é base64!", imp.ARQUIVO_INVALIDO),
    (base64.b64encode(b"").decode() or "=", imp.ARQUIVO_INVALIDO),
])
def test_arquivo_invalido_leva_422(banco, conteudo, recado):
    r = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                     json={"nome": "f.csv", "conteudo": conteudo})
    assert r.status_code == 422
    assert r.json()["detail"] == recado


def test_arquivo_grande_demais_leva_422(banco, monkeypatch):
    monkeypatch.setattr(imp, "TAMANHO_MAXIMO", 10)
    r = cliente.post(f"{BASE}/previa", headers=COM_TOKEN,
                     json={"nome": "f.csv", "conteudo": b64(CSV)})
    assert r.status_code == 422
    assert r.json()["detail"] == imp.ARQUIVO_GRANDE


# -- gravação ---------------------------------------------------------------------

def _importar(**extra):
    corpo = {"nome": "f.csv", "conteudo": b64(CSV), "vencimento": "2026-05-10",
             "conta": CONTA, **extra}
    return cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=corpo)


def test_importar_chama_a_funcao_do_streamlit_como_o_dono(banco):
    r = _importar()
    assert r.status_code == 200
    assert r.json() == {"ok": True, "inseridos": 3, "ignorados": 1,
                        "mensagem": "Fatura importada: 3 novo(s) lançamento(s), "
                                    "1 duplicado(s) ignorado(s)."}
    assert banco["importou"] == [(CSV.encode("utf-8"), date(2026, 5, 10), CONTA)]
    assert set(banco["uids"]) == {DONO}


def test_importar_em_conta_nao_oferecida_leva_422_sem_gravar(banco):
    r = _importar(conta="66666666-6666-6666-6666-666666666666")
    assert r.status_code == 422
    assert r.json()["detail"] == imp.CONTA_DESCONHECIDA
    assert banco["importou"] == []


def test_recusa_do_arquivo_aparece_como_veio(banco):
    banco["resposta"] = {"ok": False, "message": "Fatura sem linhas válidas."}
    assert _importar().json() == {"ok": False, "mensagem": "Fatura sem linhas válidas."}


def test_recusa_do_ambiente_vira_frase_neutra(banco):
    banco["resposta"] = {"ok": False, "message": "Modo mock ativo — importação não executada."}
    assert _importar().json() == {"ok": False, "mensagem": imp.FALHA_IMPORTACAO}


def test_erro_do_banco_leva_503_sem_texto_tecnico(banco):
    segredo = "postgresql://usuario:" + "senha_teste_123" + "@exemplo.test:5432/db"
    banco["resposta"] = RuntimeError(f"falhou em {segredo}")
    r = _importar()
    assert r.status_code == 503
    assert r.json()["detail"] == imp.FALHA_BANCO
    assert "senha_teste_123" not in r.text


def test_corrigir_pagamentos(banco):
    r = cliente.post(f"{BASE}/corrigir-pagamentos", headers=COM_TOKEN, json={"conta": CONTA})
    assert r.json()["mensagem"] == "✅ 2 pagamento(s) de fatura reclassificado(s) corretamente."
    banco["corrigidos"] = 0
    r = cliente.post(f"{BASE}/corrigir-pagamentos", headers=COM_TOKEN, json={"conta": CONTA})
    assert r.json()["mensagem"] == ("Nenhum lançamento incorreto encontrado — "
                                    "dados já estão corretos.")
    assert banco["corrigiu"] == [CONTA, CONTA]


def test_limpar_exige_confirmacao_e_vencimento(banco):
    sem_conf = cliente.post(f"{BASE}/limpar", headers=COM_TOKEN,
                            json={"conta": CONTA, "vencimento": "2026-05-10"})
    sem_venc = cliente.post(f"{BASE}/limpar", headers=COM_TOKEN,
                            json={"conta": CONTA, "confirmar": True})
    falso = cliente.post(f"{BASE}/limpar", headers=COM_TOKEN,
                         json={"conta": CONTA, "vencimento": "2026-05-10", "confirmar": False})
    assert {sem_conf.status_code, sem_venc.status_code, falso.status_code} == {422}
    assert banco["limpou"] == []
    r = cliente.post(f"{BASE}/limpar", headers=COM_TOKEN,
                     json={"conta": CONTA, "vencimento": "2026-05-10", "confirmar": True})
    assert r.status_code == 200 and r.json()["apagados"] == 4
    assert banco["limpou"] == [(CONTA, date(2026, 5, 10))]


def test_limpar_sem_nada_a_apagar(banco):
    banco["apagados"] = 0
    r = cliente.post(f"{BASE}/limpar", headers=COM_TOKEN,
                     json={"conta": CONTA, "vencimento": "2026-05-10", "confirmar": True})
    assert r.json()["mensagem"] == "Nenhum lançamento encontrado para esta fatura."


@pytest.mark.parametrize("caminho, corpo", [
    ("previa", {"nome": "f.csv", "conteudo": "YQ=="}),
    ("importar", {"nome": "f.csv", "conteudo": "YQ==", "vencimento": "2026-05-10",
                  "conta": CONTA}),
    ("corrigir-pagamentos", {"conta": CONTA}),
    ("limpar", {"conta": CONTA, "vencimento": "2026-05-10", "confirmar": True}),
])
def test_toda_rota_exige_token_e_recusa_campo_a_mais(banco, caminho, corpo):
    assert cliente.post(f"{BASE}/{caminho}", json=corpo).status_code == 403
    r = cliente.post(f"{BASE}/{caminho}", headers=COM_TOKEN, json={**corpo, "usuario": DONO})
    assert r.status_code == 422
    assert banco["importou"] == [] and banco["corrigiu"] == [] and banco["limpou"] == []


def test_conta_com_caracter_estranho_e_recusada_antes_do_banco(banco):
    r = cliente.post(f"{BASE}/corrigir-pagamentos", headers=COM_TOKEN,
                     json={"conta": "x' OR 1=1 --"})
    assert r.status_code == 422
    assert banco["corrigiu"] == []


def test_sem_dono_configurado_leva_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    assert cliente.get(BASE).status_code == 503
    r = cliente.post(f"{BASE}/corrigir-pagamentos", headers=COM_TOKEN, json={"conta": CONTA})
    assert r.status_code == 503
    assert "OWNER_USER_ID" in r.json()["detail"]
