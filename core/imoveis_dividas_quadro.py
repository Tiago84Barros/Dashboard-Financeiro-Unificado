"""Monta o quadro de cada imóvel a partir das linhas do banco. Puro: não lê nem grava.

As contas são de ``core.imoveis_dividas``. Aqui só se escolhe qual linha entra em
cada conta, de que mês ela é e com que fonte e confiança.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from core import imoveis_dividas as im
from core.imoveis_dividas import Condicoes, Dado, Faixa, Pagamento, Saldo

Linha = Mapping[str, Any]

FONTE_AVALIACAO = {"anuncio": "anúncio", "avaliacao": "laudo de avaliação",
                   "corretor": "corretor", "dono": "informado por você", "outro": "outra fonte"}
FONTE_SALDO = {"extrato": "escrito pela construtora", "calculo": "calculado das parcelas",
               "manual": "informado por você"}
FONTE_LANCAMENTO = "lançamentos"
TAXA_SOBRE_COMPRA = "Calculada sobre o preço de compra, corrigido na proporção das parcelas."
TAXA_SOBRE_MERCADO = "Calculada sobre o valor de mercado."
PAPEIS = ("parcela", "condominio", "iptu", "manutencao")
_FALTA_DO_PAPEL = {"parcela": "parcela do mês", "condominio": "condomínio do mês",
                   "iptu": "IPTU do mês", "manutencao": "manutenção do mês"}


@dataclass(frozen=True)
class RegistroImovel:
    """As linhas de um imóvel. ``saldos`` vem na ordem de gravação."""
    imovel: Linha
    avaliacao: Linha | None = None
    dividas: Sequence[Linha] = ()
    saldos: Sequence[Linha] = ()
    vinculos: Sequence[Linha] = ()


@dataclass(frozen=True)
class Sugestao:
    lancamento_id: str
    papel: str
    data: date
    descricao: str
    valor: Decimal


@dataclass(frozen=True)
class Quadro:
    id: str
    nome: str
    tipo: str
    area_m2: Decimal | None
    valor: Faixa
    avaliacao_nota: str | None
    saldo: Dado
    saldo_com_desconto: Dado
    taxa: Faixa
    liquido: Faixa
    partes: tuple[im.ParteDoValor, ...]
    custo: Dado
    patrimonio: Dado
    foi_custo: Dado
    mes_do_custo: date | None
    atualidade_avaliacao: im.Atualidade
    atualidade_saldo: im.Atualidade
    tem_divida: bool
    ultimo: Saldo | None
    #: Sobre o que a taxa incide, e se o dado usado nela venceu.
    taxa_base: str = TAXA_SOBRE_MERCADO
    atualidade_taxa: im.Atualidade = "atual"
    sugestoes: tuple[Sugestao, ...] = ()

    @property
    def atualidade_liquido(self) -> im.Atualidade:
        partes = (self.atualidade_saldo, self.atualidade_avaliacao, self.atualidade_taxa)
        return "desatualizado" if "desatualizado" in partes else "atual"


def _dado(valor: Any, em: date | None, fonte: str, confianca: str | None, nome: str) -> Dado:
    """Valor sem confiança declarada é estimativa, nunca fato."""
    if valor is None:
        return Dado.ausente(nome)
    return Dado(Decimal(valor), em, fonte, "fato" if confianca == "fato" else "estimativa")


def divida_do_imovel(dividas: Sequence[Linha]) -> tuple[Linha | None, str]:
    """A dívida que vale e, sem ela, o que falta. Com duas, não se escolhe uma no escuro."""
    vivas = [d for d in dividas if d["active"]] or list(dividas)
    if len(vivas) == 1:
        return vivas[0], ""
    return None, "escolha entre as dívidas deste imóvel" if vivas else "dívida deste imóvel"


def condicoes_da_divida(divida: Linha) -> Condicoes:
    confianca, fonte = divida["terms_confidence"], divida["terms_source"] or "contrato"
    return Condicoes(
        indice=divida["index_code"], defasagem_meses=divida["index_lag_months"],
        taxa_mensal_pct=_dado(divida["interest_rate"], None, fonte, confianca, "juros do contrato"),
        desconto_pct=_dado(divida["early_discount_pct"], None, fonte, confianca,
                           "desconto por pagar em dia"))


def saldo_da_linha(linha: Linha) -> Saldo:
    em, confianca, fonte = linha["reference_date"], linha["confidence"], FONTE_SALDO[linha["method"]]
    lancamento = linha["transaction_id"]
    return Saldo(
        em, _dado(linha["installment_full"], em, fonte, confianca, "parcela cheia"),
        _dado(linha["installments_left"], em, fonte, confianca, "parcelas restantes"),
        None if lancamento is None else str(lancamento),
        _dado(linha["balance_full"], em, fonte, confianca, "saldo devedor"))


def historico_da_divida(saldos: Sequence[Linha], divida_id: object) -> list[Saldo]:
    return [saldo_da_linha(s) for s in saldos if str(s["debt_id"]) == str(divida_id)]


def ultimo_saldo(historico: Sequence[Saldo]) -> Saldo | None:
    """O de data mais nova; no empate, o gravado por último."""
    if not historico:
        return None
    return max(enumerate(historico), key=lambda par: (par[1].referencia, par[0]))[1]


def indices_do_contrato(condicoes: Condicoes, ipca: Mapping[date, Decimal]) -> Mapping[date, Decimal]:
    """O app só publica o IPCA. Contrato de outro índice fica sem conferência."""
    return ipca if condicoes.indice == "IPCA" else {}


def pagamento_do_lancamento(lancamento: Linha, vencimento: date | None = None,
                            atrasado: bool = False, multa: Decimal | None = None) -> Pagamento:
    """Despesa é negativa em ``transactions``; o pagamento é positivo."""
    pago_em = lancamento["due_date"]
    return Pagamento(
        str(lancamento["id"]), vencimento or pago_em,
        Dado(-Decimal(lancamento["amount"]), pago_em, FONTE_LANCAMENTO, "fato"), atrasado,
        None if multa is None else Dado(multa, pago_em, "informado por você", "fato"))


def _mes(d: date) -> date:
    return d.replace(day=1)


def _faixa_da_avaliacao(linha: Linha | None) -> Faixa:
    if linha is None:
        falta = Dado.ausente("valor de mercado")
        return Faixa(falta, falta)

    def ponta(coluna: str) -> Dado:
        return _dado(linha[coluna], linha["valued_on"], FONTE_AVALIACAO[linha["source_type"]],
                     linha["confidence"], "valor de mercado")
    return Faixa(ponta("value_low"), ponta("value_high"))


def _soma(vinculos: Sequence[Linha], papel: str) -> Dado:
    if not vinculos:
        return Dado.ausente(_FALTA_DO_PAPEL[papel])
    return Dado(sum((-Decimal(v["amount"]) for v in vinculos), Decimal(0)),
                min(v["due_date"] for v in vinculos), FONTE_LANCAMENTO, "fato")


def _custo_do_mes(vinculos: Sequence[Linha], historico: Sequence[Saldo]
                  ) -> tuple[date | None, Dado, Dado]:
    """Mês mostrado, custo e quanto virou patrimônio.

    O mês da parcela é o do vencimento gravado no saldo: a atrasada sai do banco
    no mês seguinte e, pela data do banco, cairia no mês errado.
    """
    vencimento = {s.lancamento_id: s.referencia for s in historico if s.lancamento_id}

    def mes_de(v: Linha) -> date:
        em = vencimento.get(str(v["transaction_id"])) if v["role"] == "parcela" else None
        return _mes(em or v["due_date"])

    ultimo = ultimo_saldo(historico)
    meses = [mes_de(v) for v in vinculos if v["role"] == "parcela"]
    if meses:
        mes = max(meses)
    elif ultimo is not None:
        mes = _mes(ultimo.referencia)
    else:
        return None, Dado.ausente("parcela do mês", "condomínio do mês"), Dado.ausente("saldo devedor")
    custo = im.custo_mensal(*(_soma([v for v in vinculos if v["role"] == p and mes_de(v) == mes], p)
                              for p in PAPEIS))
    antes = _mes(date.fromordinal(mes.toordinal() - 1))
    do_mes = ultimo_saldo([s for s in historico if _mes(s.referencia) == mes])
    anterior = ultimo_saldo([s for s in historico if _mes(s.referencia) == antes])
    return mes, custo, (Dado.ausente("saldo do mês") if do_mes is None
                        else im.virou_patrimonio(anterior, do_mes))


def _sugestoes(vinculos: Sequence[Linha], soltos: Sequence[Linha], historico: Sequence[Saldo],
               condicoes: Condicoes | None, ipca: Mapping[date, Decimal]) -> tuple[Sugestao, ...]:
    """Lançamentos que batem pelo valor: a descrição do banco pode ser genérica."""
    achados: list[Sugestao] = []
    condominio = max((v for v in vinculos if v["role"] == "condominio"),
                     key=lambda v: v["due_date"], default=None)
    for t in soltos:
        pagamento = pagamento_do_lancamento(t)
        pago, em = pagamento.pago.valor, pagamento.vencimento
        papel = None
        if condicoes is not None and im.registrar_pagamento(
                historico, pagamento, condicoes,
                indices_do_contrato(condicoes, ipca)).saldo_liberado is not None:
            papel = "parcela"
        elif (condominio is not None and _mes(em) > _mes(condominio["due_date"])
              and abs(pago + Decimal(condominio["amount"])) <= im.TOLERANCIA_PARCELA):
            papel = "condominio"
        if papel:
            achados.append(Sugestao(pagamento.lancamento_id, papel, em, t["description"] or "", pago))
    return tuple(achados)


def _positivo(valor: Any, fonte: str, confianca: str | None, nome: str) -> Dado:
    """Zero no cadastro é dado que falta: não divide nem corrige nada."""
    return _dado(valor if valor and valor > 0 else None, None, fonte, confianca, nome)


def _taxa(imovel: Linha, divida: Linha | None, valor: Faixa, historico: Sequence[Saldo]
          ) -> tuple[Faixa, str, date | None]:
    """Taxa, base e data da parcela usada.

    Financiado com preço de compra: contrato cobra sobre o preço corrigido. Se
    falta um dado dessa conta, a taxa falta; não se troca de base em silêncio.
    """
    pct = _dado(imovel["sale_fee_pct"], None, "contrato", "fato", "taxa de venda")
    if divida is None or imovel["purchase_price"] is None:
        return im.taxa_de_venda(valor, pct), TAXA_SOBRE_MERCADO, None
    fonte, confianca = divida["terms_source"] or "contrato", divida["terms_confidence"]
    # O saldo informado à mão pode vir sem parcela: vale a última conhecida.
    parcela = ultimo_saldo([s for s in historico if s.parcela_cheia.valor is not None])
    taxa = im.taxa_sobre_a_compra(
        _dado(imovel["purchase_price"], None, "contrato", "fato", "preço de compra"),
        _positivo(divida["original_amount"], fonte, confianca, "valor financiado"),
        _positivo(divida["total_installments"], fonte, confianca, "total de parcelas"),
        Dado.ausente("parcela sem desconto") if parcela is None else parcela.parcela_cheia, pct)
    return taxa, TAXA_SOBRE_COMPRA, None if parcela is None else parcela.referencia


def montar_quadro(registro: RegistroImovel, soltos: Sequence[Linha],
                  ipca: Mapping[date, Decimal], hoje: date) -> Quadro:
    imovel, avaliacao = registro.imovel, registro.avaliacao
    divida, falta = divida_do_imovel(registro.dividas)
    condicoes = None if divida is None else condicoes_da_divida(divida)
    historico = [] if divida is None else historico_da_divida(registro.saldos, divida["id"])
    ultimo = ultimo_saldo(historico)
    saldo = Dado.ausente(falta or "saldo devedor") if ultimo is None else ultimo.saldo_cheio
    desconto = Dado.ausente(falta) if condicoes is None else condicoes.desconto_pct
    valor = _faixa_da_avaliacao(avaliacao)
    taxa, taxa_base, parcela_em = _taxa(imovel, divida, valor, historico)
    mes, custo, patrimonio = _custo_do_mes(registro.vinculos, historico)
    quitada = saldo.valor == 0  # dívida paga não vence com o tempo
    atualidade_avaliacao = im.atualidade_da_avaliacao(
        None if avaliacao is None else avaliacao["valued_on"], hoje)
    if taxa_base == TAXA_SOBRE_MERCADO:
        atualidade_taxa = atualidade_avaliacao
    else:
        atualidade_taxa = "atual" if quitada else im.atualidade_do_saldo(parcela_em, hoje)
    return Quadro(
        id=str(imovel["id"]), nome=imovel["name"], tipo=imovel["kind"],
        area_m2=imovel["area_m2"], valor=valor,
        avaliacao_nota=None if avaliacao is None else avaliacao["source_note"],
        saldo=saldo, saldo_com_desconto=im.saldo_com_desconto(saldo, desconto), taxa=taxa,
        liquido=im.liquido_estimado(valor, taxa, saldo),
        partes=im.partes_do_valor(valor.baixo, taxa.baixo, saldo), custo=custo, patrimonio=patrimonio,
        foi_custo=im.foi_custo(custo, patrimonio), mes_do_custo=mes,
        atualidade_avaliacao=atualidade_avaliacao,
        atualidade_saldo="atual" if quitada else im.atualidade_do_saldo(
            None if ultimo is None else ultimo.referencia, hoje),
        tem_divida=divida is not None, ultimo=ultimo,
        taxa_base=taxa_base, atualidade_taxa=atualidade_taxa,
        sugestoes=_sugestoes(registro.vinculos, soltos, historico, condicoes, ipca))
