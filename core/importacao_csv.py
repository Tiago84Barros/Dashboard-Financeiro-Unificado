"""Importação genérica de CSV/Excel (Configurações → Banco → Rotas de importação).

Antes, este bloco gravava nas tabelas antigas ``transacoes``, ``operacoes``,
``ativos`` e ``proventos`` (``etl/importacao.py``), que nenhuma tela lê: o
arquivo "entrava" e não aparecia em lugar nenhum. Agora grava nas tabelas que
as telas leem, com as mesmas regras dos outros importadores:

* transações -> ``transactions`` (conta de movimentação do dono, sinal pelo
  tipo, ``source='import'`` como o extrato bancário; cartão de crédito só
  pela fatura, como no lançamento manual);
* operações  -> ``investment_transactions`` (``external_id`` determinístico,
  ativo criado se faltar, carteira recalculada depois);
* proventos  -> ``dividends`` (quantidade ausente fica ausente; regra da
  migração 083).

A tela do Streamlit e a rota da web chamam ESTAS funções. ``simular=True``
lê e valida o arquivo sem tocar no banco.
"""
from __future__ import annotations

import io
import logging
import math
import re
import unicodedata
from collections import Counter
from datetime import date
from typing import Any

import pandas as pd
from sqlalchemy import text

from core.config import settings
from core.import_guard import acquire_transaction_import_lock
from core.lancamento_manual import (
    MSG_CARTAO,
    MSG_SEM_CONTA,
    conta_de_movimentacao,
    texto_de_cartao,
    valor_com_sinal,
)
from data_pipeline.importers.investments.common import (
    ajustar_quantidades_dividendos,
    batch_filter_existing_external_ids,
    batch_get_or_create_assets,
    batch_insert_dividends,
    batch_insert_investment_transactions,
    classify_ticker,
    ensure_external_id_columns,
    finalize_summary,
    get_or_create_b3_account,
    make_external_id,
    make_summary,
    migracao_083_aplicada,
    parse_date_br,
    quantidade_e_valor_unitario,
    safe_error,
    to_float_br,
)

_log = logging.getLogger(__name__)

TIPOS = ("transacoes", "operacoes", "proventos")
EXTENSOES = ("csv", "xlsx")
LINHAS_MAXIMAS = 5000

COLUNAS: dict[str, dict[str, tuple[str, ...]]] = {
    "transacoes": {
        "obrigatorias": ("descricao", "valor", "data_competencia", "tipo"),
        "opcionais": ("data_pagamento", "status"),
    },
    "operacoes": {
        "obrigatorias": (
            "ticker", "tipo", "quantidade", "preco_unitario", "data_operacao",
        ),
        "opcionais": ("taxas", "corretora"),
    },
    "proventos": {
        "obrigatorias": ("ticker", "tipo", "valor_total", "data_pagamento"),
        "opcionais": ("quantidade", "data_com"),
    },
}

VALORES_DE_TIPO: dict[str, tuple[str, ...]] = {
    "transacoes": ("receita", "despesa", "transferencia"),
    "operacoes": ("compra", "venda"),
    "proventos": ("dividendo", "jcp", "rendimento", "amortizacao"),
}

ROTULOS: dict[str, str] = {
    "transacoes": "Transações (receitas e despesas)",
    "operacoes": "Operações de investimento (compra e venda)",
    "proventos": "Proventos (dividendos, JCP, rendimentos)",
}

# Linhas de exemplo do modelo para baixar. Dados fictícios.
_MODELOS: dict[str, list[dict[str, str]]] = {
    "transacoes": [
        {"descricao": "Mercado", "valor": "250,00", "data_competencia": "01/05/2026",
         "tipo": "despesa", "data_pagamento": "01/05/2026", "status": "pago"},
        {"descricao": "Salário", "valor": "8500,00", "data_competencia": "05/05/2026",
         "tipo": "receita", "data_pagamento": "", "status": "pendente"},
    ],
    "operacoes": [
        {"ticker": "AAAA3", "tipo": "compra", "quantidade": "100",
         "preco_unitario": "38,20", "data_operacao": "10/02/2026", "taxas": "0,50",
         "corretora": "CORRETORA TESTE"},
        {"ticker": "CCCC11", "tipo": "venda", "quantidade": "10",
         "preco_unitario": "95,00", "data_operacao": "15/03/2026", "taxas": "",
         "corretora": ""},
    ],
    "proventos": [
        {"ticker": "CCCC11", "tipo": "rendimento", "valor_total": "20,00",
         "data_pagamento": "15/05/2026", "quantidade": "200", "data_com": "30/04/2026"},
        {"ticker": "BBBB4", "tipo": "dividendo", "valor_total": "75,00",
         "data_pagamento": "20/05/2026", "quantidade": "", "data_com": ""},
    ],
}


