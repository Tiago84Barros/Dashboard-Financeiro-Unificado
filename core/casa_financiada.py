"""Casa de moradia financiada pela tabela SAC, com saldo corrigido pela TR.

Conta pura: não lê banco, internet nem relógio. O contrato vem de ``debts`` e os
pagamentos vêm de ``transaction_asset_links``. O saldo é calculado mês a mês e fica
marcado como estimativa até existir um extrato do banco (``method = 'extrato'``).
"""
from __future__ import annotations

import re
from calendar import monthrange
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from core import imoveis_dividas_quadro as qd
from core.imoveis_dividas import Atualidade, Dado, Faixa, atualidade_da_avaliacao

Linha = Mapping[str, Any]

MORADIA = "moradia"
#: O esquema não tem coluna para o sistema de amortização, e ``debts.type`` só aceita
#: tipos gerais. A fonte do contrato diz, por exemplo "contrato, tabela SAC".
SAC = re.compile(r"\bSAC\b")
INDICES = ("TR", "nenhum")
CENTAVO = Decimal("0.01")
ZERO = Decimal(0)
#: Pagamento feito mais de uma semana antes do vencimento é da parcela anterior, atrasada.
DIAS_ADIANTADO = 7
#: Acima disto, um pagamento só cobre mais de uma parcela.
VARIAS_PARCELAS = Decimal("1.5")
CONTRATO = "Contrato"
CALCULO = "Calculado pelo contrato"
LANCAMENTOS = "Lançamentos pagos"
EXTRATO = "Escrito pelo banco"


@dataclass(frozen=True)
class Contrato:
    valor: Decimal
    assinado_em: date
    ultima: date
    parcelas: int
    juros_pct: Decimal
    indice: str

    @property
    def primeira(self) -> date:
        """A primeira parcela que abate a dívida. Antes dela, o período de obra."""
        return mesmo_dia(self.ultima, 1 - self.parcelas)


@dataclass(frozen=True)
class Mes:
    """Um vencimento. ``numero`` zero é encargo da obra, que não abate a dívida."""

    vencimento: date
    correcao: Decimal
    juros: Decimal
    amortizacao: Decimal
    saldo: Decimal
    restantes: int
    numero: int
    do_banco: bool = False

    @property
    def prestacao(self) -> Decimal:
        return self.juros + self.amortizacao


@dataclass(frozen=True)
class Evolucao:
    meses: tuple[Mes, ...]
    #: Vencimentos sem TR publicada: contados sem correção.
    sem_tr: tuple[date, ...] = ()


@dataclass(frozen=True)
class DivisaoDaParcela:
    vencimento: date
    amortizacao: Decimal
    juros: Decimal
    #: Seguro, tarifa e encargo de atraso. Nulo quando o pago não cobre o calculado.
    outros: Decimal | None
    pago: Decimal


@dataclass(frozen=True)
class AnoDoContrato:
    ano: int
    juros: Decimal
    amortizacao: Decimal
    previsto: bool


@dataclass(frozen=True)
class CasaFinanciada:
    imovel: Linha
    comprado_por: Dado
    comprado_em: date | None
    saldo: Dado
    restantes: Dado
    total: int | None
    fim: date | None
    abatido: Dado
    financiado: Dado
    juros_pagos: Decimal | None
    correcao: Decimal | None
    #: ``(vencimento, saldo, previsto)`` do contrato inteiro.
    saldos: tuple[tuple[date, Decimal, bool], ...]
    parcelas: tuple[DivisaoDaParcela, ...]
    por_ano: tuple[AnoDoContrato, ...]
    custo: Dado
    custo_mes: date | None
    custo_partes: tuple[tuple[str, Decimal, date], ...]
    pagos: tuple[tuple[date, dict[str, Decimal]], ...]
    valor: Faixa
    atualidade_valor: Atualidade
    a_lancar: tuple[date, ...]
    sem_pagamento: tuple[date, ...]
    abaixo_do_calculado: tuple[date, ...]
    sem_tr: tuple[date, ...]
    ligados_pelo_app: int
    avisos: tuple[str, ...] = field(default=())


def mesmo_dia(d: date, meses: int) -> date:
    """O mesmo dia, ``meses`` depois. Mês curto usa o último dia dele."""
    total = d.year * 12 + d.month - 1 + meses
    ano, mes = divmod(total, 12)
    return date(ano, mes + 1, min(d.day, monthrange(ano, mes + 1)[1]))


