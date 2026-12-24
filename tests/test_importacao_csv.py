"""Importação genérica de CSV grava nas tabelas que as telas leem.

Antes, Configurações → Banco → Rotas de importação gravava em ``transacoes``,
``operacoes`` e ``proventos``, tabelas que nenhuma tela lê. Estes testes
prendem o destino novo (``transactions``, ``investment_transactions`` e
``dividends``), a reimportação sem duplicar e a simulação sem gravar.
Dados sintéticos.
"""
from __future__ import annotations

import io

import pandas as pd
import pytest
from sqlalchemy import create_engine, text

from core import importacao_csv as imp

_DONO = "dono-teste"


def _engine():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE accounts (id TEXT PRIMARY KEY, user_id TEXT, "
            "name TEXT, type TEXT)"
        ))
        conn.execute(text("""
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL, account_id TEXT NOT NULL,
                category_id TEXT, description TEXT NOT NULL,
                amount NUMERIC NOT NULL, due_date DATE NOT NULL,
                payment_date DATE, type TEXT, status TEXT, source TEXT
            )
        """))
        conn.execute(text("""
            CREATE TABLE investment_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT, asset_id TEXT, type TEXT, quantity NUMERIC,
                unit_price NUMERIC, fees NUMERIC, transaction_date DATE,
                broker TEXT, external_id TEXT UNIQUE
            )
        """))
        conn.execute(text("CREATE TABLE assets (id TEXT PRIMARY KEY, ticker TEXT, name TEXT)"))
        conn.execute(text("""
            CREATE TABLE dividends (
                id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
                user_id TEXT NOT NULL, asset_id TEXT NOT NULL,
                type TEXT NOT NULL, amount_per_unit NUMERIC,
                quantity NUMERIC, total_amount NUMERIC NOT NULL,
                ex_date DATE, payment_date DATE NOT NULL, external_id TEXT,
                quantity_placeholder BOOLEAN NOT NULL DEFAULT 0
            )
        """))
        conn.execute(text(
            "CREATE UNIQUE INDEX ux_div_ext ON dividends(external_id) "
            "WHERE external_id IS NOT NULL"
        ))
        conn.execute(text(
            "INSERT INTO accounts VALUES "
            "('cartao', :u, 'Cartão Teste', 'credit_card'), "
            "('corrente', :u, 'Conta Teste', 'checking'), "
            "('outra', 'outro-dono', 'Conta Alheia', 'checking')"
        ), {"u": _DONO})
    return engine


@pytest.fixture
def banco(monkeypatch):
    engine = _engine()
    monkeypatch.setattr(imp.settings, "OWNER_USER_ID", _DONO)
    monkeypatch.setattr(imp, "ensure_external_id_columns", lambda e: None)
    monkeypatch.setattr(imp, "get_or_create_b3_account", lambda c, u: "conta-b3")
    monkeypatch.setattr(
        imp, "batch_get_or_create_assets",
        lambda conn, itens: {t: f"ativo-{t}" for t, _, _ in itens},
    )
    def _existentes(conn, tabela, ids):  # o original usa ANY(), só Postgres
        if not ids:
            return set()
        marcas = ", ".join(f":i{n}" for n in range(len(ids)))
        return {
            r[0] for r in conn.execute(
                text(f"SELECT external_id FROM {tabela} WHERE external_id IN ({marcas})"),
                {f"i{n}": v for n, v in enumerate(ids)},
            )
        }

    monkeypatch.setattr(imp, "batch_filter_existing_external_ids", _existentes)
    recalculos: list[str] = []
    monkeypatch.setattr(
        imp, "_recalcular_carteira",
        lambda engine, owner, summary: recalculos.append(owner),
    )
    monkeypatch.setattr(imp, "_limpar_caches", lambda tipo: engine.caches.append(tipo))
    engine.recalculos = recalculos
    engine.caches = []
    return engine