def modelo(tipo: str) -> pd.DataFrame:
    """Planilha de exemplo do tipo, com as colunas aceitas e dados fictícios."""
    colunas = COLUNAS[tipo]["obrigatorias"] + COLUNAS[tipo]["opcionais"]
    return pd.DataFrame(_MODELOS[tipo], columns=list(colunas))


def modelo_csv(tipo: str) -> str:
    """O modelo em CSV com ponto e vírgula, que o Excel em português abre."""
    return modelo(tipo).to_csv(index=False, sep=";")


_TIPO_TRANSACAO = {
    "receita": "income", "income": "income",
    "despesa": "expense", "expense": "expense",
    "transferencia": "transfer", "transfer": "transfer",
}
_STATUS = {
    "": "settled", "pago": "settled", "paga": "settled", "liquidado": "settled",
    "settled": "settled", "pendente": "pending", "pending": "pending",
    "cancelado": "cancelled", "cancelada": "cancelled", "cancelled": "cancelled",
}
_TIPO_OPERACAO = {"compra": "buy", "buy": "buy", "venda": "sell", "sell": "sell"}
_TIPO_PROVENTO = {
    "dividendo": "dividend", "dividendos": "dividend", "dividend": "dividend",
    "jcp": "jcp", "juros sobre capital proprio": "jcp",
    "rendimento": "reit_income", "rendimentos": "reit_income",
    "reit_income": "reit_income",
    "amortizacao": "amortization", "amortization": "amortization",
}

_SQL_CONTAS = text(
    "SELECT CAST(id AS TEXT) AS id, name, type FROM accounts "
    "WHERE user_id = :uid ORDER BY name"
)
_SQL_JA_GRAVADAS = text(
    "SELECT description, due_date, amount, type, COUNT(*) AS n "
    "FROM transactions WHERE user_id = :uid AND account_id = :acc "
    "AND due_date BETWEEN :ini AND :fim "
    "GROUP BY description, due_date, amount, type"
)
_SQL_INSERIR_TRANSACAO = text(
    "INSERT INTO transactions (user_id, account_id, category_id, description, "
    "amount, due_date, payment_date, type, status, source) VALUES "
    "(:uid, :acc, NULL, :description, :amount, :due_date, :payment_date, "
    ":type, :status, 'import')"
)


class ArquivoInvalido(ValueError):
    """O arquivo não pôde ser lido como planilha."""


# ── leitura ──────────────────────────────────────────────────────────────────

def _sem_acento(valor: Any) -> str:
    texto = unicodedata.normalize("NFKD", str(valor or ""))
    return "".join(c for c in texto if not unicodedata.combining(c)).strip().lower()


def _nome_coluna(valor: Any) -> str:
    return _sem_acento(valor).replace(" ", "_")


def _decodificar(dados: bytes) -> str:
    for codificacao in ("utf-8-sig", "latin-1"):
        try:
            return dados.decode(codificacao)
        except UnicodeDecodeError:
            continue
    raise ArquivoInvalido("Não foi possível ler o texto do arquivo.")


def ler_arquivo(nome: str, dados: bytes) -> pd.DataFrame:
    """Lê CSV (vírgula ou ponto e vírgula) ou Excel (.xlsx) como texto.

    Tudo chega como ``str``: números e datas no formato brasileiro são
    convertidos linha a linha, com o erro nomeado na linha certa.
    """
    extensao = (nome or "").rsplit(".", 1)[-1].lower()
    if extensao not in EXTENSOES:
        raise ArquivoInvalido("Envie um arquivo .csv ou .xlsx.")
    try:
        if extensao == "xlsx":
            df = pd.read_excel(io.BytesIO(dados), dtype=str)
        else:
            conteudo = _decodificar(dados)
            cabecalho = conteudo.splitlines()[0] if conteudo.strip() else ""
            separador = ";" if cabecalho.count(";") > cabecalho.count(",") else ","
            df = pd.read_csv(
                io.StringIO(conteudo), sep=separador, dtype=str,
                keep_default_na=False,
            )
    except ArquivoInvalido:
        raise
    except Exception as exc:  # noqa: BLE001 - arquivo do usuário, erro nomeado
        raise ArquivoInvalido(
            f"Não foi possível ler o arquivo ({type(exc).__name__})."
        ) from None
    df.columns = [_nome_coluna(c) for c in df.columns]
    return df.fillna("")