def _centavos(valor: Decimal) -> Decimal:
    return valor.quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _mes(d: date) -> date:
    return d.replace(day=1)


# ── contrato ─────────────────────────────────────────────────────────────────

def e_sac(divida: Linha | None) -> bool:
    return (divida is not None and divida.get("type") == "financing"
            and SAC.search(str(divida.get("terms_source") or "")) is not None)


def contrato_da_divida(divida: Linha | None) -> tuple[Contrato | None, tuple[str, ...]]:
    """O contrato completo, ou o nome de cada dado que falta para calcular."""
    if divida is None:
        return None, ("financiamento",)
    if not e_sac(divida):
        return None, ("contrato na tabela SAC",)
    campos = (("original_amount", "valor financiado"), ("start_date", "data da assinatura"),
              ("end_date", "data da última parcela"), ("total_installments", "número de parcelas"),
              ("interest_rate", "juros do contrato"))
    faltam = [nome for campo, nome in campos if divida.get(campo) is None]
    faltam += [nome for campo, nome in (campos[0], campos[3])
               if divida.get(campo) is not None and divida[campo] <= 0]
    if divida.get("index_code") not in INDICES:
        faltam.append("índice de correção (TR ou nenhum)")
    if faltam:
        return None, tuple(faltam)
    contrato = Contrato(Decimal(divida["original_amount"]), divida["start_date"], divida["end_date"],
                        int(divida["total_installments"]), Decimal(divida["interest_rate"]),
                        divida["index_code"])
    if contrato.primeira <= contrato.assinado_em:
        return None, ("datas do contrato que combinem com o número de parcelas",)
    return contrato, ()


def vencimentos(contrato: Contrato, ate: date) -> list[date]:
    """Do mês seguinte à assinatura até ``ate``, sem passar da última parcela."""
    n = 1 - contrato.parcelas
    while mesmo_dia(contrato.ultima, n - 1) > contrato.assinado_em:
        n -= 1
    datas = (mesmo_dia(contrato.ultima, k) for k in range(n, 1))
    return [v for v in datas if v <= ate]


def evolucao(contrato: Contrato, tr: Mapping[date, Decimal], ate: date,
             extratos: Iterable[Linha] = ()) -> Evolucao:
    """O saldo depois de cada vencimento: corrige pela TR, cobra os juros e abate.

    A TR do vencimento é a que começou no mesmo dia do mês anterior. Um extrato do
    banco troca o saldo calculado no último vencimento até a data dele.
    """
    datas = vencimentos(contrato, ate)
    do_banco: dict[date, Linha] = {}
    for e in sorted(extratos, key=lambda e: e["reference_date"]):
        antes = [v for v in datas if v <= e["reference_date"]]
        if antes and e.get("balance_full") is not None:
            do_banco[antes[-1]] = e
    saldo, restantes = contrato.valor, contrato.parcelas
    meses: list[Mes] = []
    sem_tr: list[date] = []
    for v in datas:
        if restantes <= 0 or saldo <= 0:
            break
        taxa = ZERO
        if contrato.indice == "TR":
            lida = tr.get(mesmo_dia(v, -1))
            if lida is None:
                sem_tr.append(v)
            else:
                taxa = lida
        correcao = _centavos(saldo * taxa / 100)
        saldo += correcao
        juros = _centavos(saldo * contrato.juros_pct / 100)
        amortizacao = ZERO
        if v >= contrato.primeira:
            amortizacao = _centavos(saldo / restantes)
            saldo -= amortizacao
            restantes -= 1
        extrato = do_banco.get(v)
        if extrato is not None:
            saldo = Decimal(extrato["balance_full"])
            if extrato.get("installments_left") is not None:
                restantes = int(extrato["installments_left"])
            # O que o extrato já corrigiu não fica devendo TR.
            sem_tr.clear()
        numero = contrato.parcelas - restantes if v >= contrato.primeira else 0
        meses.append(Mes(v, correcao, juros, amortizacao, saldo, restantes, numero,
                         extrato is not None))
    return Evolucao(tuple(meses), tuple(sem_tr))


