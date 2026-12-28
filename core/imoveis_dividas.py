"""Contas do bloco "Imóveis e dívidas": saldo, líquido, custo do mês e conferência.

Conta pura: não lê banco, API nem relógio. Os campos espelham a migration
``095_imoveis_e_dividas.sql``. Percentuais seguem o banco: ``5`` é 5%, e a
taxa de juros da dívida (``debts.interest_rate``) é mensal.

Todo número anda num ``Dado``, com data, fonte e confiança. Dado que falta é
``None`` e "faltando", nunca zero, e contamina o que depende dele.

O líquido estimado desconta a taxa de venda e o saldo cheio. Não desconta
corretagem nem imposto. Em imóvel financiado com preço de compra informado, a
taxa incide sobre esse preço corrigido; nos outros, sobre o valor de mercado.
"""
from __future__ import annotations

import calendar
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

Confianca = Literal["fato", "estimativa", "faltando"]
Atualidade = Literal["atual", "desatualizado", "sem_data", "data_futura"]
Situacao = Literal["liberado", "conferir_parcela", "sem_conferencia", "ja_registrado"]

TOLERANCIA_PARCELA = Decimal("1.00")
VALIDADE_AVALIACAO_MESES = 6
VALIDADE_SALDO_DIAS = 45

#: O contrato pode aplicar o índice negativo ou tratá-lo como zero. Não se sabe
#: qual vale, então a conferência devolve as duas contas.
INDICE_APLICADO = "indice_aplicado"
INDICE_NEGATIVO_IGNORADO = "indice_negativo_ignorado"

_CENTAVO = Decimal("0.01")
_CEM = Decimal(100)


@dataclass(frozen=True)
class Dado:
    valor: Decimal | None
    data: date | None
    fonte: str
    confianca: Confianca
    #: O que não foi informado. Com ``valor`` preenchido, o total é parcial.
    faltam: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.confianca not in ("fato", "estimativa", "faltando"):
            raise ValueError(f"confiança desconhecida: {self.confianca}")
        if (self.valor is None) != (self.confianca == "faltando"):
            raise ValueError("sem valor é 'faltando', e só sem valor")
        if self.valor is not None and not (
                isinstance(self.valor, Decimal) and self.valor.is_finite()):
            raise ValueError("valor precisa ser um Decimal finito")

    @classmethod
    def ausente(cls, *faltam: str) -> Dado:
        return cls(None, None, "", "faltando", faltam)

    @property
    def incompleto(self) -> bool:
        return self.valor is not None and bool(self.faltam)


@dataclass(frozen=True)
class Faixa:
    baixo: Dado
    alto: Dado

    def __post_init__(self) -> None:
        if (self.baixo.valor is not None and self.alto.valor is not None
                and self.baixo.valor > self.alto.valor):
            raise ValueError("faixa invertida")


@dataclass(frozen=True)
class ParteDoValor:
    """Uma fatia de um valor (o do imóvel ou o custo do mês), em reais e em percentual da base."""
    nome: Literal["divida", "taxa", "liquido", "coberto", "descoberto", "patrimonio", "custo"]
    valor: Decimal
    pct: Decimal


@dataclass(frozen=True)
class Condicoes:
    """Condições do contrato. ``indice`` None é "não informado"; "nenhum" é sem índice."""
    indice: str | None
    defasagem_meses: int | None
    taxa_mensal_pct: Dado
    desconto_pct: Dado


@dataclass(frozen=True)
class Saldo:
    """Uma linha de ``debt_balance_snapshots``."""
    referencia: date
    parcela_cheia: Dado
    restantes: Dado
    lancamento_id: str | None
    #: Saldo escrito na linha gravada. Vale sobre a conta: o da construtora é fato.
    informado: Dado | None = None

    @property
    def saldo_cheio(self) -> Dado:
        if self.informado is not None:
            return self.informado
        return saldo_cheio(self.parcela_cheia, self.restantes)


@dataclass(frozen=True)
class Pagamento:
    """``pago`` é o total que saiu da conta, com multa.

    ``atrasado`` é informado, não deduzido das datas: vencimento em fim de
    semana pago na segunda não perde o desconto.
    """
    lancamento_id: str
    vencimento: date
    pago: Dado
    atrasado: bool
    multa: Dado | None = None


@dataclass(frozen=True)
class Conferencia:
    observada: Dado
    #: Valor esperado por regra. Só há duas regras quando o índice é negativo.
    esperadas: Mapping[str, Dado] = field(default_factory=dict)
    #: Regras cujo valor ficou a até R$ 1,00 do pago.
    bateu: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResultadoPagamento:
    situacao: Situacao
    motivo: str
    conferencia: Conferencia | None = None
    #: O saldo calculado, mesmo quando ainda depende de alguém conferir.
    proposta: Saldo | None = None

    @property
    def saldo_liberado(self) -> Saldo | None:
        return self.proposta if self.situacao == "liberado" else None