def colunas_faltando(tipo: str, df: pd.DataFrame) -> list[str]:
    return [c for c in COLUNAS[tipo]["obrigatorias"] if c not in df.columns]


# ── validação linha a linha (sem banco) ─────────────────────────────────────

def _celula(row: pd.Series, coluna: str) -> str:
    valor = row.get(coluna, "")
    return "" if valor is None or pd.isna(valor) else str(valor).strip()


# Data de verdade numa célula do Excel chega, com ``dtype=str``, como
# "2026-07-01 00:00:00". Vale a parte da data.
_DATA_COM_HORA = re.compile(r"^(\d{4}-\d{2}-\d{2})[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$")


def _data(row: pd.Series, coluna: str) -> date | None:
    bruto = _celula(row, coluna)
    if not bruto:
        return None
    com_hora = _DATA_COM_HORA.match(bruto)
    return parse_date_br(com_hora.group(1) if com_hora else bruto)


def _numero(row: pd.Series, coluna: str) -> float | None:
    bruto = _celula(row, coluna)
    if not bruto:
        return None
    numero = to_float_br(bruto)
    # "NaN" e "inf" passam pelo to_float_br e pelas comparações com zero; no
    # Postgres, NaN em coluna numeric contamina todo total que a soma.
    if numero is not None and not math.isfinite(numero):
        raise ValueError(f"{coluna} não é um número")
    return numero


def _transacao(row: pd.Series) -> dict:
    descricao = _celula(row, "descricao")
    if not descricao:
        raise ValueError("descrição vazia")
    if texto_de_cartao(descricao):
        raise ValueError(MSG_CARTAO)
    tipo = _TIPO_TRANSACAO.get(_sem_acento(_celula(row, "tipo")))
    if tipo is None:
        raise ValueError("tipo deve ser receita, despesa ou transferência")
    valor = _numero(row, "valor")
    if valor is None or valor == 0:
        raise ValueError("valor vazio ou zero")
    competencia = _data(row, "data_competencia")
    if competencia is None:
        raise ValueError("data de competência inválida")
    pagamento = _data(row, "data_pagamento")
    if _celula(row, "data_pagamento") and pagamento is None:
        raise ValueError("data de pagamento inválida")
    status = _STATUS.get(_sem_acento(_celula(row, "status")))
    if status is None:
        raise ValueError("status deve ser pago, pendente ou cancelado")
    # Transferência vai para os dois lados e o arquivo não tem coluna de
    # direção: o sinal digitado é a direção. Receita e despesa seguem o tipo.
    valor_final = valor if tipo == "transfer" else valor_com_sinal(valor, tipo)
    return {
        "description": descricao[:255],
        "amount": round(valor_final, 2),
        "due_date": competencia,
        "payment_date": pagamento,
        "type": tipo,
        "status": status,
    }


def _operacao(row: pd.Series) -> dict:
    ticker = _celula(row, "ticker").upper()
    if not ticker:
        raise ValueError("ticker vazio")
    tipo = _TIPO_OPERACAO.get(_sem_acento(_celula(row, "tipo")))
    if tipo is None:
        raise ValueError("tipo deve ser compra ou venda")
    quantidade = _numero(row, "quantidade")
    if quantidade is None or quantidade <= 0:
        raise ValueError("quantidade deve ser maior que zero")
    preco = _numero(row, "preco_unitario")
    if preco is None or preco <= 0:
        raise ValueError("preço unitário deve ser maior que zero")
    data_op = _data(row, "data_operacao")
    if data_op is None:
        raise ValueError("data da operação inválida")
    taxas = _numero(row, "taxas")
    if _celula(row, "taxas") and taxas is None:
        raise ValueError("taxas inválidas")
    if taxas is not None and taxas < 0:
        raise ValueError("taxas não podem ser negativas")
    return {
        "ticker": ticker,
        "type": tipo,
        "quantity": quantidade,
        "unit_price": preco,
        "fees": taxas or 0.0,
        "transaction_date": data_op,
        "broker": (" ".join(_celula(row, "corretora").split()) or "CSV")[:100],
    }


