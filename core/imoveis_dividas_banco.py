"""Leitura e gravação de "Imóveis e dívidas" (migrações 095 e 096).

Toda consulta filtra ``user_id``. Os históricos só recebem linha nova: correção
nunca apaga nem sobrescreve. ``transactions`` só é lida.

A tela não grava: ela conta os pagamentos novos na leitura. As gravações daqui são
para correção assistida, com o valor conferido antes pelo dono.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from core import casa_financiada as cf
from core import imoveis_dividas as im
from core import imoveis_dividas_quadro as qd
from core.ipca_grupos import INDICE_GERAL, ler_ipca_grupos_publicado

#: Até onde, no mínimo, se procura pagamento ainda sem vínculo.
JANELA_LANCAMENTOS_DIAS = 120


class Recusa(Exception):
    """Pedido que não grava. A mensagem vai ao usuário."""


@dataclass(frozen=True)
class Gravacao:
    gravou: bool
    mensagem: str
    #: A parcela não bateu (ou não deu para conferir); a pessoa pode aceitar o valor pago.
    pode_aceitar: bool = False


_SOLTOS = """
    SELECT t.id, t.description, t.amount, t.due_date FROM transactions t
    WHERE t.user_id = :u AND t.type = 'expense' AND t.status = 'settled' AND t.amount < 0
      AND t.due_date BETWEEN :desde AND :hoje
      AND NOT EXISTS (SELECT 1 FROM transaction_asset_links l
                      WHERE l.transaction_id = t.id AND l.user_id = :u)
    ORDER BY t.due_date DESC, t.id"""
_SALDOS = "SELECT * FROM debt_balance_snapshots WHERE user_id = :u {} ORDER BY created_at, id"
_DIVIDAS = """
    SELECT id, asset_id, active, interest_rate, index_code, index_lag_months, early_discount_pct,
           terms_confidence, terms_source, original_amount, total_installments, type,
           start_date, end_date
    FROM debts WHERE user_id = :u {} ORDER BY id {}"""


def ipca_mensal() -> dict[date, Decimal]:
    serie = ler_ipca_grupos_publicado()
    return {mes: Decimal(str(v)) for (mes, grupo), v in serie.variacao.items()
            if grupo == INDICE_GERAL and v is not None}


#: De cada anúncio vale a linha vista por último; a desativada sai da tela.
_OFERTAS = """
    SELECT * FROM (
        SELECT DISTINCT ON (asset_id, item_key) asset_id, item_key, title, source_name, source_url,
               source_date, seen_on, confidence, active, detail, asking_price, area_m2, installments
        FROM real_asset_research WHERE user_id = :u AND kind = 'oferta'
        ORDER BY asset_id, item_key, seen_on DESC, created_at DESC) o
    WHERE active AND asking_price IS NOT NULL ORDER BY item_key"""


def _ofertas(conn: Connection, user_id: str) -> list[qd.Linha]:
    """Vazia no banco que ainda não tem a tabela da 096: o resto da aba não depende dela."""
    if not _linhas(conn, "SELECT 1 WHERE to_regclass('public.real_asset_research') IS NOT NULL"):
        return []
    return _linhas(conn, _OFERTAS, u=user_id)


def _linhas(conn: Connection, sql: str, **params: object) -> list[qd.Linha]:
    return list(conn.execute(text(sql), params).mappings())


def _desde(imoveis: set[object], dividas: list[qd.Linha], saldos: list[qd.Linha],
           vinculos: list[qd.Linha], hoje: date) -> date:
    """Recua até o último saldo, o último condomínio e o primeiro mês pulado de cada imóvel.

    Os pagamentos novos se contam em cadeia: um que ficasse fora da janela pararia
    todos os seguintes. Dívida quitada não espera pagamento. Mês sem condomínio só
    interessa nos doze meses que a tela mostra.
    """
    datas = [hoje - timedelta(days=JANELA_LANCAMENTOS_DIAS)]
    for d in dividas:
        ultimo = qd.ultimo_saldo(qd.historico_da_divida(saldos, d["id"]))
        if d["asset_id"] in imoveis and ultimo is not None and ultimo.saldo_cheio.valor != 0:
            datas.append(ultimo.referencia)
    # A dívida calculada pelo contrato não tem saldo por parcela: conta da última ligada.
    for i in {d["asset_id"] for d in dividas if cf.e_sac(d)} & imoveis:
        parcelas = [v["due_date"] for v in vinculos if v["asset_id"] == i and v["role"] == "parcela"]
        datas += [max(parcelas)] if parcelas else []
    for i in imoveis:
        meus = [v for v in vinculos if v["asset_id"] == i and v["role"] == "condominio"]
        datas += [max(v["due_date"] for v in meus)] if meus else []
        datas += [m for m in qd.meses_sem_condominio(meus) if m >= im.somar_meses(hoje, -12)]
    return min(datas)


def ler_registros(engine: Engine, user_id: str, hoje: date
                  ) -> tuple[list[qd.RegistroImovel], list[qd.Linha]]:
    """Os imóveis ativos da pessoa e os pagamentos dela ainda sem vínculo."""
    with engine.connect() as conn:
        imoveis = _linhas(conn, "SELECT id, name, kind, purpose, area_m2, purchase_price, "
                                "acquired_on, sale_fee_pct "
                                "FROM real_assets WHERE user_id = :u AND active "
                                "ORDER BY created_at, id", u=user_id)
        if not imoveis:
            return [], []
        avaliacoes = _linhas(conn, """
            SELECT DISTINCT ON (asset_id) asset_id, valued_on, value_low, value_high, source_type,
                   source_note, confidence
            FROM real_asset_valuations WHERE user_id = :u
            ORDER BY asset_id, valued_on DESC, created_at DESC""", u=user_id)
        dividas = _linhas(conn, _DIVIDAS.format("AND asset_id IS NOT NULL", ""), u=user_id)
        saldos = _linhas(conn, _SALDOS.format(""), u=user_id)
        vinculos = _linhas(conn, """
            SELECT l.asset_id, l.role, l.transaction_id, t.amount, t.due_date,
                   t.description
            FROM transaction_asset_links l
            JOIN transactions t ON t.id = l.transaction_id AND t.user_id = l.user_id
            WHERE l.user_id = :u AND t.status <> 'cancelled'""", u=user_id)
        ofertas = _ofertas(conn, user_id)
        soltos = _linhas(conn, _SOLTOS, u=user_id, hoje=hoje,
                         desde=_desde({i["id"] for i in imoveis}, dividas, saldos, vinculos, hoje))
    por_imovel = {a["asset_id"]: a for a in avaliacoes}
    registros = []
    for i in imoveis:
        minhas = [d for d in dividas if d["asset_id"] == i["id"]]
        ids = {d["id"] for d in minhas}
        registros.append(qd.RegistroImovel(
            i, por_imovel.get(i["id"]), minhas, [s for s in saldos if s["debt_id"] in ids],
            [v for v in vinculos if v["asset_id"] == i["id"]],
            [o for o in ofertas if o["asset_id"] == i["id"]]))
    return registros, soltos


# ── gravação ─────────────────────────────────────────────────────────────────

def _travar_imovel(conn: Connection, user_id: str, imovel_id: str) -> None:
    """Uma gravação por vez em cada imóvel: o clique repetido espera e vê a primeira."""
    if not _linhas(conn, "SELECT id FROM real_assets WHERE user_id = :u AND id = :a AND active "
                         "FOR UPDATE", u=user_id, a=imovel_id):
        raise Recusa("Imóvel não encontrado.")


def _travar_divida(conn: Connection, user_id: str, imovel_id: str) -> qd.Linha:
    divida, falta = qd.divida_do_imovel(
        _linhas(conn, _DIVIDAS.format("AND asset_id = :a", "FOR UPDATE"), u=user_id, a=imovel_id))
    if divida is None:
        raise Recusa(f"Não dá para gravar o saldo. Falta: {falta}.")
    return divida


def _lancamento(conn: Connection, user_id: str, lancamento_id: str) -> qd.Linha:
    achado = _linhas(conn, "SELECT id, amount, due_date FROM transactions WHERE user_id = :u "
                           "AND id = :t AND type = 'expense' AND status = 'settled' AND amount < 0 "
                           "FOR SHARE", u=user_id, t=lancamento_id)
    if not achado:
        raise Recusa("Pagamento não encontrado entre as despesas pagas.")
    return achado[0]


def _vincular(conn: Connection, user_id: str, imovel_id: str, lancamento_id: str, papel: str) -> bool:
    """False se este mesmo vínculo já existe."""
    if conn.execute(text("INSERT INTO transaction_asset_links (transaction_id, user_id, asset_id, role) "
                         "VALUES (:t, :u, :a, :r) ON CONFLICT (transaction_id) DO NOTHING "
                         "RETURNING transaction_id"),
                    {"t": lancamento_id, "u": user_id, "a": imovel_id, "r": papel}).first():
        return True
    if _linhas(conn, "SELECT 1 FROM transaction_asset_links WHERE transaction_id = :t AND user_id = :u "
                     "AND asset_id = :a AND role = :r",
               t=lancamento_id, u=user_id, a=imovel_id, r=papel):
        return False
    raise Recusa("Este pagamento já está ligado a outro imóvel ou a outro tipo de gasto.")


def _gravar_saldo(conn: Connection, user_id: str, divida_id: object, *, em: date,
                  parcela: Decimal | None, restantes: int | None, saldo: Decimal, metodo: str,
                  nota: str | None, lancamento_id: str | None) -> None:
    """Linha nova no histórico. A dívida guarda o saldo de data mais nova."""
    conn.execute(text("""
        INSERT INTO debt_balance_snapshots (user_id, debt_id, reference_date, installment_full,
            installments_left, balance_full, method, source_note, confidence, transaction_id)
        VALUES (:u, :d, :em, :parcela, :restantes, :saldo, :metodo, :nota, :confianca, :t)"""),
        {"u": user_id, "d": divida_id, "em": em, "parcela": parcela, "restantes": restantes,
         "saldo": saldo, "metodo": metodo, "nota": nota, "t": lancamento_id,
         "confianca": "fato" if metodo == "extrato" else "estimativa"})
    conn.execute(text("""
        UPDATE debts SET outstanding_balance = s.balance_full
        FROM (SELECT balance_full FROM debt_balance_snapshots
              WHERE user_id = :u AND debt_id = :d AND balance_full IS NOT NULL
              ORDER BY reference_date DESC, created_at DESC LIMIT 1) s
        WHERE debts.user_id = :u AND debts.id = :d"""), {"u": user_id, "d": divida_id})


def confirmar_parcela(engine: Engine, user_id: str, imovel_id: str, lancamento_id: str, *,
                      ipca: Mapping[date, Decimal], vencimento: date | None = None,
                      atrasado: bool = False, multa: Decimal | None = None,
                      aceitar_diferenca: bool = False) -> Gravacao:
    """Vínculo, saldo novo e saldo da dívida na mesma transação, uma vez por pagamento.

    Parcela que não bate não grava nada, a menos que a pessoa aceite o valor pago.
    """
    with engine.begin() as conn:
        _travar_imovel(conn, user_id, imovel_id)
        divida = _travar_divida(conn, user_id, imovel_id)
        lancamento = _lancamento(conn, user_id, lancamento_id)
        condicoes = qd.condicoes_da_divida(divida)
        historico = qd.historico_da_divida(
            _linhas(conn, _SALDOS.format("AND debt_id = :d"), u=user_id, d=divida["id"]), divida["id"])
        r = im.registrar_pagamento(
            historico, qd.pagamento_do_lancamento(lancamento, vencimento, atrasado, multa),
            condicoes, qd.indices_do_contrato(condicoes, ipca))
        if r.situacao == "ja_registrado":
            return Gravacao(False, "Este pagamento já estava confirmado. Nada mudou.")
        proposta = r.proposta
        if proposta is None or proposta.saldo_cheio.valor is None or proposta.parcela_cheia.valor <= 0:
            raise Recusa(f"Conferir parcela: {r.motivo}. Nada foi gravado.")
        if r.saldo_liberado is None and not aceitar_diferenca:
            motivo = ("o valor pago está mais de R$ 1,00 longe do esperado"
                      if r.situacao == "conferir_parcela" else r.motivo)
            return Gravacao(False, f"Conferir parcela: {motivo}. Nada foi gravado.", pode_aceitar=True)
        if not _vincular(conn, user_id, imovel_id, lancamento_id, "parcela"):
            raise Recusa("Este pagamento já está ligado como parcela, sem saldo. Informe o saldo à mão.")
        notas = ([f"multa de atraso: {multa}"] if multa else []) + (
            [] if r.saldo_liberado else [f"aceito sem bater: {r.motivo}"])
        _gravar_saldo(conn, user_id, divida["id"], em=proposta.referencia,
                      parcela=proposta.parcela_cheia.valor, restantes=int(proposta.restantes.valor),
                      saldo=proposta.saldo_cheio.valor, metodo="calculo",
                      nota="; ".join(notas) or None, lancamento_id=lancamento_id)
    return Gravacao(True, "Parcela confirmada e saldo atualizado.")


def confirmar_gasto(engine: Engine, user_id: str, imovel_id: str, lancamento_id: str,
                    papel: str) -> Gravacao:
    """Condomínio, IPTU ou manutenção: só liga o lançamento ao imóvel."""
    if papel not in qd.PAPEIS or papel == "parcela":
        raise Recusa("Tipo de gasto inválido.")
    with engine.begin() as conn:
        _travar_imovel(conn, user_id, imovel_id)
        _lancamento(conn, user_id, lancamento_id)
        if _vincular(conn, user_id, imovel_id, lancamento_id, papel):
            return Gravacao(True, "Gasto confirmado.")
    return Gravacao(False, "Este gasto já estava confirmado. Nada mudou.")


def informar_valor(engine: Engine, user_id: str, imovel_id: str, *, em: date, baixo: Decimal,
                   alto: Decimal, fonte: str, nota: str | None, hoje: date) -> Gravacao:
    if em > hoje:
        raise Recusa("A data da avaliação não pode ser futura.")
    if baixo <= 0 or alto < baixo:
        raise Recusa("O valor mais alto não pode ser menor que o mais baixo.")
    if fonte not in qd.FONTE_AVALIACAO:
        raise Recusa("Fonte inválida.")
    novo = {"valued_on": em, "value_low": baixo, "value_high": alto, "source_type": fonte,
            "source_note": nota or None}
    with engine.begin() as conn:
        _travar_imovel(conn, user_id, imovel_id)
        ultima = _linhas(conn, "SELECT * FROM real_asset_valuations WHERE user_id = :u AND asset_id = :a "
                               "ORDER BY created_at DESC LIMIT 1", u=user_id, a=imovel_id)
        if ultima and all(ultima[0][c] == v for c, v in novo.items()):
            return Gravacao(False, "Este valor já estava gravado. Nada mudou.")
        conn.execute(text("""
            INSERT INTO real_asset_valuations (user_id, asset_id, valued_on, value_low, value_high,
                source_type, source_note, confidence)
            VALUES (:u, :a, :valued_on, :value_low, :value_high, :source_type, :source_note,
                    'estimativa')"""), {"u": user_id, "a": imovel_id, **novo})
    return Gravacao(True, "Valor de mercado gravado.")


def informar_saldo(engine: Engine, user_id: str, imovel_id: str, *, em: date, saldo: Decimal,
                   parcela: Decimal | None, restantes: int | None, da_construtora: bool,
                   nota: str | None, hoje: date, lancamento_id: str | None = None) -> Gravacao:
    """Saldo escrito pela construtora (fato) ou corrigido à mão (estimativa).

    ``lancamento_id`` liga junto a parcela que não bateu, para o custo do mês contá-la.
    """
    if em > hoje:
        raise Recusa("A data do saldo não pode ser futura.")
    if saldo < 0 or (saldo == 0) != (restantes == 0):
        raise Recusa("Saldo zero só vale com zero parcelas restantes, e o contrário também.")
    metodo = "extrato" if da_construtora else "manual"
    with engine.begin() as conn:
        _travar_imovel(conn, user_id, imovel_id)
        divida = _travar_divida(conn, user_id, imovel_id)
        linhas = _linhas(conn, _SALDOS.format("AND debt_id = :d"), u=user_id, d=divida["id"])
        if lancamento_id is None:
            novo = {"reference_date": em, "balance_full": saldo, "installment_full": parcela,
                    "installments_left": restantes, "method": metodo, "source_note": nota or None}
            if linhas and all(linhas[-1][c] == v for c, v in novo.items()):
                return Gravacao(False, "Este saldo já estava gravado. Nada mudou.")
        else:
            if any(str(s["transaction_id"]) == lancamento_id for s in linhas):
                raise Recusa("Este pagamento já baixou uma parcela. Informe o saldo sem ele.")
            _lancamento(conn, user_id, lancamento_id)
            _vincular(conn, user_id, imovel_id, lancamento_id, "parcela")
        _gravar_saldo(conn, user_id, divida["id"], em=em, parcela=parcela, restantes=restantes,
                      saldo=saldo, metodo=metodo, nota=nota or None, lancamento_id=lancamento_id)
    return Gravacao(True, "Saldo gravado.")