def _derivar(valor, *partes: Dado) -> Dado:
    """Resultado de uma conta: herda a data mais antiga e a pior confiança.

    ``valor`` é uma função, para não ser calculada quando falta uma parte.
    """
    faltam = tuple(dict.fromkeys(f for p in partes for f in p.faltam))
    if any(p.valor is None for p in partes):
        return Dado.ausente(*faltam)
    fontes = dict.fromkeys(f for p in partes for f in p.fonte.split(" + ") if f)
    confianca = "estimativa" if any(p.confianca == "estimativa" for p in partes) else "fato"
    return Dado(valor().quantize(_CENTAVO, ROUND_HALF_UP),
                min((p.data for p in partes if p.data), default=None),
                " + ".join(fontes), confianca, faltam)


def _fracao(pct: Dado) -> Decimal:
    if not 0 <= pct.valor <= _CEM:
        raise ValueError("percentual fora de 0 a 100")
    return pct.valor / _CEM


def _indice_do_mes(d: date) -> int:
    return d.year * 12 + d.month - 1


# ── imóvel e saldo ───────────────────────────────────────────────────────────

def saldo_cheio(parcela_cheia: Dado, restantes: Dado) -> Dado:
    return _derivar(lambda: parcela_cheia.valor * restantes.valor, parcela_cheia, restantes)


def saldo_com_desconto(saldo: Dado, desconto_pct: Dado) -> Dado:
    """Informação secundária, sempre estimativa: não se sabe se o desconto da
    parcela vale para quitação."""
    r = _derivar(lambda: saldo.valor * (1 - _fracao(desconto_pct)), saldo, desconto_pct)
    return r if r.valor is None else replace(r, confianca="estimativa")


def taxa_de_venda(valor: Faixa, taxa_pct: Dado) -> Faixa:
    def ponta(v: Dado) -> Dado:
        return _derivar(lambda: v.valor * _fracao(taxa_pct), v, taxa_pct)
    return Faixa(ponta(valor.baixo), ponta(valor.alto))


def taxa_sobre_a_compra(preco: Dado, financiado: Dado, parcelas: Dado, parcela_cheia: Dado,
                        taxa_pct: Dado) -> Faixa:
    """Taxa de transferência sobre o preço de compra corrigido, igual nas duas pontas.

    O preço sobe na mesma proporção da parcela: a cheia de hoje sobre a original
    (valor financiado / total de parcelas). Vale para parcelas iguais, corrigidas
    junto com o saldo. É sempre estimativa: a construtora pode corrigir de outro modo.
    """
    if parcelas.valor is not None and parcelas.valor <= 0:
        raise ValueError("total de parcelas precisa ser positivo")
    if financiado.valor is not None and financiado.valor <= 0:
        raise ValueError("valor financiado precisa ser positivo")
    r = _derivar(lambda: (preco.valor * _fracao(taxa_pct) * parcela_cheia.valor * parcelas.valor
                          / financiado.valor),
                 preco, financiado, parcelas, parcela_cheia, taxa_pct)
    taxa = r if r.valor is None else replace(r, confianca="estimativa")
    return Faixa(taxa, taxa)


def liquido_estimado(valor: Faixa, taxa: Faixa, saldo: Dado) -> Faixa:
    """Pode ser negativo: o imóvel vale menos do que se deve."""
    def ponta(v: Dado, t: Dado) -> Dado:
        return _derivar(lambda: v.valor - t.valor - saldo.valor, v, t, saldo)
    return Faixa(ponta(valor.baixo, taxa.baixo), ponta(valor.alto, taxa.alto))


def partes_do_valor(valor: Dado, taxa: Dado, saldo: Dado) -> tuple[ParteDoValor, ...]:
    """Para onde vai o valor do imóvel: dívida, taxa de venda e o que sobra.

    Quando o valor não cobre a dívida e a taxa, a base passa a ser o que se deve,
    e as partes são o que o imóvel cobre e o que falta. Sem um dos três, não há
    divisão a mostrar.
    """
    if valor.valor is None or taxa.valor is None or saldo.valor is None:
        return ()
    compromisso = saldo.valor + taxa.valor
    sobra = valor.valor - compromisso
    partes = ((("divida", saldo.valor), ("taxa", taxa.valor), ("liquido", sobra)) if sobra >= 0
              else (("coberto", valor.valor), ("descoberto", -sobra)))
    base = max(valor.valor, compromisso)
    return tuple(ParteDoValor(nome, v, v / base * _CEM) for nome, v in partes if v > 0)


# ── mês ──────────────────────────────────────────────────────────────────────