def _provento(row: pd.Series) -> dict:
    ticker = _celula(row, "ticker").upper()
    if not ticker:
        raise ValueError("ticker vazio")
    tipo = _TIPO_PROVENTO.get(_sem_acento(_celula(row, "tipo")))
    if tipo is None:
        raise ValueError("tipo deve ser dividendo, jcp, rendimento ou amortização")
    total = _numero(row, "valor_total")
    if total is None or total <= 0:
        raise ValueError("valor total deve ser maior que zero")
    pagamento = _data(row, "data_pagamento")
    if pagamento is None:
        raise ValueError("data de pagamento inválida")
    quantidade = _numero(row, "quantidade")
    if _celula(row, "quantidade") and (quantidade is None or quantidade <= 0):
        raise ValueError("quantidade deve ser maior que zero")
    data_com = _data(row, "data_com")
    if _celula(row, "data_com") and data_com is None:
        raise ValueError("data com inválida")
    qtd, por_cota = quantidade_e_valor_unitario(quantidade, total)
    return {
        "ticker": ticker,
        "type": tipo,
        "quantity": qtd,
        "amount_per_unit": por_cota,
        "total_amount": round(total, 2),
        "ex_date": data_com,
        "payment_date": pagamento,
    }


_VALIDAR = {"transacoes": _transacao, "operacoes": _operacao, "proventos": _provento}


def _validar(tipo: str, df: pd.DataFrame, summary: dict) -> list[dict]:
    """Linhas válidas; as inválidas vão para ``errors`` como "Linha N: ...".

    N é a linha da planilha (o cabeçalho é a linha 1). O conteúdo da célula
    nunca entra na mensagem.
    """
    validas: list[dict] = []
    for posicao, (_, row) in enumerate(df.iterrows()):
        if all(not _celula(row, c) for c in df.columns):
            continue
        try:
            validas.append(_VALIDAR[tipo](row))
        except ValueError as exc:
            summary["rows_skipped"] += 1
            summary["errors"].append(f"Linha {posicao + 2}: {exc}")
    return validas


# ── gravação ────────────────────────────────────────────────────────────────

def _com_ordem(linhas: list[dict], chave) -> list[tuple[dict, int]]:
    """Numera repetições idênticas no mesmo arquivo: duas compras iguais no
    mesmo dia são duas compras, e o ``external_id`` precisa separá-las."""
    vistos: Counter = Counter()
    saida = []
    for linha in linhas:
        k = chave(linha)
        saida.append((linha, vistos[k]))
        vistos[k] += 1
    return saida


def _gravar_operacoes(conn, owner: str, linhas: list[dict], summary: dict) -> None:
    get_or_create_b3_account(conn, owner)
    ids = batch_get_or_create_assets(
        conn, [(lin["ticker"], lin["ticker"], classify_ticker(lin["ticker"])) for lin in linhas]
    )
    chave = lambda lin: (  # noqa: E731
        lin["transaction_date"].isoformat(), lin["type"], lin["ticker"],
        lin["quantity"], lin["unit_price"], lin["fees"], lin["broker"].upper(),
    )
    com_id = [
        (lin, make_external_id("csvop", [*chave(lin), ordem]))
        for lin, ordem in _com_ordem(linhas, chave)
    ]
    existentes = batch_filter_existing_external_ids(
        conn, "investment_transactions", [ext for _, ext in com_id]
    )
    novas = []
    for linha, ext in com_id:
        if ext in existentes:
            summary["duplicates_skipped"] += 1
            continue
        novas.append({
            "user_id": owner,
            "asset_id": ids[linha["ticker"]],
            "type": linha["type"],
            "quantity": linha["quantity"],
            "unit_price": linha["unit_price"],
            "fees": linha["fees"],
            "transaction_date": linha["transaction_date"],
            "broker": linha["broker"],
            "external_id": ext,
        })
    summary["transactions_imported"] += batch_insert_investment_transactions(
        conn, novas
    )