def previsao(contrato: Contrato, ultimo: Mes) -> tuple[Mes, ...]:
    """As parcelas que faltam, sem a TR futura, que ninguém conhece."""
    saldo, restantes = ultimo.saldo, ultimo.restantes
    meses: list[Mes] = []
    v = ultimo.vencimento
    passo = 1
    while restantes > 0 and saldo > 0:
        venc = mesmo_dia(v.replace(day=1), passo)
        venc = venc.replace(day=min(contrato.ultima.day, monthrange(venc.year, venc.month)[1]))
        juros = _centavos(saldo * contrato.juros_pct / 100)
        amortizacao = ZERO
        if venc >= contrato.primeira:
            amortizacao = saldo if restantes == 1 else _centavos(saldo / restantes)
            saldo -= amortizacao
            restantes -= 1
        meses.append(Mes(venc, ZERO, juros, amortizacao, saldo, restantes,
                         contrato.parcelas - restantes if amortizacao else 0))
        passo += 1
    return tuple(meses)


def por_ano(passado: Sequence[Mes], futuro: Sequence[Mes]) -> tuple[AnoDoContrato, ...]:
    anos: dict[int, AnoDoContrato] = {}
    for meses, previsto in ((passado, False), (futuro, True)):
        for m in meses:
            if not m.numero and not m.amortizacao:
                continue  # período de obra
            a = anos.get(m.vencimento.year, AnoDoContrato(m.vencimento.year, ZERO, ZERO, False))
            anos[a.ano] = AnoDoContrato(a.ano, a.juros + m.juros, a.amortizacao + m.amortizacao,
                                        a.previsto or previsto)
    return tuple(anos[a] for a in sorted(anos))


# ── pagamentos ───────────────────────────────────────────────────────────────

def _pago(v: Linha) -> Decimal:
    return -Decimal(v["amount"])


def sem_estornos(vinculos: Sequence[Linha]) -> list[Linha]:
    """Os pagamentos já sem o que foi devolvido.

    A devolução abate o pagamento anterior do mesmo tipo: primeiro o de valor igual,
    depois o mais novo. Sem pagamento anterior ligado, não há de onde abater.
    """
    pagos = sorted((dict(v) for v in vinculos if _pago(v) > 0), key=lambda v: v["due_date"])
    for e in sorted((v for v in vinculos if _pago(v) < 0), key=lambda v: v["due_date"]):
        falta = -_pago(e)
        antes = [p for p in reversed(pagos) if p["role"] == e["role"] and p["due_date"] <= e["due_date"]]
        for p in sorted(antes, key=lambda p: _pago(p) != falta):
            abate = min(falta, _pago(p))
            p["amount"] = Decimal(p["amount"]) + abate
            falta -= abate
    return [p for p in pagos if _pago(p) > 0]


def _parcelas_pagas(vinculos: Sequence[Linha]) -> list[Linha]:
    return sorted((v for v in sem_estornos(vinculos) if v["role"] == "parcela"),
                  key=lambda v: (v["due_date"], str(v["transaction_id"])))


def competencias(pagamentos: Sequence[Linha], meses: Sequence[Mes]) -> dict[date, Decimal]:
    """De que vencimento é cada pagamento. O atrasado cai no mês que estava aberto."""
    do_mes = {_mes(m.vencimento): m for m in meses}
    pagos: dict[date, Decimal] = {}
    for p in pagamentos:
        em, valor = p["due_date"], _pago(p)
        atual = do_mes.get(_mes(em))
        anterior = do_mes.get(mesmo_dia(_mes(em), -1))
        livre = anterior is not None and anterior.vencimento not in pagos
        if atual is None:
            alvo = anterior if livre else None
        elif em < atual.vencimento - timedelta(days=DIAS_ADIANTADO) and livre:
            alvo = anterior
        elif atual.vencimento in pagos and livre:
            alvo = anterior
        else:
            alvo = atual
        if alvo is None:
            continue
        cobertos = [alvo]
        if alvo.prestacao > 0 and valor >= alvo.prestacao * VARIAS_PARCELAS:
            for k in range(1, int((valor / alvo.prestacao).to_integral_value(ROUND_HALF_UP))):
                antes = do_mes.get(mesmo_dia(_mes(alvo.vencimento), -k))
                if antes is None or antes.vencimento in pagos:
                    break
                cobertos.append(antes)
        cada = _centavos(valor / len(cobertos))
        for m in cobertos:
            pagos[m.vencimento] = pagos.get(m.vencimento, ZERO) + cada
    return pagos


