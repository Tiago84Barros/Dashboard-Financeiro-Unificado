"""Gravação do Open Finance: conta corrente pelo caminho do extrato.

Tudo com dado inventado. Classificação, conciliação e escrita entram como
dublês: o que se testa aqui são as regras que evitam contar duas vezes.
"""
from __future__ import annotations

from datetime import date

import pytest

from core.bank_statement_import import build_bank_statement_hash
from core.open_finance import gravacao
from core.open_finance.gravacao import (
    GravacaoRecusada,
    ResultadoGravacao,
    conferir_corte,
    formatar_resultado,
    gravar_conta_corrente,
    movimento_de_transacao,
)
from core.open_finance.resumo import data_local
from scripts import open_finance_previa

CORTE = date(2026, 11, 5)


def _tx(id_, dia, tipo="DEBIT", status="POSTED", valor=10.0, descricao="LOJA FICTICIA"):
    return {"id": id_, "date": dia, "type": tipo, "status": status,
            "amount": valor, "description": descricao}


TRANSACOES = [
    _tx("t1", "2026-11-03T00:00:00.000Z"),                      # antes do corte
    _tx("t2", "2026-11-06T00:00:00.000Z", valor=-25.0),          # saída
    _tx("t3", "2026-11-07T00:00:00.000Z", tipo="CREDIT", valor=300.0, descricao="PIX FICTICIO"),
    _tx("t4", "2026-11-08T00:00:00.000Z", status="PENDING"),     # pendente no banco
    _tx("t5", "2026-11-09T00:00:00.000Z", descricao="  "),       # sem descrição
]


class Pecas:
    """Dublês de classificar, conciliar e importar, que guardam o que viram."""

    def __init__(self, *, ok=True, ja=(), vinculos=None, categoria=True, retorno=None):
        self.ok, self.ja, self.vinculos, self.categoria = ok, set(ja), vinculos or {}, categoria
        self.retorno = retorno
        self.classificadas = self.conciliadas = self.importadas = None
        self.origem = self.banco = None

    def classificar(self, linhas, banco):
        self.classificadas = linhas
        return [{**linha, "categoria_id": ("cat-1" if self.categoria and linha["valor"] < 0 else None)}
                for linha in linhas]

    def conciliar(self, linhas):
        self.conciliadas = linhas
        return {"ok": self.ok, "ja_importados": self.ja, "vinculos": self.vinculos}

    def importar(self, linhas, origem, banco):
        self.importadas, self.origem, self.banco = linhas, origem, banco
        if self.retorno is not None:
            return self.retorno
        publicados = sum(1 for linha in linhas if linha.get("categoria_id"))
        return {"ok": True, "summary": {"inserted": len(linhas), "published": publicados, "skipped": 0}}

    def kw(self):
        return {"classificar": self.classificar, "conciliar": self.conciliar, "importar": self.importar}


# ── conversão ────────────────────────────────────────────────────────────────

def test_sinal_vem_do_tipo_e_nao_do_amount():
    saida = movimento_de_transacao(_tx("a", "2026-11-06", tipo="DEBIT", valor=25.0), "C6 Bank")
    entrada = movimento_de_transacao(_tx("b", "2026-11-06", tipo="CREDIT", valor=-25.0), "C6 Bank")
    assert (saida["valor"], saida["direcao"]) == (-25.0, "saida")
    assert (entrada["valor"], entrada["direcao"]) == (25.0, "entrada")


def test_linha_tem_o_formato_do_extrato_e_a_origem_do_open_finance():
    linha = movimento_de_transacao(_tx("abc", "2026-11-06T00:00:00Z"), "C6 Bank")
    assert linha["data_movimento"] == date(2026, 11, 6)
    assert linha["origem_arquivo"] == "open_finance:pluggy"
    assert linha["id_externo"] == "pluggy:abc"
    assert linha["status_classificacao"] == "pendente"
    assert linha["descricao_normalizada"]


def test_descricao_vazia_vira_sem_descricao():
    linha = movimento_de_transacao(_tx("a", "2026-11-06", descricao=" \n "), "C6 Bank")
    assert linha["descricao_original"] == "Sem descrição"