def _gravar_proventos(
    conn, owner: str, linhas: list[dict], summary: dict, aplicada_083: bool,
) -> None:
    ids = batch_get_or_create_assets(
        conn, [(lin["ticker"], lin["ticker"], classify_ticker(lin["ticker"])) for lin in linhas]
    )
    chave = lambda lin: (  # noqa: E731
        lin["payment_date"].isoformat(), lin["type"], lin["ticker"],
        lin["total_amount"], lin["quantity"],
    )
    com_id = [
        (lin, make_external_id("csvprov", [*chave(lin), ordem]))
        for lin, ordem in _com_ordem(linhas, chave)
    ]
    existentes = batch_filter_existing_external_ids(
        conn, "dividends", [ext for _, ext in com_id]
    )
    novas, ja_gravadas = [], []
    for linha, ext in com_id:
        ja_existe = ext in existentes
        if ja_existe:
            summary["duplicates_skipped"] += 1
        if linha["quantity"] is None and not aplicada_083:
            if not ja_existe:
                summary["rows_skipped"] += 1
                summary["errors"].append(
                    f"{linha['ticker']} {linha['payment_date']:%d/%m/%Y}: sem "
                    "quantidade, e o banco ainda não aceita provento sem ela "
                    "(migração 083)."
                )
            continue
        (ja_gravadas if ja_existe else novas).append({
            "user_id": owner,
            "asset_id": ids[linha["ticker"]],
            "type": linha["type"],
            "amount_per_unit": linha["amount_per_unit"],
            "quantity": linha["quantity"],
            "total_amount": linha["total_amount"],
            "ex_date": linha["ex_date"],
            "payment_date": linha["payment_date"],
            "external_id": ext,
        })
    summary["incomes_imported"] += batch_insert_dividends(conn, novas)
    if aplicada_083:
        # O ajuste completa a quantidade de proventos já gravados por outra
        # fonte: sem linha nova, o cache ainda precisa ser limpo.
        summary["_dividendos_ajustados"] = ajustar_quantidades_dividendos(
            conn, novas + ja_gravadas,
        ) or 0


def _iso(valor: Any) -> str:
    return valor.isoformat() if hasattr(valor, "isoformat") else str(valor)[:10]


def _gravar_transacoes(conn, owner: str, linhas: list[dict], summary: dict) -> None:
    contas = [
        {"id": r.id, "nome": r.name, "tipo": r.type}
        for r in conn.execute(_SQL_CONTAS, {"uid": owner}).fetchall()
    ]
    conta_id = conta_de_movimentacao(contas)
    if conta_id is None:
        raise _SemConta()

    def chave(lin: dict) -> tuple:
        return (lin["description"], _iso(lin["due_date"]), round(float(lin["amount"]), 2), lin["type"])

    datas = [lin["due_date"] for lin in linhas]
    ja_gravadas = Counter({
        chave({"description": r.description, "due_date": r.due_date,
               "amount": r.amount, "type": r.type}): int(r.n)
        for r in conn.execute(_SQL_JA_GRAVADAS, {
            "uid": owner, "acc": conta_id, "ini": min(datas), "fim": max(datas),
        }).fetchall()
    })
    # Repetição legítima existe (dois cafés iguais no mesmo dia). Por isso a
    # deduplicação é por contagem: grava só o que o arquivo tem A MAIS do que
    # o banco já guarda com a mesma descrição, data, valor e tipo.
    novas = []
    for linha, ordem in _com_ordem(linhas, chave):
        if ordem < ja_gravadas[chave(linha)]:
            summary["duplicates_skipped"] += 1
            continue
        novas.append({"uid": owner, "acc": conta_id, **linha})
    if novas:
        conn.execute(_SQL_INSERIR_TRANSACAO, novas)
    summary["transactions_imported"] += len(novas)


class _SemConta(RuntimeError):
    pass


def _recalcular_carteira(engine, owner: str, summary: dict) -> None:
    try:
        from data_pipeline.importers.investments.positions import recompute_for_user

        resultado = recompute_for_user(engine, owner)
    except Exception as exc:  # noqa: BLE001 - a gravação já aconteceu
        resultado = {"ok": False, "error": safe_error(exc)}
    summary["_positions_recompute"] = resultado
    # recompute_for_user trata o próprio erro e devolve ok=False: sem olhar o
    # retorno, a importação diria "sucesso" com a carteira desatualizada.
    if not (resultado or {}).get("ok"):
        summary["avisos"].append(
            "Operações gravadas, mas a carteira não foi recalculada: "
            f"{(resultado or {}).get('error') or 'erro desconhecido'}"
        )