def custo_mensal(parcela_paga: Dado, condominio: Dado, iptu: Dado | None = None,
                 manutencao: Dado | None = None) -> Dado:
    """IPTU ou manutenção não informados não travam a conta, mas ela sai
    incompleta e como estimativa: soma parcial não é fato."""
    partes, faltam = [parcela_paga, condominio], []
    for nome, parte in (("IPTU do mês", iptu), ("manutenção do mês", manutencao)):
        if parte is None or parte.valor is None:
            faltam.append(nome)
        else:
            partes.append(parte)
    total = _derivar(lambda: sum(p.valor for p in partes), *partes)
    if total.valor is None or not faltam:
        return total
    return Dado(total.valor, total.data, total.fonte, "estimativa", (*total.faltam, *faltam))


def virou_patrimonio(anterior: Saldo | None, atual: Saldo) -> Dado:
    """Quanto a dívida caiu no mês. Negativo quando a correção superou a parcela.

    O mês vem de ``Saldo.referencia``. A data do ``Dado`` é a da parte mais
    antiga (a do contrato, por exemplo) e não diz de que mês é o saldo.
    """
    if (anterior is None
            or _indice_do_mes(atual.referencia) - _indice_do_mes(anterior.referencia) != 1):
        return Dado.ausente("saldo do mês anterior")
    antes, depois = anterior.saldo_cheio, atual.saldo_cheio
    return _derivar(lambda: antes.valor - depois.valor, antes, depois)


def foi_custo(custo: Dado, patrimonio: Dado) -> Dado:
    return _derivar(lambda: custo.valor - patrimonio.valor, custo, patrimonio)


def partes_do_custo(custo: Dado, patrimonio: Dado) -> tuple[ParteDoValor, ...]:
    """O gasto do mês dividido em dois. Vazia se falta dado ou se uma parte é negativa."""
    if custo.valor is None or patrimonio.valor is None or custo.valor <= 0:
        return ()
    if not 0 <= patrimonio.valor <= custo.valor:
        return ()
    return tuple(ParteDoValor(nome, valor, valor / custo.valor * _CEM) for nome, valor in (
        ("patrimonio", patrimonio.valor), ("custo", custo.valor - patrimonio.valor)))


# ── quitação ─────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class PontoDaDivida:
    """Saldo no fim de um mês. ``com_juros`` é None se os juros faltam."""
    mes: date
    parcela_de_hoje: Decimal
    com_juros: Decimal | None


def somar_meses(d: date, meses: int) -> date:
    ano, mes = divmod(_indice_do_mes(d) + meses, 12)
    return date(ano, mes + 1, 1)


def mes_da_quitacao(saldo: Saldo) -> date | None:
    """Mês da última parcela, com uma parcela por mês depois do saldo gravado."""
    n = saldo.restantes.valor
    if n is None or n <= 0 or saldo.saldo_cheio.valor == 0:
        return None
    return somar_meses(saldo.referencia, int(n))


def caminho_ate_quitar(saldo: Saldo, taxa_mensal_pct: Dado) -> tuple[PontoDaDivida, ...]:
    """Saldo mês a mês, do gravado até zero, em duas contas.

    Uma mantém a parcela de hoje. A outra corrige a parcela só pelos juros do
    contrato. Nenhuma inclui o índice de correção, que não se conhece antes.
    Parte do saldo gravado, que pode ser o da construtora.
    """
    total, n = saldo.saldo_cheio.valor, saldo.restantes.valor
    if total is None or n is None or total <= 0 or n <= 0:
        return ()
    n = int(n)
    juros = None if taxa_mensal_pct.valor is None else 1 + _fracao(taxa_mensal_pct)
    pontos = []
    for k in range(n + 1):
        sobra = total * (n - k) / n
        pontos.append(PontoDaDivida(
            somar_meses(saldo.referencia, k), sobra.quantize(_CENTAVO),
            None if juros is None else (sobra * juros ** k).quantize(_CENTAVO)))
    return tuple(pontos)


# ── pagamento da parcela ─────────────────────────────────────────────────────

def parcela_cheia_do_pagamento(pagamento: Pagamento, desconto_pct: Dado) -> Dado:
    """Parcela cheia por trás do valor pago.

    Em dia, o pago já vem com desconto. Em atraso, o desconto se perde e a
    multa entra: os dois são custo do mês e saem daqui.
    """
    pago = pagamento.pago
    if pagamento.atrasado:
        multa = pagamento.multa or Dado.ausente("multa do atraso")
        return _derivar(lambda: pago.valor - multa.valor, pago, multa)
    if desconto_pct.valor == _CEM:
        return Dado.ausente("parcela cheia")
    return _derivar(lambda: pago.valor / (1 - _fracao(desconto_pct)), pago, desconto_pct)