def test_sem_data_nao_vira_linha():
    assert movimento_de_transacao(_tx("a", None), "C6 Bank") is None


@pytest.mark.parametrize(("bruto", "esperado"), [
    ("2026-11-06T00:00:00.000Z", date(2026, 11, 6)),   # só o dia: fica como veio
    ("2026-11-07T01:30:00.000Z", date(2026, 11, 6)),   # 22h30 em Brasília
    ("2026-11-06T15:00:00Z", date(2026, 11, 6)),
    ("2026-11-06T22:00:00-03:00", date(2026, 11, 6)),
    ("2026-11-06", date(2026, 11, 6)),
    ("lixo", None),
])
def test_data_local_no_horario_de_brasilia(bruto, esperado):
    assert data_local(bruto) == esperado


# ── identidade ───────────────────────────────────────────────────────────────

def test_hash_sai_do_id_externo_e_nao_do_texto():
    a = movimento_de_transacao(_tx("x1", "2026-11-06"), "C6 Bank")
    b = movimento_de_transacao(_tx("x2", "2026-11-06"), "C6 Bank")   # mesmo texto, outro id
    a_editada = {**a, "descricao_original": "OUTRO TEXTO", "descricao_normalizada": "outro texto"}
    assert build_bank_statement_hash(a) != build_bank_statement_hash(b)
    assert build_bank_statement_hash(a) == build_bank_statement_hash(a_editada)


def test_hash_do_pdf_continua_o_mesmo():
    linha_pdf = {"banco": "C6 Bank", "data_movimento": date(2026, 11, 6), "valor": -25.0,
                 "tipo_original_banco": "Saida PIX", "descricao_original": "PIX FICTICIO"}
    assert build_bank_statement_hash(linha_pdf) == build_bank_statement_hash({**linha_pdf, "id_externo": ""})
    assert len(build_bank_statement_hash(linha_pdf)) == 64


# ── regras da gravação ───────────────────────────────────────────────────────

def test_simulacao_nao_escreve_e_conta_cada_motivo():
    pecas = Pecas()
    r = gravar_conta_corrente(TRANSACOES, banco="C6 Bank", a_partir_de=CORTE, **pecas.kw())
    assert pecas.importadas is None
    assert r.simulado
    assert (r.lidos, r.antes_do_corte, r.pendentes_no_banco) == (5, 1, 1)
    assert [linha["id_externo"] for linha in pecas.classificadas] == ["pluggy:t2", "pluggy:t3", "pluggy:t5"]
    assert r.sem_categoria == 1   # o crédito, no dublê, não ganha categoria


def test_grava_pelo_caminho_do_extrato_com_a_origem():
    pecas = Pecas()
    r = gravar_conta_corrente(TRANSACOES, banco="C6 Bank", a_partir_de=CORTE, gravar=True, **pecas.kw())
    assert pecas.origem == "open_finance:pluggy" and pecas.banco == "C6 Bank"
    assert (r.gravados, r.publicados, r.simulado) == (3, 2, False)


def test_par_com_lancamento_manual_espera_conferencia():
    pecas = Pecas(vinculos={0: {"transaction_id": "manual-1", "forca": "forte"}}, ja={2})
    r = gravar_conta_corrente(TRANSACOES, banco="C6 Bank", a_partir_de=CORTE, gravar=True, **pecas.kw())
    assert [linha["id_externo"] for linha in pecas.importadas] == ["pluggy:t3"]
    assert (r.aguardando_conferencia, r.ja_gravados, r.gravados) == (1, 1, 1)


def test_sem_conciliacao_nada_grava():
    pecas = Pecas(ok=False)
    with pytest.raises(GravacaoRecusada):
        gravar_conta_corrente(TRANSACOES, banco="C6 Bank", a_partir_de=CORTE, gravar=True, **pecas.kw())
    assert pecas.importadas is None


def test_escrita_recusada_vira_erro():
    pecas = Pecas(retorno={"ok": False, "message": "Banco nao configurado."})
    with pytest.raises(GravacaoRecusada, match="Banco nao configurado"):
        gravar_conta_corrente(TRANSACOES, banco="C6 Bank", a_partir_de=CORTE, gravar=True, **pecas.kw())


