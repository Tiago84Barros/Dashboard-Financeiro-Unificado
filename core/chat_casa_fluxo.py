"""Chat da aba "Casa financiada": textos, chave da conversa, contexto e resposta.

O contexto leva tudo que a tela mostra do financiamento da casa, mais os pagamentos ligados
e a conjuntura de ``core.contexto_mercado``. As contas saem prontas de ``core.casa_financiada``.
Dado que falta é nomeado, nunca some nem vira zero.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal

from core import casa_financiada as cf
from core import imoveis_dividas_quadro as qd
from core.chat_imoveis_fluxo import (
    _PAPEL,
    _br,
    _dado,
    _faixa,
    _limpo,
    _pagamentos,
    _pct,
    _reais,
    _soltos,
)
from core.chat_memory import conversation_key
from core.llm_grounding import aviso_ancoragem

TITULO = "🤖 Converse sobre o financiamento da casa (IA)"
PLACEHOLDER = "Pergunte sobre o financiamento da casa…"
ESPERA = "Lendo o financiamento da casa…"

AVISO = ("Casa onde a pessoa mora. Estes valores não entram nos investimentos nem em outra conta "
         "do app e não são patrimônio total.")


def chave() -> str:
    """Uma conversa só por pessoa: parcela nova não apaga o que já foi dito."""
    return conversation_key("casa_financiada", "aba")


def _meses(datas: Sequence[date]) -> str:
    return ", ".join(f"{d:%m/%Y}" for d in datas)


def _contrato(registro: qd.RegistroImovel) -> list[str]:
    divida, falta = qd.divida_do_imovel(registro.dividas)
    if divida is None:
        return [f"Contrato: FALTANDO ({falta})."]
    c = qd.condicoes_da_divida(divida)
    linhas = ["Contrato:", _dado("Juros por mês", c.taxa_mensal_pct, escrever=_pct),
              f"- Índice que corrige o saldo: {_limpo(c.indice) or 'FALTANDO'}"]
    if cf.e_sac(divida):
        linhas.append("- Sistema: SAC. O abatimento é quase igual todo mês; os juros caem com o "
                      "saldo, e a parcela tende a cair.")
    return linhas


def _conferir(casa: cf.CasaFinanciada) -> list[str]:
    linhas = [
        (casa.a_lancar, "Parcelas vencidas ainda não lançadas (fora da conta)"),
        (casa.sem_pagamento, "Parcelas sem pagamento lançado, que a conta CONSIDERA pagas"),
        (casa.abaixo_do_calculado, "Valor lançado menor que a parcela calculada"),
        (casa.sem_tr, "Meses sem TR lida, que ficaram sem correção")]
    return [*(f"- {rotulo}: {_meses(datas)}" for datas, rotulo in linhas if datas),
            *(f"- {a}" for a in casa.avisos)]


def _casa(registro: qd.RegistroImovel, casa: cf.CasaFinanciada) -> list[str]:
    area = casa.imovel.get("area_m2")
    linhas = [f"## Casa: {_limpo(casa.imovel['name'])} ({casa.imovel['kind']})",
              f"- Área: {_br(area, 2)} m²" if area is not None else "- Área: FALTANDO",
              _dado("Preço de compra", casa.comprado_por),
              _dado("Valor financiado", casa.financiado),
              _dado("Saldo devedor", casa.saldo),
              _dado("Parcelas que faltam", casa.restantes, escrever=lambda v: _br(v, 0)),
              f"- Total de parcelas que abatem a dívida: {casa.total or 'FALTANDO'}"]
    if casa.fim:
        linhas.append(f"- Mês previsto da última parcela: {casa.fim:%m/%Y} (estimativa; sem "
                      "antecipar nem atrasar)")
    linhas.append(_dado("Dívida já abatida pelas parcelas", casa.abatido))
    if casa.juros_pagos is not None and casa.correcao is not None:
        linhas += [f"- Juros nas parcelas já vencidas, sem o tempo de obra: {_reais(casa.juros_pagos)} "
                   "[estimativa]",
                   f"- Correção pelo índice já somada à dívida: {_reais(casa.correcao)} [estimativa]"]
    linhas.append(_faixa("Valor da casa", casa.valor, casa.atualidade_valor))
    linhas.append(_dado("Custo mensal" + (f" de {casa.custo_mes:%m/%Y}" if casa.custo_mes else ""),
                        casa.custo))
    linhas += [f"  - {_PAPEL[p]}: {_reais(v)}"
               f"{' por mês (o do ano dividido por 12)' if p == 'iptu' else ''} [{m:%m/%Y}]"
               for p, v, m in casa.custo_partes]
    linhas += _contrato(registro)
    if casa.parcelas:
        linhas.append("Para onde foi cada parcela (abatimento e juros são calculados; seguro e "
                      "tarifa são o que sobra do valor pago):")
        linhas += [f"  - {p.vencimento:%d/%m/%Y}: pago {_reais(p.pago)}; abatimento "
                   f"{_reais(p.amortizacao)}; juros {_reais(p.juros)}; seguro e tarifa "
                   f"{'FALTANDO' if p.outros is None else _reais(p.outros)}" for p in casa.parcelas]
    if casa.por_ano:
        linhas.append("Por ano do contrato (o previsto não inclui correção futura):")
        linhas += [f"  - {a.ano}: juros {_reais(a.juros)}; abatimento {_reais(a.amortizacao)}"
                   f"{' [previsto]' if a.previsto else ''}" for a in casa.por_ano]
    conferir = _conferir(casa)
    if conferir:
        linhas += ["A conferir:", *conferir]
    return linhas + _pagamentos(registro.vinculos)


def contexto(registros: Sequence[qd.RegistroImovel], soltos: Sequence[qd.Linha],
             tr: Mapping[date, Decimal], hoje: date, avisos: Sequence[str] = ()) -> str:
    """O contexto completo de uma pergunta, com a conjuntura no fim."""
    from core.contexto_mercado import bloco_contexto_mercado

    linhas = [f"Data de hoje: {hoje:%d/%m/%Y}", AVISO, *avisos]
    for r in registros:
        linhas += ["", *_casa(r, cf.montar_casa(r, tr, hoje))]
    linhas += ["", *_soltos(soltos)]
    return "\n".join(linhas).rstrip() + "\n\n" + bloco_contexto_mercado()


def responder(texto: str, historico: list[dict], pergunta: str) -> tuple[str, str]:
    """(resposta, aviso de número sem lastro no contexto)."""
    from core.llm_financeiro import chat_com_casa

    resposta = chat_com_casa(texto, historico, pergunta)
    return resposta, aviso_ancoragem(resposta, texto, pergunta)