def conferir_parcela(anterior: Saldo, pagamento: Pagamento, condicoes: Condicoes,
                     indice_pct: Mapping[date, Decimal]) -> Conferencia:
    """Compara a parcela paga com a esperada pelo contrato. O pago manda.

    ``indice_pct`` traz a variação mensal do índice do contrato, em percentual,
    pela data do dia 1 do mês.
    """
    observada = parcela_cheia_do_pagamento(pagamento, condicoes.desconto_pct)
    if condicoes.indice is None:
        indice = Dado.ausente("índice do contrato")
    elif condicoes.indice == "nenhum":
        indice = Dado(Decimal(0), None, "", "fato")
    elif condicoes.defasagem_meses is None:
        indice = Dado.ausente("defasagem do índice")
    else:
        ano, mes = divmod(_indice_do_mes(pagamento.vencimento) - condicoes.defasagem_meses, 12)
        referencia = date(ano, mes + 1, 1)
        variacao = indice_pct.get(referencia)
        indice = (Dado.ausente(f"{condicoes.indice} de {mes + 1:02d}/{ano}") if variacao is None
                  else Dado(variacao, referencia, condicoes.indice, "fato"))

    taxa, parcela = condicoes.taxa_mensal_pct, anterior.parcela_cheia

    def esperada(variacao: Decimal | None) -> Dado:
        return _derivar(lambda: parcela.valor * (1 + variacao / _CEM) * (1 + _fracao(taxa)),
                        parcela, indice, taxa)

    esperadas = {INDICE_APLICADO: esperada(indice.valor)}
    if indice.valor is not None and indice.valor < 0:
        esperadas[INDICE_NEGATIVO_IGNORADO] = esperada(Decimal(0))
    bateu = tuple(regra for regra, e in esperadas.items()
                  if e.valor is not None and observada.valor is not None
                  and abs(observada.valor - e.valor) <= TOLERANCIA_PARCELA)
    return Conferencia(observada, esperadas, bateu)


def registrar_pagamento(historico: Sequence[Saldo], pagamento: Pagamento, condicoes: Condicoes,
                        indice_pct: Mapping[date, Decimal]) -> ResultadoPagamento:
    """Baixa uma parcela, uma vez só por lançamento. Não grava nada.

    ``historico`` vem na ordem de gravação: no empate de data vale a última.
    """
    if any(s.lancamento_id == pagamento.lancamento_id for s in historico):
        return ResultadoPagamento("ja_registrado", "este pagamento já baixou uma parcela")
    if not historico:
        return ResultadoPagamento("sem_conferencia", "não há saldo anterior")
    anterior = max(enumerate(historico), key=lambda par: (par[1].referencia, par[0]))[1]
    if _indice_do_mes(pagamento.vencimento) - _indice_do_mes(anterior.referencia) != 1:
        return ResultadoPagamento("sem_conferencia", "o último saldo não é do mês anterior")
    if anterior.restantes.valor is not None and anterior.restantes.valor < 1:
        return ResultadoPagamento("sem_conferencia", "não há parcela restante")

    c = conferir_parcela(anterior, pagamento, condicoes, indice_pct)
    r = anterior.restantes
    restantes = r if r.valor is None else Dado(r.valor - 1, pagamento.vencimento, r.fonte,
                                               r.confianca, r.faltam)
    proposta = Saldo(pagamento.vencimento, c.observada, restantes, pagamento.lancamento_id)
    faltam = dict.fromkeys(
        f for d in (proposta.saldo_cheio, *c.esperadas.values()) if d.valor is None
        for f in d.faltam)
    if proposta.saldo_cheio.valor is None or any(e.valor is None for e in c.esperadas.values()):
        return ResultadoPagamento("sem_conferencia", "falta: " + ", ".join(faltam), c, proposta)
    if not c.bateu:
        return ResultadoPagamento("conferir_parcela", "conferir parcela", c, proposta)
    return ResultadoPagamento("liberado", "a parcela bateu com o contrato", c, proposta)


# ── atualidade ───────────────────────────────────────────────────────────────

def atualidade_da_avaliacao(avaliado_em: date | None, hoje: date) -> Atualidade:
    if avaliado_em is None:
        return "sem_data"
    ano, mes = divmod(_indice_do_mes(avaliado_em) + VALIDADE_AVALIACAO_MESES, 12)
    dia = min(avaliado_em.day, calendar.monthrange(ano, mes + 1)[1])
    return _atualidade(avaliado_em, date(ano, mes + 1, dia), hoje)


def atualidade_do_saldo(referencia: date | None, hoje: date) -> Atualidade:
    if referencia is None:
        return "sem_data"
    return _atualidade(referencia, date.fromordinal(referencia.toordinal() + VALIDADE_SALDO_DIAS),
                       hoje)


def _atualidade(em: date, vence_em: date, hoje: date) -> Atualidade:
    if em > hoje:
        return "data_futura"
    return "desatualizado" if hoje > vence_em else "atual"