def _limpar_caches(tipo: str) -> None:
    """Tira do cache o que a gravação mudou, como as outras importações.

    Transações: os caches do Controle Financeiro. Operações e proventos: o
    ``st.cache_data.clear()`` da importação de investimentos, porque a
    Carteira e os Proventos ficam minutos no cache deste processo.
    """
    try:
        if tipo == "transacoes":
            from core import controle

            controle._clear_controle_caches()
        else:
            import streamlit as st

            st.cache_data.clear()
    except Exception as exc:  # noqa: BLE001 - cache é conveniência
        _log.warning("importacao_csv: cache não limpo (%s)", type(exc).__name__)


def importar_csv(
    tipo: str, df: pd.DataFrame, *, simular: bool, engine=None,
) -> dict:
    """Valida e (se ``simular`` for falso) grava o arquivo nas tabelas canônicas.

    Devolve o resumo padrão dos importadores (``make_summary``), com
    ``linhas_validas`` e ``simulado`` a mais.
    """
    if tipo not in TIPOS:
        raise ValueError(f"tipo desconhecido: {tipo}")
    summary = make_summary(f"csv_{tipo}")
    summary["simulado"] = bool(simular)
    summary["linhas_validas"] = 0

    faltando = colunas_faltando(tipo, df)
    if faltando:
        summary["errors"].append("Faltam colunas: " + ", ".join(faltando) + ".")
        return finalize_summary(summary)
    if len(df) > LINHAS_MAXIMAS:
        summary["errors"].append(
            f"O arquivo tem {len(df)} linhas; o limite é {LINHAS_MAXIMAS}."
        )
        return finalize_summary(summary)

    linhas = _validar(tipo, df, summary)
    summary["linhas_validas"] = len(linhas)
    if simular or not linhas:
        resumo = finalize_summary(summary)
        if linhas:
            resumo["status"] = "partial_success" if resumo["errors"] else "success"
        elif not resumo["errors"]:
            resumo["errors"].append("Nenhuma linha com dados.")
            resumo["status"] = "failed"
        return resumo

    owner = settings.OWNER_USER_ID
    if not owner:
        summary["errors"].append("Dono dos dados não configurado (OWNER_USER_ID).")
        summary["status"] = "failed"
        return finalize_summary(summary)
    if engine is None:
        from core.database import get_engine

        engine = get_engine()
    if engine is None:
        summary["errors"].append("Banco não configurado.")
        summary["status"] = "failed"
        return finalize_summary(summary)

    try:
        aplicada_083 = False
        if tipo != "transacoes":
            ensure_external_id_columns(engine)
        if tipo == "proventos":
            aplicada_083 = migracao_083_aplicada(engine)
        with engine.connect() as conn:
            with conn.begin():
                acquire_transaction_import_lock(conn, f"settings-csv-{tipo}", owner)
                if tipo == "transacoes":
                    _gravar_transacoes(conn, owner, linhas, summary)
                elif tipo == "operacoes":
                    _gravar_operacoes(conn, owner, linhas, summary)
                else:
                    _gravar_proventos(conn, owner, linhas, summary, aplicada_083)
    except _SemConta:
        summary["errors"].append(MSG_SEM_CONTA)
        summary["status"] = "failed"
        return finalize_summary(summary)
    except Exception as exc:  # noqa: BLE001 - nada gravado: a transação voltou
        for k in ("transactions_imported", "incomes_imported"):
            summary[k] = 0
        summary["errors"].append(f"Gravação falhou, nada foi gravado: {safe_error(exc)}")
        summary["status"] = "failed"
        return finalize_summary(summary)

    if tipo == "operacoes" and summary["transactions_imported"]:
        _recalcular_carteira(engine, owner, summary)
    if (
        summary["transactions_imported"] or summary["incomes_imported"]
        or summary.get("_dividendos_ajustados")
    ):
        _limpar_caches(tipo)
    return finalize_summary(summary)