def _df(linhas: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(linhas, dtype=str).fillna("")


def _contar(engine, tabela: str) -> int:
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT COUNT(*) FROM {tabela}")).scalar()


# ── leitura ──────────────────────────────────────────────────────────────────

def test_le_csv_com_ponto_e_virgula_e_cabecalho_com_acento():
    dados = "Descrição;Valor;Data Competência;Tipo\nMercado Teste;1.234,56;05/07/2026;Despesa\n"
    df = imp.ler_arquivo("extrato.csv", dados.encode("latin-1"))
    assert list(df.columns) == ["descricao", "valor", "data_competencia", "tipo"]
    assert df.iloc[0]["valor"] == "1.234,56"


def test_le_xlsx():
    buffer = io.BytesIO()
    pd.DataFrame([{"ticker": "AAAA3", "tipo": "compra"}]).to_excel(buffer, index=False)
    df = imp.ler_arquivo("operacoes.xlsx", buffer.getvalue())
    assert df.iloc[0]["ticker"] == "AAAA3"


def test_xlsx_com_data_de_verdade_do_excel_vale_a_data(banco):
    """Célula de data do Excel chega como "2026-07-01 00:00:00" com dtype=str."""
    from datetime import date, datetime

    buffer = io.BytesIO()
    pd.DataFrame([{
        "ticker": "AAAA3", "tipo": "compra", "quantidade": 10,
        "preco_unitario": 12.5, "data_operacao": datetime(2026, 7, 1),
    }]).to_excel(buffer, index=False)
    df = imp.ler_arquivo("operacoes.xlsx", buffer.getvalue())
    resumo = imp.importar_csv("operacoes", df, simular=False, engine=banco)

    assert resumo["status"] == "success", resumo["errors"]
    with banco.connect() as conn:
        data_gravada = conn.execute(text(
            "SELECT transaction_date FROM investment_transactions"
        )).scalar()
    assert str(data_gravada)[:10] == date(2026, 7, 1).isoformat()


def test_recusa_extensao_desconhecida():
    with pytest.raises(imp.ArquivoInvalido):
        imp.ler_arquivo("planilha.ods", b"x")


# ── transações ──────────────────────────────────────────────────────────────

_TRANSACOES = [
    {"descricao": "Mercado Teste", "valor": "100,00",
     "data_competencia": "01/07/2026", "tipo": "despesa"},
    {"descricao": "Salário Teste", "valor": "5000", "data_competencia": "2026-07-05",
     "tipo": "Receita", "status": "pago"},
    {"descricao": "Café Teste", "valor": "8,50", "data_competencia": "06/07/2026",
     "tipo": "despesa"},
    {"descricao": "Café Teste", "valor": "8,50", "data_competencia": "06/07/2026",
     "tipo": "despesa"},
]


def test_transacoes_vao_para_transactions_na_conta_corrente(banco):
    resumo = imp.importar_csv("transacoes", _df(_TRANSACOES), simular=False, engine=banco)

    assert resumo["status"] == "success"
    assert resumo["transactions_imported"] == 4
    with banco.connect() as conn:
        linhas = conn.execute(text(
            "SELECT user_id, account_id, description, amount, type, status, source "
            "FROM transactions ORDER BY id"
        )).fetchall()
    assert {r.account_id for r in linhas} == {"corrente"}
    assert {r.user_id for r in linhas} == {_DONO}
    assert {r.source for r in linhas} == {"import"}
    assert [float(r.amount) for r in linhas] == [-100.0, 5000.0, -8.5, -8.5]
    assert [r.type for r in linhas] == ["expense", "income", "expense", "expense"]
    assert banco.caches == ["transacoes"]


def test_transferencia_mantem_o_sinal_do_arquivo(banco):
    """Transferência vai para os dois lados; o sinal digitado é a direção."""
    linhas = [
        {"descricao": "Transferência saída teste", "valor": "-100,00",
         "data_competencia": "01/07/2026", "tipo": "transferencia"},
        {"descricao": "Transferência entrada teste", "valor": "40,00",
         "data_competencia": "02/07/2026", "tipo": "transferencia"},
    ]
    resumo = imp.importar_csv("transacoes", _df(linhas), simular=False, engine=banco)

    assert resumo["transactions_imported"] == 2
    with banco.connect() as conn:
        valores = [float(r[0]) for r in conn.execute(text(
            "SELECT amount FROM transactions ORDER BY id"
        ))]
    assert valores == [-100.0, 40.0]


def test_reimportar_transacoes_nao_duplica_e_mantem_repeticao_legitima(banco):
    imp.importar_csv("transacoes", _df(_TRANSACOES), simular=False, engine=banco)
    segundo = imp.importar_csv("transacoes", _df(_TRANSACOES), simular=False, engine=banco)

    assert segundo["transactions_imported"] == 0
    assert segundo["duplicates_skipped"] == 4
    assert _contar(banco, "transactions") == 4

    # Um terceiro café igual no arquivo é um café a mais, não duplicata.
    terceiro = imp.importar_csv(
        "transacoes", _df(_TRANSACOES + [_TRANSACOES[-1]]), simular=False, engine=banco,
    )
    assert terceiro["transactions_imported"] == 1
    assert _contar(banco, "transactions") == 5


def test_transacao_de_cartao_e_recusada_na_linha(banco):
    linhas = _TRANSACOES[:1] + [{
        "descricao": "Fatura cartão teste", "valor": "300",
        "data_competencia": "10/07/2026", "tipo": "despesa",
    }]
    resumo = imp.importar_csv("transacoes", _df(linhas), simular=False, engine=banco)

    assert resumo["status"] == "partial_success"
    assert resumo["transactions_imported"] == 1
    assert resumo["errors"] == [f"Linha 3: {imp.MSG_CARTAO}"]


def test_sem_conta_de_movimentacao_nao_grava(banco):
    with banco.begin() as conn:
        conn.execute(text("DELETE FROM accounts WHERE type = 'checking'"))
    resumo = imp.importar_csv("transacoes", _df(_TRANSACOES), simular=False, engine=banco)

    assert resumo["status"] == "failed"
    assert imp.MSG_SEM_CONTA in resumo["errors"]
    assert _contar(banco, "transactions") == 0


def test_linha_invalida_nomeia_a_linha_sem_copiar_o_conteudo(banco):
    linhas = [{"descricao": "Segredo Teste", "valor": "abc",
               "data_competencia": "01/07/2026", "tipo": "despesa"}]
    resumo = imp.importar_csv("transacoes", _df(linhas), simular=False, engine=banco)

    assert resumo["status"] == "failed"
    assert resumo["errors"] == ["Linha 2: valor vazio ou zero"]
    assert "Segredo" not in " ".join(resumo["errors"])


@pytest.mark.parametrize("bruto", ["NaN", "inf", "-Infinity"])
def test_numero_nao_finito_e_recusado_na_linha(banco, bruto):
    linhas = [
        dict(_TRANSACOES[0], valor=bruto),
        _TRANSACOES[1],
    ]
    resumo = imp.importar_csv("transacoes", _df(linhas), simular=True, engine=banco)
    assert resumo["errors"] == ["Linha 2: valor não é um número"]
    assert resumo["linhas_validas"] == 1

    ops = [dict(_OPERACOES[0], preco_unitario=bruto)]
    resumo = imp.importar_csv("operacoes", _df(ops), simular=True, engine=banco)
    assert resumo["errors"] == ["Linha 2: preco_unitario não é um número"]

    prov = [dict(_PROVENTOS[0], quantidade=bruto)]
    resumo = imp.importar_csv("proventos", _df(prov), simular=True, engine=banco)
    assert resumo["errors"] == ["Linha 2: quantidade não é um número"]


def test_simular_nao_grava(banco):
    resumo = imp.importar_csv("transacoes", _df(_TRANSACOES), simular=True, engine=banco)

    assert resumo["simulado"] is True
    assert resumo["status"] == "success"
    assert resumo["linhas_validas"] == 4
    assert resumo["transactions_imported"] == 0
    assert _contar(banco, "transactions") == 0


def test_coluna_obrigatoria_faltando(banco):
    df = _df([{"descricao": "Mercado Teste", "valor": "10"}])
    resumo = imp.importar_csv("transacoes", df, simular=False, engine=banco)

    assert resumo["status"] == "failed"
    assert resumo["errors"] == ["Faltam colunas: data_competencia, tipo."]


def test_sem_dono_nao_grava(banco, monkeypatch):
    monkeypatch.setattr(imp.settings, "OWNER_USER_ID", "")
    resumo = imp.importar_csv("transacoes", _df(_TRANSACOES), simular=False, engine=banco)

    assert resumo["status"] == "failed"
    assert _contar(banco, "transactions") == 0


# ── operações ───────────────────────────────────────────────────────────────

_OPERACOES = [
    {"ticker": "aaaa3", "tipo": "compra", "quantidade": "100",
     "preco_unitario": "10,50", "data_operacao": "02/07/2026", "taxas": "1,20"},
    {"ticker": "CCCC11", "tipo": "Venda", "quantidade": "5",
     "preco_unitario": "98", "data_operacao": "2026-07-03", "corretora": "CORRETORA TESTE"},
    {"ticker": "AAAA3", "tipo": "compra", "quantidade": "100",
     "preco_unitario": "10,50", "data_operacao": "02/07/2026", "taxas": "1,20"},
]


def test_operacoes_vao_para_investment_transactions(banco):
    resumo = imp.importar_csv("operacoes", _df(_OPERACOES), simular=False, engine=banco)

    assert resumo["status"] == "success"
    assert resumo["transactions_imported"] == 3
    assert banco.recalculos == [_DONO]
    with banco.connect() as conn:
        linhas = conn.execute(text(
            "SELECT asset_id, type, quantity, unit_price, fees, broker "
            "FROM investment_transactions ORDER BY id"
        )).fetchall()
    assert [(r.asset_id, r.type) for r in linhas] == [
        ("ativo-AAAA3", "buy"), ("ativo-CCCC11", "sell"), ("ativo-AAAA3", "buy"),
    ]
    assert float(linhas[0].fees) == 1.2
    assert linhas[1].broker == "CORRETORA TESTE"
    assert linhas[0].broker == "CSV"


def test_reimportar_operacoes_nao_duplica(banco):
    imp.importar_csv("operacoes", _df(_OPERACOES), simular=False, engine=banco)
    segundo = imp.importar_csv("operacoes", _df(_OPERACOES), simular=False, engine=banco)

    assert segundo["transactions_imported"] == 0
    assert segundo["duplicates_skipped"] == 3
    assert _contar(banco, "investment_transactions") == 3
    assert banco.recalculos == [_DONO]
    assert banco.caches == ["operacoes"]  # nada novo, nada a limpar


def test_mesma_compra_em_corretoras_diferentes_nao_e_duplicata(banco):
    """Arquivos separados, mesma compra em duas corretoras: são duas compras."""
    compra = {"ticker": "AAAA3", "tipo": "compra", "quantidade": "100",
              "preco_unitario": "10", "data_operacao": "02/07/2026"}
    imp.importar_csv(
        "operacoes", _df([dict(compra, corretora="CORRETORA TESTE")]),
        simular=False, engine=banco,
    )
    segundo = imp.importar_csv(
        "operacoes", _df([dict(compra, corretora="OUTRA CORRETORA TESTE")]),
        simular=False, engine=banco,
    )

    assert segundo["transactions_imported"] == 1
    assert segundo["duplicates_skipped"] == 0
    assert _contar(banco, "investment_transactions") == 2


def test_recalculo_da_carteira_que_falha_vira_aviso(monkeypatch):
    """recompute_for_user não levanta: devolve ok=False. Isso vira aviso."""
    from data_pipeline.importers.investments import positions

    monkeypatch.setattr(
        positions, "recompute_for_user",
        lambda engine, owner: {"ok": False, "error": "falha teste"},
    )
    summary = {"avisos": []}
    imp._recalcular_carteira(None, _DONO, summary)

    assert summary["_positions_recompute"]["ok"] is False
    assert summary["avisos"] == [
        "Operações gravadas, mas a carteira não foi recalculada: falha teste"
    ]

    monkeypatch.setattr(
        positions, "recompute_for_user", lambda engine, owner: {"ok": True},
    )
    summary = {"avisos": []}
    imp._recalcular_carteira(None, _DONO, summary)
    assert summary["avisos"] == []


def test_operacao_com_quantidade_zero_e_recusada(banco):
    linhas = [dict(_OPERACOES[0], quantidade="0")]
    resumo = imp.importar_csv("operacoes", _df(linhas), simular=False, engine=banco)

    assert resumo["errors"] == ["Linha 2: quantidade deve ser maior que zero"]
    assert _contar(banco, "investment_transactions") == 0


# ── proventos ───────────────────────────────────────────────────────────────

_PROVENTOS = [
    {"ticker": "BBBB4", "tipo": "JCP", "valor_total": "45,00",
     "quantidade": "300", "data_pagamento": "15/07/2026", "data_com": "01/07/2026"},
    {"ticker": "DDDD11", "tipo": "rendimento", "valor_total": "12,34",
     "data_pagamento": "14/07/2026"},
]


def test_proventos_vao_para_dividends_e_sem_quantidade_fica_sem(banco):
    resumo = imp.importar_csv("proventos", _df(_PROVENTOS), simular=False, engine=banco)

    assert resumo["status"] == "success"
    assert resumo["incomes_imported"] == 2
    with banco.connect() as conn:
        linhas = {
            r.asset_id: r for r in conn.execute(text(
                "SELECT asset_id, type, quantity, amount_per_unit, total_amount, "
                "ex_date FROM dividends"
            )).fetchall()
        }
    jcp = linhas["ativo-BBBB4"]
    assert (jcp.type, float(jcp.quantity), float(jcp.amount_per_unit)) == ("jcp", 300.0, 0.15)
    assert str(jcp.ex_date) == "2026-07-01"
    fii = linhas["ativo-DDDD11"]
    assert fii.type == "reit_income"
    assert fii.quantity is None and fii.amount_per_unit is None
    # Proventos também ficam no cache da Carteira: sem limpar, a tela atrasa.
    assert banco.caches == ["proventos"]


def test_reimportar_proventos_nao_duplica(banco):
    imp.importar_csv("proventos", _df(_PROVENTOS), simular=False, engine=banco)
    segundo = imp.importar_csv("proventos", _df(_PROVENTOS), simular=False, engine=banco)

    assert segundo["incomes_imported"] == 0
    assert segundo["duplicates_skipped"] == 2
    assert _contar(banco, "dividends") == 2


def test_ajuste_de_quantidade_sem_linha_nova_limpa_o_cache(banco, monkeypatch):
    """Provento já gravado que só ganha a quantidade: a tela não pode atrasar."""
    imp.importar_csv("proventos", _df(_PROVENTOS), simular=False, engine=banco)
    banco.caches.clear()
    monkeypatch.setattr(imp, "migracao_083_aplicada", lambda e: True)
    monkeypatch.setattr(imp, "ajustar_quantidades_dividendos", lambda conn, linhas: 1)
    segundo = imp.importar_csv("proventos", _df(_PROVENTOS), simular=False, engine=banco)

    assert segundo["incomes_imported"] == 0
    assert banco.caches == ["proventos"]


def test_provento_sem_quantidade_antes_da_083_nao_grava(banco, monkeypatch):
    monkeypatch.setattr(imp, "migracao_083_aplicada", lambda e: False)
    resumo = imp.importar_csv("proventos", _df(_PROVENTOS), simular=False, engine=banco)

    assert resumo["status"] == "partial_success"
    assert resumo["incomes_imported"] == 1
    assert resumo["rows_skipped"] == 1
    assert _contar(banco, "dividends") == 1


def test_falha_no_banco_nao_grava_nada(banco, monkeypatch):
    def _quebra(conn, rows):
        raise RuntimeError("falha simulada")

    monkeypatch.setattr(imp, "batch_insert_dividends", _quebra)
    resumo = imp.importar_csv("proventos", _df(_PROVENTOS), simular=False, engine=banco)

    assert resumo["status"] == "failed"
    assert resumo["incomes_imported"] == 0
    assert _contar(banco, "dividends") == 0


@pytest.mark.parametrize("tipo", imp.TIPOS)
def test_modelo_para_baixar_passa_na_propria_validacao(tipo):
    # O modelo que a tela oferece tem de ser aceito inteiro pela importação.
    df = imp.ler_arquivo(f"modelo_{tipo}.csv", imp.modelo_csv(tipo).encode("utf-8-sig"))
    resumo = imp.importar_csv(tipo, df, simular=True)
    assert resumo["status"] == "success", resumo["errors"]
    assert resumo["linhas_validas"] == 2