def ate_quando(registro: qd.RegistroImovel, hoje: date) -> date:
    """O último vencimento que interessa: o de hoje ou o do último pagamento, se veio antes."""
    datas = [hoje]
    for p in _parcelas_pagas(registro.vinculos):
        em = p["due_date"]
        datas.append(date(em.year, em.month, monthrange(em.year, em.month)[1]))
    return max(datas)


def _extratos(registro: qd.RegistroImovel, divida: Linha) -> list[Linha]:
    return sorted((s for s in registro.saldos
                   if s["debt_id"] == divida["id"] and s["method"] == "extrato"),
                  key=lambda s: s["reference_date"])


def _evolucao_do(registro: qd.RegistroImovel, tr: Mapping[date, Decimal], hoje: date
                 ) -> tuple[Contrato | None, tuple[str, ...], Evolucao]:
    divida, falta = qd.divida_do_imovel(registro.dividas)
    if divida is None:
        return None, (falta,), Evolucao(())
    contrato, faltam = contrato_da_divida(divida)
    if contrato is None:
        return None, faltam, Evolucao(())
    return contrato, (), evolucao(contrato, tr, ate_quando(registro, hoje), _extratos(registro, divida))


# ── separação e ligação automática ───────────────────────────────────────────

def e_moradia(registro: qd.RegistroImovel) -> bool:
    return registro.imovel.get("purpose") == MORADIA


def separar(registros: Sequence[qd.RegistroImovel], soltos: Sequence[Linha], moradia: bool
            ) -> tuple[list[qd.RegistroImovel], list[Linha]]:
    """Os imóveis de um grupo, sem os pagamentos que já se sabe serem do outro."""
    meus = [r for r in registros if e_moradia(r) is moradia]
    do_grupo = {qd.descricao(v) for r in meus for v in r.vinculos}
    do_outro = {qd.descricao(v) for r in registros if e_moradia(r) is not moradia
                for v in r.vinculos} - do_grupo - {""}
    return meus, [t for t in soltos if qd.descricao(t) not in do_outro]


def _ligado(registro: qd.RegistroImovel, t: Linha, papel: str) -> qd.RegistroImovel:
    return replace(registro, vinculos=[*registro.vinculos, {
        "asset_id": registro.imovel["id"], "transaction_id": t["id"], "role": papel,
        "amount": t["amount"], "due_date": t["due_date"], "description": t["description"],
        "automatico": True}])


def _aceita(registro: qd.RegistroImovel, t: Linha, papel: str, tr: Mapping[date, Decimal],
            hoje: date) -> qd.RegistroImovel | None:
    if not qd.conhecido(t, registro.vinculos, papel):
        return None
    novo = _ligado(registro, t, papel)
    if papel != "parcela":
        ocupados = {_mes(v["due_date"]) for v in sem_estornos(registro.vinculos)
                    if v["role"] == papel}
        return None if _mes(t["due_date"]) in ocupados else novo
    contrato, _, _ = _evolucao_do(registro, tr, hoje)
    if contrato is None:
        return None
    # Parcela só entra se quitar um vencimento ainda aberto: o repetido fica de fora.
    meses = _evolucao_do(novo, tr, hoje)[2].meses
    antes = competencias(_parcelas_pagas(registro.vinculos), meses)
    depois = competencias(_parcelas_pagas(novo.vinculos), meses)
    return novo if len(depois) > len(antes) else None


def com_pagamentos_novos(registros: Sequence[qd.RegistroImovel], soltos: Sequence[Linha],
                         tr: Mapping[date, Decimal], hoje: date
                         ) -> tuple[list[qd.RegistroImovel], list[Linha]]:
    """Liga na leitura o pagamento com descrição já confirmada e valor próximo. Nada é gravado.

    Se dois imóveis ou dois tipos servem, ele fica de fora para a pessoa decidir.
    """
    registros, sobra = list(registros), []
    for t in sorted(soltos, key=lambda t: (t["due_date"], str(t["id"]))):
        cabem = [(i, novo) for i, r in enumerate(registros)
                 for papel in ("parcela", "condominio", "iptu")
                 if (novo := _aceita(r, t, papel, tr, hoje)) is not None]
        if len(cabem) == 1:
            registros[cabem[0][0]] = cabem[0][1]
        else:
            sobra.append(t)
    return registros, sobra


# ── a casa inteira ───────────────────────────────────────────────────────────