def test_nada_depois_do_corte_nao_chama_o_banco():
    pecas = Pecas()
    r = gravar_conta_corrente(TRANSACOES[:1], banco="C6 Bank", a_partir_de=CORTE, gravar=True, **pecas.kw())
    assert pecas.classificadas is None and r.gravados == 0


def test_corte_tem_de_ser_depois_do_ultimo_pdf():
    conferir_corte(date(2026, 11, 5), None)
    conferir_corte(date(2026, 11, 5), date(2026, 11, 4))
    with pytest.raises(GravacaoRecusada):
        conferir_corte(date(2026, 11, 5), date(2026, 11, 5))


def test_resultado_formatado_so_com_contagens():
    r = ResultadoGravacao(lidos=5, antes_do_corte=1, pendentes_no_banco=1, sem_categoria=1)
    texto = formatar_resultado(r)
    assert "gravaria 3" in texto
    for sensivel in ("LOJA", "PIX", "25", "300"):
        assert sensivel not in texto


# ── script ───────────────────────────────────────────────────────────────────

class ClienteFalso:
    def item(self, item_id):
        return {"connector": {"name": "C6 Bank"}, "status": "UPDATED", "executionStatus": "SUCCESS"}

    def contas(self, item_id):
        return [{"id": "conta-b", "type": "BANK", "subtype": "CHECKING_ACCOUNT"},
                {"id": "conta-c", "type": "CREDIT", "subtype": "CREDIT_CARD"}]

    def transacoes(self, account_id, *, desde, ate):
        return iter(TRANSACOES if account_id == "conta-b" else [_tx("c1", "2026-11-06")])


def test_script_grava_so_a_conta_corrente():
    chamadas = []

    def gravador(transacoes, *, banco, a_partir_de, gravar):
        chamadas.append((len(transacoes), banco, a_partir_de, gravar))
        return ResultadoGravacao(lidos=len(transacoes), gravados=2, simulado=False)

    linhas = open_finance_previa.executar(ClienteFalso(), ["i"], dias=30, hoje=date(2026, 12, 14),
                                          a_partir_de=CORTE, gravar=True, gravador=gravador)
    assert chamadas == [(5, "C6 Bank", CORTE, True)]
    assert "  cartão: não grava neste passo" in linhas
    assert linhas[-1] == "Gravação concluída."


def test_script_sem_corte_nao_chama_a_gravacao():
    def gravador(*a, **k):
        raise AssertionError("não devia gravar")

    linhas = open_finance_previa.executar(ClienteFalso(), ["i"], dias=30, hoje=date(2026, 12, 14),
                                          gravador=gravador)
    assert linhas[-1] == "Nada foi gravado."


def test_script_gravar_sem_corte_e_recusado():
    with pytest.raises(GravacaoRecusada):
        open_finance_previa.executar(ClienteFalso(), ["i"], dias=30, gravar=True)


def test_main_gravar_sem_corte_e_erro_de_uso(capsys):
    with pytest.raises(SystemExit) as saida:
        open_finance_previa.main(["--gravar"])
    assert saida.value.code == 2
    assert "--a-partir-de" in capsys.readouterr().err


def test_main_corte_antes_do_pdf_sai_com_3(monkeypatch, capsys):
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("PLUGGY_CLIENT_ID", "id-falso")
    monkeypatch.setenv("PLUGGY_CLIENT_SECRET", "segredo-falso")
    monkeypatch.setenv("PLUGGY_ITEM_IDS", "11111111-2222-3333-4444-555555555555")
    hoje = date.today()
    monkeypatch.setattr(open_finance_previa, "ultimo_extrato_pdf", lambda: hoje)
    assert open_finance_previa.main(["--a-partir-de", hoje.isoformat()]) == 3
    assert "último extrato em PDF" in capsys.readouterr().err


def test_modulo_nao_puxa_o_banco_ao_importar():
    assert "sqlalchemy" not in vars(gravacao)
