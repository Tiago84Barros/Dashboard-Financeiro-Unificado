"""Resumo da prévia do Open Finance: só contagens, datas e estado.

Nada aqui devolve descrição, valor, saldo, nome ou número de conta. É o que
pode ir para log e terminal (regra do plano, seção 3).

O ``destino`` antecipa para onde a conta irá no PR de gravação, respeitando a
separação já existente no app: conta corrente → fluxo de caixa (``checking``);
cartão → conta ``credit_card`` (fluxo futuro).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

DESTINO_POR_TIPO = {"BANK": "checking", "CREDIT": "credit_card"}
ROTULO_DESTINO = {"checking": "fluxo de caixa", "credit_card": "cartão (fluxo futuro)"}


@dataclass(frozen=True)
class ResumoItem:
    conector: str
    status: str
    execucao: str
    atualizado_em: str | None
    consentimento_ate: str | None


@dataclass(frozen=True)
class ResumoConta:
    tipo: str
    subtipo: str
    destino: str | None
    final_id: str
    transacoes: int
    debitos: int
    creditos: int
    pendentes: int
    primeira: date | None
    ultima: date | None


#: Horário de Brasília. Sem horário de verão desde 2019, o deslocamento é fixo.
FUSO_BRASILIA = timezone(timedelta(hours=-3))


def data_local(valor: Any) -> date | None:
    """Dia do movimento no horário de Brasília.

    A Pluggy manda a data em ISO 8601 com fuso. Meia-noite em UTC é o jeito de
    mandar só o dia, e o dia fica como veio. Com hora de verdade, converte: um
    Pix às 22 h de Brasília chega como 01 h UTC do dia seguinte e pertence ao
    dia anterior. Ponto único para a prévia e para a gravação.
    """
    if not valor:
        return None
    texto = str(valor)
    try:
        instante = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        try:
            return date.fromisoformat(texto[:10])
        except ValueError:
            return None
    if instante.tzinfo is None:
        return instante.date()
    utc = instante.astimezone(timezone.utc)
    if (utc.hour, utc.minute, utc.second, utc.microsecond) == (0, 0, 0, 0):
        return utc.date()
    return instante.astimezone(FUSO_BRASILIA).date()




def resumir_item(item: Mapping[str, Any]) -> ResumoItem:
    conector = item.get("connector") or {}
    return ResumoItem(
        conector=str(conector.get("name") or "?"),
        status=str(item.get("status") or "?"),
        execucao=str(item.get("executionStatus") or "?"),
        atualizado_em=item.get("lastUpdatedAt"),
        consentimento_ate=item.get("consentExpiresAt"),
    )


def resumir_conta(conta: Mapping[str, Any], transacoes: Iterable[Mapping[str, Any]]) -> ResumoConta:
    tipo = str(conta.get("type") or "?")
    total = debitos = creditos = pendentes = 0
    primeira: date | None = None
    ultima: date | None = None
    for tx in transacoes:
        total += 1
        tipo_tx = str(tx.get("type") or "").upper()
        if tipo_tx == "DEBIT":
            debitos += 1
        elif tipo_tx == "CREDIT":
            creditos += 1
        if str(tx.get("status") or "").upper() == "PENDING":
            pendentes += 1
        dia = data_local(tx.get("date"))
        if dia is not None:
            primeira = dia if primeira is None or dia < primeira else primeira
            ultima = dia if ultima is None or dia > ultima else ultima
    return ResumoConta(
        tipo=tipo,
        subtipo=str(conta.get("subtype") or "?"),
        destino=DESTINO_POR_TIPO.get(tipo),
        final_id=str(conta.get("id") or "")[-4:],
        transacoes=total,
        debitos=debitos,
        creditos=creditos,
        pendentes=pendentes,
        primeira=primeira,
        ultima=ultima,
    )


def formatar_conta(r: ResumoConta) -> str:
    destino = ROTULO_DESTINO.get(r.destino or "", "fora do escopo (não grava)")
    periodo = f"{r.primeira:%d/%m/%Y} a {r.ultima:%d/%m/%Y}" if r.primeira and r.ultima else "sem transações"
    return (
        f"  conta …{r.final_id} {r.tipo}/{r.subtipo} → {destino}: "
        f"{r.transacoes} transações ({r.debitos} saídas, {r.creditos} entradas, "
        f"{r.pendentes} pendentes), {periodo}"
    )


def formatar_item(r: ResumoItem) -> str:
    consentimento = r.consentimento_ate[:10] if r.consentimento_ate else "não informado"
    atualizado = r.atualizado_em[:10] if r.atualizado_em else "nunca"
    return (
        f"conector {r.conector}: status {r.status}/{r.execucao}, "
        f"atualizado em {atualizado}, consentimento até {consentimento}"
    )