def _saldo_do_banco(registro: qd.RegistroImovel, divida: Linha | None) -> Linha | None:
    """O último saldo gravado desta dívida, para quando o contrato não está completo."""
    com_saldo = [s for s in registro.saldos if divida is not None and s.get("balance_full") is not None
                 and str(s["debt_id"]) == str(divida["id"])]
    return max(com_saldo, key=lambda s: s["reference_date"], default=None)


def _pagos_por_mes(vinculos: Sequence[Linha], das_parcelas: Mapping[date, Decimal]
                   ) -> tuple[tuple[date, dict[str, Decimal]], ...]:
    """Os doze últimos meses. A parcela conta no mês do vencimento, o resto no do pagamento."""
    meses: dict[date, dict[str, Decimal]] = {}

    def somar(mes: date, papel: str, valor: Decimal) -> None:
        do_mes = meses.setdefault(mes, {})
        do_mes[papel] = do_mes.get(papel, ZERO) + valor

    for v, valor in das_parcelas.items():
        somar(_mes(v), "parcela", valor)
    for v in sem_estornos(vinculos):
        if v["role"] != "parcela" or not das_parcelas:
            somar(_mes(v["due_date"]), v["role"], _pago(v))
    if not meses:
        return ()
    fim = max(meses)
    inicio = max(min(meses), mesmo_dia(fim, -11))
    n = (fim.year - inicio.year) * 12 + fim.month - inicio.month
    return tuple((m, meses.get(m, {})) for m in (mesmo_dia(inicio, k) for k in range(n + 1)))


def _custo_do_mes(vinculos: Sequence[Linha], pagos: Sequence[tuple[date, dict[str, Decimal]]],
                  confirmados: Mapping[date, dict[str, Decimal]]
                  ) -> tuple[Dado, date | None, tuple[tuple[str, Decimal, date], ...]]:
    """O último valor de cada gasto mensal; o IPTU do último ano pago entra dividido por doze.

    Se um valor usado depende de pagamento ligado pelo app, o custo é estimativa: quanto
    foi pago é fato, ser desta casa não. ``confirmados`` são os meses sem essas ligações.
    """
    partes = []
    for papel in ("parcela", "condominio"):
        com = [(mes, valores[papel]) for mes, valores in pagos if papel in valores]
        if com:
            partes.append((papel, com[-1][1], com[-1][0]))
    # O IPTU sai dos vínculos, não da janela de doze meses: pago em janeiro, sumiria no janeiro seguinte.
    deduzido = any(confirmados.get(mes, {}).get(papel) != valor for papel, valor, mes in partes)
    iptu = [v for v in sem_estornos(vinculos) if v["role"] == "iptu"]
    if iptu:
        ultimo = _mes(max(v["due_date"] for v in iptu))
        do_ano = [v for v in iptu if v["due_date"].year == ultimo.year]
        partes.append(("iptu", _centavos(sum((_pago(v) for v in do_ano), ZERO) / 12), ultimo))
        deduzido = deduzido or qd.ligados_pelo_app(do_ano) > 0
    if not partes:
        return Dado.ausente("pagamentos ligados à casa"), None, ()
    mes = max(m for _, _, m in partes)
    nomes = {"parcela": "parcela", "condominio": "condomínio", "iptu": "IPTU"}
    faltam = tuple(nome for papel, nome in nomes.items() if papel not in {p for p, _, _ in partes})
    fonte, nivel = (qd.FONTE_LIGADO_PELO_APP, "estimativa") if deduzido else (LANCAMENTOS, "fato")
    return Dado(sum((v for _, v, _ in partes), ZERO), None, fonte, nivel, faltam), mes, tuple(partes)


