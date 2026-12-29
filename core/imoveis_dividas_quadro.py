"""Monta o quadro de cada imóvel a partir das linhas do banco. Puro: não lê nem grava.

As contas são de ``core.imoveis_dividas``. Aqui só se escolhe qual linha entra em
cada conta, de que mês ela é e com que fonte e confiança.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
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
#: O valor é do banco; que ele é deste imóvel, foi o app que deduziu.
FONTE_LIGADO_PELO_APP = "lançamentos ligados sozinhos pelo app"
TAXA_SOBRE_COMPRA = "Calculada sobre o preço de compra, corrigido na proporção das parcelas."
TAXA_SOBRE_MERCADO = "Calculada sobre o valor de mercado."
#: ``item_key`` do anúncio de lote no mesmo condomínio do imóvel. O resto é parecido.
PREFIXO_DO_CONDOMINIO = "proprio:"
PAPEIS = ("parcela", "condominio", "iptu", "manutencao")
_FALTA_DO_PAPEL = {"parcela": "parcela do mês", "condominio": "condomínio do mês",
                   "iptu": "IPTU do mês", "manutencao": "manutenção do mês"}
#: Quanto o valor pode variar de um mês para o outro, se a descrição é a de sempre.
VARIACAO_CONHECIDA = Decimal("0.30")
#: Palavras que qualquer pagamento tem: sozinhas, não dizem de quem ele é.
_GENERICAS = frozenset("boleto conta condominio da de debito do doc em automatico financiamento "
                       "pagamento pagto parcela pix ted titulo transferencia".split())
#: O que muda de um mês para o outro: data completa, mês/ano e número da parcela.
#: "3/12" sozinho pode ser quadra e lote, então fica.
_DO_MES = re.compile(
    r"\b\d{1,2}/\d{1,2}/(?:\d{4}|\d{2})\b|\b\d{4}-\d{2}-\d{2}\b"
    r"|(?<![\d/])(?:0?[1-9]|1[0-2])/(?:19|20)\d{2}\b"
    r"|\bparc(?:ela)?\b\.?\s*(?:n[ºo.]*\s*)?\d+(?:\s*(?:/|de)\s*\d+)?\b")


@dataclass(frozen=True)
class RegistroImovel:
    """As linhas de um imóvel. ``saldos`` vem na ordem de gravação."""
    imovel: Linha
    avaliacao: Linha | None = None
    dividas: Sequence[Linha] = ()
    saldos: Sequence[Linha] = ()
    vinculos: Sequence[Linha] = ()
    ofertas: Sequence[Linha] = ()


@dataclass(frozen=True)
class MesPago:
    """O que foi pago no mês, por papel. Papel sem registro não aparece: não é zero."""
    mes: date
    valores: Mapping[str, Decimal]


@dataclass(frozen=True)
class Quitacao:
    """Quanto falta para quitar, pelo último saldo gravado."""
    restantes: Dado
    quitada: bool = False
    fim: date | None = None
    pagas: int | None = None
    total: int | None = None
    caminho: tuple[im.PontoDaDivida, ...] = ()
    indice: str | None = None


@dataclass(frozen=True)
class ParcelasDoAno:
    """Vencimentos do contrato num ano: quantos já pagos e quantos por vir."""
    ano: int
    pagas: int
    restantes: int


@dataclass(frozen=True)
class Anuncio:
    """Um lote à venda. ``preco`` é o pedido, não o de venda."""
    chave: str
    nome: str
    proprio: bool
    preco: Decimal
    area_m2: Decimal | None
    preco_m2: Decimal | None
    parcelado: bool | None
    fonte: str
    url: str | None
    visto_em: date
    data_da_fonte: date | None
    confianca: str
    atualidade: im.Atualidade
    observacao: str | None = None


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
    preco_de_compra: Decimal | None = None
    comprado_em: date | None = None
    #: Lotes à venda. Os do mesmo condomínio podem dar o valor de mercado; os parecidos, nunca.
    anuncios: tuple[Anuncio, ...] = ()
    #: As fatias na ponta mais alta da faixa, e as do custo do mês.
    partes_alto: tuple[im.ParteDoValor, ...] = ()
    partes_custo: tuple[im.ParteDoValor, ...] = ()
    quitacao: Quitacao | None = None
    pagos: tuple[MesPago, ...] = ()
    sem_registro: Mapping[str, tuple[date, ...]] = field(default_factory=dict)
    saldos: tuple[tuple[date, Decimal], ...] = ()
    por_ano: tuple[ParcelasDoAno, ...] = ()
    # Soma do que está ligado, não do contrato: parcela sem lançamento fica fora.
    parcelas_ligadas: tuple[int, Decimal] | None = None
    ligados_pelo_app: int = 0
    custo_por_papel: Mapping[str, Decimal] = field(default_factory=dict)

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


def ligados_pelo_app(vinculos: Sequence[Linha]) -> int:
    """Quantos pagamentos entraram pelo valor ou pela descrição, sem confirmação."""
    return sum(bool(v.get("automatico")) for v in vinculos)


def _soma(vinculos: Sequence[Linha], papel: str) -> Dado:
    """Soma com ligação deduzida é estimativa: o valor é fato, ser deste imóvel não."""
    if not vinculos:
        return Dado.ausente(_FALTA_DO_PAPEL[papel])
    return Dado(sum((-Decimal(v["amount"]) for v in vinculos), Decimal(0)),
                min(v["due_date"] for v in vinculos),
                *((FONTE_LIGADO_PELO_APP, "estimativa") if ligados_pelo_app(vinculos)
                  else (FONTE_LANCAMENTO, "fato")))


def _regra_do_mes(historico: Sequence[Saldo]) -> Callable[[Linha], date]:
    """Em que mês um pagamento conta.

    O mês da parcela é o do vencimento gravado no saldo: a atrasada sai do banco
    no mês seguinte e, pela data do banco, cairia no mês errado.
    """
    vencimento = {s.lancamento_id: s.referencia for s in historico if s.lancamento_id}

    def mes_de(v: Linha) -> date:
        em = vencimento.get(str(v["transaction_id"])) if v["role"] == "parcela" else None
        return _mes(em or v["due_date"])
    return mes_de


def _pagos(vinculos: Sequence[Linha], historico: Sequence[Saldo], quitada: bool, hoje: date
           ) -> tuple[tuple[MesPago, ...], Mapping[str, tuple[date, ...]]]:
    """Os últimos 12 meses pagos por tipo, e os meses sem registro.

    Só parcela e condomínio são mensais; IPTU e manutenção não deixam lacuna.
    Vai até o mês passado, ou até o último pago se for mais novo: o mês em
    curso ainda pode ser pago.
    """
    mes_de = _regra_do_mes(historico)
    soma: dict[str, dict[date, Decimal]] = {p: {} for p in PAPEIS}
    for v in vinculos:
        do_papel, mes = soma[v["role"]], mes_de(v)
        do_papel[mes] = do_papel.get(mes, Decimal(0)) - Decimal(v["amount"])
    # Pago e estornado por inteiro é mês sem pagamento, não barra de R$ 0,00.
    pagos = {p: {m: v for m, v in meses.items() if v} for p, meses in soma.items()}
    todos = {m for meses in pagos.values() for m in meses}
    if not todos:
        return (), {}
    fim = max(*todos, im.somar_meses(hoje, -1))
    inicio = max(min(todos), im.somar_meses(fim, -11))
    janela = [m for m in (im.somar_meses(inicio, k) for k in range(12)) if m <= fim]
    if not todos & set(janela):
        return (), {}
    lacunas = {}
    for papel in ("parcela", "condominio"):
        meus = pagos[papel]
        if not meus:
            continue
        ate = max(meus) if papel == "parcela" and quitada else fim
        faltam = tuple(m for m in janela if min(meus) <= m <= ate and m not in meus)
        if faltam:
            lacunas[papel] = faltam
    return tuple(MesPago(m, {p: pagos[p][m] for p in PAPEIS if m in pagos[p]})
                 for m in janela), lacunas


def _quitacao(divida: Linha | None, ultimo: Saldo | None, condicoes: Condicoes | None
              ) -> Quitacao | None:
    if divida is None or condicoes is None:
        return None
    if ultimo is None:
        return Quitacao(Dado.ausente("parcelas restantes"), indice=condicoes.indice)
    total, restantes = divida["total_installments"], ultimo.restantes.valor
    pagas = None if not total or restantes is None else total - int(restantes)
    return Quitacao(
        restantes=ultimo.restantes, quitada=ultimo.saldo_cheio.valor == 0,
        fim=im.mes_da_quitacao(ultimo),
        # Contrato e saldo que não combinam não viram progresso.
        pagas=pagas if pagas is not None and pagas >= 0 else None, total=total or None,
        caminho=im.caminho_ate_quitar(ultimo, condicoes.taxa_mensal_pct), indice=condicoes.indice)


def _saldos_no_tempo(historico: Sequence[Saldo]) -> tuple[tuple[date, Decimal], ...]:
    """Um ponto por data; na mesma data vale o gravado por último, como no saldo da tela."""
    por_data: dict[date, Saldo] = {}
    for s in historico:
        por_data[s.referencia] = s
    return tuple((em, por_data[em].saldo_cheio.valor) for em in sorted(por_data)
                 if por_data[em].saldo_cheio.valor is not None)


def _por_ano(quitacao: Quitacao | None, ultimo: Saldo | None) -> tuple[ParcelasDoAno, ...]:
    """Uma parcela por mês, para trás e para a frente do último saldo.

    É o calendário do contrato, não o dos lançamentos: parcela adiantada ou
    atrasada continua no ano em que vence.
    """
    if quitacao is None or ultimo is None or quitacao.pagas is None or quitacao.quitada:
        return ()
    base = _mes(ultimo.referencia)
    anos: dict[int, list[int]] = {}
    for k in range(1 - quitacao.pagas, int(quitacao.restantes.valor) + 1):
        anos.setdefault(im.somar_meses(base, k).year, [0, 0])[k > 0] += 1
    return tuple(ParcelasDoAno(ano, *anos[ano]) for ano in sorted(anos))


def _parcelas_ligadas(vinculos: Sequence[Linha], historico: Sequence[Saldo]
                      ) -> tuple[int, Decimal] | None:
    """Meses com parcela ligada e a soma paga; estorno inteiro não conta."""
    mes_de = _regra_do_mes(historico)
    meses: dict[date, Decimal] = {}
    for v in vinculos:
        if v["role"] == "parcela":
            meses[mes_de(v)] = meses.get(mes_de(v), Decimal(0)) - Decimal(v["amount"])
    pagos = [v for v in meses.values() if v]
    return (len(pagos), sum(pagos, Decimal(0))) if pagos else None


def _custo_por_papel(vinculos: Sequence[Linha], historico: Sequence[Saldo], mes: date | None
                     ) -> Mapping[str, Decimal]:
    """O custo do mês mostrado, aberto por tipo; tipo sem registro fica de fora."""
    mes_de = _regra_do_mes(historico)
    somas = {p: _soma([v for v in vinculos if v["role"] == p and mes_de(v) == mes], p).valor
             for p in PAPEIS}
    return {p: v for p, v in somas.items() if v}


def _custo_do_mes(vinculos: Sequence[Linha], historico: Sequence[Saldo]
                  ) -> tuple[date | None, Dado, Dado]:
    """Mês mostrado, custo e quanto virou patrimônio."""
    mes_de = _regra_do_mes(historico)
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


def _descricao(linha: Linha) -> str:
    """A descrição sem acento, data nem número da parcela; vazia se for só genérica.

    Os outros números ficam: "Lote 1" e "Lote 2" são imóveis diferentes. A marca entre
    colchetes só sai quando é genérica, como "[Financiamento]".
    """
    texto = unicodedata.normalize("NFKD", linha.get("description") or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c)).casefold()
    texto = _DO_MES.sub(" ", texto)
    texto = re.sub(r"\[[^\]]*\]", lambda m: " " if _generica(m[0]) else m[0], texto)
    return "" if _generica(texto) else " ".join(
        p.lstrip("0") or "0" if p.isdigit() else p for p in re.findall(r"[a-z]+|[0-9]+", texto))


def _generica(texto: str) -> bool:
    """Só palavras que qualquer conta tem. Número solto não identifica ninguém."""
    if "[" in texto and re.search(r"[0-9]", texto):
        return False
    return set(re.findall(r"[a-z]+", texto)) <= _GENERICAS


def _conhecido(lancamento: Linha, vinculos: Sequence[Linha], papel: str) -> bool:
    """Tem a descrição de um pagamento já ligado e valor próximo do último desse tipo."""
    meus = [v for v in vinculos if v["role"] == papel and Decimal(v["amount"]) < 0]
    descricao = _descricao(lancamento)
    if not descricao or descricao not in {_descricao(v) for v in meus}:
        return False
    ultimo = Decimal(max(meus, key=lambda v: v["due_date"])["amount"])
    return abs(Decimal(lancamento["amount"]) - ultimo) <= abs(ultimo) * VARIACAO_CONHECIDA


def meses_sem_condominio(vinculos: Sequence[Linha]) -> list[date]:
    """Os meses pulados entre o primeiro e o último condomínio ligados."""
    pagos = {_mes(v["due_date"]) for v in vinculos if v["role"] == "condominio"}
    faltam, mes = [], min(pagos, default=None)
    while mes is not None and mes < max(pagos):
        if mes not in pagos:
            faltam.append(mes)
        mes = im.somar_meses(mes, 1)
    return faltam


def _com_pagamento(registro: RegistroImovel, lancamento: Linha,
                   ipca: Mapping[date, Decimal]) -> dict[str, RegistroImovel]:
    """O registro com o pagamento dentro, para cada papel que ele pode ter aqui.

    Vazio: não é deste imóvel. Dois papéis: serve de parcela e de condomínio, e
    quem decide é :func:`_ganhadores`, antes de qualquer baixa na dívida.
    """
    possiveis: dict[str, RegistroImovel] = {}

    def ligado(papel: str) -> list[Linha]:
        return [*registro.vinculos, {
            "asset_id": registro.imovel["id"], "transaction_id": lancamento["id"], "role": papel,
            "amount": lancamento["amount"], "due_date": lancamento["due_date"],
            "description": lancamento["description"], "automatico": True}]

    divida, _ = divida_do_imovel(registro.dividas)
    if divida is not None:
        condicoes = condicoes_da_divida(divida)
        r = im.registrar_pagamento(
            historico_da_divida(registro.saldos, divida["id"]), pagamento_do_lancamento(lancamento),
            condicoes, indices_do_contrato(condicoes, ipca))
        novo = r.proposta
        # O pago manda: valor fora do esperado, mas do pagamento de sempre, também baixa.
        if novo is not None and novo.saldo_cheio.valor is not None and (
                r.saldo_liberado is not None or _conhecido(lancamento, registro.vinculos, "parcela")):
            possiveis["parcela"] = replace(registro, vinculos=ligado("parcela"), saldos=[*registro.saldos, {
                "debt_id": divida["id"], "reference_date": novo.referencia,
                "installment_full": novo.parcela_cheia.valor,
                "installments_left": novo.restantes.valor, "balance_full": novo.saldo_cheio.valor,
                "method": "calculo", "source_note": None, "confidence": "estimativa",
                "transaction_id": lancamento["id"]}])
    condominio = max((v for v in registro.vinculos if v["role"] == "condominio"),
                     key=lambda v: v["due_date"], default=None)
    if condominio is not None:
        mes = _mes(lancamento["due_date"])
        conhecido = _conhecido(lancamento, registro.vinculos, "condominio")
        repete = (abs(Decimal(lancamento["amount"]) - Decimal(condominio["amount"]))
                  <= im.TOLERANCIA_PARCELA)
        # Lançado com atraso, num mês pulado: só o valor igual não basta, a descrição decide.
        if (mes > _mes(condominio["due_date"]) and (repete or conhecido)
                or conhecido and mes in meses_sem_condominio(registro.vinculos)):
            possiveis["condominio"] = replace(registro, vinculos=ligado("condominio"))
    return possiveis


#: Onde um pagamento cabe num mês: qual imóvel e se é parcela ou condomínio.
_Vaga = tuple[int, str]


def _vagas(lancamento: Linha, registros: Sequence[RegistroImovel],
           ipca: Mapping[date, Decimal]) -> tuple[list[_Vaga], bool]:
    """As vagas em que o pagamento cabe, e se a descrição já foi confirmada antes.

    A descrição de um pagamento confirmado diz de quem ele é e se é parcela ou
    condomínio, mesmo que o valor também sirva a outra vaga.
    """
    descricao = _descricao(lancamento)
    donos = {(i, v["role"]) for i, r in enumerate(registros) for v in r.vinculos
             if descricao and not v.get("automatico") and _descricao(v) == descricao}
    return [(i, papel) for i, r in enumerate(registros) for papel in _com_pagamento(r, lancamento, ipca)
            if not donos or (i, papel) in donos], bool(donos)


def _ganhadores(do_mes: Sequence[Linha], registros: Sequence[RegistroImovel],
                ipca: Mapping[date, Decimal], so_confirmados: bool) -> list[tuple[_Vaga, Linha]]:
    """Quem fica com cada vaga do mês. Empate não se resolve pela ordem de nada.

    Ganha quem só cabe numa vaga e não tem concorrente nela. Lançamentos com a mesma
    descrição e o mesmo valor são o mesmo pagamento repetido: conta o primeiro. Descrição
    genérica não prova repetição, então esses concorrem entre si.
    """
    disputa: dict[_Vaga, list[tuple[Linha, int]]] = {}
    for t in do_mes:
        vagas, confirmado = _vagas(t, registros, ipca)
        for vaga in vagas if confirmado or not so_confirmados else ():
            disputa.setdefault(vaga, []).append((t, len(vagas)))
    return [(vaga, quem[0][0]) for vaga, quem in disputa.items()
            if quem[0][1] == 1
            and len({(_descricao(t) or t["id"], Decimal(t["amount"])) for t, _ in quem}) == 1]


def com_pagamentos_novos(registros: Sequence[RegistroImovel], soltos: Sequence[Linha],
                         ipca: Mapping[date, Decimal]
                         ) -> tuple[list[RegistroImovel], list[Linha]]:
    """Os imóveis com os pagamentos novos já contados, e o que sobrou sem dono.

    Nada é gravado: a cada leitura a conta sai de novo dos lançamentos. Vai do mês
    mais antigo ao mais novo, porque cada parcela parte do saldo da anterior. Dentro
    do mês, todos concorrem antes de qualquer baixa: primeiro os de descrição
    confirmada, depois os outros. Na dúvida, o pagamento fica sem dono.
    """
    atuais, ligados = list(registros), set()
    ordem = sorted(soltos, key=lambda t: (t["due_date"], str(t["id"])))
    for mes in sorted({_mes(t["due_date"]) for t in ordem}):
        for so_confirmados in (True, False):
            livres = [t for t in ordem if _mes(t["due_date"]) == mes and t["id"] not in ligados]
            for (i, papel), t in _ganhadores(livres, atuais, ipca, so_confirmados):
                atuais[i] = _com_pagamento(atuais[i], t, ipca)[papel]
                ligados.add(t["id"])
    return atuais, [t for t in ordem if t["id"] not in ligados]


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


def anuncios(ofertas: Sequence[Linha], hoje: date) -> tuple[Anuncio, ...]:
    """Do menor para o maior preço por m². Sem área não há preço por m²: vai para o fim."""
    lista = [Anuncio(
        chave=o["item_key"], nome=o["title"],
        proprio=o["item_key"].startswith(PREFIXO_DO_CONDOMINIO), preco=o["asking_price"],
        area_m2=o["area_m2"], preco_m2=o["asking_price"] / o["area_m2"] if o["area_m2"] else None,
        parcelado=o["installments"], fonte=o["source_name"], url=o["source_url"],
        visto_em=o["seen_on"], data_da_fonte=o["source_date"], confianca=o["confidence"],
        atualidade=im.atualidade_da_avaliacao(o["seen_on"], hoje), observacao=o["detail"])
        for o in ofertas]
    return tuple(sorted(lista, key=lambda a: (a.preco_m2 is None, a.preco_m2 or a.preco, a.chave)))


def tem_estimado(lista: Sequence[Anuncio]) -> bool:
    """Se a faixa por m² usa algum preço estimado, e não só preço lido em anúncio."""
    return any(a.confianca == "estimativa" for a in lista if a.preco_m2 is not None)


def faixa_do_m2(lista: Sequence[Anuncio]) -> tuple[Decimal, Decimal] | None:
    precos = [a.preco_m2 for a in lista if a.preco_m2 is not None]
    return (min(precos), max(precos)) if precos else None


def _valor_de_mercado(imovel: Linha, avaliacao: Linha | None, lista: Sequence[Anuncio],
                      hoje: date) -> tuple[Faixa, date | None, str | None]:
    """Faixa, data e nota do valor de mercado.

    Os anúncios lidos do mesmo condomínio dão a faixa. Enquanto a avaliação por anúncio
    vale, ela é a base: o anúncio tão novo quanto ela pode alargar a faixa, nunca estreitar,
    e o mais antigo ela já substituiu. Um anúncio só não apaga os que ela resume. Laudo,
    corretor e valor informado pelo dono valem mais que anúncio enquanto não vencem.
    Sem a área do imóvel não há faixa por anúncio: o preço de outro lote não diz o deste.
    """
    area = imovel["area_m2"]
    gravada = None if avaliacao is None else avaliacao["valued_on"]
    vigente = gravada is not None and im.atualidade_da_avaliacao(gravada, hoje) != "desatualizado"
    meus = [a for a in lista if area and a.proprio and a.confianca == "fato"
            and a.atualidade == "atual" and a.preco_m2 is not None
            and (not vigente or (avaliacao["source_type"] == "anuncio" and a.visto_em >= gravada))]
    if not meus:
        return (_faixa_da_avaliacao(avaliacao), gravada,
                None if avaliacao is None else avaliacao["source_note"])
    visto_em = max(a.visto_em for a in meus)
    precos = [(a.preco_m2 * area).quantize(Decimal("0.01")) for a in meus]
    # Preço pedido é fato do anúncio; como valor deste imóvel, é estimativa.
    baixo, alto = (Dado(p, visto_em, FONTE_AVALIACAO["anuncio"], "estimativa")
                   for p in (min(precos), max(precos)))
    quantos = f"{len(meus)} anúncio{'s' if len(meus) > 1 else ''} do mesmo condomínio."
    base = _faixa_da_avaliacao(avaliacao)
    # Avaliação gravada como "faltando" não tem pontas para alargar.
    if not vigente or base.baixo.valor is None or base.alto.valor is None:
        return Faixa(baixo, alto), visto_em, f"Menor e maior preço pedido em {quantos}"
    if base.baixo.valor <= baixo.valor and alto.valor <= base.alto.valor:
        return base, gravada, avaliacao["source_note"]
    return (Faixa(min(base.baixo, baixo, key=lambda d: d.valor),
                  max(base.alto, alto, key=lambda d: d.valor)), visto_em,
            f"Última avaliação por anúncio, alargada pelo preço pedido em {quantos}")


def montar_quadro(registro: RegistroImovel, hoje: date) -> Quadro:
    """``registro`` já vem com os pagamentos novos (ver ``com_pagamentos_novos``)."""
    imovel, avaliacao = registro.imovel, registro.avaliacao
    divida, falta = divida_do_imovel(registro.dividas)
    condicoes = None if divida is None else condicoes_da_divida(divida)
    historico = [] if divida is None else historico_da_divida(registro.saldos, divida["id"])
    ultimo = ultimo_saldo(historico)
    saldo = Dado.ausente(falta or "saldo devedor") if ultimo is None else ultimo.saldo_cheio
    desconto = Dado.ausente(falta) if condicoes is None else condicoes.desconto_pct
    a_venda = anuncios(registro.ofertas, hoje)
    valor, avaliado_em, nota = _valor_de_mercado(imovel, avaliacao, a_venda, hoje)
    taxa, taxa_base, parcela_em = _taxa(imovel, divida, valor, historico)
    mes, custo, patrimonio = _custo_do_mes(registro.vinculos, historico)
    quitada = saldo.valor == 0  # dívida paga não vence com o tempo
    pagos, sem_registro = _pagos(registro.vinculos, historico, quitada, hoje)
    atualidade_avaliacao = im.atualidade_da_avaliacao(avaliado_em, hoje)
    if taxa_base == TAXA_SOBRE_MERCADO:
        atualidade_taxa = atualidade_avaliacao
    else:
        atualidade_taxa = "atual" if quitada else im.atualidade_do_saldo(parcela_em, hoje)
    quitacao = _quitacao(divida, ultimo, condicoes)
    return Quadro(
        id=str(imovel["id"]), nome=imovel["name"], tipo=imovel["kind"],
        area_m2=imovel["area_m2"], valor=valor,
        avaliacao_nota=nota, preco_de_compra=imovel["purchase_price"] or None,
        comprado_em=imovel["acquired_on"],
        saldo=saldo, saldo_com_desconto=im.saldo_com_desconto(saldo, desconto), taxa=taxa,
        liquido=im.liquido_estimado(valor, taxa, saldo),
        partes=im.partes_do_valor(valor.baixo, taxa.baixo, saldo),
        partes_alto=im.partes_do_valor(valor.alto, taxa.alto, saldo),
        partes_custo=im.partes_do_custo(custo, patrimonio),
        quitacao=quitacao, pagos=pagos, sem_registro=sem_registro,
        saldos=_saldos_no_tempo(historico), por_ano=_por_ano(quitacao, ultimo),
        parcelas_ligadas=_parcelas_ligadas(registro.vinculos, historico),
        ligados_pelo_app=ligados_pelo_app(registro.vinculos),
        custo_por_papel=_custo_por_papel(registro.vinculos, historico, mes),
        custo=custo, patrimonio=patrimonio,
        foi_custo=im.foi_custo(custo, patrimonio), mes_do_custo=mes,
        atualidade_avaliacao=atualidade_avaliacao,
        atualidade_saldo="atual" if quitada else im.atualidade_do_saldo(
            None if ultimo is None else ultimo.referencia, hoje),
        tem_divida=divida is not None, ultimo=ultimo,
        taxa_base=taxa_base, atualidade_taxa=atualidade_taxa,
        anuncios=a_venda)