def montar_casa(registro: qd.RegistroImovel, tr: Mapping[date, Decimal], hoje: date) -> CasaFinanciada:
    imovel = registro.imovel
    contrato, faltam, ev = _evolucao_do(registro, tr, hoje)
    pagamentos = _parcelas_pagas(registro.vinculos)
    pagas = competencias(pagamentos, ev.meses)
    # Sem pagamento ligado, só o calendário diz quantas parcelas já foram.
    corte = max(pagas, default=None)
    do_banco = [m.vencimento for m in ev.meses if m.do_banco]
    if corte is not None and do_banco:
        corte = max(corte, do_banco[-1])
    vencidos = [m for m in ev.meses if m.vencimento <= hoje]
    contam = tuple(m for m in ev.meses if m.vencimento <= corte) if corte else tuple(vencidos)
    ultimo = contam[-1] if contam else None
    a_lancar = tuple(m.vencimento for m in vencidos if corte and m.vencimento > corte)
    primeiro_pago = min(pagas, default=None)
    sem_pagamento = tuple(m.vencimento for m in contam
                          if primeiro_pago and m.vencimento > primeiro_pago and m.vencimento not in pagas)
    sem_tr = tuple(v for v in ev.sem_tr if ultimo and v <= ultimo.vencimento)
    divida, _ = qd.divida_do_imovel(registro.dividas)
    confianca = (divida or {}).get("terms_confidence") or "estimativa"

    saldo = restantes = abatido = financiado = Dado.ausente(*(faltam or ("primeiro vencimento",)))
    juros_pagos = correcao = fim = None
    futuro: tuple[Mes, ...] = ()
    parcelas: list[DivisaoDaParcela] = []
    abaixo: list[date] = []
    if contrato is not None and ultimo is not None:
        fonte = EXTRATO if ultimo.do_banco else (
            f"{CALCULO} e pela TR" if contrato.indice == "TR" else CALCULO)
        nivel = "fato" if ultimo.do_banco else "estimativa"
        saldo = Dado(ultimo.saldo, ultimo.vencimento, fonte, nivel)
        restantes = Dado(Decimal(ultimo.restantes), ultimo.vencimento, fonte, nivel)
        financiado = Dado(contrato.valor, contrato.assinado_em, CONTRATO, confianca)
        amortizando = [m for m in contam if m.numero]
        abatido = Dado(sum((m.amortizacao for m in amortizando), ZERO), ultimo.vencimento,
                       CALCULO, "estimativa")
        juros_pagos = sum((m.juros for m in amortizando), ZERO)
        correcao = sum((m.correcao for m in contam), ZERO)
        futuro = previsao(contrato, ultimo)
        fim = futuro[-1].vencimento if futuro else ultimo.vencimento
        for m in contam:
            if m.vencimento in pagas:
                outros = pagas[m.vencimento] - m.prestacao
                if outros < 0:
                    abaixo.append(m.vencimento)
                parcelas.append(DivisaoDaParcela(m.vencimento, m.amortizacao, m.juros,
                                                 outros if outros >= 0 else None, pagas[m.vencimento]))
    else:
        lido = _saldo_do_banco(registro, divida)
        if lido is not None:
            fonte = EXTRATO if lido["method"] == "extrato" else "Informado"
            saldo = Dado(Decimal(lido["balance_full"]), lido["reference_date"], fonte,
                         lido.get("confidence") or "estimativa")
            if lido.get("installments_left") is not None:
                restantes = Dado(Decimal(lido["installments_left"]), lido["reference_date"], fonte,
                                 lido.get("confidence") or "estimativa")

    pagos = _pagos_por_mes(registro.vinculos, pagas)
    sem_deducao = [v for v in registro.vinculos if not v.get("automatico")]
    confirmados = dict(_pagos_por_mes(sem_deducao, competencias(_parcelas_pagas(sem_deducao), ev.meses)))
    custo, custo_mes, custo_partes = _custo_do_mes(registro.vinculos, pagos, confirmados)
    preco = imovel.get("purchase_price")
    comprado_em = imovel.get("acquired_on")
    avaliacao = registro.avaliacao
    return CasaFinanciada(
        imovel=imovel,
        comprado_por=(Dado(Decimal(preco), comprado_em, "Informado", "fato") if preco is not None
                      else Dado.ausente("preço da compra")),
        comprado_em=comprado_em, saldo=saldo, restantes=restantes,
        total=contrato.parcelas if contrato else None, fim=fim, abatido=abatido, financiado=financiado,
        juros_pagos=juros_pagos, correcao=correcao,
        saldos=tuple([(m.vencimento, m.saldo, False) for m in contam]
                     + [(m.vencimento, m.saldo, True) for m in futuro]) if contrato else (),
        parcelas=tuple(parcelas[-12:]), por_ano=por_ano(contam, futuro),
        custo=custo, custo_mes=custo_mes, custo_partes=custo_partes, pagos=pagos,
        valor=qd.faixa_da_avaliacao(avaliacao),
        atualidade_valor=atualidade_da_avaliacao(avaliacao["valued_on"] if avaliacao else None, hoje),
        a_lancar=a_lancar, sem_pagamento=sem_pagamento, abaixo_do_calculado=tuple(abaixo),
        sem_tr=sem_tr, ligados_pelo_app=qd.ligados_pelo_app(registro.vinculos))
